/** Contract v1. Keep aligned with backend/app/contracts.py; JSON Schema is exported from Python. */
export type Id = string;
export type Cell = [number, number];
export type Vec3 = [number, number, number];
export type FactKey = 'dragon.alive' | 'dragon.can_hear' | 'dragon.distracted' | 'seal.owner' | 'player.escaped' | 'door.open' | 'player.health';
export type Facts = Partial<{
  'dragon.alive': boolean; 'dragon.can_hear': boolean; 'dragon.distracted': boolean;
  'seal.owner': string; 'player.escaped': boolean; 'door.open': boolean; 'player.health': number;
}>;
export type MechanicTag = 'sound_distraction' | 'bridge_crossing' | 'switch_door' | 'item_retrieval';
export type IntentTag = 'retrieve_seal' | 'no_harm' | 'escape';
export type GenerationStatus = 'planning' | 'selecting' | 'building' | 'awaiting_client' | 'active' | 'completed' | 'rejected' | 'failed' | 'superseded';
export type JobStatus = 'queued' | 'running' | 'awaiting_client' | 'active' | 'failed' | 'superseded';
export type BuildStage = 'queued' | 'modeling' | 'exporting' | 'checking' | 'loading' | 'complete';
export type WorkerState = 'idle' | 'busy' | 'unknown' | 'unavailable';
export type Predicate =
  | { type: 'at_cell'; parameters: { entity_id: Id; cell: Cell } }
  | { type: 'owns_item'; parameters: { owner_id: Id; item_id: Id } }
  | { type: 'interaction_activated'; parameters: { interaction_id: Id } };
export interface Precondition { fact_key: FactKey; op: 'eq' | 'gte'; value: boolean | number | string }
export interface Objective { objective_id: Id; description: string; all_of: Predicate[] }
type InteractionBase = { interaction_id: Id; entity_id: Id };
export type Interaction = InteractionBase & (
  | { type: 'pickup'; parameters: { item_id: Id } }
  | { type: 'place'; parameters: { item_id: Id; destination_cell: Cell } }
  | { type: 'ring'; parameters: { target_entity_id: Id } }
  | { type: 'toggle'; parameters: { target_entity_id: Id } }
  | { type: 'inspect'; parameters: Record<string, never> }
);
export interface Entity {
  entity_id: Id; template: 'player' | 'dragon' | 'seal' | 'tunnel' | 'terrain' | 'npc' | 'bridge' | 'bell' | 'door' | 'switch';
  position: Vec3; yaw: number; status: 'prepared' | 'pending' | 'active'; asset_id: Id | null; interactions: Interaction[];
}
export interface Player { entity_id: Id; cell: Cell; inventory: Id[] }
export interface Evidence { evidence_id: Id; source_event_id: number; kind: 'observed' | 'stated'; text: string; predicates: Predicate[]; superseded: boolean }
export interface Navigation { walkable_cells: Cell[]; blocked_cells: Cell[] }
export interface Movement { command_id: Id; path: Cell[]; started_at: string; arrives_at: string }
export interface AssetSpec { kind: 'bridge' | 'bell'; dimensions_m: Vec3; color_hex: string; style: 'low_poly'; detail: 'none' | 'railings' }
export interface Dialogue { speaker_id: Id; text: string; requires: Predicate[] }
export interface CandidatePlan {
  candidate_id: Id; title: string; source_revision: number; branch_id: Id; objective: Objective;
  mechanic_tags: MechanicTag[]; preconditions: Precondition[]; entities: Entity[]; interactions: Interaction[];
  navigation_patch: Navigation; asset_spec: AssetSpec | null; dialogue: Dialogue[]; intent_matches: IntentTag[];
}
export interface ValidationCheck { code: Id; passed: boolean; detail: string }
export interface CandidateValidation { candidate_id: Id; eligible: boolean; checks: ValidationCheck[] }
export interface SelectionRanking { candidate_id: Id; goal_match: number; preference_match: number; build_units: number }
export interface SelectionResult { selected_candidate_id: Id; ranking: SelectionRanking[]; reason: string }
export interface GenerationRecord {
  contract_version: 1; generation_id: Id; parent_generation_id: Id | null; branch_id: Id; source_revision: number;
  source_event_ids: number[]; inherited_facts: Facts; evidence_ids: Id[]; candidates: CandidatePlan[];
  validation: CandidateValidation[]; selection: SelectionResult | null; status: GenerationStatus; outcome_event_ids: number[];
}
export interface BuildLimits { max_objects: number; max_triangles: number; max_bytes: number }
export interface BuildRequest {
  contract_version: 1; job_id: Id; branch_id: Id; generation_id: Id; candidate_id: Id; source_revision: number;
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
  contract_version: 1; asset_id: Id; job_id: Id; generation_id: Id; candidate_id: Id; url: string; sha256: string;
  byte_size: number; triangle_count: number; bounds_m: Bounds; transform: Transform; anchors: Anchors;
  collision: CollisionBox[]; walkable_cells: Cell[];
}
export interface JobError { code: Id; message: string }
export interface JobRecord {
  job_id: Id; generation_id: Id; candidate_id: Id; status: JobStatus; stage: BuildStage;
  started_at: string | null; updated_at: string; manifest: AssetManifest | null; error: JobError | null; worker_state: WorkerState;
}
export interface GenerationSummary { generation_id: Id; parent_generation_id: Id | null; status: GenerationStatus; selected_candidate_id: Id | null }
export interface WorldSnapshot {
  contract_version: 1; session_id: Id; branch_id: Id; revision: number; last_event_id: number;
  active_generation_id: Id | null; player: Player; entities: Entity[]; facts: Facts; evidence: Evidence[];
  active_objective: Objective | null; jobs: JobRecord[]; generation_summaries: GenerationSummary[];
  navigation: Navigation; movement: Movement | null;
}
export interface HealthResponse { status: 'ok' | 'degraded' | 'mock'; contract_version: 1; builder_status: WorkerState | 'not_configured'; demo_tools_enabled: boolean }
export interface CreateSessionRequest { command_id: Id; seed: 'dragon_demo' }
type CommandBase = { command_id: Id; expected_revision: number };
export type Command = CommandBase & (
  | { type: 'move'; payload: { destination_cell: Cell } }
  | { type: 'interact'; payload: { entity_id: Id; interaction_id: Id } }
  | { type: 'set_goal'; payload: { text: string } }
  | { type: 'say'; payload: { entity_id: Id; text: string } }
);
export interface CommandReceipt { command_id: Id; status: 'accepted' | 'duplicate'; job_id: Id | null }
export interface ClientAssetResult { command_id: Id; client_id: Id; asset_id: Id; status: 'loaded' | 'failed'; error_code: Id | null }
export interface InterventionRequest { command_id: Id; expected_revision: number; fact_key: FactKey; value: boolean | number | string }
export interface ReplayRequest { command_id: Id; generation_id: Id; fact_key: FactKey; value: boolean | number | string }
export interface ReplayResponse { session_id: Id }
export interface ApiError { code: Id; message: string; retryable: boolean; current_revision?: number | null }
export interface ErrorResponse { error: ApiError }
export interface EventBase {
  contract_version: 1; event_id: number; session_id: Id; branch_id: Id; revision: number; timestamp: string;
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
);
export interface FixtureBundle {
  label: 'MOCK'; snapshot: WorldSnapshot; generation: GenerationRecord; build_request: BuildRequest;
  manifest: AssetManifest; job: JobRecord; events: EngineEvent[];
}
