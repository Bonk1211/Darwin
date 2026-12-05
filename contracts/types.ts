/** Contract v2 (DRAFT, pending Member 1 review). Keep aligned with backend/app/contracts.py; JSON Schema is exported from Python. */
export type Id = string;
export type Cell = [number, number];
export type Vec3 = [number, number, number];
/** [x, z] point in world metres. */
export type Point2 = [number, number];
/** Half-open [min, max) bounds on the one-metre grid. */
export type Range = [number, number];
/** World-space [dx, dz]; each component in [-1, 1]. */
export type Direction = [number, number];
export type FactKey =
  | 'dragon.alive' | 'dragon.can_hear' | 'dragon.distracted' | 'dragon.alert' | 'gate.open'
  | 'seal.owner' | 'route.side_entered' | 'bridge.active' | 'player.region';
export type Facts = Partial<{
  'dragon.alive': boolean; 'dragon.can_hear': boolean; 'dragon.distracted': boolean; 'dragon.alert': boolean;
  'gate.open': boolean; 'seal.owner': Id; 'route.side_entered': boolean; 'bridge.active': boolean; 'player.region': Id;
}>;
export type FactValue = boolean | string;
export type MechanicTag = 'sound_distraction' | 'bridge_crossing' | 'switch_door' | 'item_retrieval';
export type IntentTag = 'retrieve_seal' | 'no_harm' | 'escape';
export type GenerationStatus = 'planning' | 'selecting' | 'building' | 'awaiting_client' | 'active' | 'completed' | 'rejected' | 'failed' | 'superseded';
export type JobStatus = 'queued' | 'running' | 'awaiting_client' | 'active' | 'failed' | 'superseded';
export type BuildStage = 'queued' | 'modeling' | 'exporting' | 'checking' | 'loading' | 'complete';
export type WorkerState = 'idle' | 'busy' | 'unknown' | 'unavailable';
export type OutcomeKind =
  | 'gate_opened' | 'gate_closed' | 'dragon_distracted' | 'dragon_alerted' | 'dragon_calmed'
  | 'seal_collected' | 'route_side_entered' | 'region_entered' | 'objective_completed'
  | 'bridge_activated' | 'entity_inspected';
export type MilestoneKind =
  | 'gate_opened' | 'dragon_distracted' | 'dragon_alerted' | 'seal_collected' | 'route_side_entered'
  | 'region_entered' | 'objective_completed' | 'bridge_activated';
export type RejectionCode = 'STALE_INPUT' | 'INVALID_TARGET' | 'UNREACHABLE' | 'OUT_OF_REACH' | 'OBSTRUCTED' | 'UNAVAILABLE' | 'GATE_OCCUPIED';
export type TriggerKind = 'session_start' | 'milestone' | 'goal' | 'intervention' | 'replay';
export type Predicate =
  | { type: 'at_cell'; parameters: { entity_id: Id; cell: Cell } }
  | { type: 'owns_item'; parameters: { owner_id: Id; item_id: Id } }
  | { type: 'interaction_activated'; parameters: { interaction_id: Id } };
export interface Precondition { fact_key: FactKey; op: 'eq'; value: FactValue }
export interface Objective { objective_id: Id; description: string; all_of: Predicate[] }
type InteractionBase = { interaction_id: Id; entity_id: Id };
export type Interaction = InteractionBase & (
  | { type: 'pickup'; parameters: { item_id: Id } }
  | { type: 'place'; parameters: { item_id: Id; destination_cell: Cell } }
  | { type: 'ring'; parameters: { target_entity_id: Id } }
  | { type: 'toggle'; parameters: { target_entity_id: Id } }
  | { type: 'inspect'; parameters: Record<string, never> }
);
export interface InteractionRef { entity_id: Id; interaction_id: Id }
/** World entity; the player is reported in WorldSnapshot.player, not here. `carried` entities are not rendered. */
export interface Entity {
  entity_id: Id; template: 'player' | 'dragon' | 'seal' | 'tunnel' | 'terrain' | 'npc' | 'bridge' | 'bell' | 'gate' | 'switch';
  position: Vec3; yaw: number; status: 'prepared' | 'pending' | 'active' | 'carried'; asset_id: Id | null; interactions: Interaction[];
}
/** Authoritative position at WorldSnapshot.simulated_at; cell = [floor(x), floor(z)]. */
export interface Player { entity_id: Id; position: Vec3; cell: Cell; region_id: Id; inventory: Id[] }
export interface Evidence { evidence_id: Id; source_event_id: number; kind: 'observed' | 'stated'; text: string; predicates: Predicate[]; superseded: boolean }
/** Height at (x, z) = height_at_z0 + grade_z * (z - z[0]). Inactive regions (bridge-only) do not support movement. */
export interface Region { region_id: Id; x: Range; z: Range; height_at_z0: number; grade_z: number; requires_bridge: boolean; active: boolean }
export interface SolidFootprint { footprint_id: Id; entity_id: Id | null; x: Range; z: Range }
/** Closed barriers block crossing in both directions; segment is axis-aligned [[x,z],[x,z]]. */
export interface Barrier { barrier_id: Id; kind: 'gate' | 'guard'; entity_id: Id; segment: [Point2, Point2]; open: boolean }
export interface Navigation { regions: Region[]; solid_footprints: SolidFootprint[]; barriers: Barrier[] }
export interface BarrierUpdate { barrier_id: Id; open: boolean }
export interface NavigationPatch { activate_region_ids: Id[]; barrier_updates: BarrierUpdate[] }
export interface RouteMovement {
  mode: 'route'; movement_seq: number; command_id: Id; path: Vec3[]; speed_mps: number;
  started_at: string; arrives_at: string; pending_interaction: InteractionRef | null;
}
export interface DirectionMovement {
  mode: 'direction'; movement_seq: number; command_id: Id; origin: Vec3; direction: Direction; speed_mps: number;
  started_at: string; expires_at: string;
}
export type Movement = RouteMovement | DirectionMovement;
export interface AssetSpec { kind: 'bridge' | 'bell'; dimensions_m: Vec3; color_hex: string; style: 'low_poly'; detail: 'none' | 'railings' }
export interface Dialogue { speaker_id: Id; text: string; requires: Predicate[] }
export interface CandidatePlan {
  candidate_id: Id; title: string; source_revision: number; branch_id: Id; objective: Objective;
  mechanic_tags: MechanicTag[]; preconditions: Precondition[]; entities: Entity[]; interactions: Interaction[];
  navigation_patch: NavigationPatch; asset_spec: AssetSpec | null; dialogue: Dialogue[]; intent_matches: IntentTag[];
}
export interface ValidationCheck { code: Id; passed: boolean; detail: string }
export interface CandidateValidation { candidate_id: Id; eligible: boolean; checks: ValidationCheck[] }
export interface SelectionRanking { candidate_id: Id; goal_match: number; preference_match: number; build_units: number }
export interface SelectionResult { selected_candidate_id: Id; ranking: SelectionRanking[]; reason: string }
export interface Milestone { milestone_id: Id; kind: MilestoneKind; source_event_ids: number[] }
export interface GenerationTrigger { kind: TriggerKind; milestone_ids: Id[]; source_event_ids: number[] }
export interface GenerationRecord {
  contract_version: 2; generation_id: Id; parent_generation_id: Id | null; branch_id: Id; trigger: GenerationTrigger;
  source_revision: number; pre_selection_revision: number | null; source_event_ids: number[]; inherited_facts: Facts;
  evidence_ids: Id[]; candidates: CandidatePlan[]; validation: CandidateValidation[]; selection: SelectionResult | null;
  status: GenerationStatus; superseded_reason: string | null; outcome_event_ids: number[];
}
export interface BuildLimits { max_objects: number; max_triangles: number; max_bytes: number }
export interface BuildRequest {
  contract_version: 2; job_id: Id; branch_id: Id; generation_id: Id; candidate_id: Id; source_revision: number;
  asset_id: Id; spec: AssetSpec; limits: BuildLimits; deadline_seconds: number;
}
export interface Bounds { min: Vec3; max: Vec3 }
export interface Anchors { entry: Vec3; exit: Vec3 }
/** Internal adapter only: never serialize local_path into an HTTP response. */
export interface BuildResult { job_id: Id; asset_id: Id; local_path: string; byte_size: number; triangle_count: number; bounds_m: Bounds; anchors: Anchors; warnings: string[] }
export interface BuildProgress { stage: 'modeling' | 'exporting' | 'checking'; message: string }
export interface BuildFailure { code: Id; message: string; worker_state: 'idle' | 'unknown' }
export interface Transform { position: Vec3; yaw: number; scale: 1 }
export interface CollisionBox { center: Vec3; size: Vec3 }
export interface AssetManifest {
  contract_version: 2; asset_id: Id; job_id: Id; generation_id: Id; candidate_id: Id; url: string; sha256: string;
  byte_size: number; triangle_count: number; bounds_m: Bounds; transform: Transform; anchors: Anchors;
  collision: CollisionBox[]; walkable_region_ids: Id[];
}
export interface JobError { code: Id; message: string }
export interface JobRecord {
  job_id: Id; generation_id: Id; candidate_id: Id; status: JobStatus; stage: BuildStage;
  started_at: string | null; updated_at: string; manifest: AssetManifest | null; error: JobError | null; worker_state: WorkerState;
}
export interface GenerationSummary { generation_id: Id; parent_generation_id: Id | null; status: GenerationStatus; selected_candidate_id: Id | null }
export interface WorldSnapshot {
  contract_version: 2; session_id: Id; branch_id: Id; scenario_id: Id; revision: number; movement_seq: number;
  last_input_seq: number; last_event_id: number; simulated_at: string;
  active_generation_id: Id | null; player: Player; entities: Entity[]; facts: Facts; evidence: Evidence[];
  active_objective: Objective | null; jobs: JobRecord[]; generation_summaries: GenerationSummary[];
  navigation: Navigation; movement: Movement | null;
}
export interface HealthResponse { status: 'ok' | 'degraded' | 'mock'; contract_version: 2; builder_status: WorkerState | 'not_configured'; demo_tools_enabled: boolean; director_status: 'configured' | 'not_configured' }
export interface CreateSessionRequest { command_id: Id; seed: 'dragon_demo' }
/** Movement-related commands are ordered by a strictly increasing per-session input_seq. */
type InputCommandBase = { command_id: Id; input_seq: number };
/** Other commands keep v1 optimistic revision checks. */
type WorldCommandBase = { command_id: Id; expected_revision: number };
export type InputCommand = InputCommandBase & (
  | { type: 'move_to'; payload: { destination: Vec3 } }
  | { type: 'move_input'; payload: { direction: Direction } }
  | { type: 'stop'; payload: Record<string, never> }
  | { type: 'interact'; payload: { entity_id: Id; interaction_id: Id; approach: boolean } }
);
export type WorldCommand = WorldCommandBase & (
  | { type: 'set_goal'; payload: { text: string } }
  | { type: 'say'; payload: { entity_id: Id; text: string } }
);
export type Command = InputCommand | WorldCommand;
export interface CommandRejection { code: RejectionCode; message: string }
export interface CommandReceipt {
  command_id: Id; status: 'accepted' | 'duplicate' | 'rejected'; job_id: Id | null;
  revision: number; movement_seq: number; movement: Movement | null; rejection: CommandRejection | null;
}
export interface ClientAssetResult { command_id: Id; client_id: Id; asset_id: Id; status: 'loaded' | 'failed'; error_code: Id | null }
export interface InterventionRequest { command_id: Id; expected_revision: number; fact_key: FactKey; value: FactValue }
export interface ReplayRequest { command_id: Id; generation_id: Id; fact_key: FactKey; value: FactValue }
export interface ReplayResponse { session_id: Id }
export interface ApiError { code: Id; message: string; retryable: boolean; current_revision?: number | null }
export interface ErrorResponse { error: ApiError }
export interface Outcome { kind: OutcomeKind; entity_id: Id; region_id: Id | null; detail: string }
export interface EventBase {
  contract_version: 2; event_id: number; session_id: Id; branch_id: Id; revision: number; timestamp: string;
  command_id: Id | null; generation_id: Id | null; job_id: Id | null;
}
export type EngineEvent = EventBase & (
  | { type: 'command.committed'; payload: { command_id: Id } }
  | { type: 'command.rejected'; payload: { command_id: Id; code: Id; message: string } }
  | { type: 'generation.started'; payload: { generation_id: Id } }
  | { type: 'candidates.proposed'; payload: { generation_id: Id } }
  | { type: 'selection.completed'; payload: { selected_candidate_id: Id } }
  | { type: 'generation.rejected'; payload: { generation_id: Id; reason: string } }
  | { type: 'job.updated'; payload: { job_id: Id; status: JobStatus; stage: BuildStage } }
  | { type: 'asset.ready'; payload: { job_id: Id; manifest: AssetManifest } }
  | { type: 'scene.activated'; payload: { generation_id: Id; asset_id: Id | null } }
  | { type: 'objective.completed'; payload: { objective_id: Id } }
  | { type: 'generation.superseded'; payload: { generation_id: Id; reason: string } }
  | { type: 'dialogue.ready'; payload: { dialogue_id: Id; speaker_id: Id; text: string; audio_url: string | null; requires_revision: number; branch_id: Id } }
  | { type: 'dialogue.cancelled'; payload: { dialogue_id: Id } }
  | { type: 'world.changed'; payload: { revision: number } }
  | { type: 'system.error'; payload: { code: Id; message: string } }
  | { type: 'outcome.committed'; payload: Outcome }
  | { type: 'milestone.recorded'; payload: Milestone }
);
export interface FixturePhase { phase_id: Id; title: string; event_ids: number[] }
export interface FixtureBundle {
  label: 'MOCK'; snapshot: WorldSnapshot; generations: GenerationRecord[]; build_request: BuildRequest;
  manifest: AssetManifest; job: JobRecord; events: EngineEvent[]; phases: FixturePhase[];
}
