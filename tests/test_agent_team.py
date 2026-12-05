import asyncio
import pytest
from app.agent_team import AgentTeam
from app.agents import ActionBatch, BuildBatch, NarrativeBatch
from app.model_client import ModelResponse
from app.model_router import ModelPool
from test_agents import split_draft
from test_director import named_objective, seal_owned_ctx
from test_model_router import answer


class Client:
    def __init__(self):
        self.started=asyncio.Event(); self.release=asyncio.Event(); self.calls=[]; self.decisions=0
    async def decide(self,payload,*,deadline):
        self.decisions+=1
        a=answer(); a['answers']={k:v for k,v in a['answers'].items() if k in payload['questions']}
        return a
    async def generate(self,model,instructions,payload,output_type,*,deadline):
        self.calls.append((output_type,deadline))
        briefs,build=split_draft()
        if issubclass(output_type, ActionBatch):
            from app.agents import NarrativeBrief
            briefs.candidates[0].narrative=NarrativeBrief(speaker_id='dragon_1',purpose='Guide the crossing')
            result=output_type(candidates=[dict(
                **brief.model_dump(exclude={'mechanic_tags','interactions','geometry','objective'}),
                objective=named_objective(brief.objective, seal_owned_ctx()),
                action_ids=[i.interaction_id for i in brief.interactions] + (['cross_bridge_1'] if brief.geometry else []),
            ) for brief in briefs.candidates])
        elif output_type is BuildBatch:
            await self.started.wait(); result=build
        else:
            self.started.set(); await self.release.wait(); result=NarrativeBatch(items=[{'key':'a','lines':[]}])
        return ModelResponse(result,model,'req',None)


async def report(record): pass

@pytest.mark.asyncio
async def test_builder_and_narrative_overlap():
    c=Client(); job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=report)
    result=await asyncio.wait_for(job.proposals(),1)
    assert len(result.candidates)==2 and c.started.is_set()
    assert not job.narrative_task.done()
    c.release.set(); await job.narrative()
    await job.cancel()

@pytest.mark.asyncio
async def test_proposals_do_not_wait_for_narrative():
    await test_builder_and_narrative_overlap()

@pytest.mark.asyncio
async def test_one_repair_cycle_and_shared_deadline():
    c=Client(); c.release.set(); checks=0
    def validate(d):
        nonlocal checks
        checks+=1
        return ['SCENE_SPEC_FIT: width invalid'] if checks==1 else []
    job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=validate,report=report)
    await job.proposals(); await job.narrative()
    assert c.decisions==2
    assert sum(t is BuildBatch for t,_ in c.calls)==2
    assert len({deadline for _,deadline in c.calls})==1
    await job.cancel()

@pytest.mark.asyncio
async def test_director_repair_invalidates_dependents():
    c=Client(); checks=0
    def validate(d):
        nonlocal checks
        checks+=1
        return ['OBJECTIVE_REACHABLE: impossible goal'] if checks==1 else []
    job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=validate,report=report)
    await job.proposals()
    assert sum(issubclass(t, ActionBatch) for t,_ in c.calls)==2
    c.release.set(); await job.narrative(); await job.cancel()

@pytest.mark.asyncio
async def test_supersession_cancels_children():
    c=Client(); job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=report)
    await job.proposals(); await job.cancel()
    assert job.narrative_task.cancelled()

@pytest.mark.asyncio
async def test_two_sessions_do_not_share_trace():
    traces=[[],[]]; clients=[Client(),Client()]
    async def report0(r): traces[0].append(r)
    async def report1(r): traces[1].append(r)
    jobs=[AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=r) for c,r in zip(clients,[report0,report1])]
    await asyncio.gather(*(j.proposals() for j in jobs))
    assert {r.task_id for r in traces[0]}.isdisjoint(r.task_id for r in traces[1])
    await asyncio.gather(*(j.cancel() for j in jobs))


def test_agent_trace_redacts_secrets_and_bounds_size(monkeypatch):
    from app.agent_team import artifact
    import json
    monkeypatch.setenv('OPENROUTER_API_KEY','super-secret-test-value')
    result=artifact({'x':'super-secret-test-value'*2000})
    assert 'super-secret-test-value' not in json.dumps(result)
    assert len(json.dumps(result).encode())<3000 and result['truncated']

@pytest.mark.asyncio
async def test_semantic_repair_records_failed_contribution():
    c=Client();c.release.set();trace=[];checks=0
    async def capture(r): trace.append(r)
    def validate(d):
        nonlocal checks
        checks+=1
        return ['SCENE_SPEC_FIT: width invalid'] if checks==1 else []
    job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=validate,report=capture)
    await job.proposals();await job.narrative();await job.cancel()
    assert any(t.role=='builder' and t.status=='failed' and t.validation_errors for t in trace)

@pytest.mark.asyncio
async def test_narrative_validation_uses_remaining_repair_once():
    class BadNarrative(Client):
        def __init__(self): super().__init__();self.n=0
        async def generate(self,model,instructions,payload,output_type,*,deadline):
            if output_type is NarrativeBatch:
                self.started.set();self.n+=1
                output=NarrativeBatch(items=[{'key':'a','lines':[{'speaker_id':'invented' if self.n==1 else 'dragon_1','text':'Use the crossing.', 'requires':[]}]}])
                return ModelResponse(output,model,'req',None)
            return await super().generate(model,instructions,payload,output_type,deadline=deadline)
    c=BadNarrative();job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=report)
    await job.proposals();lines=await job.narrative()
    assert lines.items[0].lines[0].speaker_id=='dragon_1'
    assert c.n==2 and c.decisions==2
    await job.cancel()

@pytest.mark.asyncio
async def test_director_grounding_errors_repair_director():
    c=Client();c.release.set();checks=0
    def validate(d):
        nonlocal checks
        checks+=1
        return ['candidate[0]: grounded_in_event_ids cites unknown events [999].'] if checks==1 else []
    job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=validate,report=report)
    await job.proposals();await job.narrative();await job.cancel()
    assert sum(issubclass(t, ActionBatch) for t,_ in c.calls)==2

@pytest.mark.asyncio
async def test_specialists_receive_only_delegated_briefs():
    class Capture(Client):
        async def generate(self,model,instructions,payload,output_type,*,deadline):
            if output_type in (BuildBatch,NarrativeBatch):
                assert [b['key'] for b in payload['briefs']['candidates']]==['a']
            return await super().generate(model,instructions,payload,output_type,deadline=deadline)
    c=Capture();c.release.set();job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=report)
    await job.proposals();await job.narrative();await job.cancel()

@pytest.mark.asyncio
async def test_invalid_director_brief_repairs_before_specialists():
    class InvalidFirst(Client):
        async def generate(self,model,instructions,payload,output_type,*,deadline):
            result=await super().generate(model,instructions,payload,output_type,deadline=deadline)
            if issubclass(output_type, ActionBatch) and sum(issubclass(t, ActionBatch) for t,_ in self.calls)==1:
                result.parsed.candidates[1].grounded_in_event_ids=[99999]
            return result
    c=InvalidFirst();c.release.set();trace=[]
    async def capture(record): trace.append(record)
    job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=capture)
    await job.proposals();await job.narrative();await job.cancel()
    assert sum(issubclass(t, ActionBatch) for t,_ in c.calls)==2
    assert sum(t is BuildBatch for t,_ in c.calls)==1
    assert sum(t is NarrativeBatch for t,_ in c.calls)==1
    assert any(t.role=='director' and t.status=='failed' and 'grounded_in_event_ids' in str(t.validation_errors) for t in trace)

@pytest.mark.asyncio
async def test_repair_budget_is_bounded_and_deadline_error_is_truthful():
    from app.director import DirectorError
    c=Client();trace=[]
    async def capture(record):trace.append(record)
    before=asyncio.get_running_loop().time()
    job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=capture)
    assert 59 <= job.deadline-before <= 60.1
    job.deadline=before-1
    with pytest.raises(DirectorError,match='deadline'):
        await job.proposals()
    assert trace[-1].status=='failed' and 'deadline' in trace[-1].validation_errors[0]
    assert c.decisions<=1


@pytest.mark.asyncio
async def test_repair_unknown_action_before_dispatching_specialists():
    class UnknownAction(Client):
        async def generate(self, model, instructions, payload, output_type, *, deadline):
            result = await super().generate(model, instructions, payload, output_type, deadline=deadline)
            if issubclass(output_type, ActionBatch):
                if not payload['repair_feedback']:
                    candidate = result.parsed.candidates[1]
                    candidate.action_ids = ['invented_action']
                else:
                    assert payload['repair_feedback'] == ['candidate b: select distinct IDs from available_actions.']
                    assert payload['previous_briefs']['candidates'][1]['action_ids'] == ['invented_action']
            return result

    client = UnknownAction()
    client.release.set()
    job = AgentTeam(client, ModelPool()).start(seal_owned_ctx(), validate=lambda _: [], report=report)
    await job.proposals()
    await job.narrative()
    assert all(issubclass(output, ActionBatch) for output, _ in client.calls[:2])
    assert [output for output, _ in client.calls].count(BuildBatch) == 1
    await job.cancel()


@pytest.mark.asyncio
async def test_timeout_records_role_and_attempt():
    from app.director import DirectorError

    records = []

    async def capture(task):
        records.append(task)

    job = AgentTeam(Client(), ModelPool()).start(seal_owned_ctx(), validate=lambda _: [], report=capture)
    job.attempt = 2
    job.deadline = asyncio.get_running_loop().time()
    with pytest.raises(DirectorError) as caught:
        await job._call('director', 'test', {}, lambda: asyncio.sleep(5))
    assert caught.value.code == 'DIRECTOR_TIMEOUT'
    assert caught.value.message == 'Director attempt 2 exceeded the shared proposal deadline.'
    assert records[-1].status == 'failed'
    assert records[-1].validation_errors == [caught.value.message]



@pytest.mark.asyncio
async def test_completed_bridge_and_bell_stop_before_any_paid_calls():
    from app.director import DirectorError

    ctx = seal_owned_ctx()
    ctx.facts.update({'bridge.active': True, 'dragon.distracted': True})
    client = Client()
    job = AgentTeam(client, ModelPool()).start(ctx, validate=lambda _: [], report=report)
    with pytest.raises(DirectorError, match='fewer than two available mechanisms') as caught:
        await job.proposals()
    assert caught.value.code == 'TEAM_REJECTED'
    assert client.decisions == 0
    assert client.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(('method','role','model','seconds'), [
    ('speech','narrative','elevenlabs/eleven-v4',20),
    ('compose','composer','google/lyria-3-clip-preview',60),
])
async def test_audio_specialists_report_actual_model_usage_and_own_deadline(method,role,model,seconds):
    from unittest.mock import AsyncMock
    from app.audio import AudioClient, AudioResponse

    audio=AsyncMock(spec=AudioClient)
    operation=audio.synthesize if method=='speech' else audio.compose
    response=AudioResponse(b'audio',model,'gen-audio',{'prompt_tokens':9,'completion_tokens':4,'cost':0.04})
    operation.return_value=response
    records=[]
    async def capture(record): records.append(record)
    team=AgentTeam(Client(),ModelPool(),audio=audio)
    started=asyncio.get_running_loop().time()
    result=await getattr(team,method)('Approved scene content',report=capture,parent_task_id='agent_parent')
    assert result is response
    assert [r.status for r in records]==['running','succeeded']
    final=records[-1]
    assert final.role==role and final.requested_model==model and final.actual_model==model
    assert final.request_id=='gen-audio' and final.parent_task_id=='agent_parent'
    assert (final.input_tokens,final.output_tokens,final.cost_usd)==(9,4,0.04)
    assert final.output_artifact['audio_bytes']==5 and final.duration_ms is not None
    deadline=operation.await_args.kwargs['deadline']
    assert started+seconds <= deadline <= asyncio.get_running_loop().time()+seconds


@pytest.mark.asyncio
@pytest.mark.parametrize('expected_error', [True,False])
async def test_audio_failure_reports_safe_error(expected_error):
    from unittest.mock import AsyncMock
    from app.audio import AudioClient, AudioError

    audio=AsyncMock(spec=AudioClient)
    audio.synthesize.side_effect=AudioError('AUDIO_TIMEOUT','Speech deadline expired.') if expected_error else RuntimeError('private-provider-payload')
    records=[]
    async def capture(record): records.append(record)
    team=AgentTeam(Client(),ModelPool(),audio=audio)
    with pytest.raises(AudioError):
        await team.speech('Approved dialogue',report=capture)
    assert [r.status for r in records]==['running','failed']
    assert records[-1].validation_errors==['Speech deadline expired.' if expected_error else 'Audio generation failed.']
    assert 'private-provider-payload' not in str(records)


@pytest.mark.asyncio
async def test_music_cancellation_reaches_provider_and_trace():
    from unittest.mock import AsyncMock
    from app.audio import AudioClient

    audio=AsyncMock(spec=AudioClient)
    started=asyncio.Event()
    stopped=asyncio.Event()
    async def compose(*args,**kwargs):
        started.set()
        try: await asyncio.Future()
        finally: stopped.set()
    audio.compose.side_effect=compose
    records=[]
    async def capture(record): records.append(record)
    task=asyncio.create_task(AgentTeam(Client(),ModelPool(),audio=audio).compose('Approved scene',report=capture))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError): await task
    assert stopped.is_set()
    assert [r.status for r in records]==['running','cancelled']


@pytest.mark.asyncio
@pytest.mark.parametrize('method', ['speech','compose'])
async def test_audio_cancellation_during_initial_trace_finishes_record(method):
    from unittest.mock import AsyncMock
    from app.audio import AudioClient

    audio=AsyncMock(spec=AudioClient)
    recorded=asyncio.Event()
    records=[]
    async def capture(record):
        records.append(record)
        if record.status=='running':
            recorded.set()
            await asyncio.Future()
    team=AgentTeam(Client(),ModelPool(),audio=audio)
    task=asyncio.create_task(getattr(team,method)('Approved content',report=capture))
    await recorded.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError): await task
    assert [r.status for r in records]==['running','cancelled']
    assert records[0].task_id==records[-1].task_id
    assert records[-1].ended_at is not None and records[-1].duration_ms is not None
    audio.synthesize.assert_not_awaited()
    audio.compose.assert_not_awaited()


@pytest.mark.asyncio
async def test_team_close_closes_both_provider_clients():
    from unittest.mock import AsyncMock
    from app.audio import AudioClient

    client=AsyncMock()
    audio=AsyncMock(spec=AudioClient)
    await AgentTeam(client,ModelPool(),audio=audio).close()
    client.close.assert_awaited_once()
    audio.close.assert_awaited_once()


class ImmediateNarrativeClient(Client):
    def __init__(self,first_lines=None):
        super().__init__()
        self.payloads=[]
        self.first_lines=first_lines

    async def generate(self,model,instructions,payload,output_type,*,deadline):
        assert output_type is NarrativeBatch
        self.payloads.append(payload)
        assert 'requires=[]' in instructions
        items=[]
        for brief in payload['briefs']['candidates']:
            lines=[{'speaker_id':brief['narrative']['speaker_id'],'text':'Consider this route.','requires':[]}]
            if len(self.payloads)==1 and self.first_lines is not None:
                lines=self.first_lines
            items.append({'key':brief['key'],'lines':lines})
        return ModelResponse(NarrativeBatch(items=items),model,'req-narrative',None)


@pytest.mark.asyncio
@pytest.mark.parametrize(('template','status'), [('dragon','active'),('npc','prepared')])
async def test_audio_requests_objective_grounded_speech_for_missing_briefs(template,status):
    ctx=seal_owned_ctx()
    speaker=next(e for e in ctx.entities if e.template=='dragon')
    speaker.template=template
    speaker.status=status
    briefs,_=split_draft()
    original=briefs.model_dump()
    client=ImmediateNarrativeClient()
    job=AgentTeam(client,ModelPool(),audio=object()).start(ctx,validate=lambda _:[],report=report)
    await job._route(('narrative',),[])
    batch=await job._narrate(briefs)
    assert [item.key for item in batch.items]==['a','b']
    payload=client.payloads[0]
    assert payload['npc_speech_required'] is True
    for brief,delegated in zip(briefs.candidates,payload['briefs']['candidates']):
        assert delegated['narrative']['speaker_id']==speaker.entity_id
        assert brief.objective.description in delegated['narrative']['purpose']
    assert briefs.model_dump()==original


@pytest.mark.asyncio
async def test_audio_preserves_existing_director_narrative_brief():
    from app.agents import NarrativeBrief

    briefs,_=split_draft()
    briefs.candidates[0].narrative=NarrativeBrief(speaker_id='dragon_1',purpose='Respect the chosen quiet route.')
    original=briefs.model_dump()
    client=ImmediateNarrativeClient()
    job=AgentTeam(client,ModelPool(),audio=object()).start(seal_owned_ctx(),validate=lambda _:[],report=report)
    await job._route(('narrative',),[])
    await job._narrate(briefs)
    assert client.payloads[0]['briefs']['candidates'][0]['narrative']==original['candidates'][0]['narrative']
    assert briefs.model_dump()==original


@pytest.mark.asyncio
@pytest.mark.parametrize('reason', ['audio_disabled','no_npc','dead_dragon','pending','carried'])
async def test_missing_narrative_still_skips_without_eligible_audio_speaker(reason):
    ctx=seal_owned_ctx()
    if reason=='no_npc':
        ctx.entities=[e for e in ctx.entities if e.template not in ('npc','dragon')]
    elif reason=='dead_dragon':
        ctx.facts['dragon.alive']=False
    elif reason in ('pending','carried'):
        next(e for e in ctx.entities if e.template=='dragon').status=reason
    briefs,_=split_draft()
    client=ImmediateNarrativeClient()
    records=[]
    async def capture(record): records.append(record)
    job=AgentTeam(client,ModelPool(),audio=None if reason=='audio_disabled' else object()).start(
        ctx,validate=lambda _:[],report=capture)
    await job._route(('narrative',),[])
    assert (await job._narrate(briefs)).items==[]
    assert client.payloads==[]
    assert records[-1].role=='narrative' and records[-1].status=='skipped'


@pytest.mark.asyncio
@pytest.mark.parametrize('first_lines', [
    [],
    [{'speaker_id':'dragon_1','text':'   ','requires':[]}],
    [{'speaker_id':'dragon_1','text':'A later hint.','requires':[{'type':'at_cell','parameters':{'entity_id':'dragon_1','cell':[0,0]}}]}],
])
async def test_audio_narrative_repairs_missing_immediate_nonempty_line(first_lines):
    client=ImmediateNarrativeClient(first_lines)
    records=[]
    async def capture(record): records.append(record)
    job=AgentTeam(client,ModelPool(),audio=object()).start(seal_owned_ctx(),validate=lambda _:[],report=capture)
    await job._route(('narrative',),[])
    job.briefs,_=split_draft()
    job.narrative_task=job.spawn(job._narrate(job.briefs))
    batch=await job.narrative()
    assert all(item.lines[0].text.strip() and item.lines[0].requires==[] for item in batch.items)
    assert len(client.payloads)==2 and job.repair_used
    assert 'requires=[]' in client.payloads[1]['repair_feedback'][0]
    assert any(r.role=='narrative' and r.status=='failed' for r in records)
