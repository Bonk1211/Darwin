"""Version 1 wire contracts. Game legality remains the authoritative rules' responsibility."""
from datetime import datetime, timezone
from typing import Annotated, Literal, Union

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, StrictStr, model_validator

CONTRACT_VERSION = 1
Id = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")]
Text = Annotated[str, Field(min_length=1, max_length=1000)]
Count = Annotated[int, Field(strict=True, ge=0)]
Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]
Cell = tuple[StrictInt, StrictInt]
Vec3 = tuple[Number, Number, Number]
Dimension = Annotated[float, Field(strict=True, ge=0.1, le=12)]
Dimensions = tuple[Dimension, Dimension, Dimension]
FactValue = StrictBool | StrictInt | StrictFloat | StrictStr
FactKey = Literal['dragon.alive', 'dragon.can_hear', 'dragon.distracted', 'seal.owner', 'player.escaped', 'door.open', 'player.health']
MechanicTag = Literal['sound_distraction', 'bridge_crossing', 'switch_door', 'item_retrieval']
IntentTag = Literal['retrieve_seal', 'no_harm', 'escape']
GenerationStatus = Literal['planning', 'selecting', 'building', 'awaiting_client', 'active', 'completed', 'rejected', 'failed', 'superseded']
JobStatus = Literal['queued', 'running', 'awaiting_client', 'active', 'failed', 'superseded']
BuildStage = Literal['queued', 'modeling', 'exporting', 'checking', 'loading', 'complete']
WorkerState = Literal['idle', 'busy', 'unknown', 'unavailable']


def utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError('Timestamp must include the UTC timezone.')
    return value


UtcDatetime = Annotated[datetime, AfterValidator(utc_datetime)]


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


def validate_fact(key: str, value: object) -> None:
    expected = str if key == 'seal.owner' else (int, float) if key == 'player.health' else bool
    if (expected == (int, float) and type(value) not in expected) or (expected != (int, float) and type(value) is not expected):
        raise ValueError(f'Invalid value type for fact {key}.')


def validate_facts(values: dict[FactKey, FactValue]) -> dict[FactKey, FactValue]:
    for key, value in values.items():
        validate_fact(key, value)
    return values


Facts = Annotated[dict[FactKey, FactValue], AfterValidator(validate_facts)]


class AtCellParameters(Contract):
    entity_id: Id
    cell: Cell


class OwnsItemParameters(Contract):
    owner_id: Id
    item_id: Id


class InteractionActivatedParameters(Contract):
    interaction_id: Id


class AtCellPredicate(Contract):
    type: Literal['at_cell']
    parameters: AtCellParameters


class OwnsItemPredicate(Contract):
    type: Literal['owns_item']
    parameters: OwnsItemParameters


class InteractionActivatedPredicate(Contract):
    type: Literal['interaction_activated']
    parameters: InteractionActivatedParameters


Predicate = Annotated[Union[AtCellPredicate, OwnsItemPredicate, InteractionActivatedPredicate], Field(discriminator='type')]


class Precondition(Contract):
    fact_key: FactKey
    op: Literal['eq', 'gte']
    value: FactValue

    @model_validator(mode='after')
    def check_type(self):
        validate_fact(self.fact_key, self.value)
        if self.op == 'gte' and type(self.value) not in (int, float):
            raise ValueError('gte requires a numeric fact and value.')
        return self


class Objective(Contract):
    objective_id: Id
    description: Text
    all_of: Annotated[list[Predicate], Field(min_length=1, max_length=10)]


class EmptyParameters(Contract):
    pass


class PickupParameters(Contract):
    item_id: Id


class PlaceParameters(Contract):
    item_id: Id
    destination_cell: Cell


class RingParameters(Contract):
    target_entity_id: Id


class ToggleParameters(Contract):
    target_entity_id: Id


class InteractionBase(Contract):
    interaction_id: Id
    entity_id: Id


class PickupInteraction(InteractionBase):
    type: Literal['pickup']
    parameters: PickupParameters


class PlaceInteraction(InteractionBase):
    type: Literal['place']
    parameters: PlaceParameters


class RingInteraction(InteractionBase):
    type: Literal['ring']
    parameters: RingParameters


class ToggleInteraction(InteractionBase):
    type: Literal['toggle']
    parameters: ToggleParameters


class InspectInteraction(InteractionBase):
    type: Literal['inspect']
    parameters: EmptyParameters


Interaction = Annotated[Union[PickupInteraction, PlaceInteraction, RingInteraction, ToggleInteraction, InspectInteraction], Field(discriminator='type')]


class Entity(Contract):
    entity_id: Id
    template: Literal['player', 'dragon', 'seal', 'tunnel', 'terrain', 'npc', 'bridge', 'bell', 'door', 'switch']
    position: Vec3
    yaw: Number
    status: Literal['prepared', 'pending', 'active']
    asset_id: Id | None
    interactions: list[Interaction]


class Player(Contract):
    entity_id: Id
    cell: Cell
    inventory: list[Id]


class Evidence(Contract):
    evidence_id: Id
    source_event_id: Count
    kind: Literal['observed', 'stated']
    text: Text
    predicates: list[Predicate]
    superseded: StrictBool


class Navigation(Contract):
    walkable_cells: list[Cell]
    blocked_cells: list[Cell]

    @model_validator(mode='after')
    def disjoint_cells(self):
        if set(self.walkable_cells) & set(self.blocked_cells):
            raise ValueError('A cell cannot be both walkable and blocked.')
        return self


class Movement(Contract):
    command_id: Id
    path: Annotated[list[Cell], Field(min_length=2)]
    started_at: UtcDatetime
    arrives_at: UtcDatetime

    @model_validator(mode='after')
    def increasing_time(self):
        if self.arrives_at <= self.started_at:
            raise ValueError('Arrival must be after movement start.')
        return self


class AssetSpec(Contract):
    kind: Literal['bridge', 'bell']
    dimensions_m: Dimensions
    color_hex: Annotated[str, Field(pattern=r'^#[0-9A-Fa-f]{6}$')]
    style: Literal['low_poly']
    detail: Literal['none', 'railings']

    @model_validator(mode='after')
    def supported_detail(self):
        if self.kind == 'bell' and self.detail != 'none':
            raise ValueError('Bell supports detail=none only.')
        return self


class Dialogue(Contract):
    speaker_id: Id
    text: Text
    requires: list[Predicate]


class CandidatePlan(Contract):
    candidate_id: Id
    title: Text
    source_revision: Count
    branch_id: Id
    objective: Objective
    mechanic_tags: Annotated[list[MechanicTag], Field(min_length=1, max_length=4)]
    preconditions: list[Precondition]
    entities: list[Entity]
    interactions: list[Interaction]
    navigation_patch: Navigation
    asset_spec: AssetSpec | None
    dialogue: list[Dialogue]
    intent_matches: list[IntentTag]


class ValidationCheck(Contract):
    code: Id
    passed: StrictBool
    detail: Text


class CandidateValidation(Contract):
    candidate_id: Id
    eligible: StrictBool
    checks: list[ValidationCheck]


class SelectionRanking(Contract):
    candidate_id: Id
    goal_match: Count
    preference_match: Count
    build_units: Count


class SelectionResult(Contract):
    selected_candidate_id: Id
    ranking: Annotated[list[SelectionRanking], Field(min_length=1, max_length=2)]
    reason: Text


class GenerationRecord(Contract):
    contract_version: Literal[1]
    generation_id: Id
    parent_generation_id: Id | None
    branch_id: Id
    source_revision: Count
    source_event_ids: list[Count]
    inherited_facts: Facts
    evidence_ids: list[Id]
    candidates: Annotated[list[CandidatePlan], Field(max_length=2)]
    validation: Annotated[list[CandidateValidation], Field(max_length=2)]
    selection: SelectionResult | None
    status: GenerationStatus
    outcome_event_ids: list[Count]

    @model_validator(mode='after')
    def candidate_references(self):
        ids = [candidate.candidate_id for candidate in self.candidates]
        if len(ids) != len(set(ids)):
            raise ValueError('Candidate IDs must be distinct.')
        if self.status not in ('planning', 'rejected', 'failed', 'superseded') and len(ids) != 2:
            raise ValueError('Normal generations require exactly two candidates.')
        for candidate in self.candidates:
            if candidate.branch_id != self.branch_id or candidate.source_revision != self.source_revision:
                raise ValueError('Candidates must share the generation source and branch.')
        if len({item.candidate_id for item in self.validation}) != len(self.validation):
            raise ValueError('Duplicate candidate validation.')
        if any(item.candidate_id not in ids for item in self.validation):
            raise ValueError('Validation must refer to a candidate.')
        if self.selection and self.selection.selected_candidate_id not in ids:
            raise ValueError('Selection must refer to a candidate.')
        if self.selection and any(item.candidate_id not in ids for item in self.selection.ranking):
            raise ValueError('Ranking must refer to a candidate.')
        return self


class BuildLimits(Contract):
    max_objects: Annotated[int, Field(strict=True, ge=1, le=30)]
    max_triangles: Annotated[int, Field(strict=True, ge=1, le=20000)]
    max_bytes: Annotated[int, Field(strict=True, ge=1, le=10485760)]


class BuildRequest(Contract):
    contract_version: Literal[1]
    job_id: Id
    branch_id: Id
    generation_id: Id
    candidate_id: Id
    source_revision: Count
    asset_id: Id
    spec: AssetSpec
    limits: BuildLimits
    deadline_seconds: Annotated[int, Field(strict=True, ge=1, le=30)]


class Bounds(Contract):
    min: Vec3
    max: Vec3

    @model_validator(mode='after')
    def ordered_bounds(self):
        if any(low >= high for low, high in zip(self.min, self.max)):
            raise ValueError('Bounds require positive extent on every axis.')
        return self


class Anchors(Contract):
    entry: Vec3
    exit: Vec3


class BuildResult(Contract):
    job_id: Id
    asset_id: Id
    local_path: Annotated[str, Field(min_length=1)]
    byte_size: Annotated[int, Field(strict=True, gt=0)]
    triangle_count: Count
    bounds_m: Bounds
    anchors: Anchors
    warnings: list[Text]


class BuildProgress(Contract):
    stage: Literal['modeling', 'exporting', 'checking']
    message: Text


class BuildFailure(Contract):
    code: Id
    message: Text
    worker_state: Literal['idle', 'unknown']


class Transform(Contract):
    position: Vec3
    yaw: Number
    scale: Literal[1]


PositiveNumber = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]


class CollisionBox(Contract):
    center: Vec3
    size: tuple[PositiveNumber, PositiveNumber, PositiveNumber]


class AssetManifest(Contract):
    contract_version: Literal[1]
    asset_id: Id
    job_id: Id
    generation_id: Id
    candidate_id: Id
    url: Annotated[str, Field(pattern=r'^/assets/[A-Za-z0-9_-]+\.glb$')]
    sha256: Annotated[str, Field(pattern=r'^[0-9a-f]{64}$')]
    byte_size: Annotated[int, Field(strict=True, gt=0, le=10485760)]
    triangle_count: Annotated[int, Field(strict=True, ge=0, le=20000)]
    bounds_m: Bounds
    transform: Transform
    anchors: Anchors
    collision: list[CollisionBox]
    walkable_cells: list[Cell]

    @model_validator(mode='after')
    def asset_url_matches(self):
        if self.url != f'/assets/{self.asset_id}.glb':
            raise ValueError('Asset URL must match its immutable asset ID.')
        return self


class JobError(Contract):
    code: Id
    message: Text


class JobRecord(Contract):
    job_id: Id
    generation_id: Id
    candidate_id: Id
    status: JobStatus
    stage: BuildStage
    started_at: UtcDatetime | None
    updated_at: UtcDatetime
    manifest: AssetManifest | None
    error: JobError | None
    worker_state: WorkerState


class GenerationSummary(Contract):
    generation_id: Id
    parent_generation_id: Id | None
    status: GenerationStatus
    selected_candidate_id: Id | None


class WorldSnapshot(Contract):
    contract_version: Literal[1]
    session_id: Id
    branch_id: Id
    revision: Count
    last_event_id: Count
    active_generation_id: Id | None
    player: Player
    entities: list[Entity]
    facts: Facts
    evidence: list[Evidence]
    active_objective: Objective | None
    jobs: list[JobRecord]
    generation_summaries: list[GenerationSummary]
    navigation: Navigation
    movement: Movement | None


class HealthResponse(Contract):
    status: Literal['ok', 'degraded', 'mock']
    contract_version: Literal[1]
    builder_status: WorkerState | Literal['not_configured']
    demo_tools_enabled: StrictBool


class CreateSessionRequest(Contract):
    command_id: Id
    seed: Literal['dragon_demo']


class MovePayload(Contract):
    destination_cell: Cell


class InteractPayload(Contract):
    entity_id: Id
    interaction_id: Id


class GoalPayload(Contract):
    text: Text


class SayPayload(Contract):
    entity_id: Id
    text: Text


class CommandBase(Contract):
    command_id: Id
    expected_revision: Count


class MoveCommand(CommandBase):
    type: Literal['move']
    payload: MovePayload


class InteractCommand(CommandBase):
    type: Literal['interact']
    payload: InteractPayload


class SetGoalCommand(CommandBase):
    type: Literal['set_goal']
    payload: GoalPayload


class SayCommand(CommandBase):
    type: Literal['say']
    payload: SayPayload


Command = Annotated[Union[MoveCommand, InteractCommand, SetGoalCommand, SayCommand], Field(discriminator='type')]


class CommandReceipt(Contract):
    command_id: Id
    status: Literal['accepted', 'duplicate']
    job_id: Id | None


class ClientAssetResult(Contract):
    command_id: Id
    client_id: Id
    asset_id: Id
    status: Literal['loaded', 'failed']
    error_code: Id | None

    @model_validator(mode='after')
    def status_and_error(self):
        if (self.status == 'loaded') != (self.error_code is None):
            raise ValueError('loaded requires null error_code; failed requires an error code.')
        return self


class InterventionRequest(CommandBase):
    fact_key: FactKey
    value: FactValue

    @model_validator(mode='after')
    def fact_type(self):
        validate_fact(self.fact_key, self.value)
        return self


class ReplayRequest(Contract):
    command_id: Id
    generation_id: Id
    fact_key: FactKey
    value: FactValue

    @model_validator(mode='after')
    def fact_type(self):
        validate_fact(self.fact_key, self.value)
        return self


class ReplayResponse(Contract):
    session_id: Id


class ApiError(Contract):
    code: Id
    message: Text
    retryable: StrictBool
    current_revision: Count | None = None


class ErrorResponse(Contract):
    error: ApiError


class CommandCommittedPayload(Contract):
    command_id: Id


class CommandRejectedPayload(CommandCommittedPayload):
    code: Id
    message: Text


class GenerationPayload(Contract):
    generation_id: Id


class SelectionPayload(Contract):
    selected_candidate_id: Id


class GenerationReasonPayload(GenerationPayload):
    reason: Text


class JobUpdatedPayload(Contract):
    job_id: Id
    status: JobStatus
    stage: BuildStage


class AssetReadyPayload(Contract):
    job_id: Id
    manifest: AssetManifest


class SceneActivatedPayload(GenerationPayload):
    asset_id: Id | None


class ObjectiveCompletedPayload(Contract):
    objective_id: Id


class DialogueReadyPayload(Contract):
    dialogue_id: Id
    speaker_id: Id
    text: Text
    audio_url: Annotated[str, Field(pattern=r'^/assets/[A-Za-z0-9_-]+\.mp3$')] | None
    requires_revision: Count
    branch_id: Id


class DialogueCancelledPayload(Contract):
    dialogue_id: Id


class WorldChangedPayload(Contract):
    revision: Count


class EventBase(Contract):
    contract_version: Literal[1]
    event_id: Annotated[int, Field(strict=True, ge=1)]
    session_id: Id
    branch_id: Id
    revision: Count
    timestamp: UtcDatetime
    command_id: Id | None
    generation_id: Id | None
    job_id: Id | None


class CommandCommittedEvent(EventBase):
    type: Literal['command.committed']
    payload: CommandCommittedPayload


class CommandRejectedEvent(EventBase):
    type: Literal['command.rejected']
    payload: CommandRejectedPayload


class GenerationStartedEvent(EventBase):
    type: Literal['generation.started']
    payload: GenerationPayload


class CandidatesProposedEvent(EventBase):
    type: Literal['candidates.proposed']
    payload: GenerationPayload


class SelectionCompletedEvent(EventBase):
    type: Literal['selection.completed']
    payload: SelectionPayload


class GenerationRejectedEvent(EventBase):
    type: Literal['generation.rejected']
    payload: GenerationReasonPayload


class JobUpdatedEvent(EventBase):
    type: Literal['job.updated']
    payload: JobUpdatedPayload


class AssetReadyEvent(EventBase):
    type: Literal['asset.ready']
    payload: AssetReadyPayload


class SceneActivatedEvent(EventBase):
    type: Literal['scene.activated']
    payload: SceneActivatedPayload


class ObjectiveCompletedEvent(EventBase):
    type: Literal['objective.completed']
    payload: ObjectiveCompletedPayload


class GenerationSupersededEvent(EventBase):
    type: Literal['generation.superseded']
    payload: GenerationReasonPayload


class DialogueReadyEvent(EventBase):
    type: Literal['dialogue.ready']
    payload: DialogueReadyPayload


class DialogueCancelledEvent(EventBase):
    type: Literal['dialogue.cancelled']
    payload: DialogueCancelledPayload


class WorldChangedEvent(EventBase):
    type: Literal['world.changed']
    payload: WorldChangedPayload


class SystemErrorEvent(EventBase):
    type: Literal['system.error']
    payload: JobError


EngineEvent = Annotated[Union[
    CommandCommittedEvent, CommandRejectedEvent, GenerationStartedEvent, CandidatesProposedEvent,
    SelectionCompletedEvent, GenerationRejectedEvent, JobUpdatedEvent, AssetReadyEvent,
    SceneActivatedEvent, ObjectiveCompletedEvent, GenerationSupersededEvent, DialogueReadyEvent,
    DialogueCancelledEvent, WorldChangedEvent, SystemErrorEvent,
], Field(discriminator='type')]


class FixtureBundle(Contract):
    label: Literal['MOCK']
    snapshot: WorldSnapshot
    generation: GenerationRecord
    build_request: BuildRequest
    manifest: AssetManifest
    job: JobRecord
    events: list[EngineEvent]
