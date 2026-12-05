/** Contract v3: trusted Three.js scene recipes replace build jobs and GLB assets. Keep aligned with backend/app/contracts.py;
 * JSON Schema is exported from Python. Contract v2 payloads (jobs, manifests, build ranking) are rejected, never reinterpreted. */
export const CONTRACT_VERSION = 3;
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
  | 'dragon.freed' | 'dragon.alive' | 'dragon.can_hear' | 'dragon.distracted' | 'dragon.alert' | 'gate.open'
  | 'seal.owner' | 'route.side_entered' | 'bridge.active' | 'player.region';
export type Facts = Partial<{
  'dragon.freed': boolean; 'dragon.alive': boolean; 'dragon.can_hear': boolean; 'dragon.distracted': boolean; 'dragon.alert': boolean;
  'gate.open': boolean; 'seal.owner': Id; 'route.side_entered': boolean; 'bridge.active': boolean; 'player.region': Id;
}>;
export type FactValue = boolean | string;
export type MechanicTag = 'sound_distraction' | 'bridge_crossing' | 'switch_door' | 'item_retrieval' | 'guardian_rescue';
export type IntentTag = 'retrieve_seal' | 'no_harm' | 'escape';
export type GenerationStatus = 'planning' | 'selecting' | 'awaiting_client' | 'active' | 'completed' | 'rejected' | 'failed' | 'superseded';
export type SceneStatus = 'awaiting_client' | 'active' | 'failed' | 'superseded';
export type SceneTemplate = 'bridge' | 'bell' | 'shackle';
/** Bounded, allowlisted reasons a browser may report for a failed scene preparation. */
export type SceneErrorCode =
  | 'UNSUPPORTED_TEMPLATE' | 'UNSUPPORTED_VERSION' | 'UNSUPPORTED_TEMPLATE_VERSION' | 'INVALID_RECIPE' | 'BUDGET_EXCEEDED'
  | 'WEBGL_UNAVAILABLE' | 'WEBGL_CONTEXT_LOST' | 'RENDER_FAILED';
export type OutcomeKind =
  | 'gate_opened' | 'gate_closed' | 'dragon_distracted' | 'dragon_alerted' | 'dragon_calmed'
  | 'seal_collected' | 'route_side_entered' | 'region_entered' | 'objective_completed'
  | 'bridge_activated' | 'entity_inspected' | 'guardian_freed' | 'guardian_inspected_with_seal';
export type MilestoneKind =
  | 'gate_opened' | 'dragon_distracted' | 'dragon_alerted' | 'seal_collected' | 'route_side_entered'
  | 'region_entered' | 'objective_completed' | 'bridge_activated' | 'guardian_inspected_with_seal';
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
  | { type: 'release'; parameters: { target_entity_id: Id } }
  | { type: 'ring'; parameters: { target_entity_id: Id } }
  | { type: 'toggle'; parameters: { target_entity_id: Id } }
  | { type: 'inspect'; parameters: Record<string, never> }
);
export interface InteractionRef { entity_id: Id; interaction_id: Id }
/** World entity; the player is reported in WorldSnapshot.player, not here. `carried` entities are not rendered. */
export interface Entity {
  entity_id: Id; template: 'player' | 'dragon' | 'seal' | 'tunnel' | 'terrain' | 'npc' | 'bridge' | 'bell' | 'gate' | 'switch' | 'shackle';
  position: Vec3; yaw: number; status: 'prepared' | 'pending' | 'active' | 'carried'; interactions: Interaction[];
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
export interface GenerationMapWorld { revision: number; player_position: Vec3; navigation: Navigation; entities: Entity[] }
export interface GenerationRouteMap {
  contract_version: 3; session_id: Id; branch_id: Id; generation_id: Id; candidate_id: Id | null;
  checkpoint: GenerationMapWorld | null; path: Vec3[];
}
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
/** Bounded template input (metres, Y-up, bridge span along X, unit scale). Dimensions are finite, 0.1–12 m; railings only for bridge.
 * Position/yaw/entity come from the candidate's entity; materials from the authored palette. No URLs, colours or code. */
export interface SceneSpec { template: SceneTemplate; template_version: 1; dimensions_m: Vec3; detail: 'none' | 'railings' }
export interface Dialogue { speaker_id: Id; text: string; requires: Predicate[] }
export interface CandidatePlan {
  candidate_id: Id; title: string; source_revision: number; branch_id: Id; objective: Objective;
  mechanic_tags: MechanicTag[]; preconditions: Precondition[]; entities: Entity[]; interactions: Interaction[];
  navigation_patch: NavigationPatch; scene_spec: SceneSpec | null; dialogue: Dialogue[]; intent_matches: IntentTag[];
}
export interface ValidationCheck { code: Id; passed: boolean; detail: string }
export interface CandidateValidation { candidate_id: Id; eligible: boolean; checks: ValidationCheck[] }
/** preparation_units: deterministic complexity estimate (prepared 0, bell 1, bridge 2), not measured time. */
export interface SelectionRanking { candidate_id: Id; goal_match: number; preference_match: number; preparation_units: number }
export interface SelectionResult { selected_candidate_id: Id; ranking: SelectionRanking[]; reason: string }
export interface Milestone { milestone_id: Id; kind: MilestoneKind; source_event_ids: number[] }
export interface GenerationTrigger { kind: TriggerKind; milestone_ids: Id[]; source_event_ids: number[] }
export interface GenerationRecord {
  reselection_route?: { revision: number; candidate_id: Id; path: Vec3[] } | null;
  contract_version: 3; generation_id: Id; parent_generation_id: Id | null; branch_id: Id; trigger: GenerationTrigger;
  source_revision: number; pre_selection_revision: number | null; source_event_ids: number[]; inherited_facts: Facts;
  evidence_ids: Id[]; candidates: CandidatePlan[]; validation: CandidateValidation[]; selection: SelectionResult | null;
  status: GenerationStatus; superseded_reason: string | null; outcome_event_ids: number[]; scene_id: Id | null;
}
/** Immutable server-generated recipe (serialized JSON ≤ 65536 bytes). Renderer dispatch accepts template_version 1 only. */
export interface SceneRecipe {
  scene_id: Id; generation_id: Id; candidate_id: Id; branch_id: Id; source_revision: number; entity_id: Id; spec: SceneSpec;
}
/** Recipe identity/content never change; status and error_code (failed only) do. */
export interface SceneRecord { recipe: SceneRecipe; status: SceneStatus; error_code: SceneErrorCode | null }
export interface SceneSummary { scene_id: Id; generation_id: Id; status: SceneStatus }
export interface GenerationSummary { generation_id: Id; parent_generation_id: Id | null; status: GenerationStatus; selected_candidate_id: Id | null }
export interface MusicReadyPayload {
  music_id: Id; generation_id: Id; branch_id: Id; requires_revision: number; audio_url: string;
}
export interface WorldSnapshot {
  contract_version: 3; session_id: Id; branch_id: Id; scenario_id: Id; revision: number; movement_seq: number;
  last_input_seq: number; last_event_id: number; simulated_at: string;
  active_generation_id: Id | null; player: Player; entities: Entity[]; facts: Facts; evidence: Evidence[];
  activated_interaction_ids?: Id[];
  active_objective: Objective | null; scene_summaries: SceneSummary[]; generation_summaries: GenerationSummary[];
  navigation: Navigation; movement: Movement | null;
  background_music?: MusicReadyPayload | null;
}
export interface HealthResponse { status: 'ok' | 'degraded' | 'mock'; contract_version: 3; renderer: 'threejs'; demo_tools_enabled: boolean; director_status: 'configured' | 'not_configured' }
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
  command_id: Id; status: 'accepted' | 'duplicate' | 'rejected'; scene_id: Id | null;
  revision: number; movement_seq: number; movement: Movement | null; rejection: CommandRejection | null;
}
/** Browser readiness for a prepared scene: ready requires error_code null; failed requires an allowlisted code. Idempotent by command_id. */
export interface SceneClientResult { command_id: Id; client_id: Id; generation_id: Id; status: 'ready' | 'failed'; error_code: SceneErrorCode | null }
export interface InterventionRequest { command_id: Id; expected_revision: number; fact_key: FactKey; value: FactValue }
export interface ReplayRequest { command_id: Id; generation_id: Id; fact_key: FactKey; value: FactValue }
export interface ReplayResponse { session_id: Id }
export interface ApiError { code: Id; message: string; retryable: boolean; current_revision?: number | null }
export interface ErrorResponse { error: ApiError }
export interface Outcome { kind: OutcomeKind; entity_id: Id; region_id: Id | null; detail: string }
export interface EventBase {
  contract_version: 3; event_id: number; session_id: Id; branch_id: Id; revision: number; timestamp: string;
  command_id: Id | null; generation_id: Id | null; scene_id: Id | null;
}
export type EngineEvent = EventBase & (
  | { type: 'command.committed'; payload: { command_id: Id } }
  | { type: 'command.rejected'; payload: { command_id: Id; code: Id; message: string } }
  | { type: 'generation.started'; payload: { generation_id: Id } }
  | { type: 'candidates.proposed'; payload: { generation_id: Id } }
  | { type: 'selection.completed'; payload: { selected_candidate_id: Id } }
  | { type: 'generation.rejected'; payload: { generation_id: Id; reason: string } }
  | { type: 'scene.prepared'; payload: { generation_id: Id; scene_id: Id } }
  | { type: 'scene.failed'; payload: { generation_id: Id; scene_id: Id; code: SceneErrorCode } }
  /** scene_id null: prepared reuse (no new geometry, no browser readiness). */
  | { type: 'scene.activated'; payload: { generation_id: Id; scene_id: Id | null } }
  | { type: 'objective.completed'; payload: { objective_id: Id } }
  | { type: 'generation.superseded'; payload: { generation_id: Id; reason: string } }
  | { type: 'dialogue.ready'; payload: { dialogue_id: Id; speaker_id: Id; text: string; audio_url: string | null; requires_revision: number; branch_id: Id } }
  | { type: 'dialogue.cancelled'; payload: { dialogue_id: Id } }
  | { type: 'music.ready'; payload: MusicReadyPayload }
  | { type: 'world.changed'; payload: { revision: number } }
  | { type: 'system.error'; payload: { code: Id; message: string } }
  | { type: 'outcome.committed'; payload: Outcome }
  | { type: 'milestone.recorded'; payload: Milestone }
);
export interface FixturePhase { phase_id: Id; title: string; event_ids: number[] }
export interface FixtureBundle {
  label: 'MOCK'; snapshot: WorldSnapshot; generations: GenerationRecord[]; scenes: SceneRecord[];
  events: EngineEvent[]; phases: FixturePhase[];
}

export interface AgentTaskRecord {
  task_id: string; parent_task_id: string | null;
  role: 'router' | 'director' | 'builder' | 'narrative' | 'composer'; attempt: number;
  status: 'pending' | 'running' | 'succeeded' | 'failed' | 'skipped' | 'cancelled';
  requested_model: string; actual_model: string | null;
  request_id?: string | null;
  started_at: string | null; ended_at: string | null; duration_ms: number | null;
  input_tokens: number | null; output_tokens: number | null; cost_usd: number | null;
  input_artifact: Record<string, unknown>; output_artifact: Record<string, unknown>;
  validation_errors: string[];
}
export interface AgentRunRecord {
  schema_version: 1; generation_id: string; branch_id: string; source_revision: number;
  mode: 'team'; status: 'running' | 'completed' | 'failed' | 'cancelled'; tasks: AgentTaskRecord[];
}
