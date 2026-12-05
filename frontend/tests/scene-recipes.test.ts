import test from 'node:test';
import assert from 'node:assert/strict';
import { Box3, Mesh, PerspectiveCamera, Scene, type WebGLRenderer } from 'three';
import type { SceneRecipe } from '../../contracts/types.ts';
import { compileSceneGeometry, createSceneGeometry, disposeSceneGeometry, ScenePreparationError, sceneGeometryBudget, validateSceneRecipe } from '../src/game/sceneRecipes.ts';

const recipe: SceneRecipe = { scene_id: 'scene_1', generation_id: 'gen_1', candidate_id: 'candidate_1', branch_id: 'branch_1',
  source_revision: 2, entity_id: 'bridge_1', spec: { template: 'bridge', template_version: 1, dimensions_m: [3, .4, 3], detail: 'railings' } };

test('scene readiness rejects a failed native shader link under the live lighting configuration', () => {
  const group = createSceneGeometry(recipe), camera = new PerspectiveCamera(), target = new Scene();
  const material = (group.children[0] as Mesh).material;
  const program = {};
  const previous = () => {};
  const debug = { onShaderError: previous };
  const context = {
    LINK_STATUS: 35714,
    isContextLost: () => false,
    getProgramParameter(nativeProgram: unknown, parameter: number) {
      assert.equal(nativeProgram, program);
      assert.equal(parameter, context.LINK_STATUS);
      assert.notEqual(debug.onShaderError, previous);
      return false;
    },
  };
  const renderer = {
    debug, getContext: () => context,
    compile(staged: unknown, view: unknown, environment: unknown) {
      assert.equal(staged, group);
      assert.equal(view, camera);
      assert.equal(environment, target);
      assert.equal(group.parent, null);
      return new Set([material]);
    },
    properties: { get: (item: unknown) => { assert.equal(item, material); return { currentProgram: { program } }; } },
  };
  assert.throws(() => compileSceneGeometry(renderer as unknown as WebGLRenderer, group, camera, target),
    error => error instanceof ScenePreparationError && error.code === 'RENDER_FAILED');
  assert.equal(debug.onShaderError, previous);
  disposeSceneGeometry(group);
});

test('scene recipes accept exact v3 identity and reject code, URLs, unsupported templates and invalid dimensions', () => {
  assert.deepEqual(validateSceneRecipe(recipe), recipe);
  for (const changed of [
    { ...recipe, code: 'alert(1)' }, { ...recipe, scene_id: '../scene' }, { ...recipe, source_revision: -1 },
    { ...recipe, spec: { ...recipe.spec, template_version: 2 } }, { ...recipe, spec: { ...recipe.spec, template: 'script' } },
    { ...recipe, spec: { ...recipe.spec, template: 'bell' } }, { ...recipe, spec: { ...recipe.spec, url: 'https://example.com/model.glb' } },
    ...[NaN, Infinity, 0, .09, 12.01].map(size => ({ ...recipe, spec: { ...recipe.spec, dimensions_m: [size, 1, 1] } })),
  ]) assert.throws(() => validateSceneRecipe(changed));
});

test('fixed template geometry stays within mesh and triangle budgets at maximum dimensions', () => {
  for (const template of ['bridge', 'bell'] as const) {
    const group = createSceneGeometry({ ...recipe, spec: { template, template_version: 1, dimensions_m: [12, 12, 12], detail: template === 'bridge' ? 'railings' : 'none' } });
    const budget = sceneGeometryBudget(group);
    assert.deepEqual(budget, template === 'bridge' ? { meshes: 15, triangles: 180 } : { meshes: 5, triangles: 120 });
    assert.deepEqual(group.scale.toArray(), [1, 1, 1]);
    const bounds = new Box3().setFromObject(group);
    assert.ok([...bounds.min.toArray(), ...bounds.max.toArray()].every(Number.isFinite));
    assert.ok(bounds.max.x - bounds.min.x <= 12.00001);
    assert.ok(bounds.max.z - bounds.min.z <= 12.00001);
    disposeSceneGeometry(group);
  }
});

test('each generated scene disposes only its owned geometry and material resources', () => {
  const first = createSceneGeometry(recipe), second = createSceneGeometry({ ...recipe, scene_id: 'scene_2' });
  const disposed = new Set<unknown>();
  first.traverse(object => {
    if (object instanceof Mesh) {
      object.geometry.addEventListener('dispose', () => disposed.add(object.geometry));
      for (const material of Array.isArray(object.material) ? object.material : [object.material]) material.addEventListener('dispose', () => disposed.add(material));
    }
  });
  let secondDisposed = false;
  second.traverse(object => { if (object instanceof Mesh) object.geometry.addEventListener('dispose', () => { secondDisposed = true; }); });
  disposeSceneGeometry(first);
  assert.equal(disposed.size, 16);
  assert.equal(secondDisposed, false);
  disposeSceneGeometry(second);
});
