"""Phase 4 orchestration: triggers -> Director -> Darwin -> build -> client readiness -> activation.

The engine is a commit listener (`on_commit`) plus a few request handlers (client results, judge
interventions, replays). It never mutates the world except through `EngineRuntime.commit`, always
under the session lock (`runtime.run_locked`), and it keeps the listener fast: model and build work
runs in spawned tasks (`_spawn`). In production those are asyncio tasks; with `autorun=False`
(tests) they wait in a queue until `await engine.drain()`, which makes ordering deterministic.

Triggers (deduplicated, durable): a generation is requested by
* `session_start` — a new session with no generation yet;
* meaningful milestones — `ms_route_side_entered`, `ms_seal_collected`, `ms_objective_*` and first
  entry into a reserved (bridge) region (`ms_region_bridge_deck`, `ms_region_far_landing`);
* an explicit `set_goal` (its stated evidence's `command.committed` event);
* `intervention` / `replay` (forced, see below).
Other milestones (gate opened, dragon alerted/distracted, bridge activated) never start model work
on their own but are coalesced into the next trigger as context. Ordinary steps, inspections,
failed or duplicate commands, SSE replays and snapshot refreshes commit no milestone and therefore
never start a generation. Requests are derived from the store (recorded milestones and stated
evidence not yet consumed by any GenerationRecord.trigger), so they survive restarts and a replayed
or retried action can never be counted twice (the store records each milestone ID once).

Coalescing: at most one pending continuation (planning/selecting/building/awaiting_client) per
session. A milestone trigger also waits while an *active* continuation still has its objective
unfinished (an explicit goal does not wait for that). A trigger that arrives while a generation is
planning is left for later: when the Director returns, its selection is checked against the newest
state; if it is already obsolete it is superseded and exactly one fresh generation starts from the
newest state. Model work is therefore bounded by meaningful milestones, never queued unboundedly,
and capped per session (`Settings.max_generations_per_session`).

Supersession: after every world-changing commit each pending generation's selected plan is
revalidated with `darwin.supersession_reason`; an obsolete one becomes `superseded` with a concrete
reason, its open job is marked `superseded` (a running Blender call keeps running, but its result is
recorded as late and never activates) and its undelivered dialogue is cancelled. Unrelated movement
or facts the plan does not depend on leave it pending. An *active* continuation whose objective gets
completed becomes `completed`, or `superseded` (bypassed) if the player completed it without using
the plan's own interactions (e.g. the seal taken via the side route instead of the bell plan).
Committed history and achievements are never rewritten.

Status transitions implemented:
  generation: planning -> selecting -> (rejected | superseded | building | active)
              building -> awaiting_client -> active -> (completed | superseded)
              planning|selecting|building -> failed (Director/builder/asset error, restart INTERRUPTED)
              building|awaiting_client -> superseded (stale) | failed (build/client failure)
  job:        queued -> running -> awaiting_client -> active
              queued|running|awaiting_client -> superseded ; running|awaiting_client -> failed

Judge tools (demo tools only):
* Interventions may change only INTERVENTION_FACTS (`dragon.can_hear`): it is a pure capability with
  no derived navigation state. The change is committed as labelled observed evidence. The pending
  generation's stored candidates are revalidated: an unaffected winner is kept; an invalidated
  winner is replaced by the other eligible candidate (new selection reason, old job superseded); if
  none remain the generation is superseded and one fresh generation (trigger `intervention`) runs.
  Interventions never touch an active/completed encounter (409 ENCOUNTER_ALREADY_ACTIVE -> replays).
* Replays create a NEW session (label `replay_of:<session>/<generation>`, new branch) from the stored
  pre-selection snapshot with the fact change applied, then re-run validation/selection on the
  stored candidates (re-targeted to the new branch). A Director call happens only if none is
  feasible. The original session is never written.
"""
from __future__ import annotations

import asyncio
import json
import logging
from collections import deque
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from app import assets, darwin, rules
from app.builder_queue import BuilderQueue, Outcome, QueuedBuild
from app.contracts import (
    BuildFailure, BuildLimits, BuildProgress, BuildRequest, BuildResult, CandidatePlan, ClientAssetResult,
    CommandReceipt, CommandRejection, Evidence, GenerationRecord, GenerationTrigger, InterventionRequest, JobError,
    JobRecord, ReplayRequest,
)
from app.director import DirectorError, SupersededSummary, build_context, propose_candidates
from app.navigation import cell_of
from app.scenario import SCENARIO, SEAL_ID
from app.state import WorldState
from app.store import CommandIdReused, EventDraft, SessionNotFound, body_sha256, committed, rejected, rule_event_drafts

logger = logging.getLogger(__name__)

PENDING_STATUSES = ('planning', 'selecting', 'building', 'awaiting_client')
CHECKED_STATUSES = ('selecting', 'building', 'awaiting_client')  # pending with a stored selection
OPEN_JOB_STATUSES = ('queued', 'running', 'awaiting_client')
INTERVENTION_FACTS: tuple[str, ...] = ('dragon.can_hear',)
TRIGGER_MILESTONES: frozenset[str] = frozenset({
    rules.MS_ROUTE_SIDE_ENTERED, rules.MS_SEAL_COLLECTED,
    *(rules.ms_region_entered(r.region_id) for r in SCENARIO.navigation.regions if r.requires_bridge),
})
OUTCOME_EVENT_TYPES = frozenset({
    'selection.completed', 'generation.rejected', 'asset.ready', 'scene.activated', 'generation.superseded',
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


def job_copy(job: JobRecord, **update: Any) -> JobRecord:
    return JobRecord.model_validate({**job.model_dump(), **update})


def selected(record: GenerationRecord) -> CandidatePlan | None:
    if record.selection is None:
        return None
    return next((c for c in record.candidates if c.candidate_id == record.selection.selected_candidate_id), None)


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


def ev_job(job: JobRecord) -> EventDraft:
    return EventDraft('job.updated', {'job_id': job.job_id, 'status': job.status, 'stage': job.stage},
                      generation_id=job.generation_id, job_id=job.job_id)


def ev_gen(kind: str, gen: str, job: str | None = None, /, **payload: Any) -> EventDraft:
    """An event whose envelope names generation `gen` (and job `job`); keyword arguments are the payload."""
    return EventDraft(kind, payload, generation_id=gen, job_id=job)


def gen_write(record: GenerationRecord, drafts: list[EventDraft], extra_event_ids: tuple[int, ...] = ()):
    """Upsert `record` with this commit's lifecycle events appended to outcome_event_ids."""
    indexes = [i for i, d in enumerate(drafts) if d.type in OUTCOME_EVENT_TYPES and d.generation_id == record.generation_id]

    def write(assigned: list[int | None]) -> GenerationRecord:
        ids = [*record.outcome_event_ids, *extra_event_ids, *(assigned[i] for i in indexes if assigned[i] is not None)]
        return rec(record, outcome_event_ids=list(dict.fromkeys(ids)))
    return write


def receipt(command_id: str, status: str, state: WorldState, *, job_id: str | None = None,
            rejection: CommandRejection | None = None, revision: int | None = None) -> CommandReceipt:
    return CommandReceipt(command_id=command_id, status=status, job_id=job_id,
                          revision=state.revision if revision is None else revision, movement_seq=state.movement_seq,
                          movement=state.movement, rejection=rejection)


# ---------------------------------------------------------------------------- engine

class Engine:
    def __init__(self, runtime, *, director, builder, settings, autorun: bool = True, builder_configured: bool = True):
        self.rt = runtime
        self.director = director
        self.settings = settings
        self.autorun = autorun
        self.builder_configured = builder_configured
        self._work: deque[Callable[[], Awaitable[Any]]] = deque()
        self._tasks: set[asyncio.Task] = set()
        self._scheduled: set[str] = set()
        self._running: set[str] = set()
        self._forced: dict[str, GenerationTrigger] = {}
        self.queue = BuilderQueue(builder, hooks=self, clock=runtime.clock, spawn=self._spawn)

    # ------------------------------------------------------------------ plumbing

    @property
    def store(self):
        return self.rt.store

    @property
    def builder_status(self) -> str:
        return self.queue.worker_state if self.builder_configured else 'not_configured'

    def limits(self) -> BuildLimits:
        s = self.settings
        return BuildLimits(max_objects=s.build_max_objects, max_triangles=s.build_max_triangles, max_bytes=s.build_max_bytes)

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
        """Run all scheduled engine and build work until nothing can progress (deterministic in tests).
        A build blocked on an unknown worker, or still running past its deadline, does not count."""
        for _ in range(10_000):
            if self._work:
                await self._guard(self._work.popleft())
            elif self._tasks:
                await asyncio.gather(*list(self._tasks), return_exceptions=True)
            elif self.queue.has_work():
                await self.queue.pump()
            else:
                return
        raise RuntimeError('engine.drain did not converge')

    async def _locked(self, session_id: str, fn: Callable[[WorldState, datetime], tuple[Any, list]], *, catch_up: bool = True) -> Any:
        return await self.rt.run_locked(session_id, fn, catch_up=catch_up)

    def _commit(self, sid: str, state: WorldState, new_state, drafts: list[EventDraft], now: datetime, *,
                reason: str = 'engine', **kw):
        return self.rt.commit(sid, state, new_state, drafts, reason=reason, now=now, **kw)

    # ------------------------------------------------------------------ lifecycle

    async def start(self) -> None:
        """Recovery: generations interrupted mid-flight (planning/selecting/building) are failed with
        INTERRUPTED, never silently completed. awaiting_client generations keep their manifest.
        The build worker starts idle; nothing is restarted automatically."""
        for session_id in self.store.session_ids():
            await self._locked(session_id, lambda state, now, sid=session_id: self._recover(sid, state, now), catch_up=False)

    async def stop(self) -> None:
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._work.clear()
        await self.queue.stop()

    def _recover(self, sid: str, state: WorldState, now: datetime):
        infos = []
        for record in self.store.list_generations(sid):
            if record.status not in ('planning', 'selecting', 'building'):
                continue
            drafts = [ev_gen('system.error', record.generation_id, code='INTERRUPTED',
                             message=f'The server restarted while generation {record.generation_id} was {record.status}; '
                                     'it was marked failed, not completed.')]
            infos.append(self._commit(sid, state, None, drafts, now, reason='recovery',
                                      generations=[gen_write(rec(record, status='failed'), drafts)]))
        return None, infos

    # ------------------------------------------------------------------ commit listener

    async def on_commit(self, info) -> None:
        if info.reason == 'recovery':
            return
        sid = info.session_id
        if any(event.type == 'world.changed' for event in info.events):
            await self._locked(sid, lambda state, now: self._reconcile(sid, info, state, now))
        self._kick(sid)

    def _kick(self, sid: str) -> None:
        """Schedule one generation if a deduplicated request is pending and nothing blocks it."""
        if sid in self._running or sid in self._scheduled:
            return
        try:
            request = self._request(sid, self.store.load_state(sid), self.store.list_generations(sid))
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

    def _request(self, sid: str, state: WorldState, gens: list[GenerationRecord]) -> GenerationTrigger | None:
        if len(gens) >= self.settings.max_generations_per_session:
            return None
        if any(record.status in PENDING_STATUSES for record in gens):
            return None
        consumed_ms = {m for record in gens for m in record.trigger.milestone_ids}
        consumed_events = {e for record in gens for e in record.trigger.source_event_ids}
        unconsumed = [m for m in self.store.list_milestones(sid) if m.milestone_id not in consumed_ms]
        meaningful = [m for m in unconsumed if is_trigger_milestone(m.milestone_id)]
        # source_event_id 0 marks evidence inherited from another session (replays): never a new request here.
        goals = [e for e in state.evidence if e.kind == 'stated' and not e.superseded and e.source_event_id > 0
                 and e.source_event_id not in consumed_events]
        forced = self._forced.get(sid)
        if forced is not None:
            kind, extra = forced.kind, list(forced.source_event_ids)
        elif goals:
            kind, extra = 'goal', [goals[-1].source_event_id]
        elif meaningful:
            if self._live_active(state, gens):
                return None  # the active continuation still owns the unfinished objective
            kind, extra = 'milestone', []
        elif not gens:
            kind, extra = 'session_start', []
        else:
            return None
        milestones = unconsumed[-MAX_TRIGGER_ITEMS:]
        sources = sorted({*extra, *(m.event_id for m in milestones)})[-MAX_TRIGGER_ITEMS:]
        return GenerationTrigger(kind=kind, milestone_ids=[m.milestone_id for m in milestones], source_event_ids=sources)

    # ------------------------------------------------------------------ generation pipeline

    async def _run_generation(self, sid: str) -> None:
        self._scheduled.discard(sid)
        if sid in self._running:
            return
        self._running.add(sid)
        try:
            await self._generate(sid)
        finally:
            self._running.discard(sid)
        self._kick(sid)  # a superseded result, or triggers that arrived meanwhile, get one fresh generation

    async def _generate(self, sid: str) -> None:
        begun = await self._locked(sid, lambda state, now: self._begin(sid, state, now))
        if begun is None:
            return
        gen_id, source_state, ctx, sel_ctx = begun

        def validate(cands: list[CandidatePlan]) -> list[str]:
            # Repair only when no candidate is eligible; one ineligible alternative is kept with its
            # failed checks (visible in the record) rather than discarding a valid plan.
            if any(v.eligible for v in darwin.validate_all(cands, source_state, sel_ctx)):
                return []
            return darwin.semantic_reasons(cands, source_state, sel_ctx)

        try:
            outcome = await propose_candidates(self.director, ctx, source_revision=source_state.revision,
                                               branch_id=source_state.branch_id, id_factory=self.rt.ids, validate=validate)
        except DirectorError as error:
            code, message = error.code, error.message
            await self._locked(sid, lambda state, now: self._fail(sid, gen_id, code, message, state, now))
            return
        except Exception:  # noqa: BLE001
            logger.exception('engine.generation_crashed session=%s generation=%s', sid, gen_id)
            await self._locked(sid, lambda state, now: self._fail(sid, gen_id, 'ENGINE_ERROR',
                                                                  'Generation failed inside the engine; see server logs.', state, now))
            return
        await self._locked(sid, lambda state, now: self._after_proposals(sid, gen_id, outcome, source_state, sel_ctx, state, now))

    def _source_events(self, sid: str, trigger: GenerationTrigger) -> list[int]:
        ids = set(trigger.source_event_ids)
        for event_id in trigger.source_event_ids:
            event = self.store.get_event(sid, event_id)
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

    def _begin(self, sid: str, state: WorldState, now: datetime):
        gens = self.store.list_generations(sid)
        trigger = self._request(sid, state, gens)
        if trigger is None:
            return None, []
        self._forced.pop(sid, None)
        gen_id = self.rt.ids('gen')
        record = GenerationRecord(
            contract_version=2, generation_id=gen_id, parent_generation_id=state.active_generation_id, branch_id=state.branch_id,
            trigger=trigger, source_revision=state.revision, pre_selection_revision=None,
            source_event_ids=self._source_events(sid, trigger), inherited_facts=dict(state.facts),
            evidence_ids=[e.evidence_id for e in state.evidence if not e.superseded], candidates=[], validation=[],
            selection=None, status='planning', superseded_reason=None, outcome_event_ids=[])
        info = self._commit(sid, state, None, [ev_gen('generation.started', gen_id, generation_id=gen_id)], now, generations=[record])
        ctx = build_context(state, trigger=trigger, recent_outcomes=self.store.recent_events(sid, ('outcome.committed',), 20),
                            superseded_summaries=self._superseded_summaries(gens))
        sel_ctx = darwin.make_context(state, asset_limits=self.limits())
        logger.info('generation.started session=%s generation=%s trigger=%s', sid, gen_id, trigger.kind)
        return (gen_id, state, ctx, sel_ctx), [info]

    def _fail(self, sid: str, gen_id: str, code: str, message: str, state: WorldState, now: datetime):
        record = self.store.get_generation(sid, gen_id)
        if record is None or record.status not in PENDING_STATUSES:
            return None, []
        drafts = [ev_gen('system.error', gen_id, code=code, message=clip(message))]
        return None, [self._commit(sid, state, None, drafts, now, generations=[gen_write(rec(record, status='failed'), drafts)])]

    def _after_proposals(self, sid: str, gen_id: str, outcome, source_state: WorldState, sel_ctx, state: WorldState, now: datetime):
        record = self.store.get_generation(sid, gen_id)
        if record is None or record.status != 'planning':
            return None, []  # e.g. failed by a restart in between
        if not outcome.accepted:
            reason = clip(f'Director proposals were rejected after {outcome.attempts} attempt(s): ' + '; '.join(outcome.rejected_reasons))
            drafts = [ev_gen('generation.rejected', gen_id, generation_id=gen_id, reason=reason)]
            return None, [self._commit(sid, state, None, drafts, now, generations=[gen_write(rec(record, status='rejected'), drafts)])]
        cands = outcome.candidates
        record = rec(record, candidates=cands, status='selecting')
        infos = [self._commit(sid, state, None, [ev_gen('candidates.proposed', gen_id, generation_id=gen_id)], now, generations=[record])]
        validation = darwin.validate_all(cands, source_state, sel_ctx)
        selection = darwin.select(cands, validation, sel_ctx)
        if selection is None:
            failed = [f'{v.candidate_id} {ch.code}: {ch.detail}' for v in validation for ch in v.checks if not ch.passed]
            reason = clip('No candidate passed the hard checks: ' + '; '.join(failed))
            drafts = [ev_gen('generation.rejected', gen_id, generation_id=gen_id, reason=reason)]
            infos.append(self._commit(sid, state, None, drafts, now,
                                      generations=[gen_write(rec(record, status='rejected', validation=validation), drafts)]))
            return None, infos
        record = rec(record, validation=validation, selection=selection, pre_selection_revision=source_state.revision)
        drafts = [ev_gen('selection.completed', gen_id, selected_candidate_id=selection.selected_candidate_id)]
        infos.append(self._commit(sid, state, None, drafts, now, generations=[gen_write(record, drafts)],
                                  kv=[(f'presel:{gen_id}', source_state)]))
        infos += self._proceed(sid, gen_id, now)
        return None, infos

    def _proceed(self, sid: str, gen_id: str, now: datetime) -> list:
        """After a selection: supersede if already obsolete, else activate a prepared plan or queue its one build."""
        state = self.store.load_state(sid)
        record = self.store.get_generation(sid, gen_id)
        plan = selected(record)
        reason = darwin.supersession_reason(plan, state, darwin.make_context(state, asset_limits=self.limits()))
        if reason is not None:
            return [self._supersede(sid, state, now, record, self._explain(record, state, reason))]
        if plan.asset_spec is None:
            info, stale = self._activate(sid, record, plan, now)
            if info is not None:
                return [info]
            return [self._supersede(sid, self.store.load_state(sid), now, record, stale)]
        return [self._create_job(sid, state, now, record, plan)]

    def _explain(self, record: GenerationRecord, state: WorldState, reason: str) -> str:
        changed = [f'{key} {_fmt(record.inherited_facts.get(key))}->{_fmt(value)}'
                   for key, value in state.facts.items() if record.inherited_facts.get(key) != value]
        prefix = f'Facts changed since source revision {record.source_revision}: {", ".join(changed)}. ' if changed else ''
        return clip(prefix + reason)

    # ------------------------------------------------------------------ jobs

    def _new_job(self, record: GenerationRecord, plan: CandidatePlan, now: datetime, job_id: str | None = None) -> tuple[JobRecord, BuildRequest]:
        job_id = job_id or self.rt.ids('job')
        request = BuildRequest(contract_version=2, job_id=job_id, branch_id=record.branch_id, generation_id=record.generation_id,
                               candidate_id=plan.candidate_id, source_revision=record.source_revision, asset_id=self.rt.ids('asset'),
                               spec=plan.asset_spec, limits=self.limits(), deadline_seconds=self.settings.build_deadline_s)
        job = JobRecord(job_id=job_id, generation_id=record.generation_id, candidate_id=plan.candidate_id, status='queued', stage='queued',
                        started_at=None, updated_at=now, manifest=None, error=None, worker_state=self.queue.worker_state)
        return job, request

    def _create_job(self, sid: str, state: WorldState, now: datetime, record: GenerationRecord, plan: CandidatePlan, *,
                    job_id: str | None = None, lead: list[EventDraft] = (), extra_jobs: list[JobRecord] = (), **kw):
        job, request = self._new_job(record, plan, now, job_id)
        drafts = [*lead, ev_job(job)]
        info = self._commit(sid, state, None, drafts, now, jobs=[*extra_jobs, job],
                            generations=[gen_write(rec(record, status='building'), drafts)], **kw)
        self.queue.enqueue(QueuedBuild(sid, job.job_id, request))
        logger.info('job.queued session=%s job=%s generation=%s', sid, job.job_id, record.generation_id)
        return info

    def _open_jobs(self, sid: str, generation_id: str) -> list[JobRecord]:
        return [j for j in self.store.list_jobs(sid, OPEN_JOB_STATUSES) if j.generation_id == generation_id]

    # ------------------------------------------------------------------ dialogue

    def _dialogue_status(self, sid: str, record: GenerationRecord) -> dict[str, str]:
        return dict(self.store.get_kv(sid, f'dialogue:{record.generation_id}') or {})

    def _ready_lines(self, record: GenerationRecord, plan: CandidatePlan, state: WorldState, status: dict[str, str]) -> list[EventDraft]:
        """dialogue.ready for undelivered lines whose `requires` hold now (mutates `status`)."""
        drafts = []
        for index, line in enumerate(plan.dialogue):
            line_id = dialogue_id(plan.candidate_id, index)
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

    def _supersede(self, sid: str, state: WorldState, now: datetime, record: GenerationRecord, reason: str, *,
                   lead: list[EventDraft] = (), **kw):
        """Mark a generation superseded with a concrete reason, retire its open jobs and cancel its
        undelivered dialogue. Event-only: committed world content is never touched."""
        reason = clip(reason)
        status = self._dialogue_status(sid, record)
        drafts = [*lead, ev_gen('generation.superseded', record.generation_id, generation_id=record.generation_id, reason=reason)]
        jobs = []
        for job in self._open_jobs(sid, record.generation_id):
            job = job_copy(job, status='superseded', updated_at=now)
            jobs.append(job)
            drafts.append(ev_job(job))
        drafts += self._cancel_lines(record, selected(record), status)
        logger.info('generation.superseded session=%s generation=%s', sid, record.generation_id)
        return self._commit(sid, state, None, drafts, now, jobs=jobs,
                            generations=[gen_write(rec(record, status='superseded', superseded_reason=reason), drafts)],
                            kv=[(f'dialogue:{record.generation_id}', status)], **kw)

    def _activate(self, sid: str, record: GenerationRecord, plan: CandidatePlan, now: datetime, *, job: JobRecord | None = None,
                  lead: list[EventDraft] = (), command=None, body_hash: str | None = None,
                  receipt_fn: Callable[[WorldState], CommandReceipt] | None = None):
        """Revalidate against the latest state, then commit entities, navigation, objective, job/generation
        status, scene.activated, world.changed and ready dialogue in ONE commit. Returns (info, None) or
        (None, stale_reason) without committing anything."""
        state = self.store.load_state(sid)
        if record.branch_id != state.branch_id:
            return None, f'Generation {record.generation_id} belongs to branch {record.branch_id}, but the world is on {state.branch_id}.'
        failed = [ch for ch in darwin.check_still_valid(plan, state, darwin.make_context(state, asset_limits=self.limits())) if not ch.passed]
        if failed:
            return None, self._explain(record, state, f'{plan.candidate_id} is obsolete: ' + ' '.join(ch.detail for ch in failed))
        asset_id = job.manifest.asset_id if job is not None and job.manifest is not None else None
        if asset_id is not None:
            entities = [e.model_copy(update={'asset_id': asset_id}) if plan.asset_spec and e.template == plan.asset_spec.kind else e
                        for e in plan.entities]
            plan = plan.model_copy(update={'entities': entities})
        result = rules.activate_continuation(state, plan, now)
        if not result.accepted:
            return None, f'Activation of {plan.candidate_id} was refused by the rules: {result.rejection.message}'
        new_state = WorldState.model_validate({**result.state.model_dump(), 'active_generation_id': record.generation_id})
        gen_id = record.generation_id
        drafts = list(lead)
        generations, jobs = [], []
        for other in self.store.list_generations(sid):
            if other.status == 'active' and other.generation_id != gen_id:
                reason = clip(f'Replaced by {gen_id}, activated at revision {new_state.revision}.')
                other_drafts = [ev_gen('generation.superseded', other.generation_id, generation_id=other.generation_id, reason=reason)]
                drafts += other_drafts
                generations.append(gen_write(rec(other, status='superseded', superseded_reason=reason), other_drafts))
        job_id = None
        if job is not None:
            job = job_copy(job, status='active', stage='complete', updated_at=now, worker_state=self.queue.worker_state
                           if self.queue.worker_state != 'busy' else job.worker_state)
            jobs.append(job)
            drafts.append(ev_job(job))
            job_id = job.job_id
        drafts.append(ev_gen('scene.activated', gen_id, job_id, generation_id=gen_id, asset_id=asset_id))
        drafts = rule_event_drafts(result, None, drafts, generation_id=gen_id, job_id=job_id)
        status = self._dialogue_status(sid, record)
        drafts += self._ready_lines(record, plan, new_state, status)
        generations.append(gen_write(rec(record, status='active'), drafts))
        info = self._commit(sid, state, new_state, drafts, now, jobs=jobs, generations=generations,
                            kv=[(f'dialogue:{gen_id}', status)], command=command, body_hash=body_hash,
                            receipt=receipt_fn(new_state) if receipt_fn else None)
        logger.info('scene.activated session=%s generation=%s asset=%s revision=%d', sid, gen_id, asset_id, new_state.revision)
        return info, None

    def _reconcile(self, sid: str, info, state: WorldState, now: datetime):
        """After a world change: supersede obsolete pending plans; deliver dialogue that became true;
        resolve an active continuation whose objective was completed."""
        infos = []
        gens = self.store.list_generations(sid)
        ctx = darwin.make_context(state, asset_limits=self.limits())
        for record in gens:
            if record.status in CHECKED_STATUSES and record.selection is not None:
                reason = darwin.supersession_reason(selected(record), state, ctx)
                if reason is not None:
                    infos.append(self._supersede(sid, state, now, record, self._explain(record, state, reason)))
        completed_events = {e.payload.objective_id: e.event_id for e in info.events if e.type == 'objective.completed'}
        for record in gens:
            plan = selected(record) if record.status == 'active' else None
            if plan is None:
                continue
            status = self._dialogue_status(sid, record)
            drafts = self._ready_lines(record, plan, state, status)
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
                    drafts.append(ev_gen('generation.superseded', record.generation_id, generation_id=record.generation_id, reason=reason))
                    drafts += self._cancel_lines(record, plan, status)
                    update = {'status': 'superseded', 'superseded_reason': reason}
                else:
                    update = {'status': 'completed'}
            if drafts or update:
                infos.append(self._commit(sid, state, None, drafts, now, generations=[gen_write(rec(record, **update), drafts, extra)],
                                          kv=[(f'dialogue:{record.generation_id}', status)]))
        return None, infos

    # ------------------------------------------------------------------ build queue hooks

    async def job_starting(self, item: QueuedBuild) -> bool:
        def fn(state: WorldState, now: datetime):
            job = self.store.get_job(item.session_id, item.job_id)
            record = self.store.get_generation(item.session_id, job.generation_id) if job else None
            if job is None or job.status != 'queued' or record is None or record.status != 'building':
                return False, []
            self.settings.job_dir(item.job_id).mkdir(parents=True, exist_ok=True)
            job = job_copy(job, status='running', started_at=now, updated_at=now, worker_state='busy')
            return True, [self._commit(item.session_id, state, None, [ev_job(job)], now, jobs=[job])]
        return await self._locked(item.session_id, fn)

    async def job_progress(self, item: QueuedBuild, progress: BuildProgress) -> None:
        def fn(state: WorldState, now: datetime):
            job = self.store.get_job(item.session_id, item.job_id)
            if job is None or job.status != 'running':
                return None, []
            job = job_copy(job, stage=progress.stage, updated_at=now)
            return None, [self._commit(item.session_id, state, None, [ev_job(job)], now, jobs=[job])]
        await self._locked(item.session_id, fn)

    def _late(self, sid: str, state: WorldState, now: datetime, job: JobRecord, note: str, worker_state: str):
        message = f'Late: the builder {note} at {now.isoformat()} after this job was {job.status}; it was discarded and never activated.'
        if job.status == 'failed' and job.error is not None:
            error = JobError(code=job.error.code, message=clip(f'{job.error.message} {message}'))
        else:
            error = JobError(code='LATE_RESULT', message=clip(message))
        job = job_copy(job, error=error, updated_at=now, worker_state=worker_state)
        logger.warning('job.late_result session=%s job=%s status=%s', sid, job.job_id, job.status)
        return self._commit(sid, state, None, [ev_job(job)], now, jobs=[job])

    async def job_succeeded(self, item: QueuedBuild, result: BuildResult) -> None:
        sid = item.session_id

        def fn(state: WorldState, now: datetime):
            job = self.store.get_job(sid, item.job_id)
            record = self.store.get_generation(sid, job.generation_id)
            plan = selected(record)
            if job.status != 'running' or record.status != 'building' or plan is None or plan.candidate_id != job.candidate_id:
                return None, [self._late(sid, state, now, job, 'returned a result', self.queue.worker_state)]
            try:
                data = assets.validate_result(result, item.request, plan, job_dir=self.settings.job_dir(item.job_id))
                published = assets.publish(data, item.request.asset_id, self.settings.asset_dir)
                assets.register(self.store, published, session_id=sid, created_at=now)
                manifest = assets.build_manifest(result, item.request, plan, published)
            except assets.AssetRejected as error:
                return None, [self._job_failure(sid, state, now, job, record, error.code, error.message, self.queue.worker_state)]
            except Exception as error:  # noqa: BLE001 - untrusted output must fail the job, never the worker
                logger.exception('asset.publish_failed session=%s job=%s', sid, item.job_id)
                return None, [self._job_failure(sid, state, now, job, record, 'ASSET_PUBLISH_FAILED',
                                                f'The built asset could not be published ({type(error).__name__}).', self.queue.worker_state)]
            job = job_copy(job, status='awaiting_client', stage='loading', updated_at=now, manifest=manifest,
                           worker_state=self.queue.worker_state)
            drafts = [ev_job(job), ev_gen('asset.ready', record.generation_id, job.job_id, job_id=job.job_id, manifest=manifest.model_dump(mode='json'))]
            logger.info('asset.ready session=%s job=%s asset=%s', sid, job.job_id, manifest.asset_id)
            return None, [self._commit(sid, state, None, drafts, now, jobs=[job],
                                       generations=[gen_write(rec(record, status='awaiting_client'), drafts)])]
        await self._locked(sid, fn)

    def _job_failure(self, sid: str, state: WorldState, now: datetime, job: JobRecord, record: GenerationRecord | None,
                     code: str, message: str, worker_state: str):
        job = job_copy(job, status='failed', updated_at=now, error=JobError(code=code, message=clip(message)), worker_state=worker_state)
        drafts = [ev_job(job), ev_gen('system.error', job.generation_id, job.job_id, code=code, message=clip(message))]
        generations = []
        if record is not None and record.status in ('building', 'awaiting_client') and selected(record) is not None \
                and selected(record).candidate_id == job.candidate_id:
            generations.append(gen_write(rec(record, status='failed'), drafts))
        logger.warning('job.failed session=%s job=%s code=%s', sid, job.job_id, code)
        return self._commit(sid, state, None, drafts, now, jobs=[job], generations=generations)

    async def job_failed(self, item: QueuedBuild, failure: BuildFailure) -> None:
        sid = item.session_id

        def fn(state: WorldState, now: datetime):
            job = self.store.get_job(sid, item.job_id)
            if job.status != 'running':
                return None, [self._late(sid, state, now, job, f'failed with {failure.code}', failure.worker_state)]
            record = self.store.get_generation(sid, job.generation_id)
            return None, [self._job_failure(sid, state, now, job, record, failure.code, failure.message, failure.worker_state)]
        await self._locked(sid, fn)

    async def job_late(self, item: QueuedBuild, outcome: Outcome) -> None:
        kind, value = outcome
        note = 'returned a result' if kind == 'ok' else f'failed with {value.code}'
        worker = 'unknown' if kind == 'error' and value.worker_state == 'unknown' else 'idle'

        def fn(state: WorldState, now: datetime):
            job = self.store.get_job(item.session_id, item.job_id)
            return None, [self._late(item.session_id, state, now, job, note, worker)]
        await self._locked(item.session_id, fn)

    # ------------------------------------------------------------------ client readiness

    async def client_result(self, sid: str, job_id: str, body: ClientAssetResult) -> CommandReceipt:
        body_hash = body_sha256({'job_id': job_id, **body.model_dump(mode='json')})

        def fn(state: WorldState, now: datetime):
            prior = self.store.get_receipt(sid, body.command_id)
            if prior is not None:
                if prior[0] != body_hash:
                    raise EngineError(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.')
                return prior[1].model_copy(update={'status': 'duplicate'}), []
            job = self.store.get_job(sid, job_id)
            if job is None:
                raise EngineError(404, 'JOB_NOT_FOUND', 'Unknown job ID.')
            if job.manifest is not None and body.asset_id != job.manifest.asset_id:
                raise EngineError(409, 'ASSET_MISMATCH', f'Job {job_id} published asset {job.manifest.asset_id}, not {body.asset_id}.')
            if job.status in ('queued', 'running'):
                raise EngineError(409, 'JOB_NOT_READY', 'The asset is not ready; wait for asset.ready.', retryable=True)
            record = self.store.get_generation(sid, job.generation_id)
            record_cmd = dict(command=body, body_hash=body_hash)
            if job.status == 'active':  # a second load acknowledgement: harmless, no second activation
                ack = receipt(body.command_id, 'duplicate', state, job_id=job_id)
                return ack, [self._commit(sid, state, None, [], now, receipt=ack, **record_cmd)]
            if job.status in ('failed', 'superseded') or job.manifest is None:
                why = record.superseded_reason if record is not None and record.superseded_reason else (
                    job.error.message if job.error else f'The job is {job.status}.')
                rejection = CommandRejection(code='UNAVAILABLE', message=clip(f'Job {job_id} is {job.status}; its asset will never activate. {why}'))
                ack = receipt(body.command_id, 'rejected', state, job_id=job_id, rejection=rejection)
                return ack, [self._commit(sid, state, None, [rejected(body.command_id, rejection)], now, receipt=ack, **record_cmd)]
            # awaiting_client
            if body.status == 'failed':
                message = clip(f'Client {body.client_id} could not load asset {body.asset_id} ({body.error_code}); the current scene is unchanged.')
                failed_job = job_copy(job, status='failed', updated_at=now, error=JobError(code='CLIENT_LOAD_FAILED', message=message))
                drafts = [committed(body.command_id), ev_job(failed_job),
                          ev_gen('system.error', job.generation_id, job_id, code='CLIENT_LOAD_FAILED', message=message)]
                generations = []
                if record is not None and record.status == 'awaiting_client':
                    generations.append(gen_write(rec(record, status='failed'), drafts))
                ack = receipt(body.command_id, 'accepted', state, job_id=job_id)
                return ack, [self._commit(sid, state, None, drafts, now, jobs=[failed_job], generations=generations, receipt=ack, **record_cmd)]
            plan = selected(record) if record is not None else None
            stale = None
            if record is None or record.status != 'awaiting_client' or plan is None or plan.candidate_id != job.candidate_id:
                stale = f'Generation {job.generation_id} is {record.status if record else "missing"}.'
            else:
                info, stale = self._activate(sid, record, plan, now, job=job, lead=[committed(body.command_id)], command=body,
                                             body_hash=body_hash,
                                             receipt_fn=lambda s: receipt(body.command_id, 'accepted', s, job_id=job_id))
                if info is not None:
                    return info.receipt, [info]
            rejection = CommandRejection(code='UNAVAILABLE', message=clip(f'Stale asset not activated: {stale}'))
            ack = receipt(body.command_id, 'rejected', state, job_id=job_id, rejection=rejection)
            lead = [rejected(body.command_id, rejection)]
            if record is not None and record.status in PENDING_STATUSES:
                return ack, [self._supersede(sid, state, now, record, stale, lead=lead, receipt=ack, **record_cmd)]
            return ack, [self._commit(sid, state, None, lead, now, receipt=ack, **record_cmd)]
        return await self._locked(sid, fn)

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

        def fn(state: WorldState, now: datetime):
            prior = self.store.get_receipt(sid, body.command_id)
            if prior is not None:
                if prior[0] != body_hash:
                    raise EngineError(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.')
                return prior[1].model_copy(update={'status': 'duplicate'}), []
            if body.expected_revision != state.revision:
                raise EngineError(409, 'STALE_REVISION', 'Refresh the world snapshot.', retryable=True, current_revision=state.revision)
            gens = self.store.list_generations(sid)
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
            return self._intervene_locked(sid, state, now, body, body_hash, target)
        return await self._locked(sid, fn)

    def _intervene_locked(self, sid: str, state: WorldState, now: datetime, body: InterventionRequest, body_hash: str,
                          target: GenerationRecord):
        key, value = body.fact_key, body.value
        label = f'Judge intervention (demo tool, not a player action): {key} set to {_fmt(value)}.'
        open_jobs = self._open_jobs(sid, target.generation_id)
        current_job = open_jobs[-1].job_id if open_jobs else None
        if state.facts.get(key) == value:  # nothing changes: record the request, keep everything
            ack = receipt(body.command_id, 'accepted', state, job_id=current_job)
            return ack, [self._commit(sid, state, None, [committed(body.command_id)], now, command=body, body_hash=body_hash, receipt=ack)]
        preview = self._apply_fact(state, key, value, label)(1)
        ctx = darwin.make_context(preview, asset_limits=self.limits())
        plan = selected(target)
        still = [ch for ch in darwin.check_still_valid(plan, preview, ctx) if not ch.passed]
        validation = darwin.validate_all(target.candidates, preview, ctx)
        choice = darwin.select(target.candidates, validation, ctx) if still else None
        new_plan = next((c for c in target.candidates if choice and c.candidate_id == choice.selected_candidate_id), None)
        new_job_id = self.rt.ids('job') if new_plan is not None and new_plan.asset_spec is not None else None
        job_for_receipt = current_job if not still else new_job_id
        ack = receipt(body.command_id, 'accepted', state, job_id=job_for_receipt, revision=state.revision + 1)
        drafts = [committed(body.command_id), EventDraft('world.changed', {'revision': state.revision + 1}, command_id=body.command_id)]
        infos = [self._commit(sid, state, self._apply_fact(state, key, value, label), drafts, now, reason='intervention',
                              command=body, body_hash=body_hash, receipt=ack)]
        event_id = infos[0].events[0].event_id
        state = self.store.load_state(sid)
        if not still:
            logger.info('intervention.kept session=%s generation=%s', sid, target.generation_id)
            return ack, infos  # the winner does not depend on this fact: no theatre
        why = f'{plan.candidate_id} became ineligible after judge intervention (event {event_id}: {key}={_fmt(value)}): ' + \
              ' '.join(ch.detail for ch in still)
        if new_plan is None:
            self._forced[sid] = GenerationTrigger(kind='intervention', milestone_ids=[], source_event_ids=[event_id])
            infos.append(self._supersede(sid, state, now, target, f'{why} No stored candidate remains eligible; a fresh generation follows.'))
            return ack, infos
        # Reselect the other eligible candidate; the obsolete job (if any) is superseded, never activated.
        choice = choice.model_copy(update={'reason': clip(f'Reselected: {why} {choice.reason}')})
        status = self._dialogue_status(sid, target)
        lead = [ev_gen('selection.completed', target.generation_id, selected_candidate_id=new_plan.candidate_id)]
        old_jobs = []
        for job in open_jobs:
            job = job_copy(job, status='superseded', updated_at=now)
            old_jobs.append(job)
            lead.append(ev_job(job))
        lead += self._cancel_lines(target, plan, status)
        record = rec(target, validation=validation, selection=choice, pre_selection_revision=state.revision, status='selecting')
        if new_plan.asset_spec is not None:
            infos.append(self._create_job(sid, state, now, record, new_plan, job_id=new_job_id, lead=lead, extra_jobs=old_jobs,
                                          kv=[(f'dialogue:{target.generation_id}', status)]))
            return ack, infos
        infos.append(self._commit(sid, state, None, lead, now, jobs=old_jobs, generations=[gen_write(record, lead)],
                                  kv=[(f'dialogue:{target.generation_id}', status)]))
        infos += self._proceed(sid, target.generation_id, now)
        return ack, infos

    async def replay(self, sid: str, body: ReplayRequest) -> str:
        """Create a labelled replay session; returns its session ID. Never writes the original session."""
        self._check_fact(body.fact_key)
        record = self.store.get_generation(sid, body.generation_id)
        if record is None:
            raise EngineError(404, 'GENERATION_NOT_FOUND', 'Unknown generation ID.')
        snapshot = self.store.get_kv(sid, f'presel:{body.generation_id}')
        if snapshot is None or len(record.candidates) != 2:
            raise EngineError(409, 'REPLAY_UNAVAILABLE', 'This generation has no stored pre-selection snapshot and candidates.')
        body_hash = body_sha256({'replay_of': sid, **body.model_dump(mode='json')})
        found = self.store.find_session_by_create_command(body.command_id)
        if found is not None:
            if found[1] != body_hash:
                raise EngineError(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.')
            return found[0]
        base = WorldState.model_validate_json(json.dumps(snapshot))
        new_sid, new_branch = self.rt.ids('s'), self.rt.ids('b')
        # Inherited evidence keeps its text and IDs, but its source events belong to the original session (0 = not here).
        evidence = [e.model_copy(update={'source_event_id': 0}) for e in base.evidence]
        start = WorldState.model_validate({**base.model_dump(), 'session_id': new_sid, 'branch_id': new_branch, 'movement': None,
                                           'simulated_at': self.rt.clock.now(), 'active_generation_id': None,
                                           'evidence': [e.model_dump() for e in evidence]})
        label = f'replay_of:{sid}/{body.generation_id}'
        try:
            new_sid, created = self.store.create_session(body.command_id, body_hash, start, label=label)
        except CommandIdReused:
            raise EngineError(409, 'COMMAND_ID_REUSED', 'This command ID was already used with a different body.') from None
        if created:
            await self._locked(new_sid, lambda state, now: self._replay_locked(new_sid, state, now, body, body_hash, sid, record, base))
            self._kick(new_sid)
        return new_sid

    def _replay_locked(self, sid: str, state: WorldState, now: datetime, body: ReplayRequest, body_hash: str, origin: str,
                       original: GenerationRecord, base: WorldState):
        key, value = body.fact_key, body.value
        label = (f'Labelled replay of {origin}/{original.generation_id} from pre-selection revision {base.revision} with judge change '
                 f'{key}={_fmt(value)} (demo tool, not a player action).')
        new_revision = state.revision + 1
        ack = receipt(body.command_id, 'accepted', state, revision=new_revision)
        drafts = [committed(body.command_id), EventDraft('world.changed', {'revision': new_revision}, command_id=body.command_id)]
        infos = [self._commit(sid, state, self._apply_fact(state, key, value, label), drafts, now, reason='replay',
                              command=body, body_hash=body_hash, receipt=ack)]
        event_id = infos[0].events[0].event_id
        state = self.store.load_state(sid)
        cands = [c.model_copy(update={'branch_id': state.branch_id, 'source_revision': state.revision}) for c in original.candidates]
        trigger = GenerationTrigger(kind='replay', milestone_ids=[], source_event_ids=[event_id])
        ctx = darwin.make_context(state, asset_limits=self.limits())
        validation = darwin.validate_all(cands, state, ctx)
        choice = darwin.select(cands, validation, ctx)
        gen_id = self.rt.ids('gen')
        record = GenerationRecord(
            contract_version=2, generation_id=gen_id, parent_generation_id=None, branch_id=state.branch_id, trigger=trigger,
            source_revision=state.revision, pre_selection_revision=state.revision if choice else None, source_event_ids=[event_id],
            inherited_facts=dict(state.facts), evidence_ids=[e.evidence_id for e in state.evidence if not e.superseded],
            candidates=cands, validation=validation, selection=choice, status='selecting' if choice else 'rejected',
            superseded_reason=None, outcome_event_ids=[])
        drafts = [ev_gen('generation.started', gen_id, generation_id=gen_id), ev_gen('candidates.proposed', gen_id, generation_id=gen_id)]
        if choice is not None:
            drafts.append(ev_gen('selection.completed', gen_id, selected_candidate_id=choice.selected_candidate_id))
        else:
            failed = [f'{v.candidate_id} {ch.code}: {ch.detail}' for v in validation for ch in v.checks if not ch.passed]
            drafts.append(ev_gen('generation.rejected', gen_id, generation_id=gen_id,
                                 reason=clip('No stored candidate is feasible in this replay: ' + '; '.join(failed) + ' A fresh Director call follows.')))
            self._forced[sid] = GenerationTrigger(kind='replay', milestone_ids=[], source_event_ids=[event_id])
        infos.append(self._commit(sid, state, None, drafts, now, generations=[gen_write(record, drafts)], kv=[(f'presel:{gen_id}', state)]))
        if choice is not None:
            infos += self._proceed(sid, gen_id, now)
        return None, infos

