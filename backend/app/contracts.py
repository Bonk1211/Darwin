"""Version 3 wire contracts: bounded procedural scenes and authoritative gameplay."""
import math
from datetime import datetime, timezone
from typing import Annotated, Literal, Union

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, field_validator, model_validator

CONTRACT_VERSION = 3
MAX_RECIPE_BYTES = 65536
MAX_SNAPSHOT_SCENES = 64
MAX_SAFE_INT = 2**53 - 1  # JavaScript Number.MAX_SAFE_INTEGER
ID_PATTERN = r"^[A-Za-z0-9_-]+$"
Id = Annotated[str, Field(min_length=1, max_length=100, pattern=ID_PATTERN)]
Text = Annotated[str, Field(min_length=1, max_length=1000)]
Count = Annotated[int, Field(strict=True, ge=0, le=MAX_SAFE_INT)]
PositiveInt = Annotated[int, Field(strict=True, ge=1, le=MAX_SAFE_INT)]
EventId = PositiveInt
Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]
PositiveNumber = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]
Coordinate = Annotated[float, Field(strict=True, ge=-1000, le=1000, allow_inf_nan=False)]
UnitComponent = Annotated[float, Field(strict=True, ge=-1, le=1, allow_inf_nan=False)]
Cell = tuple[StrictInt, StrictInt]
Vec3 = tuple[Number, Number, Number]
Point2 = tuple[Coordinate, Coordinate]
Range = tuple[Coordinate, Coordinate]
Direction = tuple[UnitComponent, UnitComponent]
Dimension = Annotated[float, Field(strict=True, ge=0.1, le=12)]
Dimensions = tuple[Dimension, Dimension, Dimension]
FactValue = StrictBool | StrictStr
FactKey = Literal[
    'dragon.freed', 'dragon.alive', 'dragon.can_hear', 'dragon.distracted', 'dragon.alert', 'gate.open',
    'seal.owner', 'route.side_entered', 'bridge.active', 'player.region',
]
# Every allowlisted fact has exactly one value type. String facts hold IDs, never free text or code.
FACT_TYPES: dict[str, type] = {
    'dragon.freed': bool, 'dragon.alive': bool, 'dragon.can_hear': bool, 'dragon.distracted': bool, 'dragon.alert': bool,
    'gate.open': bool, 'seal.owner': str, 'route.side_entered': bool, 'bridge.active': bool,
    'player.region': str,
}
MechanicTag = Literal['sound_distraction', 'bridge_crossing', 'switch_door', 'item_retrieval', 'guardian_rescue']
IntentTag = Literal['retrieve_seal', 'no_harm', 'escape']
GenerationStatus = Literal['planning', 'selecting', 'awaiting_client', 'active', 'completed', 'rejected', 'failed', 'superseded']
SceneStatus = Literal['awaiting_client', 'active', 'failed', 'superseded']
SceneErrorCode = Literal['UNSUPPORTED_TEMPLATE', 'UNSUPPORTED_VERSION', 'UNSUPPORTED_TEMPLATE_VERSION', 'BUDGET_EXCEEDED', 'INVALID_RECIPE', 'WEBGL_UNAVAILABLE', 'WEBGL_CONTEXT_LOST', 'RENDER_FAILED']
OutcomeKind = Literal[
    'gate_opened', 'gate_closed', 'dragon_distracted', 'dragon_alerted', 'dragon_calmed',
    'seal_collected', 'route_side_entered', 'region_entered', 'objective_completed',
    'bridge_activated', 'entity_inspected', 'guardian_inspected_with_seal', 'guardian_freed',
]
# Milestones are the subset of committed outcomes that may trigger a fresh generation.
MilestoneKind = Literal[
    'gate_opened', 'dragon_distracted', 'dragon_alerted', 'seal_collected', 'route_side_entered',
    'region_entered', 'objective_completed', 'bridge_activated', 'guardian_inspected_with_seal',
]
RejectionCode = Literal[
    'STALE_INPUT', 'INVALID_TARGET', 'UNREACHABLE', 'OUT_OF_REACH', 'OBSTRUCTED', 'UNAVAILABLE', 'GATE_OCCUPIED',
]
TriggerKind = Literal['session_start', 'milestone', 'goal', 'intervention', 'replay']


def utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError('Timestamp must include the UTC timezone.')
    return value


UtcDatetime = Annotated[datetime, AfterValidator(utc_datetime)]


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


def validate_fact(key: str, value: object) -> None:
    expected = FACT_TYPES.get(key)
    if expected is None:
        raise ValueError(f'Unknown fact {key}.')
    if type(value) is not expected:
        raise ValueError(f'Invalid value type for fact {key}.')
    if expected is str and (not 1 <= len(value) <= 100 or not all(c.isascii() and (c.isalnum() or c in '_-') for c in value)):
        raise ValueError(f'Fact {key} must hold an ID.')


def validate_facts(values: dict[FactKey, FactValue]) -> dict[FactKey, FactValue]:
    for key, value in values.items():
        validate_fact(key, value)
    return values


Facts = Annotated[dict[FactKey, FactValue], AfterValidator(validate_facts)]


def unique(values: list, label: str) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f'{label} must be unique.')


def ordered_integer_range(values: tuple[float, float], label: str) -> None:
    low, high = values
    if not low < high:
        raise ValueError(f'{label} requires min < max.')
    if not (float(low).is_integer() and float(high).is_integer()):
        raise ValueError(f'{label} bounds must lie on the one-metre grid.')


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
    """Typed equality on one allowlisted fact. v2 removes `gte`: no numeric facts remain."""
    fact_key: FactKey
    op: Literal['eq']
    value: FactValue

    @model_validator(mode='after')
    def check_type(self):
        validate_fact(self.fact_key, self.value)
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


class ReleaseInteraction(InteractionBase):
    type: Literal['release']
    parameters: RingParameters


class ToggleInteraction(InteractionBase):
    type: Literal['toggle']
    parameters: ToggleParameters


class InspectInteraction(InteractionBase):
    type: Literal['inspect']
    parameters: EmptyParameters


Interaction = Annotated[Union[PickupInteraction, PlaceInteraction, RingInteraction, ReleaseInteraction, ToggleInteraction, InspectInteraction], Field(discriminator='type')]


class InteractionRef(Contract):
    entity_id: Id
    interaction_id: Id


class Entity(Contract):
    """A world entity. The player is not listed here; see WorldSnapshot.player.

    `carried` entities are held in an owner's inventory: they keep their last world position
    and are not rendered in the world.
    """
    entity_id: Id
    template: Literal['player', 'dragon', 'seal', 'tunnel', 'terrain', 'npc', 'bridge', 'bell', 'gate', 'switch', 'shackle']
    position: Vec3
    yaw: Number
    status: Literal['prepared', 'pending', 'active', 'carried']
    interactions: Annotated[list[Interaction], Field(max_length=16)]


class Player(Contract):
    """Authoritative player position (metres, Y-up) at WorldSnapshot.simulated_at.

    `cell` is derived: [floor(x), floor(z)]. `region_id` is the navigation region containing the position.
    """
    entity_id: Id
    position: Vec3
    cell: Cell
    region_id: Id
    inventory: Annotated[list[Id], Field(max_length=32)]

    @model_validator(mode='after')
    def derived_cell(self):
        if self.cell != (math.floor(self.position[0]), math.floor(self.position[2])):
            raise ValueError('Player cell must equal floor of position x/z.')
        unique(self.inventory, 'Inventory items')
        return self


class Evidence(Contract):
    evidence_id: Id
    source_event_id: Count
    kind: Literal['observed', 'stated']
    text: Text
    predicates: list[Predicate]
    superseded: StrictBool


class Region(Contract):
    """One authored walking surface. Bounds are half-open [min, max) on the metre grid.

    Height at (x, z) is `height_at_z0 + grade_z * (z - z[0])`. Regions with `requires_bridge`
    are reserved: they support movement only while `active`; all other regions are always active.
    """
    region_id: Id
    x: Range
    z: Range
    height_at_z0: Annotated[float, Field(strict=True, ge=-100, le=100, allow_inf_nan=False)]
    grade_z: Annotated[float, Field(strict=True, ge=-1, le=1, allow_inf_nan=False)]
    requires_bridge: StrictBool
    active: StrictBool

    @model_validator(mode='after')
    def bounds(self):
        ordered_integer_range(self.x, 'Region x')
        ordered_integer_range(self.z, 'Region z')
        if not self.requires_bridge and not self.active:
            raise ValueError('Only reserved bridge regions may be inactive.')
        return self


class SolidFootprint(Contract):
    """Non-walkable footprint (e.g. bell base, plinth, dragon body). The player disc may not overlap it."""
    footprint_id: Id
    entity_id: Id | None
    x: Range
    z: Range

    @model_validator(mode='after')
    def bounds(self):
        ordered_integer_range(self.x, 'Footprint x')
        ordered_integer_range(self.z, 'Footprint z')
        return self


class Barrier(Contract):
    """Axis-aligned edge segment [[x,z],[x,z]]. While closed it blocks crossing in both directions
    and the player disc may not overlap it. `entity_id` controls it (gate_1 or the guarding dragon)."""
    barrier_id: Id
    kind: Literal['gate', 'guard']
    entity_id: Id
    segment: tuple[Point2, Point2]
    open: StrictBool

    @model_validator(mode='after')
    def axis_aligned(self):
        (ax, az), (bx, bz) = self.segment
        if (ax != bx) == (az != bz):
            raise ValueError('Barrier segment must be axis-aligned with nonzero length.')
        return self


class Navigation(Contract):
    regions: Annotated[list[Region], Field(min_length=1, max_length=32)]
    solid_footprints: Annotated[list[SolidFootprint], Field(max_length=32)]
    barriers: Annotated[list[Barrier], Field(max_length=16)]

    @model_validator(mode='after')
    def consistent(self):
        unique([item.region_id for item in self.regions], 'Region IDs')
        unique([item.footprint_id for item in self.solid_footprints], 'Footprint IDs')
        unique([item.barrier_id for item in self.barriers], 'Barrier IDs')
        for index, a in enumerate(self.regions):
            for b in self.regions[index + 1:]:
                if a.x[0] < b.x[1] and b.x[0] < a.x[1] and a.z[0] < b.z[1] and b.z[0] < a.z[1]:
                    raise ValueError(f'Regions {a.region_id} and {b.region_id} overlap; one surface per ground position.')
        return self


class BarrierUpdate(Contract):
    barrier_id: Id
    open: StrictBool


class NavigationPatch(Contract):
    """Applied atomically with scene activation. Activates reserved regions and/or sets barrier state."""
    activate_region_ids: Annotated[list[Id], Field(max_length=8)]
    barrier_updates: Annotated[list[BarrierUpdate], Field(max_length=8)]

    @model_validator(mode='after')
    def distinct(self):
        unique(self.activate_region_ids, 'Activated region IDs')
        unique([item.barrier_id for item in self.barrier_updates], 'Barrier updates')
        return self


class RouteMovement(Contract):
    """Click-to-move route. Waypoints carry authoritative surface heights; the player travels them
    at `speed_mps` from `started_at`. `pending_interaction` is attempted (and rechecked) on arrival."""
    mode: Literal['route']
    movement_seq: PositiveInt
    command_id: Id
    path: Annotated[list[Vec3], Field(min_length=2, max_length=256)]
    speed_mps: PositiveNumber
    started_at: UtcDatetime
    arrives_at: UtcDatetime
    pending_interaction: InteractionRef | None

    @model_validator(mode='after')
    def increasing_time(self):
        if self.arrives_at <= self.started_at:
            raise ValueError('Arrival must be after movement start.')
        return self


class DirectionMovement(Contract):
    """Held keyboard input. Starts at `origin`, sweeps along unit world-space `direction` [dx, dz]
    (sliding along blockers) until `expires_at` unless refreshed by a newer move_input."""
    mode: Literal['direction']
    movement_seq: PositiveInt
    command_id: Id
    origin: Vec3
    direction: Direction
    speed_mps: PositiveNumber
    started_at: UtcDatetime
    expires_at: UtcDatetime

    @model_validator(mode='after')
    def unit_and_time(self):
        if abs(math.hypot(*self.direction) - 1) > 1e-6:
            raise ValueError('Movement direction must be a unit vector.')
        if self.expires_at <= self.started_at:
            raise ValueError('Expiry must be after movement start.')
        return self


Movement = Annotated[Union[RouteMovement, DirectionMovement], Field(discriminator='mode')]


class SceneSpec(Contract):
    template: Literal['bridge', 'bell', 'shackle']
    dimensions_m: Dimensions
    template_version: Literal[1]
    detail: Literal['none', 'railings']

    @field_validator('template_version', mode='before')
    @classmethod
    def integer_version(cls, value):
        if type(value) is not int:
            raise ValueError('Template version must be the integer 1.')
        return value

    @model_validator(mode='after')
    def supported_detail(self):
        if self.template != 'bridge' and self.detail != 'none':
            raise ValueError('Only bridges support railings.')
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
    preconditions: Annotated[list[Precondition], Field(max_length=10)]
    entities: Annotated[list[Entity], Field(max_length=1)]
    interactions: Annotated[list[Interaction], Field(max_length=10)]
    navigation_patch: NavigationPatch
    scene_spec: SceneSpec | None
    dialogue: Annotated[list[Dialogue], Field(max_length=4)]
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
    preparation_units: Count


class SelectionResult(Contract):
    selected_candidate_id: Id
    ranking: Annotated[list[SelectionRanking], Field(min_length=1, max_length=2)]
    reason: Text


class Milestone(Contract):
    """A committed, deduplicated gameplay milestone. IDs are stable per session (one-shot),
    so re-detection of the same milestone is a no-op. Sources are earlier persisted event IDs."""
    milestone_id: Id
    kind: MilestoneKind
    source_event_ids: Annotated[list[EventId], Field(min_length=1, max_length=32)]


class GenerationTrigger(Contract):
    """Why a generation started. `milestone` triggers list coalesced milestone IDs and the
    `milestone.recorded` event IDs that carried them."""
    kind: TriggerKind
    milestone_ids: Annotated[list[Id], Field(max_length=32)]
    source_event_ids: Annotated[list[EventId], Field(max_length=32)]

    @model_validator(mode='after')
    def milestone_sources(self):
        unique(self.milestone_ids, 'Trigger milestone IDs')
        if self.kind == 'milestone' and not (self.milestone_ids and self.source_event_ids):
            raise ValueError('A milestone trigger requires milestone IDs and source events.')
        return self


class ReselectionRoute(Contract):
    revision: Count
    candidate_id: Id
    path: list[Vec3]


class GenerationRecord(Contract):
    contract_version: Literal[3]
    generation_id: Id
    parent_generation_id: Id | None
    branch_id: Id
    trigger: GenerationTrigger
    source_revision: Count
    reselection_route: ReselectionRoute | None = None
    pre_selection_revision: Count | None
    source_event_ids: list[Count]
    inherited_facts: Facts
    evidence_ids: list[Id]
    candidates: Annotated[list[CandidatePlan], Field(max_length=2)]
    validation: Annotated[list[CandidateValidation], Field(max_length=2)]
    selection: SelectionResult | None
    status: GenerationStatus
    superseded_reason: Text | None
    outcome_event_ids: list[Count]
    scene_id: Id | None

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
        if (self.status == 'superseded') != (self.superseded_reason is not None):
            raise ValueError('superseded status requires superseded_reason, and only then.')
        if self.pre_selection_revision is not None and self.pre_selection_revision < self.source_revision:
            raise ValueError('pre_selection_revision cannot precede source_revision.')
        if self.selection and self.pre_selection_revision is None:
            raise ValueError('A selected generation must record pre_selection_revision.')
        if self.scene_id is not None and self.selection is None:
            raise ValueError('A scene requires a selected candidate.')
        if self.status == 'awaiting_client' and self.scene_id is None:
            raise ValueError('awaiting_client requires a prepared scene_id.')
        return self


class SceneLimits(Contract):
    max_objects: Annotated[int, Field(strict=True, ge=1, le=30)] = 30
    max_triangles: Annotated[int, Field(strict=True, ge=1, le=20000)] = 20000
    max_bytes: Annotated[int, Field(strict=True, ge=1, le=MAX_RECIPE_BYTES)] = MAX_RECIPE_BYTES


class SceneRecipe(Contract):
    scene_id: Id
    generation_id: Id
    candidate_id: Id
    branch_id: Id
    source_revision: Count
    entity_id: Id
    spec: SceneSpec

    @model_validator(mode='after')
    def bounded_json(self):
        if len(self.model_dump_json().encode('utf-8')) > MAX_RECIPE_BYTES:
            raise ValueError('Scene recipe exceeds 65536 bytes.')
        return self


class SceneRecord(Contract):
    recipe: SceneRecipe
    status: SceneStatus
    error_code: SceneErrorCode | None

    @model_validator(mode='after')
    def error_matches_status(self):
        if (self.status == 'failed') != (self.error_code is not None):
            raise ValueError('Only a failed scene requires an error code.')
        return self


class SceneSummary(Contract):
    scene_id: Id
    generation_id: Id
    status: SceneStatus


class SystemErrorPayload(Contract):
    code: Id
    message: Text


class GenerationSummary(Contract):
    generation_id: Id
    parent_generation_id: Id | None
    status: GenerationStatus
    selected_candidate_id: Id | None


class MusicReadyPayload(Contract):
    music_id: Id
    generation_id: Id
    branch_id: Id
    requires_revision: Count
    audio_url: Annotated[str, Field(pattern=r'^/assets/[A-Za-z0-9_-]+\.mp3$')]


class WorldSnapshot(Contract):
    """`revision` counts committed world changes; motion does not bump it. `movement_seq` counts
    changes to the movement plan. `last_input_seq` is the highest accepted input sequence, so a
    reloaded client can continue above it. `simulated_at` is the server time the state was integrated to."""
    contract_version: Literal[3]
    session_id: Id
    branch_id: Id
    scenario_id: Id
    revision: Count
    movement_seq: Count
    last_input_seq: Count
    last_event_id: Count
    simulated_at: UtcDatetime
    active_generation_id: Id | None
    player: Player
    entities: Annotated[list[Entity], Field(max_length=64)]
    facts: Facts
    evidence: list[Evidence]
    active_objective: Objective | None
    activated_interaction_ids: list[Id] = Field(default_factory=list)
    scene_summaries: Annotated[list[SceneSummary], Field(max_length=MAX_SNAPSHOT_SCENES)]
    generation_summaries: list[GenerationSummary]
    navigation: Navigation
    movement: Movement | None
    background_music: MusicReadyPayload | None = None

    @model_validator(mode='after')
    def entity_references(self):
        ids = [entity.entity_id for entity in self.entities]
        unique(ids, 'Entity IDs')
        if self.player.entity_id in ids:
            raise ValueError('The player is reported in `player`, not `entities`.')
        if self.movement is not None and self.movement.movement_seq > self.movement_seq:
            raise ValueError('Movement sequence cannot exceed the snapshot movement_seq.')
        return self


class RouteMapCheckpoint(Contract):
    revision: Count
    navigation: Navigation
    entities: list[Entity]
    player_position: Vec3


class GenerationRouteMap(Contract):
    """Immutable planning geometry and a predicted walk for the recorded selection."""
    contract_version: Literal[3]
    session_id: Id
    branch_id: Id
    generation_id: Id
    candidate_id: Id | None
    checkpoint: RouteMapCheckpoint | None
    path: list[Vec3]


class HealthResponse(Contract):
    status: Literal['ok', 'degraded', 'mock']
    contract_version: Literal[3]
    renderer: Literal['threejs']
    demo_tools_enabled: StrictBool
    director_status: Literal['configured', 'not_configured']  # static configuration only; not proof of reachability


class CreateSessionRequest(Contract):
    command_id: Id
    seed: Literal['dragon_demo']


class MoveToPayload(Contract):
    """Destination in world metres. The server derives Y from the surface; the client's Y is advisory."""
    destination: Vec3


class MoveInputPayload(Contract):
    """World-space X/Z direction from held keys; each component in [-1, 1], not both zero. The server normalises it."""
    direction: Direction

    @model_validator(mode='after')
    def nonzero(self):
        if math.hypot(*self.direction) < 1e-6:
            raise ValueError('Direction must be nonzero; send stop instead.')
        return self


class InteractPayload(Contract):
    """`approach=true`: if out of reach, the server routes to the nearest valid use position and
    rechecks the interaction on arrival. `approach=false`: reject when out of reach."""
    entity_id: Id
    interaction_id: Id
    approach: StrictBool


class GoalPayload(Contract):
    text: Text


class SayPayload(Contract):
    entity_id: Id
    text: Text


class InputCommandBase(Contract):
    """Movement-related commands are ordered by `input_seq` (strictly increasing per session),
    not by `expected_revision`; a stale input_seq is rejected with STALE_INPUT."""
    command_id: Id
    input_seq: PositiveInt


class WorldCommandBase(Contract):
    command_id: Id
    expected_revision: Count


class MoveToCommand(InputCommandBase):
    type: Literal['move_to']
    payload: MoveToPayload


class MoveInputCommand(InputCommandBase):
    type: Literal['move_input']
    payload: MoveInputPayload


class StopCommand(InputCommandBase):
    type: Literal['stop']
    payload: EmptyParameters


class InteractCommand(InputCommandBase):
    type: Literal['interact']
    payload: InteractPayload


class SetGoalCommand(WorldCommandBase):
    type: Literal['set_goal']
    payload: GoalPayload


class SayCommand(WorldCommandBase):
    type: Literal['say']
    payload: SayPayload


Command = Annotated[Union[MoveToCommand, MoveInputCommand, StopCommand, InteractCommand, SetGoalCommand, SayCommand], Field(discriminator='type')]


class CommandRejection(Contract):
    code: RejectionCode
    message: Text


class CommandReceipt(Contract):
    """`accepted` is not committed success. `movement` is the movement plan after this command
    (null = standing still) at `movement_seq`. A `duplicate` replays the original receipt's data."""
    command_id: Id
    status: Literal['accepted', 'duplicate', 'rejected']
    scene_id: Id | None
    revision: Count
    movement_seq: Count
    movement: Movement | None
    rejection: CommandRejection | None

    @model_validator(mode='after')
    def status_and_rejection(self):
        if self.status == 'rejected' and self.rejection is None:
            raise ValueError('A rejected receipt requires a rejection.')
        if self.status == 'accepted' and self.rejection is not None:
            raise ValueError('An accepted receipt cannot carry a rejection.')
        return self


class SceneClientResult(Contract):
    command_id: Id
    client_id: Id
    generation_id: Id
    status: Literal['ready', 'failed']
    error_code: SceneErrorCode | None

    @model_validator(mode='after')
    def status_and_error(self):
        if (self.status == 'ready') != (self.error_code is None):
            raise ValueError('ready requires null error_code; failed requires an error code.')
        return self


class InterventionRequest(WorldCommandBase):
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


class ScenePreparedPayload(GenerationPayload):
    scene_id: Id


class SceneFailedPayload(ScenePreparedPayload):
    code: SceneErrorCode


class SceneActivatedPayload(GenerationPayload):
    scene_id: Id | None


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


class Outcome(Contract):
    """A committed gameplay consequence. `entity_id` is the affected entity (e.g. gate_1, seal_1,
    player_1 for region changes); `region_id` is set for region/route outcomes."""
    kind: OutcomeKind
    entity_id: Id
    region_id: Id | None
    detail: Text


class EventBase(Contract):
    contract_version: Literal[3]
    event_id: EventId
    session_id: Id
    branch_id: Id
    revision: Count
    timestamp: UtcDatetime
    command_id: Id | None
    generation_id: Id | None
    scene_id: Id | None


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


class ScenePreparedEvent(EventBase):
    type: Literal['scene.prepared']
    payload: ScenePreparedPayload


class SceneFailedEvent(EventBase):
    type: Literal['scene.failed']
    payload: SceneFailedPayload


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


class MusicReadyEvent(EventBase):
    type: Literal['music.ready']
    payload: MusicReadyPayload


class WorldChangedEvent(EventBase):
    type: Literal['world.changed']
    payload: WorldChangedPayload


class SystemErrorEvent(EventBase):
    type: Literal['system.error']
    payload: SystemErrorPayload


class OutcomeCommittedEvent(EventBase):
    type: Literal['outcome.committed']
    payload: Outcome


class MilestoneRecordedEvent(EventBase):
    type: Literal['milestone.recorded']
    payload: Milestone


EngineEvent = Annotated[Union[
    CommandCommittedEvent, CommandRejectedEvent, GenerationStartedEvent, CandidatesProposedEvent,
    SelectionCompletedEvent, GenerationRejectedEvent, ScenePreparedEvent, SceneFailedEvent,
    SceneActivatedEvent, ObjectiveCompletedEvent, GenerationSupersededEvent, DialogueReadyEvent,
    DialogueCancelledEvent, MusicReadyEvent, WorldChangedEvent, SystemErrorEvent, OutcomeCommittedEvent, MilestoneRecordedEvent,
], Field(discriminator='type')]


class FixturePhase(Contract):
    """Labels a contiguous slice of the MOCK fixture's event history."""
    phase_id: Id
    title: Text
    event_ids: Annotated[list[EventId], Field(min_length=1)]


class FixtureBundle(Contract):
    label: Literal['MOCK']
    snapshot: WorldSnapshot
    generations: Annotated[list[GenerationRecord], Field(min_length=1, max_length=16)]
    scenes: Annotated[list[SceneRecord], Field(max_length=MAX_SNAPSHOT_SCENES)]
    events: list[EngineEvent]
    phases: Annotated[list[FixturePhase], Field(min_length=1, max_length=16)]


class AgentTaskRecord(Contract):
    task_id: Id
    parent_task_id: Id | None = None
    role: Literal['router','director','builder','narrative','composer']
    attempt: Annotated[int, Field(ge=1, le=2)]
    status: Literal['pending','running','succeeded','failed','skipped','cancelled']
    requested_model: str
    actual_model: str | None = None
    request_id: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_ms: Annotated[float, Field(ge=0,allow_inf_nan=False)] | None = None
    input_tokens: Count | None = None
    output_tokens: Count | None = None
    cost_usd: Annotated[float, Field(ge=0,allow_inf_nan=False)] | None = None
    input_artifact: dict = Field(default_factory=dict)
    output_artifact: dict = Field(default_factory=dict)
    validation_errors: list[str] = Field(default_factory=list)


class AgentRunRecord(Contract):
    schema_version: Literal[1] = 1
    generation_id: Id
    branch_id: Id
    source_revision: Count
    mode: Literal['team'] = 'team'
    status: Literal['running','completed','failed','cancelled'] = 'running'
    tasks: Annotated[list[AgentTaskRecord], Field(max_length=24)] = Field(default_factory=list)
