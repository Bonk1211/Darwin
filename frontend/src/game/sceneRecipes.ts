/**
 * Contract v3 scene recipes → bounded, trusted template descriptions. Pure: no Three.js, no I/O.
 *
 * Every value arriving from the network is `unknown` until `validateSceneRecord` / `validateSceneRecipe`
 * accept it, and budgets are computed from the description before any geometry is allocated. The
 * templates are versioned frontend code with fixed part (subdivision) counts; a recipe only supplies
 * bounded dimensions and a detail flag. Position and yaw come from the selected candidate's entity
 * (`recipe.entity_id`) and the template renders at unit scale. Recipes never carry code, URLs,
 * shaders, colours or vertex data, and nothing here evaluates or imports anything dynamically.
 */
import type {
  Entity, SceneClientErrorCode, SceneRecipe, SceneRecord, SceneSpec, SceneStatus, SceneTemplate, Vec3,
} from '../../../contracts/types.ts';

export const SCENE_LIMITS = {
  /** Incremental budget for one generated scene (new content only, not the authored world). */
  maxMeshes: 30,
  maxTriangles: 20_000,
  maxRecipeBytes: 65_536,
  minDimension: 0.1,
  maxDimension: 12,
  maxCoordinate: 1000,
} as const;

/** Renderer dispatch: (template, template_version) pairs this build can draw. */
export const SUPPORTED_TEMPLATES: Readonly<Record<SceneTemplate, readonly number[]>> = { bridge: [1], bell: [1] };

export type TemplateShape = 'block' | 'post' | 'bell' | 'ball';
/** Authored palette materials (see sceneArtResources.ts); templates never choose colours. */
export type TemplateTint = 'wood' | 'bridge' | 'sandstone' | 'leather' | 'iron' | 'gold' | 'goldShade';
export const TEMPLATE_TINTS: readonly TemplateTint[] = ['wood', 'bridge', 'sandstone', 'leather', 'iron', 'gold', 'goldShade'];

/** Triangles per authored geometry factory (fixed subdivisions). Tests compare these with the real
 * geometries, so the pre-allocation budget equals what is actually drawn. */
export const SHAPE_TRIANGLES: Readonly<Record<TemplateShape, number>> = { block: 28, post: 40, bell: 324, ball: 100 };

export interface TemplatePart {
  readonly shape: TemplateShape;
  readonly tint: TemplateTint;
  /** Metres, relative to the entity origin (before yaw). */
  readonly at: Vec3;
  /** Metres; the authored unit geometry is scaled to this size. */
  readonly size: Vec3;
  readonly turn?: Vec3;
}

export interface SceneDescription {
  readonly template: SceneTemplate;
  readonly parts: readonly TemplatePart[];
  readonly meshCount: number;
  readonly triangleCount: number;
}

export interface ScenePlacement {
  readonly position: Vec3;
  readonly yaw: number;
}

export interface PreparedDescription {
  readonly record: SceneRecord;
  readonly placement: ScenePlacement;
  readonly description: SceneDescription;
}

export type SceneResult =
  | { status: 'ready'; error_code: null }
  | { status: 'failed'; error_code: SceneClientErrorCode };

export class SceneRecipeError extends Error {
  readonly code: SceneClientErrorCode;
  constructor(code: SceneClientErrorCode, message: string) {
    super(message);
    this.code = code;
  }
}

const ID = /^[A-Za-z0-9_-]{1,100}$/;
const STATUSES: readonly SceneStatus[] = ['awaiting_client', 'active', 'failed', 'superseded'];
const RECIPE_KEYS = ['branch_id', 'candidate_id', 'entity_id', 'generation_id', 'scene_id', 'source_revision', 'spec'];
const SPEC_KEYS = ['detail', 'dimensions_m', 'template', 'template_version'];
const RECORD_KEYS = ['error_code', 'recipe', 'status'];

function invalid(message: string): never {
  throw new SceneRecipeError('INVALID_RECIPE', message);
}

function plainObject(value: unknown, label: string): Record<string, unknown> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) invalid(`${label} must be an object.`);
  const proto = Object.getPrototypeOf(value);
  if (proto !== Object.prototype && proto !== null) invalid(`${label} must be a plain JSON object.`);
  return value as Record<string, unknown>;
}

function exactKeys(value: Record<string, unknown>, keys: readonly string[], label: string): void {
  const actual = Object.keys(value).sort();
  if (actual.length !== keys.length || actual.some((key, index) => key !== keys[index])) {
    invalid(`${label} must have exactly the fields ${keys.join(', ')}.`);
  }
}

function id(value: unknown, label: string): string {
  if (typeof value !== 'string' || !ID.test(value)) invalid(`${label} must be an ID (1-100 of A-Z a-z 0-9 _ -).`);
  return value;
}

function finite(value: unknown, label: string, low: number = -SCENE_LIMITS.maxCoordinate, high: number = SCENE_LIMITS.maxCoordinate): number {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < low || value > high) {
    invalid(`${label} must be a finite number in [${low}, ${high}].`);
  }
  return value;
}

function jsonBytes(value: unknown): number {
  let text: string | undefined;
  try { text = JSON.stringify(value); } catch { invalid('Scene recipe is not serializable JSON.'); }
  if (typeof text !== 'string') invalid('Scene recipe is not serializable JSON.');
  return new TextEncoder().encode(text).length;
}

/** Validate an untrusted recipe. Returns a frozen copy holding only contract fields. */
export function validateSceneRecipe(value: unknown): SceneRecipe {
  const recipe = plainObject(value, 'Scene recipe');
  if (jsonBytes(recipe) > SCENE_LIMITS.maxRecipeBytes) invalid(`Scene recipe exceeds ${SCENE_LIMITS.maxRecipeBytes} bytes.`);
  const spec = plainObject(recipe.spec, 'Scene spec');
  // Dispatch first: a future template or version is reported as unsupported, not as malformed.
  if (typeof spec.template !== 'string' || !Object.hasOwn(SUPPORTED_TEMPLATES, spec.template)) {
    throw new SceneRecipeError('UNSUPPORTED_TEMPLATE', 'Scene template is not supported by this renderer.');
  }
  const template = spec.template as SceneTemplate;
  if (!SUPPORTED_TEMPLATES[template].includes(spec.template_version as number)) {
    throw new SceneRecipeError('UNSUPPORTED_TEMPLATE_VERSION', `Scene template ${template} version is not supported by this renderer.`);
  }
  exactKeys(recipe, RECIPE_KEYS, 'Scene recipe');
  exactKeys(spec, SPEC_KEYS, 'Scene spec');
  const sourceRevision = recipe.source_revision;
  if (typeof sourceRevision !== 'number' || !Number.isSafeInteger(sourceRevision) || sourceRevision < 0) {
    invalid('source_revision must be a non-negative safe integer.');
  }
  const dimensions = spec.dimensions_m;
  if (!Array.isArray(dimensions) || dimensions.length !== 3) invalid('dimensions_m must hold three numbers.');
  const dims = dimensions.map((value, index) =>
    finite(value, `dimensions_m[${index}]`, SCENE_LIMITS.minDimension, SCENE_LIMITS.maxDimension)) as Vec3;
  const detail = spec.detail;
  if (detail !== 'none' && detail !== 'railings') invalid('detail must be none or railings.');
  if (template !== 'bridge' && detail !== 'none') invalid('Only the bridge template supports railings.');
  const copy: SceneRecipe = {
    scene_id: id(recipe.scene_id, 'scene_id'),
    generation_id: id(recipe.generation_id, 'generation_id'),
    candidate_id: id(recipe.candidate_id, 'candidate_id'),
    branch_id: id(recipe.branch_id, 'branch_id'),
    source_revision: sourceRevision,
    entity_id: id(recipe.entity_id, 'entity_id'),
    spec: Object.freeze({ template, template_version: 1, dimensions_m: Object.freeze(dims) as unknown as Vec3, detail }) as SceneSpec,
  };
  return Object.freeze(copy);
}

/** Validate an untrusted SceneRecord (recipe plus mutable preparation status). */
export function validateSceneRecord(value: unknown): SceneRecord {
  const record = plainObject(value, 'Scene record');
  // Recipe first so a future template/version surfaces as such, not as a record-shape error.
  const recipe = validateSceneRecipe(record.recipe);
  exactKeys(record, RECORD_KEYS, 'Scene record');
  const status = record.status;
  if (typeof status !== 'string' || !STATUSES.includes(status as SceneStatus)) invalid('Unknown scene status.');
  const errorCode = record.error_code;
  if (status === 'failed' ? errorCode === null || typeof errorCode !== 'string' || !ID.test(errorCode) : errorCode !== null) {
    invalid('error_code is required exactly when the scene failed.');
  }
  return Object.freeze({ recipe, status: status as SceneStatus, error_code: errorCode as string | null });
}

/** Position and yaw of the recipe's entity, taken from the selected candidate (pending) or the
 * snapshot (active). The entity must be the recipe's and match its template. */
export function scenePlacement(recipe: SceneRecipe, entity: unknown): ScenePlacement {
  const value = plainObject(entity, 'Scene entity') as Partial<Entity> & Record<string, unknown>;
  if (value.entity_id !== recipe.entity_id) invalid('Scene entity does not match recipe.entity_id.');
  if (value.template !== recipe.spec.template) invalid('Scene entity template does not match the recipe template.');
  const position = value.position;
  if (!Array.isArray(position) || position.length !== 3) invalid('Scene entity position must hold three numbers.');
  return Object.freeze({
    position: Object.freeze(position.map((v, index) => finite(v, `position[${index}]`))) as unknown as Vec3,
    yaw: finite(value.yaw, 'yaw', -2 * Math.PI, 2 * Math.PI),
  });
}

// ------------------------------------------------------------------------------------------------
// Templates (version 1). Fixed part counts: the budget does not depend on the dimensions.

const PLANKS = 6;

/** Bridge v1: deck slab + 6 planks; two side stringers; with railings, a top rail and three posts per
 * side. Deck top at the entity origin (walking height), span along +X, deck width along Z. The local
 * scripted rehearsal bridge renders this same template at [3, 0.22, 3] with railings. */
export function bridgeParts([span, thickness, width]: Vec3, detail: SceneSpec['detail']): TemplatePart[] {
  const parts: TemplatePart[] = [{ shape: 'block', tint: 'wood', at: [0, -thickness / 2, 0], size: [span, thickness, width] }];
  for (let index = 0; index < PLANKS; index++) {
    parts.push({ shape: 'block', tint: 'bridge', at: [-span / 2 + (index + .5) * span / PLANKS, -.033, 0],
      size: [Math.max(span / PLANKS - .012, span / PLANKS * .96), .09, Math.max(width - .012, width * .96)] });
  }
  for (const side of [-1, 1]) {
    const z = side * (width / 2 + .1);
    parts.push({ shape: 'block', tint: 'wood', at: [0, -(thickness + .02), z], size: [span, .25, .17] });
    if (detail !== 'railings') continue;
    parts.push({ shape: 'block', tint: 'wood', at: [0, .68, z], size: [span, .12, .14] });
    const inset = Math.min(.14, span / 4);
    for (const x of [-span / 2 + inset, 0, span / 2 - inset]) {
      parts.push({ shape: 'block', tint: 'wood', at: [x, .2, z], size: [Math.min(.18, span / 3), .96, .16] });
    }
  }
  return parts;
}

/** Authored bell frame proportions (metres) that a bell recipe's dimensions scale. */
export const BELL_REFERENCE_DIMENSIONS: Vec3 = [.98, 1.64, .91];

/** Bell v1: base, two posts with caps and pins, crossbeam, hanger, bell and clapper (11 parts), laid out
 * to fill [width, height, depth]. The authored bell_1 renders this template at the reference size. */
export function bellParts([width, height, depth]: Vec3): TemplatePart[] {
  const [rx, ry, rz] = BELL_REFERENCE_DIMENSIONS;
  const sx = width / rx, sy = height / ry, sz = depth / rz;
  const part = (shape: TemplateShape, tint: TemplateTint, [x, y, z]: Vec3, [w, h, d]: Vec3, turn?: Vec3): TemplatePart =>
    ({ shape, tint, at: [x * sx, y * sy, z * sz], size: [w * sx, h * sy, d * sz], ...(turn ? { turn } : {}) });
  const parts = [part('block', 'sandstone', [0, .11, 0], [.92, .22, .91])];
  for (const x of [-.33, .33]) {
    parts.push(part('block', 'wood', [x, .83, 0], [.144, 1.52, .215]));
    parts.push(part('block', 'leather', [x, 1.35, 0], [.185, .107, .256]));
    parts.push(part('post', 'iron', [x, 1.351, .136], [.07, .04, .07], [Math.PI / 2, 0, 0]));
  }
  parts.push(part('block', 'wood', [0, 1.54, 0], [.98, .193, .23]));
  parts.push(part('post', 'iron', [0, 1.402, 0], [.078, .25, .078]));
  parts.push(part('bell', 'gold', [0, 1.07, 0], [.8, .82, .8]));
  parts.push(part('ball', 'goldShade', [0, .826, 0], [.12, .16, .12]));
  return parts;
}

/** Bounded description of a validated spec; throws BUDGET_EXCEEDED before any allocation. */
export function describeScene(spec: SceneSpec): SceneDescription {
  const parts = spec.template === 'bridge' ? bridgeParts(spec.dimensions_m, spec.detail) : bellParts(spec.dimensions_m);
  const triangleCount = parts.reduce((sum, part) => sum + SHAPE_TRIANGLES[part.shape], 0);
  if (parts.length > SCENE_LIMITS.maxMeshes || triangleCount > SCENE_LIMITS.maxTriangles) {
    throw new SceneRecipeError('BUDGET_EXCEEDED',
      `Template ${spec.template} needs ${parts.length} meshes / ${triangleCount} triangles; the budget is ` +
      `${SCENE_LIMITS.maxMeshes} / ${SCENE_LIMITS.maxTriangles}.`);
  }
  if (!parts.every(part => [...part.at, ...part.size].every(Number.isFinite))) invalid('Template produced non-finite bounds.');
  return Object.freeze({ template: spec.template, parts: Object.freeze(parts), meshCount: parts.length, triangleCount });
}

/** Everything needed before allocation: validated record, placement and budgeted description. */
export function prepareSceneDescription(record: unknown, entity: unknown): PreparedDescription {
  const validated = validateSceneRecord(record);
  const placement = scenePlacement(validated.recipe, entity);
  return { record: validated, placement, description: describeScene(validated.recipe.spec) };
}

/** Pending preparations are hidden and never playable; only server-active content is shown. */
export function sceneVisible(status: SceneStatus): boolean {
  return status === 'active';
}

/** Turn any preparation error into an allowlisted client error code. */
export function sceneErrorCode(error: unknown): SceneClientErrorCode {
  return error instanceof SceneRecipeError ? error.code : 'RENDER_FAILED';
}
