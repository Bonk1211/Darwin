"""Durable continuation planning, deterministic selection and client scene readiness."""
from __future__ import annotations

import asyncio
import json
import logging
from collections import deque
from collections.abc import Awaitable, Callable
from datetime import datetime
from functools import partial
from typing import Any

from app import darwin, rules
from app import scenes
from app.audio import SPEECH_MODEL
from app.audio_assets import AudioAssets
from app.narration import publish_narration
from app.contracts import (
    SceneLimits, SceneRecord, SceneClientResult, CandidatePlan, ReselectionRoute,
    AgentRunRecord, AgentTaskRecord, Dialogue, CommandReceipt, CommandRejection, Evidence, GenerationRecord, GenerationTrigger, InterventionRequest, ReplayRequest,
)
from app.director import DirectorError, SupersededSummary, build_context, propose_candidates, _check_draft, ProposalOutcome, _predicate_reasons
from app.navigation import cell_of
from app.route_preview import proposal_route
from app.scenario import SCENARIO, SEAL_ID
from app.state import WorldState
from app.store import CommandIdReused, EventDraft, RuntimeOwnershipLost, SessionNotFound, StoreUnavailable, body_sha256, committed, rejected, rule_event_drafts

logger = logging.getLogger(__name__)

PENDING_STATUSES = ('planning', 'selecting', 'awaiting_client')
CHECKED_STATUSES = ('selecting', 'awaiting_client')  # pending with a stored selection
OPEN_SCENE_STATUSES = ('awaiting_client',)
INTERVENTION_FACTS: tuple[str, ...] = ('dragon.can_hear',)
TRIGGER_MILESTONES: frozenset[str] = frozenset({
    rules.INSPECT_WITH_SEAL, rules.MS_GATE_OPENED, rules.MS_DRAGON_ALERTED, rules.MS_DRAGON_DISTRACTED, rules.MS_ROUTE_SIDE_ENTERED, rules.MS_SEAL_COLLECTED,
})
RESCUE_REASON = 'The player returned to inspect the dragon with the royal seal.'
GUARD_ENCOUNTER_REASON = 'The dragon spotted the player on the guarded main stairs, creating an opportunity to distract it.'
OUTCOME_EVENT_TYPES = frozenset({
    'selection.completed', 'generation.rejected', 'scene.prepared', 'scene.failed', 'scene.activated', 'generation.superseded',
    'objective.completed', 'system.error',
})
MAX_TRIGGER_ITEMS = 32
TEXT_LIMIT = 1000


def is_trigger_milestone(milestone_id: str) -> bool:
    return milestone_id in TRIGGER_MILESTONES or milestone_id.startswith('ms_objective_')


class EngineError(Exception):
    """A request-level refusal mapped to the shared HTTP error envelope by main.py."""

    def __init__(self, status: int, code: str, message: str, *, retryable: bool = False, current_revision: int | None = None):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message
        self.retryable, self.current_revision = retryable, current_revision


# ---------------------------------------------------------------------------- small helpers

def clip(text: str, limit: int = TEXT_LIMIT) -> str:
    text = ' '.join(str(text).split()) or 'No detail.'
    return text if len(text) <= limit else text[:limit - 3] + '...'


def _fmt(value: object) -> str:
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return 'unset' if value is None else str(value)


def rec(record: GenerationRecord, **update: Any) -> GenerationRecord:
    return GenerationRecord.model_validate({**record.model_dump(), **update})


def scene_copy(scene: SceneRecord, **update: Any) -> SceneRecord:
    return SceneRecord.model_validate({**scene.model_dump(), **update})


def selected(record: GenerationRecord) -> CandidatePlan | None:
    if record.selection is None:
        return None
    return next((c for c in record.candidates if c.candidate_id == record.selection.selected_candidate_id), None)


def seal_bypass_reason(record: GenerationRecord, state: WorldState) -> str | None:
    if record.inherited_facts.get('seal.owner') != state.player_id and rules.seal_bypassed_guard(state):
        return f'{state.player_id} took {SEAL_ID} through the side passage with the dragon undistracted, bypassing the previous plan.'
    return None


def can_respond_to_guard(state: WorldState) -> bool:
    return (rules.MS_DRAGON_ALERTED in state.recorded_milestone_ids and state.facts['seal.owner'] != state.player_id
            and state.facts['dragon.alive'] and state.facts['dragon.can_hear'] and not state.facts['dragon.distracted']
            and not any(e.kind == 'stated' and not e.superseded for e in state.evidence))


def guard_trigger(trigger: GenerationTrigger) -> bool:
    return trigger.kind == 'milestone' and rules.MS_DRAGON_ALERTED in trigger.milestone_ids


def plan_interactions(plan: CandidatePlan) -> list:
    seen, out = set(), []
    for interaction in [*plan.interactions, *(i for e in plan.entities for i in e.interactions)]:
        if interaction.interaction_id not in seen:
            seen.add(interaction.interaction_id)
            out.append(interaction)
    return out


def holds(predicate, state: WorldState) -> bool:
    """Same predicate semantics as the rules engine (used for dialogue dependencies)."""
    p = predicate.parameters
    if predicate.type == 'at_cell':
        if p.entity_id == state.player_id:
            position = state.player_position
        else:
            entity = next((e for e in state.entities if e.entity_id == p.entity_id), None)
            if entity is None:
                return False
            position = entity.position
        return cell_of(position[0], position[2]) == tuple(p.cell)
    if predicate.type == 'owns_item':
        if p.owner_id == state.player_id and p.item_id in state.inventory:
            return True
        return p.item_id == SEAL_ID and state.facts.get('seal.owner') == p.owner_id
    return p.interaction_id in state.activated_interaction_ids


def dialogue_id(candidate_id: str, index: int) -> str:
    return f'dlg_{candidate_id}_{index + 1}'


def ev_gen(kind: str, gen: str, scene: str | None = None, /, **payload: Any) -> EventDraft:
    return EventDraft(kind, payload, generation_id=gen, scene_id=scene)


def gen_write(record: GenerationRecord, drafts: list[EventDraft], extra_event_ids: tuple[int, ...] = ()):
    """Upsert `record` with this commit's lifecycle events appended to outcome_event_ids."""
    indexes = [i for i, d in enumerate(drafts) if d.type in OUTCOME_EVENT_TYPES and d.generation_id == record.generation_id]

    def write(assigned: list[int | None]) -> GenerationRecord:
        ids = [*record.outcome_event_ids, *extra_event_ids, *(assigned[i] for i in indexes if assigned[i] is not None)]
        return rec(record, outcome_event_ids=list(dict.fromkeys(ids)))
    return write


def receipt(command_id: str, status: str, state: WorldState, *, scene_id: str | None = None,
            rejection: CommandRejection | None = None, revision: int | None = None) -> CommandReceipt:
    return CommandReceipt(command_id=command_id, status=status, scene_id=scene_id,
                          revision=state.revision if revision is None else revision, movement_seq=state.movement_seq,
                          movement=state.movement, rejection=rejection)


# ---------------------------------------------------------------------------- engine

class Engine:
    def __init__(self, runtime, *, director, settings, autorun: bool = True):
        self.rt = runtime
        self.director = director
        self.settings = settings
        self.autorun = autorun
        self._work: deque[Callable[[], Awaitable[Any]]] = deque()
        self._tasks: set[asyncio.Task] = set()
        self._scheduled: set[str] = set()
        self._running: set[str] = set()
        self._model_lock = asyncio.Lock()
        self.team = None
        self._team_jobs = {}
        self.audio_assets = AudioAssets()
        self._audio_pending: set[tuple[str, str, str]] = set()
        self._audio_tasks: dict[tuple[str, str, str], asyncio.Task] = {}
        self._audio_slots = asyncio.Semaphore(2)

    # ------------------------------------------------------------------ plumbing

    @property
    def store(self):
        return self.rt.store

    def limits(self) -> SceneLimits:
        return SceneLimits()

    def _spawn(self, factory: Callable[[], Awaitable[Any]]) -> None:
        if not self.autorun:
            self._work.append(factory)
            return
        task = asyncio.create_task(self._guard(factory))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    @staticmethod
    async def _guard(factory: Callable[[], Awaitable[Any]]) -> None:
        try:
            await factory()
        except Exception:  # noqa: BLE001 - background work must never crash the loop
            logger.exception('engine.background_failed')

    async def drain(self) -> None:
        """Run scheduled model work until nothing can progress (deterministic in tests)."""
        for _ in range(10_000):
            if self._work:
                await self._guard(self._work.popleft())
            elif self._tasks:
                await asyncio.gather(*list(self._tasks), return_exceptions=True)
            else:
                return
        raise RuntimeError('engine.drain did not converge')

    async def _locked(self, session_id: str, fn: Callable[[WorldState, datetime], tuple[Any, list]], *, catch_up: bool = True) -> Any:
        return await self.rt.run_locked(session_id, fn, catch_up=catch_up)

    async def _commit(self, sid: str, state: WorldState, new_state, drafts: list[EventDraft], now: datetime, *,
                reason: str = 'engine', **kw):
        return await self.rt.commit(sid, state, new_state, drafts, reason=reason, now=now, **kw)

    # ------------------------------------------------------------------ lifecycle

    async def start(self) -> None:
        """Recovery: generations interrupted mid-flight (planning/selecting) are failed with
        INTERRUPTED, never silently completed. Pending and active immutable recipes survive restart; durable triggers resume."""
        for session_id in await self.store.session_ids():
            await self._locked(session_id, lambda state, now, sid=session_id: self._recover(sid, state, now), catch_up=False)
            await self._kick(session_id)

    async def stop(self) -> None:
        for job in self._team_jobs.values():
            job.signal_cancel()
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.gather(*(job.cancel() for job in self._team_jobs.values()), return_exceptions=True)
        self._team_jobs.clear()
        self._audio_tasks.clear()
        self._audio_pending.clear()
        self._work.clear()

    async def _recover(self, sid: str, state: WorldState, now: datetime):
        infos = []
        for record in await self.store.list_generations(sid):
            trace = await self.store.get_kv(sid, f'agent_run:{record.generation_id}')
            if trace and trace['status'] == 'running':
                trace['status'] = 'cancelled'
                for task in trace['tasks']:
                    if task['status'] in ('running', 'pending'): task['status'] = 'cancelled'
                infos.append(await self._commit(sid, state, None, [], now, reason='recovery', kv=[(f'agent_run:{record.generation_id}', trace)]))
            if record.status not in ('planning', 'selecting'):
                if record.status == 'awaiting_client' and (reason := await self._route_change_reason(sid, record, state)):
                    infos.append(await self._supersede(sid, state, now, record, reason))
                continue
            drafts = [ev_gen('system.error', record.generation_id, code='INTERRUPTED',
                             message=f'The server restarted while generation {record.generation_id} was {record.status}; '
                                     'it was marked failed, not completed.')]
            infos.append(await self._commit(sid, state, None, drafts, now, reason='recovery',
                                      generations=[gen_write(rec(record, status='failed'), drafts)]))
        return None, infos

    # ------------------------------------------------------------------ commit listener

    async def on_commit(self, info) -> None:
        if info.reason in ('recovery', 'agent_trace', 'audio'):
            return
        sid = info.session_id
        for event in info.events:
            if event.type == 'generation.superseded':
                job = self._team_jobs.get((sid, event.generation_id))
                if job is not None: job.signal_cancel()
                for key, task in list(self._audio_tasks.items()):
                    if key[:2] == (sid, event.generation_id):
                        task.cancel()
            elif event.type == 'scene.activated':
                for key, task in list(self._audio_tasks.items()):
                    if key[0] == sid and key[1] != event.generation_id:
                        task.cancel()
            if self.team is not None and self.team.audio is not None:
                if event.type == 'scene.activated':
                    self._schedule_audio(sid, event.generation_id, 'music', lambda event=event: self._compose_music(sid, event))
                elif event.type == 'dialogue.ready' and event.payload.audio_url is None:
                    self._schedule_audio(sid, event.generation_id, event.payload.dialogue_id,
                                         lambda event=event: self._speak_dialogue(sid, event))
        if any(event.type == 'world.changed' for event in info.events):
            await self._locked(sid, lambda state, now: self._reconcile(sid, info, state, now))
        await self._kick(sid)

    async def _kick(self, sid: str) -> None:
        """Schedule one generation if a deduplicated request is pending and nothing blocks it."""
        if sid in self._running or sid in self._scheduled:
            return
        try:
            request = await self._request(sid, await self.store.load_state(sid), await self.store.list_generations(sid))
        except SessionNotFound:
            return
        if request is None:
            return
        self._scheduled.add(sid)
        self._spawn(lambda: self._run_generation(sid))

    def _live_active(self, state: WorldState, gens: list[GenerationRecord]) -> bool:
        objective = state.active_objective
        if objective is None:
            return False
        for record in gens:
            plan = selected(record) if record.status == 'active' else None
            if plan is not None and plan.objective.objective_id == objective.objective_id:
                return True
        return False

    async def _request(self, sid: str, state: WorldState, gens: list[GenerationRecord]) -> GenerationTrigger | None:
        if len(gens) >= self.settings.max_generations_per_session:
            return None
        if any(record.status in PENDING_STATUSES for record in gens):
            return None
        consumed_ms = {m for record in gens for m in record.trigger.milestone_ids}
        consumed_events = {e for record in gens for e in record.trigger.source_event_ids}
        unconsumed = [m for m in await self.store.list_milestones(sid) if m.milestone_id not in consumed_ms]
        meaningful = [m for m in unconsumed if is_trigger_milestone(m.milestone_id)
                      and (m.milestone_id != rules.MS_DRAGON_ALERTED or can_respond_to_guard(state))]
        # source_event_id 0 marks evidence inherited from another session (replays): never a new request here.
        goals = [e for e in state.evidence if e.kind == 'stated' and not e.superseded and e.source_event_id > 0
                 and e.source_event_id not in consumed_events]
        forced = await self.store.pending_trigger(sid)
        if forced is not None:
            kind, extra = forced.kind, list(forced.source_event_ids)
        elif goals:
            kind, extra = 'goal', [goals[-1].source_event_id]
        elif meaningful:
            bypass = any(m.milestone_id == rules.MS_SEAL_COLLECTED for m in meaningful) and rules.seal_bypassed_guard(state)
            alert = any(m.milestone_id == rules.MS_DRAGON_ALERTED for m in meaningful)
            rescue = any(m.milestone_id == rules.INSPECT_WITH_SEAL for m in meaningful)
            if state.facts.get('dragon.freed') or (self._live_active(state, gens) and not (bypass or alert or rescue)):
                return None
            kind, extra = 'milestone', []
        elif not gens:
            kind, extra = 'session_start', []
        else:
            return None
        milestones = meaningful[:max(0, MAX_TRIGGER_ITEMS - len(extra))]
        sources = sorted({*extra, *(m.event_id for m in milestones)})[-MAX_TRIGGER_ITEMS:]
        return GenerationTrigger(kind=kind, milestone_ids=[m.milestone_id for m in milestones], source_event_ids=sources)

    # ------------------------------------------------------------------ generation pipeline

    async def _run_generation(self, sid: str) -> None:
        self._scheduled.discard(sid)
        if sid in self._running:
            return
        self._running.add(sid)
        try:
            async with self._model_lock:
                completion = await self._generate(sid)
            if completion is not None:
                await self._persist_generation(sid, *completion)
                job = self._team_jobs.get((sid, completion[0]))
                if job is not None:
                    self._spawn(lambda: self._finish_team(sid, completion[0], job))
        finally:
            self._running.discard(sid)
        await self._kick(sid)  # a superseded result, or triggers that arrived meanwhile, get one fresh generation

    async def _generate(self, sid: str):
        begun = await self._locked(sid, lambda state, now: self._begin(sid, state, now))
        if begun is None:
            return
        gen_id, source_state, ctx, sel_ctx = begun

        validation_attempt = 0

        def validate(cands: list[CandidatePlan]) -> list[str]:
            nonlocal validation_attempt
            validation_attempt += 1
            checks = darwin.validate_all(cands, source_state, sel_ctx)
            if sel_ctx.rescue and not any(v.eligible and darwin.is_rescue(c) for c, v in zip(cands, checks)):
                return [*darwin.semantic_reasons(cands, source_state, sel_ctx),
                        'Include a valid guardian_shackle scene with the sole release_guardian action and completion predicate.']
            if sel_ctx.guard_encounter and not any(v.eligible and darwin.guard_bell_objective(c)
                                                   for c, v in zip(cands, checks)):
                errors = darwin.semantic_reasons(cands, source_state, sel_ctx)
                if not any(darwin.guard_bell_objective(c) for c in cands):
                    errors.append('The guarded stairs require a generated bell scene with one interaction_activated '
                                  'objective targeting the ring interaction of the new bell. Propose a different alternative.')
                return errors
            # State-ineligible alternatives remain evidence; malformed geometry/references get one repair.
            repairable = {'OBJECTIVE_REACHABLE', 'REFERENCES_EXIST', 'SCENE_SPEC_FIT'}
            broken = any(not check.passed and check.code in repairable for v in checks for check in v.checks)
            if any(v.eligible for v in checks) and (not broken or validation_attempt > 1):
                return []
            return darwin.semantic_reasons(cands, source_state, sel_ctx)

        try:
            if self.team is None:
                outcome = await propose_candidates(self.director, ctx, source_revision=source_state.revision,
                                                   branch_id=source_state.branch_id, id_factory=self.rt.ids, validate=validate)
            else:
                checked = []
                def validate_draft(draft):
                    nonlocal checked
                    checked, errors = _check_draft(draft, ctx, source_revision=source_state.revision,
                                                  branch_id=source_state.branch_id, id_factory=self.rt.ids)
                    return errors or validate(checked)
                job = self.team.start(ctx, validate=validate_draft,
                    report=lambda task: self._record_agent_task(sid, gen_id, task))
                self._team_jobs[(sid, gen_id)] = job
                draft = await job.spawn(job.proposals())
                outcome = ProposalOutcome(checked, job.attempt, job.rejected_reasons,
                                          [draft.model_dump(mode='json')], 'openrouter-team')
        except DirectorError as error:
            return gen_id, partial(self._fail, sid, gen_id, error.code, error.message)
        except Exception:  # noqa: BLE001
            logger.exception('engine.generation_crashed session=%s generation=%s', sid, gen_id)
            return gen_id, partial(self._fail, sid, gen_id, 'ENGINE_ERROR', 'Generation failed inside the engine; see server logs.')
        return gen_id, partial(self._after_proposals, sid, gen_id, outcome, source_state, sel_ctx)

    async def _persist_generation(self, sid: str, gen_id: str, apply) -> None:
        # apply holds the original model result. Each retry reads the generation under its session lock.
        for delay in (0, 0.1, 0.5):
            if delay:
                await asyncio.sleep(delay)
            try:
                await self._locked(sid, apply)
                return
            except RuntimeOwnershipLost:
                raise  # the next owner's startup recovery closes interrupted generations
            except StoreUnavailable:
                logger.warning('generation.persistence_unavailable session=%s generation=%s', sid, gen_id)
            except Exception:
                logger.exception('generation.result_failed session=%s generation=%s', sid, gen_id)
                break
        # After exhausting result retries, record only the terminal error as soon as storage returns.
        fail = partial(self._fail, sid, gen_id, 'PERSISTENCE_FAILED', 'Could not persist the generation result.')
        while True:
            try:
                await self._locked(sid, fail)
                return
            except RuntimeOwnershipLost:
                raise
            except StoreUnavailable:
                await asyncio.sleep(2)

    async def _source_events(self, sid: str, trigger: GenerationTrigger) -> list[int]:
        ids = set(trigger.source_event_ids)
        for event_id in trigger.source_event_ids:
            event = await self.store.get_event(sid, event_id)
            if event is not None and event.type == 'milestone.recorded':
                ids.update(event.payload.source_event_ids)
        return sorted(ids)

    def _superseded_summaries(self, gens: list[GenerationRecord]) -> list[SupersededSummary]:
        out = []
        for record in gens:
            if record.status == 'superseded':
                plan = selected(record)
                out.append(SupersededSummary(generation_id=record.generation_id, candidate_id=plan.candidate_id if plan else None,
                                             title=plan.title if plan else 'No selected plan', reason=record.superseded_reason))
        return out

    async def _begin(self, sid: str, state: WorldState, now: datetime):
        gens = await self.store.list_generations(sid)
        trigger = await self._request(sid, state, gens)
        if trigger is None:
            return None, []
        seal_bypass = (rules.INSPECT_WITH_SEAL not in trigger.milestone_ids and trigger.kind == 'milestone' and rules.MS_SEAL_COLLECTED in trigger.milestone_ids
                       and rules.seal_bypassed_guard(state))
        infos = []
        guard_encounter = guard_trigger(trigger)
        rescue = rules.INSPECT_WITH_SEAL in trigger.milestone_ids
        if seal_bypass or guard_encounter or rescue:
            for prior in gens:
                reason = RESCUE_REASON if rescue else GUARD_ENCOUNTER_REASON if guard_encounter else seal_bypass_reason(prior, state)
                if prior.status == 'active' and reason:
                    infos.append(await self._supersede(sid, state, now, prior, reason))
                    state = infos[-1].state
            if infos:
                gens = await self.store.list_generations(sid)
        await self.store.save_pending_trigger(sid, None)
        gen_id = self.rt.ids('gen')
        record = GenerationRecord(
            contract_version=3, generation_id=gen_id, parent_generation_id=state.active_generation_id, branch_id=state.branch_id,
            trigger=trigger, source_revision=state.revision, pre_selection_revision=None,
            source_event_ids=await self._source_events(sid, trigger), inherited_facts=dict(state.facts),
            evidence_ids=[e.evidence_id for e in state.evidence if not e.superseded], candidates=[], validation=[],
            selection=None, status='planning', superseded_reason=None, outcome_event_ids=[], scene_id=None)
        info = await self._commit(sid, state, None, [ev_gen('generation.started', gen_id, generation_id=gen_id)], now,
                                  generations=[record], kv=[(f'presel:{gen_id}', state)])
        ctx = build_context(state, trigger=trigger, recent_outcomes=await self.store.recent_events(sid, ('outcome.committed',), 20),
                            superseded_summaries=self._superseded_summaries(gens), previous_generations=gens, seal_bypass=seal_bypass)
        sel_ctx = darwin.make_context(state, scene_limits=self.limits(), seal_bypass=seal_bypass, guard_encounter=guard_encounter, rescue=rescue)
        logger.info('generation.started session=%s generation=%s trigger=%s', sid, gen_id, trigger.kind)
        return (gen_id, state, ctx, sel_ctx), [*infos, info]

    async def _fail(self, sid: str, gen_id: str, code: str, message: str, state: WorldState, now: datetime):
        record = await self.store.get_generation(sid, gen_id)
        if record is None or record.status != 'planning':
            return None, []
        drafts = [ev_gen('system.error', gen_id, code=code, message=clip(message))]
        return None, [await self._commit(sid, state, None, drafts, now, generations=[gen_write(rec(record, status='failed'), drafts)])]

    async def _after_proposals(self, sid: str, gen_id: str, outcome, source_state: WorldState, sel_ctx, state: WorldState, now: datetime):
        record = await self.store.get_generation(sid, gen_id)
        if record is None or record.status != 'planning':
            return None, []  # e.g. failed by a restart in between
        if not outcome.accepted:
            reason = clip(f'Director proposals were rejected after {outcome.attempts} attempt(s): ' + '; '.join(outcome.rejected_reasons))
            drafts = [ev_gen('generation.rejected', gen_id, generation_id=gen_id, reason=reason)]
            return None, [await self._commit(sid, state, None, drafts, now, generations=[gen_write(rec(record, status='rejected'), drafts)])]
        cands = outcome.candidates
        record = rec(record, candidates=cands, status='selecting')
        infos = [await self._commit(sid, state, None, [ev_gen('candidates.proposed', gen_id, generation_id=gen_id)], now, generations=[record])]
        validation = darwin.validate_all(cands, source_state, sel_ctx)
        selection = darwin.select(cands, validation, sel_ctx)
        if selection is None:
            failed = [f'{v.candidate_id} {ch.code}: {ch.detail}' for v in validation for ch in v.checks if not ch.passed]
            reason = clip('No candidate passed the hard checks: ' + '; '.join(failed))
            drafts = [ev_gen('generation.rejected', gen_id, generation_id=gen_id, reason=reason)]
            infos.append(await self._commit(sid, state, None, drafts, now,
                                      generations=[gen_write(rec(record, status='rejected', validation=validation), drafts)]))
            return None, infos
        record = rec(record, validation=validation, selection=selection, pre_selection_revision=source_state.revision)
        drafts = [ev_gen('selection.completed', gen_id, selected_candidate_id=selection.selected_candidate_id)]
        infos.append(await self._commit(sid, state, None, drafts, now, generations=[gen_write(record, drafts)],
                                  kv=[(f'presel:{gen_id}', source_state)]))
        infos += await self._proceed(sid, gen_id, now)
        return None, infos

    async def _proceed(self, sid: str, gen_id: str, now: datetime) -> list:
        """After a selection: supersede if already obsolete, else activate a prepared plan or prepare its immutable scene recipe."""
        state = await self.store.load_state(sid)
        record = await self.store.get_generation(sid, gen_id)
        plan = selected(record)
        reason = (darwin.supersession_reason(plan, state, darwin.make_context(state, scene_limits=self.limits()))
                  or await self._route_change_reason(sid, record, state))
        if reason is not None:
            return [await self._supersede(sid, state, now, record, self._explain(record, state, reason))]
        if plan.scene_spec is None:
            info, stale = await self._activate(sid, record, plan, now)
            if info is not None:
                return [info]
            return [await self._supersede(sid, await self.store.load_state(sid), now, record, stale)]
        return [await self._create_scene(sid, state, now, record, plan)]

    def _explain(self, record: GenerationRecord, state: WorldState, reason: str) -> str:
        changed = [f'{key} {_fmt(record.inherited_facts.get(key))}->{_fmt(value)}'
                   for key, value in state.facts.items() if record.inherited_facts.get(key) != value]
        prefix = f'Facts changed since source revision {record.source_revision}: {", ".join(changed)}. ' if changed else ''
        return clip(prefix + reason)

    # ------------------------------------------------------------------ immutable scene preparation

    async def _create_scene(self, sid, state, now, record, plan, *, scene_id=None, lead=(), extra_scenes=(), **kw):
        try:
            recipe = scenes.prepare_scene(plan, record.generation_id, scene_id or self.rt.ids('scene'))
        except scenes.SceneRejected as error:
            drafts = [*lead, ev_gen('system.error', record.generation_id, code=error.code, message=clip(error.message))]
            return await self._commit(sid, state, None, drafts, now, scenes=list(extra_scenes),
                                      generations=[gen_write(rec(record, status='failed', scene_id=None), drafts)], **kw)
        scene = SceneRecord(recipe=recipe, status='awaiting_client', error_code=None)
        drafts = [*lead, ev_gen('scene.prepared', record.generation_id, recipe.scene_id,
                               scene_id=recipe.scene_id, generation_id=record.generation_id)]
        return await self._commit(sid, state, None, drafts, now, scenes=[*extra_scenes, scene],
                            generations=[gen_write(rec(record, status='awaiting_client', scene_id=recipe.scene_id), drafts)], **kw)

    async def _open_scenes(self, sid, generation_id):
        return [scene for scene in await self.store.list_scenes(sid, OPEN_SCENE_STATUSES)
                if scene.recipe.generation_id == generation_id]

    async def _record_agent_task(self, sid, gen_id, task):
        from app.agent_team import artifact
        async def save(state, now):
            record = await self.store.get_generation(sid, gen_id)
            if record is None: return None, []
            prior = await self.store.get_kv(sid, f'agent_run:{gen_id}')
            trace = AgentRunRecord.model_validate(prior) if prior else AgentRunRecord(
                generation_id=gen_id, branch_id=record.branch_id, source_revision=record.source_revision)
            safe_task = task.model_copy(update={'input_artifact': artifact(task.input_artifact), 'output_artifact': artifact(task.output_artifact)})
            by_id = {t.task_id: t for t in trace.tasks}; by_id[task.task_id] = safe_task
            trace.tasks = list(by_id.values())
            if record.status == 'superseded':
                trace.status = 'cancelled'
            elif trace.status == 'failed':
                pass  # Optional media cannot erase a failed core agent run.
            elif any(t.status in ('running', 'pending') for t in trace.tasks):
                trace.status = 'running'
            elif safe_task.role == 'composer' or safe_task.requested_model == SPEECH_MODEL:
                trace.status = 'completed'
            trace = AgentRunRecord.model_validate(trace.model_dump())
            return None, [await self._commit(sid, state, None, [], now, reason='agent_trace',
                                            kv=[(f'agent_run:{gen_id}', trace.model_dump(mode='json'))])]
        await self._locked(sid, save, catch_up=False)

    async def _team_status(self, sid, gen_id, status):
        async def save(state, now):
            value = await self.store.get_kv(sid, f'agent_run:{gen_id}')
            if value is None: return None, []
            record = await self.store.get_generation(sid, gen_id)
            value['status'] = 'cancelled' if record.status == 'superseded' else status
            if value['status'] == 'completed' and any(t['status'] in ('running', 'pending') for t in value['tasks']):
                value['status'] = 'running'
            return None, [await self._commit(sid, state, None, [], now, reason='agent_trace', kv=[(f'agent_run:{gen_id}', value)])]
        await self._locked(sid, save, catch_up=False)

    async def _finish_team(self, sid, gen_id, job):
        try:
            record = await self.store.get_generation(sid, gen_id)
            if record.status in ('failed', 'rejected', 'superseded'):
                await job.cancel()
                await self._team_status(sid, gen_id, 'failed')
                return
            batch = await job.narrative()
            await self._accept_agent_narrative(sid, gen_id, batch)
            await self._team_status(sid, gen_id, 'completed')
        except asyncio.CancelledError:
            await self._team_status(sid, gen_id, 'cancelled')
        except (DirectorError, ValueError):
            await self._team_status(sid, gen_id, 'failed')
        finally:
            await job.cancel()
            self._team_jobs.pop((sid, gen_id), None)

    async def _accept_agent_narrative(self, sid, gen_id, batch):
        async def accept(state, now):
            record = await self.store.get_generation(sid, gen_id)
            if record is None or record.branch_id != state.branch_id or record.status in ('superseded','failed','rejected','completed'):
                return None, []
            plan = selected(record)
            if plan is not None and plan.objective.objective_id in state.completed_objective_ids:
                return None, []
            if record.status == 'active' and (state.active_objective is None or state.active_objective.objective_id != plan.objective.objective_id):
                return None, []
            if len({item.key for item in batch.items}) != len(batch.items):
                raise ValueError('Duplicate narrative candidate keys.')
            saved = {}
            for item in batch.items:
                index = ('a','b').index(item.key)
                if index >= len(record.candidates): raise ValueError('Unknown narrative candidate.')
                candidate = record.candidates[index]
                entities = {e.entity_id for e in state.entities}
                predicate_entities = entities | {state.player_id}
                interactions = {i.interaction_id for e in state.entities for i in e.interactions}
                for line in item.lines:
                    if line.speaker_id not in entities or line.speaker_id == state.player_id: raise ValueError('Invalid narrative speaker.')
                    if _predicate_reasons('narrative', line.requires, predicate_entities, interactions): raise ValueError('Invalid narrative references.')
                saved[candidate.candidate_id] = [line.model_dump(mode='json') for line in item.lines]
            existing = await self.store.get_kv(sid, f'agent_narrative:{gen_id}')
            if existing is not None: return None, []
            infos = [await self._commit(sid, state, None, [], now, reason='agent_trace', kv=[(f'agent_narrative:{gen_id}',saved)])]
            if record.status == 'active':
                status = await self._dialogue_status(sid, record)
                drafts = await self._ready_lines(record, selected(record), state, status)
                infos.append(await self._commit(sid, state, None, drafts, now, kv=[(f'dialogue:{gen_id}',status)]))
            return None, infos
        await self._locked(sid, accept)

    # ------------------------------------------------------------------ dialogue

    def _schedule_audio(self, sid, gen_id, item_id, operation):
        key = (sid, gen_id, item_id)
        if gen_id is None or key in self._audio_pending:
            return
        self._audio_pending.add(key)

        async def run():
            self._audio_tasks[key] = asyncio.current_task()
            try:
                async with self._audio_slots:
                    await operation()
            finally:
                self._audio_tasks.pop(key, None)
                self._audio_pending.discard(key)

        self._spawn(run)

    async def _audio_current(self, sid, gen_id, branch_id, state=None):
        state = state or await self.store.load_state(sid)
        record = await self.store.get_generation(sid, gen_id)
        return (record is not None and record.status in ('active', 'completed')
                and record.branch_id == state.branch_id == branch_id and state.active_generation_id == gen_id)

    async def _audio_parent(self, sid, gen_id, role):
        trace = await self.store.get_kv(sid, f'agent_run:{gen_id}') or {}
        return next((task['task_id'] for task in reversed(trace.get('tasks', []))
                     if task['role'] == role and task['status'] == 'succeeded'
                     and task['requested_model'] != SPEECH_MODEL), None)

    async def _speak_dialogue(self, sid, event):
        line, gen_id = event.payload, event.generation_id
        parent = await self._audio_parent(sid, gen_id, 'narrative')

        async def current():
            return await self._audio_current(sid, gen_id, line.branch_id)

        async def synthesize(text):
            result = await self.team.speech(text, parent_task_id=parent,
                report=lambda task: self._record_agent_task(sid, gen_id, task))
            return result.data

        async def register(data):
            return await asyncio.to_thread(self.audio_assets.register, data)

        async def publish(kind, payload):
            # Captions were committed immediately; only append a successful audio upgrade.
            if kind != 'dialogue.ready' or payload['audio_url'] is None:
                return
            async def accept(state, now):
                if not await self._audio_current(sid, gen_id, line.branch_id, state):
                    return None, []
                status = await self.store.get_kv(sid, f'dialogue:{gen_id}') or {}
                if status.get(line.dialogue_id) != 'ready':
                    return None, []
                return None, [await self._commit(sid, state, None, [ev_gen(kind, gen_id, **payload)], now, reason='audio')]
            await self._locked(sid, accept, catch_up=False)

        await publish_narration(approved_text=line.text, dialogue_id=line.dialogue_id, speaker_id=line.speaker_id,
            branch_id=line.branch_id, requires_revision=line.requires_revision, synthesize=synthesize,
            register=register, is_current=current, publish=publish, timeout_seconds=35)

    async def _compose_music(self, sid, event):
        gen_id, branch_id = event.generation_id, event.branch_id
        if not await self._audio_current(sid, gen_id, branch_id):
            return
        state = await self.store.load_state(sid)
        record = await self.store.get_generation(sid, gen_id)
        plan = selected(record)
        context = json.dumps({'objective': plan.objective.model_dump(mode='json'),
            'mechanics': plan.mechanic_tags, 'facts': state.facts,
            'setting': 'Stylised fantasy ruins, stone paths, a seal, a bell and a dragon.'}, ensure_ascii=False)
        parent = await self._audio_parent(sid, gen_id, 'director')
        try:
            result = await self.team.compose(context, parent_task_id=parent,
                report=lambda task: self._record_agent_task(sid, gen_id, task))
            if not await self._audio_current(sid, gen_id, branch_id):
                return
            audio = await asyncio.to_thread(self.audio_assets.register, result.data)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning('music.unavailable session=%s generation=%s', sid, gen_id)
            return

        async def accept(state, now):
            if not await self._audio_current(sid, gen_id, branch_id, state):
                return None, []
            event = ev_gen('music.ready', gen_id, music_id=f'music_{gen_id}', generation_id=gen_id,
                branch_id=branch_id, requires_revision=state.revision, audio_url=audio.url)
            return None, [await self._commit(sid, state, None, [event], now, reason='audio')]
        await self._locked(sid, accept, catch_up=False)

    async def _dialogue_status(self, sid: str, record: GenerationRecord) -> dict[str, str]:
        return dict(await self.store.get_kv(sid, f'dialogue:{record.generation_id}') or {})

    async def _ready_lines(self, record: GenerationRecord, plan: CandidatePlan, state: WorldState, status: dict[str, str]) -> list[EventDraft]:
        """dialogue.ready for undelivered lines whose `requires` hold now (mutates `status`)."""
        drafts = []
        supplemental = await self.store.get_kv(state.session_id, f'agent_narrative:{record.generation_id}') or {}
        lines = [(dialogue_id(plan.candidate_id, i), line) for i, line in enumerate(plan.dialogue)]
        if plan.objective.objective_id not in state.completed_objective_ids:
            lines += [(f'agent_narrative_{plan.candidate_id}_{i}', Dialogue.model_validate(line))
                      for i, line in enumerate(supplemental.get(plan.candidate_id, []))]
        for line_id, line in lines:
            if status.get(line_id) in ('ready', 'cancelled'):
                continue
            if all(holds(p, state) for p in line.requires):
                status[line_id] = 'ready'
                drafts.append(ev_gen('dialogue.ready', record.generation_id, dialogue_id=line_id, speaker_id=line.speaker_id,
                                     text=line.text, audio_url=None, requires_revision=state.revision, branch_id=state.branch_id))
            else:
                status[line_id] = 'pending'
        return drafts

    def _cancel_lines(self, record: GenerationRecord, plan: CandidatePlan | None, status: dict[str, str]) -> list[EventDraft]:
        if plan is None:
            return []
        drafts = []
        for index, _line in enumerate(plan.dialogue):
            line_id = dialogue_id(plan.candidate_id, index)
            if status.get(line_id) in ('ready', 'cancelled'):
                continue
            status[line_id] = 'cancelled'
            drafts.append(ev_gen('dialogue.cancelled', record.generation_id, dialogue_id=line_id))
        return drafts

    # ------------------------------------------------------------------ supersession and activation

    async def _route_change_reason(self, sid: str, record: GenerationRecord, state: WorldState) -> str | None:
        if (rules.INSPECT_WITH_SEAL in state.recorded_milestone_ids and rules.INSPECT_WITH_SEAL not in record.trigger.milestone_ids
                and any(m.milestone_id == rules.INSPECT_WITH_SEAL for m in await self.store.list_milestones(sid, unclaimed=True))):
            return RESCUE_REASON
        if reason := seal_bypass_reason(record, state):
            return reason
        if guard_trigger(record.trigger):
            plan = selected(record)
            if plan is not None and darwin.guard_bell_objective(plan) and not can_respond_to_guard(state):
                return 'The opportunity to distract the dragon on the main stairs has passed.'
        elif can_respond_to_guard(state):
            if any(m.milestone_id == rules.MS_DRAGON_ALERTED for m in await self.store.list_milestones(sid, unclaimed=True)):
                return GUARD_ENCOUNTER_REASON
        return None

    async def _supersede(self, sid: str, state: WorldState, now: datetime, record: GenerationRecord, reason: str, *,
                   lead: list[EventDraft] = (), **kw):
        """Retire pending work and withdraw the objective if this generation still owns it."""
        reason = clip(reason)
        job = self._team_jobs.get((sid, record.generation_id))
        if job is not None: job.signal_cancel()
        status = await self._dialogue_status(sid, record)
        drafts = [*lead, ev_gen('generation.superseded', record.generation_id, record.scene_id, generation_id=record.generation_id, reason=reason)]
        scenes = [scene_copy(scene, status='superseded') for scene in await self._open_scenes(sid, record.generation_id)]
        plan = selected(record)
        drafts += self._cancel_lines(record, plan, status)
        new_state = None
        if record.status == 'active' and plan and state.active_objective == plan.objective:
            new_state = state.model_copy(update={'active_objective': None, 'revision': state.revision + 1})
            drafts.append(EventDraft('world.changed', {'revision': new_state.revision}))
        logger.info('generation.superseded session=%s generation=%s', sid, record.generation_id)
        return await self._commit(sid, state, new_state, drafts, now, scenes=scenes,
                            generations=[gen_write(rec(record, status='superseded', superseded_reason=reason), drafts)],
                            kv=[(f'dialogue:{record.generation_id}', status)], **kw)

    async def _activate(self, sid: str, record: GenerationRecord, plan: CandidatePlan, now: datetime, *, scene: SceneRecord | None = None,
                  lead: list[EventDraft] = (), command=None, body_hash: str | None = None,
                  receipt_fn: Callable[[WorldState], CommandReceipt] | None = None, readiness=()):
        """Revalidate against the latest state, then commit entities, navigation, objective, scene/generation
        status, scene.activated, world.changed and ready dialogue in ONE commit. Returns (info, None) or
        (None, stale_reason) without committing anything."""
        state = await self.store.load_state(sid)
        if record.branch_id != state.branch_id:
            return None, f'Generation {record.generation_id} belongs to branch {record.branch_id}, but the world is on {state.branch_id}.'
        if reason := await self._route_change_reason(sid, record, state):
            return None, reason
        failed = [ch for ch in darwin.check_still_valid(plan, state, darwin.make_context(state, scene_limits=self.limits())) if not ch.passed]
        if failed:
            return None, self._explain(record, state, f'{plan.candidate_id} is obsolete: ' + ' '.join(ch.detail for ch in failed))
        result = rules.activate_continuation(state, plan, now)
        if not result.accepted:
            return None, f'Activation of {plan.candidate_id} was refused by the rules: {result.rejection.message}'
        new_state = WorldState.model_validate({**result.state.model_dump(), 'active_generation_id': record.generation_id})
        gen_id = record.generation_id
        drafts = list(lead)
        generations, scenes = [], []
        for other in await self.store.list_generations(sid):
            if other.status == 'active' and other.generation_id != gen_id:
                reason = clip(f'Replaced by {gen_id}, activated at revision {new_state.revision}.')
                other_drafts = [ev_gen('generation.superseded', other.generation_id, other.scene_id, generation_id=other.generation_id, reason=reason)]
                drafts += other_drafts
                generations.append(rec(other, status='superseded', superseded_reason=reason))
        scene_id = scene.recipe.scene_id if scene is not None else None
        if scene is not None:
            scenes.append(scene_copy(scene, status='active'))
        drafts.append(ev_gen('scene.activated', gen_id, scene_id, generation_id=gen_id, scene_id=scene_id))
        drafts = rule_event_drafts(result, None, drafts, generation_id=gen_id, scene_id=scene_id)
        status = await self._dialogue_status(sid, record)
        drafts += await self._ready_lines(record, plan, new_state, status)
        generations.append(rec(record, status='active'))
        generations = [gen_write(item, drafts) for item in generations]
        info = await self._commit(sid, state, new_state, drafts, now, scenes=scenes, generations=generations,
                            kv=[(f'dialogue:{gen_id}', status)], command=command, body_hash=body_hash,
                            receipt=receipt_fn(new_state) if receipt_fn else None, readiness=readiness)
        logger.info('scene.activated session=%s generation=%s scene=%s revision=%d', sid, gen_id, scene_id, new_state.revision)
        return info, None

    async def _reconcile(self, sid: str, info, state: WorldState, now: datetime):
        """After a world change: supersede obsolete pending plans; deliver dialogue that became true;
        resolve an active continuation whose objective was completed."""
        infos = []
        gens = await self.store.list_generations(sid)
        ctx = darwin.make_context(state, scene_limits=self.limits())
        for record in gens:
            if record.status in CHECKED_STATUSES and record.selection is not None:
                reason = darwin.supersession_reason(selected(record), state, ctx) or await self._route_change_reason(sid, record, state)
                if reason is not None:
                    infos.append(await self._supersede(sid, state, now, record, self._explain(record, state, reason)))
        completed_events = {e.payload.objective_id: e.event_id for e in info.events if e.type == 'objective.completed'}
        for record in gens:
            plan = selected(record) if record.status == 'active' else None
            if plan is None:
                continue
            status = await self._dialogue_status(sid, record)
            drafts = await self._ready_lines(record, plan, state, status)
            objective_id = plan.objective.objective_id
            update: dict[str, Any] = {}
            extra = ()
            if objective_id in state.completed_objective_ids:
                extra = (completed_events[objective_id],) if objective_id in completed_events else ()
                unused = [i.interaction_id for i in plan_interactions(plan)
                          if i.type != 'inspect' and i.interaction_id not in state.activated_interaction_ids]
                if unused:
                    darwin_reason = darwin.supersession_reason(plan, state, ctx) or ''
                    reason = clip(f'{state.player_id} completed objective {objective_id} without using {", ".join(unused)} from this plan '
                                  f'({", ".join(plan.mechanic_tags)}), so the plan was bypassed. '
                                  + self._explain(record, state, darwin_reason))
                    drafts.append(ev_gen('generation.superseded', record.generation_id, record.scene_id, generation_id=record.generation_id, reason=reason))
                    drafts += self._cancel_lines(record, plan, status)
                    update = {'status': 'superseded', 'superseded_reason': reason}
                else:
                    update = {'status': 'completed'}
            if drafts or update:
                infos.append(await self._commit(sid, state, None, drafts, now, generations=[gen_write(rec(record, **update), drafts, extra)],
                                          kv=[(f'dialogue:{record.generation_id}', status)]))
        return None, infos

    # ------------------------------------------------------------------ client readiness

    async def client_result(self, sid: str, scene_id: str, body: SceneClientResult) -> CommandReceipt:
        body_hash = body_sha256({'scene_id': scene_id, **body.model_dump(mode='json')})

        async def fn(state: WorldState, now: datetime):
            prior = await self.store.get_receipt(sid, body.command_id)
            if prior is not None:
                if prior[0] != body_hash:
                    raise EngineError(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.')
                return prior[1].model_copy(update={'status': 'duplicate'}), []
            state = await self.rt.advance_elapsed(sid, now)
            scene = await self.store.get_scene(sid, scene_id)
            if scene is None:
                raise EngineError(404, 'SCENE_NOT_FOUND', 'Unknown scene ID.')
            recipe = scene.recipe
            if body.generation_id != recipe.generation_id:
                raise EngineError(409, 'SCENE_MISMATCH', 'Scene belongs to another generation.')
            record = await self.store.get_generation(sid, recipe.generation_id)
            record_cmd = dict(command=body, body_hash=body_hash, readiness=[(scene_id, body)])
            if scene.status == 'active':
                ack = receipt(body.command_id, 'duplicate', state, scene_id=scene_id)
                return ack, [await self._commit(sid, state, None, [], now, receipt=ack, **record_cmd)]
            if scene.status in ('failed', 'superseded'):
                reason = (record.superseded_reason if record else None) or scene.error_code or ''
                rejection = CommandRejection(code='UNAVAILABLE', message=clip(f'Scene {scene_id} is {scene.status}; it cannot activate. {reason}'))
                ack = receipt(body.command_id, 'rejected', state, scene_id=scene_id, rejection=rejection)
                return ack, [await self._commit(sid, state, None, [rejected(body.command_id, rejection)], now, receipt=ack, **record_cmd)]
            plan = selected(record) if record is not None else None
            identity_ok = (record is not None and record.status == 'awaiting_client' and record.scene_id == scene_id
                           and plan is not None and plan.candidate_id == recipe.candidate_id
                           and record.branch_id == recipe.branch_id == state.branch_id
                           and record.source_revision == recipe.source_revision)
            if identity_ok:
                try:
                    identity_ok = scenes.prepare_scene(plan, record.generation_id, scene_id) == recipe
                except scenes.SceneRejected:
                    identity_ok = False
            if not identity_ok:
                stale = 'Scene and pending generation identities no longer match.'
            elif body.status == 'failed':
                failed_scene = scene_copy(scene, status='failed', error_code=body.error_code)
                drafts = [committed(body.command_id), ev_gen('scene.failed', recipe.generation_id, scene_id,
                          scene_id=scene_id, generation_id=recipe.generation_id, code=body.error_code)]
                ack = receipt(body.command_id, 'accepted', state, scene_id=scene_id)
                return ack, [await self._commit(sid, state, None, drafts, now, scenes=[failed_scene],
                             generations=[gen_write(rec(record, status='failed'), drafts)], receipt=ack, **record_cmd)]
            else:
                info, stale = await self._activate(sid, record, plan, now, scene=scene, lead=[committed(body.command_id)],
                                             receipt_fn=lambda current: receipt(body.command_id, 'accepted', current, scene_id=scene_id),
                                             **record_cmd)
                if info is not None:
                    return info.receipt, [info]
            rejection = CommandRejection(code='UNAVAILABLE', message=clip(f'Stale scene not activated: {stale}'))
            ack = receipt(body.command_id, 'rejected', state, scene_id=scene_id, rejection=rejection)
            lead = [rejected(body.command_id, rejection)]
            if record is not None and record.status in PENDING_STATUSES and record.scene_id == scene_id:
                return ack, [await self._supersede(sid, state, now, record, stale, lead=lead, receipt=ack, **record_cmd)]
            return ack, [await self._commit(sid, state, None, lead, now,
                         scenes=[scene_copy(scene, status='superseded')], receipt=ack, **record_cmd)]
        return await self._locked(sid, fn, catch_up=False)

    # ------------------------------------------------------------------ judge tools

    @staticmethod
    def _check_fact(fact_key: str) -> None:
        if fact_key not in INTERVENTION_FACTS:
            raise EngineError(422, 'FACT_NOT_ALLOWED', f'Judge tools may change only: {", ".join(INTERVENTION_FACTS)}.')

    @staticmethod
    def _apply_fact(state: WorldState, key: str, value, text: str, *, bump: bool = True) -> Callable[[int], WorldState]:
        def build(first_event_id: int) -> WorldState:
            data = state.model_dump()
            data['facts'] = {**state.facts, key: value}
            data['evidence'].append(Evidence(evidence_id=f'ev_{first_event_id}', source_event_id=first_event_id, kind='observed',
                                             text=clip(text), predicates=[], superseded=False).model_dump())
            if bump:
                data['revision'] = state.revision + 1
            return WorldState.model_validate(data)
        return build

    async def intervene(self, sid: str, body: InterventionRequest) -> CommandReceipt:
        self._check_fact(body.fact_key)
        body_hash = body_sha256(body)

        async def fn(state: WorldState, now: datetime):
            prior = await self.store.get_receipt(sid, body.command_id)
            if prior is not None:
                if prior[0] != body_hash:
                    raise EngineError(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.')
                return prior[1].model_copy(update={'status': 'duplicate'}), []
            state = await self.rt.advance_elapsed(sid, now)
            if body.expected_revision != state.revision:
                raise EngineError(409, 'STALE_REVISION', 'Refresh the world snapshot.', retryable=True, current_revision=state.revision)
            gens = await self.store.list_generations(sid)
            target = next((g for g in reversed(gens) if g.status in CHECKED_STATUSES and g.selection is not None), None)
            if target is None:
                if any(g.status == 'planning' for g in gens):
                    raise EngineError(409, 'GENERATION_NOT_READY', 'A generation is still planning; intervene after its selection.', retryable=True)
                done = next((g for g in reversed(gens) if g.status in ('active', 'completed')), None)
                if done is not None:
                    raise EngineError(409, 'ENCOUNTER_ALREADY_ACTIVE',
                                      f'Generation {done.generation_id} is already {done.status}; a committed encounter is never undone. '
                                      f'Use POST /api/v1/sessions/{sid}/replays from its pre-selection snapshot instead.')
                raise EngineError(409, 'NO_PENDING_GENERATION', 'No pending generation has stored candidates to revalidate; use a replay.')
            return await self._intervene_locked(sid, state, now, body, body_hash, target)
        return await self._locked(sid, fn, catch_up=False)

    async def _intervene_locked(self, sid: str, state: WorldState, now: datetime, body: InterventionRequest, body_hash: str,
                          target: GenerationRecord):
        key, value = body.fact_key, body.value
        label = f'Judge intervention (demo tool, not a player action): {key} set to {_fmt(value)}.'
        open_scenes = await self._open_scenes(sid, target.generation_id)
        current_scene = open_scenes[-1].recipe.scene_id if open_scenes else None
        if state.facts.get(key) == value:  # nothing changes: record the request, keep everything
            ack = receipt(body.command_id, 'accepted', state, scene_id=current_scene)
            return ack, [await self._commit(sid, state, None, [committed(body.command_id)], now, command=body, body_hash=body_hash, receipt=ack)]
        preview = self._apply_fact(state, key, value, label)(1)
        ctx = darwin.make_context(preview, scene_limits=self.limits())
        plan = selected(target)
        still = [ch for ch in darwin.check_still_valid(plan, preview, ctx) if not ch.passed]
        validation = darwin.validate_all(target.candidates, preview, ctx)
        choice = darwin.select(target.candidates, validation, ctx) if still else None
        new_plan = next((c for c in target.candidates if choice and c.candidate_id == choice.selected_candidate_id), None)
        new_scene_id = self.rt.ids('scene') if new_plan is not None and new_plan.scene_spec is not None else None
        scene_for_receipt = current_scene if not still else new_scene_id
        ack = receipt(body.command_id, 'accepted', state, scene_id=scene_for_receipt, revision=state.revision + 1)
        drafts = [committed(body.command_id), EventDraft('world.changed', {'revision': state.revision + 1}, command_id=body.command_id)]
        infos = [await self._commit(sid, state, self._apply_fact(state, key, value, label), drafts, now, reason='intervention',
                              command=body, body_hash=body_hash, receipt=ack)]
        event_id = infos[0].events[0].event_id
        state = await self.store.load_state(sid)
        if not still:
            logger.info('intervention.kept session=%s generation=%s', sid, target.generation_id)
            return ack, infos  # the winner does not depend on this fact: no theatre
        why = f'{plan.candidate_id} became ineligible after judge intervention (event {event_id}: {key}={_fmt(value)}): ' + \
              ' '.join(ch.detail for ch in still)
        if new_plan is None:
            await self.store.save_pending_trigger(sid, GenerationTrigger(kind='intervention', milestone_ids=[], source_event_ids=[event_id]))
            infos.append(await self._supersede(sid, state, now, target, f'{why} No stored candidate remains eligible; a fresh generation follows.'))
            return ack, infos
        # Reselect the other eligible candidate; the obsolete scene (if any) is superseded, never activated.
        choice = choice.model_copy(update={'reason': clip(f'Reselected: {why} {choice.reason}')})
        status = await self._dialogue_status(sid, target)
        lead = [ev_gen('selection.completed', target.generation_id, selected_candidate_id=new_plan.candidate_id)]
        old_scenes = [scene_copy(scene, status='superseded') for scene in open_scenes]
        lead += self._cancel_lines(target, plan, status)
        forecast = ReselectionRoute(revision=state.revision, candidate_id=new_plan.candidate_id,
                                    path=await asyncio.to_thread(proposal_route, state, new_plan))
        record = rec(target, validation=validation, selection=choice, pre_selection_revision=state.revision,
                     reselection_route=forecast, status='selecting', scene_id=None)
        if new_plan.scene_spec is not None:
            infos.append(await self._create_scene(sid, state, now, record, new_plan, scene_id=new_scene_id, lead=lead, extra_scenes=old_scenes,
                                          kv=[(f'dialogue:{target.generation_id}', status)]))
            return ack, infos
        infos.append(await self._commit(sid, state, None, lead, now, scenes=old_scenes, generations=[gen_write(record, lead)],
                                  kv=[(f'dialogue:{target.generation_id}', status)]))
        infos += await self._proceed(sid, target.generation_id, now)
        return ack, infos

    async def replay(self, sid: str, body: ReplayRequest) -> str:
        """Create a labelled replay session; returns its session ID. Never writes the original session."""
        self._check_fact(body.fact_key)
        record = await self.store.get_generation(sid, body.generation_id)
        if record is None:
            raise EngineError(404, 'GENERATION_NOT_FOUND', 'Unknown generation ID.')
        snapshot = await self.store.get_kv(sid, f'presel:{body.generation_id}')
        if (snapshot is None or len(record.candidates) != 2 or
                (record.pre_selection_revision is None and record.trigger.kind != 'replay')):
            raise EngineError(409, 'REPLAY_UNAVAILABLE', 'This generation has no stored pre-selection snapshot and candidates.')
        body_hash = body_sha256({'replay_of': sid, **body.model_dump(mode='json')})
        found = await self.store.find_replay(sid, body.command_id)
        if found is not None:
            if found[1] != body_hash:
                raise EngineError(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.')
            return found[0]
        base = WorldState.model_validate_json(json.dumps(snapshot))
        authored = {entity.entity_id for entity in SCENARIO.entities}
        if any(entity.entity_id not in authored for entity in base.entities):
            raise EngineError(409, 'REPLAY_UNAVAILABLE', 'This checkpoint contains generated scenery from an earlier generation. '
                              'Replay the generation that created it or choose an earlier checkpoint.')
        new_sid, new_branch = self.rt.ids('s'), self.rt.ids('b')
        # Inherited evidence keeps its text and IDs, but its source events belong to the original session (0 = not here).
        evidence = [e.model_copy(update={'source_event_id': 0}) for e in base.evidence]
        start = WorldState.model_validate({**base.model_dump(), 'session_id': new_sid, 'branch_id': new_branch, 'movement': None,
                                           'simulated_at': self.rt.clock.now(), 'active_generation_id': None,
                                           'evidence': [e.model_dump() for e in evidence]})
        label = f'replay_of:{sid}/{body.generation_id}'
        infos = []
        due = None
        async def initialize(created_sid):
            nonlocal due
            token = self.rt._commit_infos.set(infos)
            try:
                await self._replay_locked(created_sid, await self.store.load_state(created_sid), self.rt.clock.now(),
                                          body, body_hash, sid, record, base)
                due = rules.next_settle_at(await self.store.load_state(created_sid))
            finally:
                self.rt._commit_infos.reset(token)
        try:
            new_sid, created = await self.store.create_session(body.command_id, body_hash, start, label=label,
                                                               replay_of=sid, initializer=initialize)
        except CommandIdReused:
            raise EngineError(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.') from None
        if created:
            self.rt.schedule_at(new_sid, due)
        await self.rt._notify(infos)
        if created:
            await self._kick(new_sid)
        return new_sid

    async def _replay_locked(self, sid: str, state: WorldState, now: datetime, body: ReplayRequest, body_hash: str, origin: str,
                       original: GenerationRecord, base: WorldState):
        key, value = body.fact_key, body.value
        label = (f'Labelled replay of {origin}/{original.generation_id} from pre-selection revision {base.revision} with judge change '
                 f'{key}={_fmt(value)} (demo tool, not a player action).')
        new_revision = state.revision + 1
        ack = receipt(body.command_id, 'accepted', state, revision=new_revision)
        drafts = [committed(body.command_id), EventDraft('world.changed', {'revision': new_revision}, command_id=body.command_id)]
        infos = [await self._commit(sid, state, self._apply_fact(state, key, value, label), drafts, now, reason='replay',
                              command=body, body_hash=body_hash, receipt=ack)]
        event_id = infos[0].events[0].event_id
        state = await self.store.load_state(sid)
        cands = [c.model_copy(update={'branch_id': state.branch_id, 'source_revision': state.revision}) for c in original.candidates]
        trigger = GenerationTrigger(kind='replay', milestone_ids=[], source_event_ids=[event_id])
        ctx = darwin.make_context(state, scene_limits=self.limits())
        validation = darwin.validate_all(cands, state, ctx)
        choice = darwin.select(cands, validation, ctx)
        gen_id = self.rt.ids('gen')
        record = GenerationRecord(
            contract_version=3, generation_id=gen_id, parent_generation_id=None, branch_id=state.branch_id, trigger=trigger,
            source_revision=state.revision, pre_selection_revision=state.revision if choice else None, source_event_ids=[event_id],
            inherited_facts=dict(state.facts), evidence_ids=[e.evidence_id for e in state.evidence if not e.superseded],
            candidates=cands, validation=validation, selection=choice, status='selecting' if choice else 'rejected',
            superseded_reason=None, outcome_event_ids=[], scene_id=None)
        drafts = [ev_gen('generation.started', gen_id, generation_id=gen_id), ev_gen('candidates.proposed', gen_id, generation_id=gen_id)]
        if choice is not None:
            drafts.append(ev_gen('selection.completed', gen_id, selected_candidate_id=choice.selected_candidate_id))
        else:
            failed = [f'{v.candidate_id} {ch.code}: {ch.detail}' for v in validation for ch in v.checks if not ch.passed]
            drafts.append(ev_gen('generation.rejected', gen_id, generation_id=gen_id,
                                 reason=clip('No stored candidate is feasible in this replay: ' + '; '.join(failed) + ' A fresh Director call follows.')))
            await self.store.save_pending_trigger(sid, GenerationTrigger(kind='replay', milestone_ids=[], source_event_ids=[event_id]))
        infos.append(await self._commit(sid, state, None, drafts, now, generations=[gen_write(record, drafts)], kv=[(f'presel:{gen_id}', state)]))
        if choice is not None:
            infos += await self._proceed(sid, gen_id, now)
        return None, infos

