"""Real local Postgres gates. No SQLite/fake database or hosted target is accepted."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
import pytest
import pytest_asyncio
from pydantic import ValidationError

from app.contracts import CommandReceipt, GenerationRecord, GenerationTrigger, SceneClientResult, SceneRecord
from app.director import draft_to_plan
from app.scenes import prepare_scene
from app.scenario import initial_state
from app.store import CommandIdReused, EventDraft, RevisionConflict, Store, StoreError, StoreUnavailable, committed, validate_db_url

import drafts as d

NOW = datetime(2026,12,5,tzinfo=timezone.utc)


@pytest_asyncio.fixture
async def store(settings):
    instance = Store(settings.db_url)
    await instance.open()
    await instance.acquire_runtime_owner()
    try:
        yield instance
    finally:
        await instance.close()


def state(sid='s_one',branch='b_one'):
    return initial_state(sid,branch,NOW)


def receipt(command_id='cmd_one', revision=0):
    return CommandReceipt(command_id=command_id,status='accepted',scene_id=None,revision=revision,
                          movement_seq=0,movement=None,rejection=None)


def generation(s,gen='gen_one',milestones=(),event_ids=()):
    return GenerationRecord(contract_version=3,generation_id=gen,parent_generation_id=None,branch_id=s.branch_id,
        trigger=GenerationTrigger(kind='milestone' if milestones else 'session_start',milestone_ids=list(milestones),source_event_ids=list(event_ids)),
        source_revision=s.revision,pre_selection_revision=None,source_event_ids=[],inherited_facts=s.facts,evidence_ids=[],
        candidates=[],validation=[],selection=None,status='planning',superseded_reason=None,outcome_event_ids=[],scene_id=None)


@pytest.mark.asyncio
async def test_concurrent_creation_is_idempotent_and_mismatched_body_rejected(store):
    results=await asyncio.gather(*(store.create_session('cmd_create','hash',state(f's_{i}',f'b_{i}')) for i in range(8)))
    assert len({sid for sid,_ in results})==1
    assert sum(created for _,created in results)==1
    assert len(await store.session_ids())==1
    with pytest.raises(CommandIdReused):
        await store.create_session('cmd_create','changed',state('s_other','b_other'))


@pytest.mark.asyncio
async def test_rollback_and_duplicate_receipt_precede_revision(store):
    original=state()
    await store.create_session('cmd_create','hash',original)
    changed=original.model_copy(update={'revision':1})
    with pytest.raises(ValidationError):
        await store.commit('s_one',0,changed,[committed('cmd_one'),EventDraft('nonexistent',{})],timestamp=NOW,
                           command=('cmd_one','body',receipt(revision=1)))
    assert (await store.load_state('s_one')).revision==0
    assert await store.last_event_id('s_one')==0
    assert await store.get_receipt('s_one','cmd_one') is None
    results=await asyncio.gather(*(store.commit('s_one',0,changed,[committed('cmd_one')],timestamp=NOW,
                                               command=('cmd_one','body',receipt(revision=1))) for _ in range(6)))
    assert sum(len(r.events) for r in results)==1
    assert (await store.load_state('s_one')).revision==1
    with pytest.raises(CommandIdReused):
        await store.commit('s_one',0,None,[],timestamp=NOW,command=('cmd_one','other',receipt()))
    with pytest.raises(RevisionConflict):
        await store.commit('s_one',0,None,[],timestamp=NOW)


@pytest.mark.asyncio
async def test_lost_commit_response_resolves_original_receipt_without_replay(store,monkeypatch):
    await store.create_session('cmd_create','hash',state())
    original=store._connection
    lost=False
    @asynccontextmanager
    async def uncertain(**kwargs):
        nonlocal lost
        should_lose=kwargs.get('write') and not lost
        if should_lose:
            lost=True
        async with original(**kwargs) as db:
            yield db
        if should_lose:
            raise StoreUnavailable('injected lost COMMIT response')
    monkeypatch.setattr(store,'_connection',uncertain)
    result=await store.commit('s_one',0,None,[committed('cmd_one')],timestamp=NOW,command=('cmd_one','body',receipt()))
    assert len(result.events)==1
    assert len(await store.events_after('s_one',0))==1
    assert await store.get_receipt('s_one','cmd_one') is not None


@pytest.mark.asyncio
async def test_snapshot_is_coherent_across_concurrent_commits(store):
    await store.create_session('cmd_create','hash',state())
    async def write():
        for rev in range(1,11):
            await store.commit('s_one',rev-1,state().model_copy(update={'revision':rev}),
                               [EventDraft('world.changed',{'revision':rev})],timestamp=NOW)
    async def read():
        for _ in range(15):
            snapshot=await store.snapshot_with_cursor('s_one')
            assert snapshot.state.revision==snapshot.last_event_id
    await asyncio.gather(write(),read())


@pytest.mark.asyncio
async def test_scene_immutable_ready_and_status_are_atomic(store,test_database,monkeypatch):
    s=state()
    await store.create_session('cmd_create','hash',s)
    plans = [draft_to_plan(draft, candidate_id=f'cand_{i}', branch_id=s.branch_id, source_revision=s.revision)
             for i, draft in enumerate(d.draft(d.bridge_far(), d.prepared_bell()).candidates)]
    record = GenerationRecord.model_validate({
        **generation(s).model_dump(), 'candidates': plans, 'status': 'awaiting_client', 'scene_id': 'scene_one',
        'pre_selection_revision': 0, 'selection': {'selected_candidate_id': plans[0].candidate_id, 'reason': 'Test.',
            'ranking': [{'candidate_id': plans[0].candidate_id, 'goal_match': 0, 'preference_match': 0, 'preparation_units': 2}]}})
    scene = SceneRecord(recipe=prepare_scene(plans[0], record.generation_id, 'scene_one'),
                        status='awaiting_client', error_code=None)
    await store.commit('s_one',0,None,[],timestamp=NOW,generations=[record],scenes=[scene])
    with pytest.raises(StoreError,match='immutable'):
        await store.save_scene('s_one',scene.model_copy(update={'recipe':scene.recipe.model_copy(update={'entity_id':'other'})}))
    with psycopg.connect(test_database.runtime_url,autocommit=True) as db:
        for statement in ('UPDATE darwin.scenes SET recipe=recipe', 'UPDATE darwin.events SET event=event',
                          'UPDATE darwin.preselection_snapshots SET state=state','DELETE FROM darwin.sessions',
                          'CREATE TABLE darwin.forbidden(id int)'):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                db.execute(statement)
    ready=SceneClientResult(command_id='cmd_ready',client_id='client_one',generation_id=record.generation_id,status='ready',error_code=None)
    await store.commit('s_one',0,None,[committed('cmd_ready')],timestamp=NOW,scenes=[scene.model_copy(update={'status':'active'})],
                       readiness=[('scene_one',ready)],command=('cmd_ready','ready_body',receipt('cmd_ready')))
    assert (await store.get_scene('s_one','scene_one')).status=='active'
    assert (await store.snapshot_with_cursor('s_one')).scene_summaries[0].status=='active'
    assert await store.get_scene('another_session','scene_one') is None

    # A newer failed recipe must not displace an older live scene from a bounded snapshot.
    later = record.model_copy(update={'generation_id': 'gen_two', 'scene_id': 'scene_two', 'status': 'failed'})
    failed = SceneRecord(recipe=prepare_scene(plans[0], later.generation_id, later.scene_id),
                         status='failed', error_code='UNSUPPORTED_TEMPLATE_VERSION')
    await store.commit('s_one', 0, None, [], timestamp=NOW, generations=[later], scenes=[failed])
    monkeypatch.setattr('app.store.MAX_SNAPSHOT_SCENES', 1)
    [visible] = (await store.snapshot_with_cursor('s_one')).scene_summaries
    assert visible.scene_id == 'scene_one' and visible.status == 'active'
    assert await store.get_scene('s_one', 'scene_two') == failed


@pytest.mark.asyncio
async def test_cross_session_foreign_keys_and_rls(store,test_database):
    await store.create_session('cmd_create','hash',state())
    await store.create_session('cmd_other','hash',state('s_two','b_two'))
    await store.save_generation('s_one',generation(state()))
    with psycopg.connect(test_database.runtime_url,autocommit=True) as db:
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            db.execute('INSERT INTO darwin.preselection_snapshots(session_id,generation_id,state,revision,last_event_id) VALUES(%s,%s,%s,0,0)',
                       ('s_two','gen_one',Jsonb(state('s_two','b_two').model_dump(mode='json'))))
        assert db.execute("SELECT count(*) FROM pg_tables WHERE schemaname='darwin' AND rowsecurity").fetchone()[0]==12
    with psycopg.connect(test_database.admin_url,autocommit=True) as db:
        probe = sql.Identifier(test_database.role + "_probe")
        db.execute(sql.SQL('CREATE ROLE {} NOLOGIN').format(probe))
        try:
            db.execute(sql.SQL('SET ROLE {}').format(probe))
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                db.execute('SELECT * FROM darwin.sessions')
            db.execute('RESET ROLE')
            # RLS still denies rows even if a future misconfiguration grants basic read access.
            db.execute(sql.SQL('GRANT USAGE ON SCHEMA darwin TO {}').format(probe))
            db.execute(sql.SQL('GRANT SELECT ON darwin.sessions TO {}').format(probe))
            db.execute(sql.SQL('SET ROLE {}').format(probe))
            assert db.execute('SELECT count(*) FROM darwin.sessions').fetchone()[0]==0
            db.execute('RESET ROLE')
        finally:
            db.execute(sql.SQL('DROP OWNED BY {}').format(probe))
            db.execute(sql.SQL('DROP ROLE {}').format(probe))


@pytest.mark.asyncio
async def test_milestone_overflow_stays_durable(store):
    s=state()
    await store.create_session('cmd_create','hash',s)
    drafts=[EventDraft('outcome.committed',{'kind':'gate_opened','entity_id':'gate_1','region_id':None,'detail':'Opened gate.'})]
    drafts += [EventDraft('milestone.recorded',{'milestone_id':f'ms_{i}','kind':'gate_opened'},source_refs=(0,),
                       milestone_id=f'ms_{i}',milestone_kind='gate_opened') for i in range(40)]
    await store.commit('s_one',0,None,drafts,timestamp=NOW)
    rows=await store.list_milestones('s_one',unclaimed=True)
    await store.save_generation('s_one',generation(s,milestones=[m.milestone_id for m in rows[:32]],event_ids=[m.event_id for m in rows[:32]]))
    assert len(await store.list_milestones('s_one',unclaimed=True))==8
    assert len(await store.list_milestones('s_one'))==40
    with pytest.raises(StoreError,match='already claimed'):
        await store.save_generation('s_one',generation(s,'gen_second',milestones=['ms_0'],event_ids=[2]))
    assert await store.get_generation('s_one','gen_second') is None


@pytest.mark.asyncio
async def test_owner_exclusion_and_loss_stop_writes(store,settings,test_database):
    other=Store(settings.db_url)
    await other.open()
    with pytest.raises(StoreError,match='Another Darwin runtime'):
        await other.acquire_runtime_owner()
    await other.close()
    with psycopg.connect(test_database.admin_url,autocommit=True) as admin:
        admin.execute('SELECT pg_terminate_backend(%s)',(store._owner.info.backend_pid,))
    with pytest.raises(StoreUnavailable,match='ownership'):
        await store.create_session('cmd_create','hash',state())
    assert await store.session_ids()==[]


@pytest.mark.asyncio
async def test_atomic_replay_initializer_rolls_back_creation_and_receipt(store):
    await store.create_session('cmd_create','hash',state())
    async def bad(sid):
        await store.commit(sid,0,None,[committed('cmd_child')],timestamp=NOW)
        raise ValueError('initializer failed')
    with pytest.raises(ValueError):
        await store.create_session('cmd_replay','body',state('s_replay','b_replay'),replay_of='s_one',initializer=bad)
    assert await store.find_replay('s_one','cmd_replay') is None
    assert not await store.has_session('s_replay')


def test_config_rejects_hosted_test_target_and_unverified_tls():
    for url in ('postgresql://user@db.remote.example/postgres', 'postgresql://user@127.0.0.1/postgres?hostaddr=8.8.8.8'):
        with pytest.raises(StoreError):
            validate_db_url(url,local_only=True)
    with pytest.raises(StoreError,match='sslmode=verify-full'):
        validate_db_url('postgresql://user@db.remote.example/postgres?sslmode=require')
    with pytest.raises(StoreError,match='required'):
        validate_db_url('')


@pytest.mark.asyncio
async def test_lost_engine_commit_resolves_immutable_generation_event(store,monkeypatch):
    s=state()
    await store.create_session('cmd_create','hash',s)
    original=store._connection
    lost=False
    @asynccontextmanager
    async def uncertain(**kwargs):
        nonlocal lost
        should_lose=kwargs.get('write') and not lost
        if should_lose:
            lost=True
        async with original(**kwargs) as db:
            yield db
        if should_lose:
            raise StoreUnavailable('injected lost engine COMMIT response')
    monkeypatch.setattr(store,'_connection',uncertain)
    result=await store.commit('s_one',0,None,
        [EventDraft('generation.started',{'generation_id':'gen_one'},generation_id='gen_one')],timestamp=NOW,
        generations=[generation(s)])
    assert len(result.events)==1
    assert (await store.get_generation('s_one','gen_one')).status=='planning'
    assert len(await store.events_after('s_one',0))==1


@pytest.mark.parametrize('owned', [True, False])
@pytest.mark.asyncio
async def test_cancelled_owner_check_finishes_without_cancelling_shared_connection(owned):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from app.store import RuntimeOwnershipLost

    started, release = asyncio.Event(), asyncio.Event()
    queries, interrupted = [], []

    async def execute(query):
        queries.append(query)
        started.set()
        try:
            await release.wait()
        except asyncio.CancelledError:
            interrupted.append(True)
            raise
        return SimpleNamespace(fetchone=AsyncMock(return_value={'owned': owned}))

    instance = Store('unused')
    instance._owner = SimpleNamespace(execute=execute)
    check = asyncio.create_task(instance.check_owner())
    following = None
    try:
        await started.wait()
        check.cancel()
        await asyncio.sleep(0)
        check.cancel()  # ASGI cancellation can repeat while the query is finishing.
        await asyncio.sleep(0)
        assert interrupted == [], 'Request cancellation must not reach the advisory-lock connection'
        assert not check.done(), 'Join the protected query before releasing its serialization lock'
        following = asyncio.create_task(instance.check_owner())
        await asyncio.sleep(0)
        assert len(queries) == 1
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await check
        if owned:
            await following
            assert not instance._ownership_lost
            assert len(queries) == 2
        else:
            with pytest.raises(RuntimeOwnershipLost):
                await following
            assert instance._ownership_lost
            assert len(queries) == 1, 'A lost owner must stay fenced, never reacquire'
    finally:
        release.set()
        await asyncio.gather(check, *([following] if following is not None else []), return_exceptions=True)


@pytest.mark.parametrize(('closed', 'unlock_fails'), [(False, False), (False, True), (True, False)])
@pytest.mark.asyncio
async def test_close_unlocks_owner_before_pooler_disconnect_and_always_closes(closed, unlock_fails):
    from types import SimpleNamespace

    calls = []

    async def execute(query):
        assert query == 'SELECT pg_advisory_unlock(68421, 1)'
        calls.append('unlock')
        if unlock_fails:
            raise psycopg.OperationalError('injected unlock failure')

    async def owner_close(): calls.append('owner close')
    async def pool_close(): calls.append('pool close')

    instance = Store('unused')
    instance._owner = SimpleNamespace(closed=closed, execute=execute, close=owner_close)
    instance.pool = SimpleNamespace(close=pool_close)
    if unlock_fails:
        with pytest.raises(psycopg.OperationalError, match='injected unlock failure'):
            await instance.close()
    else:
        await instance.close()
    assert calls == ([] if closed else ['unlock']) + ['owner close', 'pool close']
    assert instance._owner is None and instance.pool is None
    await instance.close()
    assert calls == ([] if closed else ['unlock']) + ['owner close', 'pool close']
