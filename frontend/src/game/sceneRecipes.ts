import { BoxGeometry, CylinderGeometry, Group, TorusGeometry, Mesh, MeshStandardMaterial, type BufferGeometry, type Camera, type Scene, type WebGLRenderer } from 'three';
import type { SceneErrorCode, SceneRecipe } from '../../../contracts/types.ts';
import { SCENARIO } from './local/scenario.ts';

export class ScenePreparationError extends Error {
  readonly code: SceneErrorCode;
  constructor(code: SceneErrorCode, message: string) { super(message); this.code = code; }
}

export function compileSceneGeometry(renderer: WebGLRenderer, group: Group, camera: Camera, target: Scene) {
  const context = renderer.getContext();
  const previous = renderer.debug.onShaderError;
  let shaderFailed = false;
  renderer.debug.onShaderError = () => { shaderFailed = true; };
  try {
    const materials = renderer.compile(group, camera, target);
    for (const material of materials) {
      const properties = renderer.properties.get(material) as { currentProgram?: { program?: WebGLProgram } };
      const program = properties.currentProgram?.program;
      if (!program || !context.getProgramParameter(program, context.LINK_STATUS)) shaderFailed = true;
    }
    if (context.isContextLost()) throw new ScenePreparationError('WEBGL_CONTEXT_LOST', 'Graphics context lost.');
    if (shaderFailed) throw new ScenePreparationError('RENDER_FAILED', 'Shader program failed to link.');
  } finally {
    renderer.debug.onShaderError = previous;
  }
}
const invalid = (message: string): never => { throw new ScenePreparationError('INVALID_RECIPE', message); };
const exactKeys = (value: unknown, keys: string[]): value is Record<string, unknown> => !!value && typeof value === 'object'
  && !Array.isArray(value) && Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));
const idPattern = /^[A-Za-z0-9_-]{1,100}$/;

export function validateSceneRecipe(value: unknown): SceneRecipe {
  if (!exactKeys(value, ['scene_id', 'generation_id', 'candidate_id', 'branch_id', 'source_revision', 'entity_id', 'spec'])) return invalid('Invalid recipe fields.');
  for (const key of ['scene_id', 'generation_id', 'candidate_id', 'branch_id', 'entity_id']) {
    if (typeof value[key] !== 'string' || !idPattern.test(value[key] as string)) invalid('Invalid scene identity.');
  }
  if (!Number.isSafeInteger(value.source_revision) || (value.source_revision as number) < 0) invalid('Invalid source revision.');
  const spec = value.spec;
  if (!exactKeys(spec, ['template', 'template_version', 'dimensions_m', 'detail'])) return invalid('Invalid template fields.');
  if (spec.template !== 'bridge' && spec.template !== 'bell' && spec.template !== 'shackle') throw new ScenePreparationError('UNSUPPORTED_TEMPLATE', 'Unknown scene template.');
  if (spec.template_version !== 1) throw new ScenePreparationError('UNSUPPORTED_VERSION', 'Unknown template version.');
  if (!Array.isArray(spec.dimensions_m) || spec.dimensions_m.length !== 3
    || !spec.dimensions_m.every(value => typeof value === 'number' && Number.isFinite(value) && value >= .1 && value <= 12)) invalid('Invalid dimensions.');
  if (spec.detail !== 'none' && spec.detail !== 'railings' || spec.template !== 'bridge' && spec.detail === 'railings') invalid('Invalid template detail.');
  if (new TextEncoder().encode(JSON.stringify(value)).length > 65536) throw new ScenePreparationError('BUDGET_EXCEEDED', 'Scene recipe exceeds 64 KiB.');
  return structuredClone(value) as unknown as SceneRecipe;
}

/** Owns only these new resources; authored SceneArt resources are never disposed here. */
export function disposeSceneGeometry(group: Group) {
  const geometries = new Set<BufferGeometry>();
  const materials = new Set<MeshStandardMaterial>();
  group.traverse(object => {
    if (object instanceof Mesh) {
      geometries.add(object.geometry);
      for (const material of Array.isArray(object.material) ? object.material : [object.material]) materials.add(material);
    }
  });
  geometries.forEach(item => item.dispose());
  materials.forEach(item => item.dispose());
}

export function sceneGeometryBudget(group: Group) {
  let meshes = 0, triangles = 0;
  group.traverse(object => {
    if (object instanceof Mesh) {
      meshes++;
      triangles += (object.geometry.index?.count ?? object.geometry.getAttribute('position').count) / 3;
    }
  });
  return { meshes, triangles };
}

export function createSceneGeometry(input: SceneRecipe): Group {
  const recipe = validateSceneRecipe(input);
  const [x, y, z] = recipe.spec.dimensions_m;
  const group = new Group();
  group.name = recipe.scene_id;
  const wood = new MeshStandardMaterial({ color: SCENARIO.palette.bridge, roughness: .85 });
  const metal = new MeshStandardMaterial({ color: SCENARIO.palette.seal, roughness: .45, metalness: .65 });
  const add = (geometry: BufferGeometry, position: [number, number, number], material = wood) => {
    const mesh = new Mesh(geometry, material);
    mesh.position.set(...position); mesh.castShadow = true; mesh.receiveShadow = true;
    // Navigation and interaction hit targets come only from the authoritative snapshot.
    mesh.raycast = () => {};
    group.add(mesh);
  };
  const box = (size: [number, number, number], position: [number, number, number]) => add(new BoxGeometry(...size), position);
  if (recipe.spec.template === 'bridge') {
    box([x, y * .25, z], [0, -y * .125, 0]);
    for (let plank = 0; plank < 6; plank++) box([x / 6 * .97, y * .08, z], [(plank + .5) * x / 6 - x / 2, -y * .04, 0]);
    if (recipe.spec.detail === 'railings') for (const side of [-1, 1]) {
      box([x, y * .12, z * .045], [0, y * .69, side * z * .47]);
      for (const offset of [-.46, 0, .46]) box([x * .035, y * .75, z * .055], [offset * x, y * .375, side * z * .47]);
    }
    metal.dispose();
  } else if (recipe.spec.template === 'shackle') {
    wood.color.set('#414b50');
    metal.color.set('#ffcf65');
    metal.emissive.set('#ffb640');
    metal.emissiveIntensity = .65;
    box([x, .15 * y, z], [0, .075 * y, 0]);
    for (let i = 0; i < 5; i++) {
      add(new TorusGeometry(.21, .065, 8, 20), [i * .07, (.25 + i * .085) * y, -i * .23], i === 4 ? metal : wood);
      group.children.at(-1)!.rotation.y = i % 2 ? Math.PI / 2 : Math.PI / 6;
    }
    add(new CylinderGeometry(.17, .17, .12, 6), [.26, .6 * y, -.85], metal);
    group.children.at(-1)!.rotation.x = Math.PI / 2;
  } else {
    box([x, y * .1, z], [0, y * .05, 0]);
    for (const side of [-1, 1]) box([x * .12, y * .85, z * .2], [side * x * .39, y * .525, 0]);
    box([x, y * .1, z * .2], [0, y * .95, 0]);
    add(new CylinderGeometry(x * .16, x * .34, y * .42, 18), [0, y * .55, 0], metal);
    // Bell radius follows the narrower horizontal dimension.
    group.children.at(-1)!.scale.z = z / x;
  }
  const budget = sceneGeometryBudget(group);
  if (budget.meshes > 30 || budget.triangles > 20000) {
    disposeSceneGeometry(group);
    throw new ScenePreparationError('BUDGET_EXCEEDED', 'Template exceeds the scene budget.');
  }
  return group;
}
