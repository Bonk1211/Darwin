import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { Box3, Mesh, MeshStandardMaterial, Raycaster, Vector3 } from 'three';
import type { FixtureBundle, SceneRecord } from '../../contracts/types';
import { geometryFactory } from '../src/game/sceneArtResources.ts';
import { countTriangles, createSceneGeometry, SceneCache, type TemplateMaterials } from '../src/game/sceneGeometry.ts';
import {
  BELL_REFERENCE_DIMENSIONS, bellParts, bridgeParts, describeScene, prepareSceneDescription, SCENE_LIMITS, SceneRecipeError,
  SHAPE_TRIANGLES, TEMPLATE_TINTS, validateSceneRecipe, validateSceneRecord, type TemplateShape,
} from '../src/game/sceneRecipes.ts';

const fixture = JSON.parse(readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8')) as FixtureBundle;
const record = fixture.scenes[0];
const generation = fixture.generations.find(item => item.generation_id === record.recipe.generation_id)!;
const candidateEntity = generation.candidates.find(item => item.candidate_id === record.recipe.candidate_id)!.entities[0];

function sharedMaterials(): TemplateMaterials & Record<string, MeshStandardMaterial> {
  return Object.fromEntries(TEMPLATE_TINTS.map(tint => [tint, new MeshStandardMaterial()])) as never;
}

function withRecipe(change: (recipe: Record<string, unknown>) => void): unknown {
  const copy = structuredClone(record) as unknown as { recipe: Record<string, unknown> };
  change(copy.recipe);
  return copy;
}

function code(fn: () => unknown): string {
  try { fn(); } catch (error) {
    assert.ok(error instanceof SceneRecipeError, `expected SceneRecipeError, got ${String(error)}`);
    return error.code;
  }
  assert.fail('expected the recipe to be rejected');
}

function bridgeRecord(dimensions: number[], detail = 'railings', status: SceneRecord['status'] = 'awaiting_client'): unknown {
  const copy = withRecipe(recipe => { (recipe.spec as Record<string, unknown>).dimensions_m = dimensions; (recipe.spec as Record<string, unknown>).detail = detail; });
  (copy as { status: string }).status = status;
  return copy;
}

function bellRecord(dimensions: number[]): { record: unknown; entity: unknown } {
  const copy = withRecipe(recipe => {
    recipe.entity_id = 'bell_2';
    recipe.spec = { template: 'bell', template_version: 1, dimensions_m: dimensions, detail: 'none' };
  });
  return { record: copy, entity: { entity_id: 'bell_2', template: 'bell', position: [2.5, 0, 2.5], yaw: 0.5, status: 'pending', interactions: [] } };
}

test('recipe identity and bounds', () => {
  const valid = validateSceneRecord(record);
  assert.deepEqual(valid, record);
  assert.equal(valid.recipe.entity_id, 'bridge_1');
  assert.ok(Object.isFrozen(valid.recipe) && Object.isFrozen(valid.recipe.spec));
  assert.ok(new TextEncoder().encode(JSON.stringify(valid.recipe)).length <= SCENE_LIMITS.maxRecipeBytes);

  // Placement comes from the selected candidate's own entity, unit scale.
  const prepared = prepareSceneDescription(record, candidateEntity);
  assert.deepEqual(prepared.placement, { position: [14.5, 2, 12.5], yaw: 0 });
  assert.equal(code(() => prepareSceneDescription(record, { ...candidateEntity, entity_id: 'bridge_9' })), 'INVALID_RECIPE');
  assert.equal(code(() => prepareSceneDescription(record, { ...candidateEntity, template: 'bell' })), 'INVALID_RECIPE');
  assert.equal(code(() => prepareSceneDescription(record, { ...candidateEntity, position: [14.5, Infinity, 12.5] })), 'INVALID_RECIPE');
  assert.equal(code(() => prepareSceneDescription(record, null)), 'INVALID_RECIPE');

  // Renderer dispatch accepts template_version 1 of bridge/bell only.
  assert.equal(code(() => validateSceneRecord(withRecipe(r => { (r.spec as Record<string, unknown>).template_version = 2; }))), 'UNSUPPORTED_TEMPLATE_VERSION');
  assert.equal(code(() => validateSceneRecord(withRecipe(r => { (r.spec as Record<string, unknown>).template = 'tower'; }))), 'UNSUPPORTED_TEMPLATE');
  assert.equal(code(() => validateSceneRecord(withRecipe(r => { (r.spec as Record<string, unknown>).template = 'constructor'; }))), 'UNSUPPORTED_TEMPLATE');

  const invalid: [string, (r: Record<string, unknown>) => void][] = [
    ['extra recipe field', r => { r.url = 'https://example.com/model.glb'; }],
    ['extra spec field', r => { (r.spec as Record<string, unknown>).shader = 'void main(){}'; }],
    ['vertex buffer', r => { (r.spec as Record<string, unknown>).vertices = [0, 0, 0]; }],
    ['missing field', r => { delete r.candidate_id; }],
    ['path in ID', r => { r.scene_id = '../scene'; }],
    ['long ID', r => { r.branch_id = 'b'.repeat(101); }],
    ['negative revision', r => { r.source_revision = -1; }],
    ['fractional revision', r => { r.source_revision = 1.5; }],
    ['too small', r => { (r.spec as Record<string, unknown>).dimensions_m = [0.05, 0.4, 3]; }],
    ['too large', r => { (r.spec as Record<string, unknown>).dimensions_m = [12.01, 0.4, 3]; }],
    ['non-finite', r => { (r.spec as Record<string, unknown>).dimensions_m = [3, Number.NaN, 3]; }],
    ['string number', r => { (r.spec as Record<string, unknown>).dimensions_m = ['3', 0.4, 3]; }],
    ['two dimensions', r => { (r.spec as Record<string, unknown>).dimensions_m = [3, 3]; }],
    ['unknown detail', r => { (r.spec as Record<string, unknown>).detail = 'spikes'; }],
    ['oversized JSON', r => { r.branch_id = 'b'.repeat(SCENE_LIMITS.maxRecipeBytes); }],
  ];
  for (const [label, change] of invalid) {
    assert.equal(code(() => validateSceneRecord(withRecipe(change))), 'INVALID_RECIPE', label);
  }
  const bell = bellRecord([1, 2, 1]);
  assert.equal(code(() => validateSceneRecord(withRecipe(r => {
    r.spec = { template: 'bell', template_version: 1, dimensions_m: [1, 2, 1], detail: 'railings' };
  }))), 'INVALID_RECIPE');
  assert.equal(validateSceneRecord(bell.record).recipe.spec.template, 'bell');

  // Record shape: status allowlist and error_code exactly when failed.
  assert.equal(code(() => validateSceneRecord({ ...record, status: 'building' })), 'INVALID_RECIPE');
  assert.equal(code(() => validateSceneRecord({ ...record, status: 'failed', error_code: null })), 'INVALID_RECIPE');
  assert.equal(code(() => validateSceneRecord({ ...record, error_code: 'RENDER_FAILED' })), 'INVALID_RECIPE');
  assert.equal(code(() => validateSceneRecord({ ...record, extra: true })), 'INVALID_RECIPE');
  assert.equal(code(() => validateSceneRecord([record])), 'INVALID_RECIPE');
  assert.equal(code(() => validateSceneRecipe(Object.assign(Object.create({ polluted: true }), record.recipe))), 'INVALID_RECIPE');
  assert.equal(validateSceneRecord({ ...record, status: 'failed', error_code: 'RENDER_FAILED' }).status, 'failed');
});

test('unknown version and invalid data are rejected before any allocation', () => {
  const cache = new SceneCache(sharedMaterials());
  const v2 = cache.prepare('scene_bridge_1', withRecipe(r => { (r.spec as Record<string, unknown>).template_version = 2; }), candidateEntity);
  assert.deepEqual(v2, { status: 'failed', sceneId: 'scene_bridge_1', code: 'UNSUPPORTED_TEMPLATE_VERSION' });
  const bad = cache.prepare('scene_x', withRecipe(r => { r.url = 'https://example.com'; }), candidateEntity);
  assert.equal(bad.status === 'failed' && bad.code, 'INVALID_RECIPE');
  const mismatch = cache.prepare('scene_other', record, candidateEntity); // record for a different scene ID
  assert.equal(mismatch.status === 'failed' && mismatch.code, 'INVALID_RECIPE');
  assert.equal(cache.allocations, 0);
});

test('template geometry budget', () => {
  // The pre-allocation triangle table matches what the authored factories actually build.
  for (const shape of Object.keys(SHAPE_TRIANGLES) as TemplateShape[]) {
    const geometry = geometryFactory[shape]();
    const triangles = (geometry.index ? geometry.index.count : geometry.getAttribute('position').count) / 3;
    assert.equal(triangles, SHAPE_TRIANGLES[shape], shape);
    geometry.dispose();
  }
  const materials = sharedMaterials();
  const cases = [
    { label: 'max bridge', ...{ record: bridgeRecord([12, 12, 12]), entity: candidateEntity } },
    { label: 'max bridge, no railings', ...{ record: bridgeRecord([12, 12, 12], 'none'), entity: candidateEntity } },
    { label: 'min bridge', ...{ record: bridgeRecord([0.1, 0.1, 0.1]), entity: candidateEntity } },
    { label: 'max bell', ...bellRecord([12, 12, 12]) },
    { label: 'min bell', ...bellRecord([0.1, 0.1, 0.1]) },
  ];
  const measured: Record<string, string> = {};
  for (const { label, record: data, entity } of cases) {
    const { record: valid, placement, description } = prepareSceneDescription(data, entity);
    assert.ok(description.meshCount <= SCENE_LIMITS.maxMeshes, label);
    assert.ok(description.triangleCount <= SCENE_LIMITS.maxTriangles, label);
    const scene = createSceneGeometry(valid.recipe, description, placement, materials);
    const actual = countTriangles(scene.group);
    assert.deepEqual(actual, { meshes: description.meshCount, triangles: description.triangleCount }, label);
    assert.deepEqual(scene.group.scale.toArray(), [1, 1, 1], `${label}: unit scale`);
    assert.deepEqual(scene.group.position.toArray(), [...placement.position], label);
    assert.equal(scene.group.rotation.y, placement.yaw, label);
    scene.group.rotation.y = 0; // measure template extents in its own frame
    scene.group.updateMatrixWorld(true);
    const bounds = new Box3().setFromObject(scene.group);
    scene.group.rotation.y = placement.yaw;
    assert.ok([...bounds.min.toArray(), ...bounds.max.toArray()].every(Number.isFinite), `${label}: finite bounds`);
    const size = bounds.getSize(new Vector3());
    const [dx, dy, dz] = valid.recipe.spec.dimensions_m;
    // Within the requested dimensions, plus fixed-size railing/stringer margins (≤ 1 m) for the bridge.
    assert.ok(size.x <= dx + 0.01 && size.y <= dy + 1 && size.z <= dz + 0.5, `${label}: bounded size ${size.toArray()}`);
    measured[label] = `${actual.meshes} meshes / ${actual.triangles} triangles`;
    scene.dispose();
  }
  assert.equal(measured['max bridge'], '17 meshes / 476 triangles');
  assert.equal(measured['max bell'], '11 meshes / 712 triangles');
  // Fixed part counts: budgets do not grow with dimensions.
  assert.equal(describeScene({ template: 'bridge', template_version: 1, dimensions_m: [0.1, 0.1, 0.1], detail: 'railings' }).meshCount, 17);
  // The local scripted bridge and authored bell use the same templates as live recipes.
  assert.equal(bridgeParts([3, 0.22, 3], 'railings').length, 17);
  assert.equal(bellParts(BELL_REFERENCE_DIMENSIONS).length, 11);
  assert.deepEqual(bellParts(BELL_REFERENCE_DIMENSIONS)[0], { shape: 'block', tint: 'sandstone', at: [0, 0.11, 0], size: [0.92, 0.22, 0.91] });
});

test('pending not playable', () => {
  const cache = new SceneCache(sharedMaterials());
  const prepared = cache.prepare('scene_bridge_1', record, candidateEntity);
  assert.equal(prepared.status, 'prepared');
  if (prepared.status !== 'prepared') return;
  const group = prepared.geometry.group;
  assert.equal(group.visible, false, 'awaiting_client content is hidden');
  // Never a pick target, pending or active: navigation comes only from the server snapshot.
  const ray = new Raycaster(new Vector3(14.5, 10, 12.5), new Vector3(0, -1, 0));
  group.updateMatrixWorld(true);
  assert.deepEqual(ray.intersectObject(group, true), []);
  group.traverse(object => { if (object instanceof Mesh) assert.equal(object.raycast.length, 0); });
  cache.setStatus('scene_bridge_1', 'active');
  assert.equal(group.visible, true, 'server-active content is shown');
  cache.setStatus('scene_bridge_1', 'superseded');
  assert.equal(group.visible, false);
});

test('prepare once and dispose', () => {
  const materials = sharedMaterials();
  const disposedMaterials: string[] = [];
  for (const [tint, material] of Object.entries(materials)) material.addEventListener('dispose', () => disposedMaterials.push(tint));
  const cache = new SceneCache(materials);
  const first = cache.prepare('scene_bridge_1', record, candidateEntity);
  const again = cache.prepare('scene_bridge_1', structuredClone(record), candidateEntity);
  assert.equal(again, first);
  assert.equal(cache.allocations, 1);
  assert.equal(first.status, 'prepared');
  if (first.status !== 'prepared') return;
  const owned = first.geometry.ownedGeometries;
  assert.equal(owned.length, 1); // one block geometry shared by the bridge's 17 meshes
  let disposedGeometries = 0;
  for (const geometry of owned) geometry.addEventListener('dispose', () => disposedGeometries++);

  const bell = bellRecord([1, 2, 1]);
  cache.prepare('scene_bell_2', withRecipe(r => {
    r.scene_id = 'scene_bell_2'; r.entity_id = 'bell_2';
    r.spec = { template: 'bell', template_version: 1, dimensions_m: [1, 2, 1], detail: 'none' };
  }), bell.entity);
  assert.equal(cache.allocations, 2);

  // Superseded/failed scene leaves the current list: its owned geometry is released, shared art is not.
  cache.retain(['scene_bell_2']);
  assert.equal(disposedGeometries, 1);
  assert.equal(first.geometry.disposed, true);
  assert.equal(first.geometry.group.children.length, 0);
  assert.deepEqual(disposedMaterials, []);
  assert.equal(cache.get('scene_bridge_1'), undefined);
  first.geometry.dispose(); // idempotent
  assert.equal(disposedGeometries, 1);
  cache.clear();
  assert.deepEqual(disposedMaterials, []);
  assert.equal(cache.get('scene_bell_2'), undefined);
});
