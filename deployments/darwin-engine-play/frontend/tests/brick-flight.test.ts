import test from 'node:test';
import assert from 'node:assert/strict';
import { BoxGeometry, Group, Mesh, MeshStandardMaterial } from 'three';
import { createBrickFlight } from '../src/game/brickFlight.ts';
import { createSceneGeometry, disposeSceneGeometry } from '../src/game/sceneRecipes.ts';

function bridge() {
  return createSceneGeometry({ scene_id: 'scene_1', generation_id: 'gen_1', candidate_id: 'candidate_1',
    branch_id: 'branch_1', source_revision: 2, entity_id: 'bridge_1',
    spec: { template: 'bridge', template_version: 1, dimensions_m: [3, .4, 3], detail: 'railings' } });
}

function transforms(root: Group) {
  const result: number[][] = [];
  root.traverse(object => {
    if (object instanceof Mesh) result.push([...object.position.toArray(), ...object.quaternion.toArray(), ...object.scale.toArray()]);
  });
  return result;
}

test('pending bridge pieces fly without changing resources and settle back exactly on activation', t => {
  const root = bridge();
  t.after(() => disposeSceneGeometry(root));
  const home = transforms(root);
  const resources = root.children.map(mesh => [(mesh as Mesh).geometry, (mesh as Mesh).material]);
  const flight = createBrickFlight(root, false);
  for (let frame = 0; frame < 120; frame++) flight.update(1 / 60, false, false);
  assert.notDeepEqual(transforms(root), home);
  assert.ok(transforms(root).flat().every(Number.isFinite));
  assert.deepEqual(root.children.map(mesh => [(mesh as Mesh).geometry, (mesh as Mesh).material]), resources);
  for (let frame = 0; frame < 240; frame++) flight.update(1 / 60, true, false);
  assert.deepEqual(transforms(root), home);
  flight.update(1, true, false);
  assert.deepEqual(transforms(root), home);
});

test('paused frames preserve both the pose and the elapsed flight time', t => {
  const first = bridge(), second = bridge();
  t.after(() => { disposeSceneGeometry(first); disposeSceneGeometry(second); });
  const paused = createBrickFlight(first, false), uninterrupted = createBrickFlight(second, false);
  paused.update(.05, false, false);
  uninterrupted.update(.05, false, false);
  const before = transforms(first);
  paused.update(60, false, false, true);
  assert.deepEqual(transforms(first), before);
  paused.update(.05, false, false);
  uninterrupted.update(.05, false, false);
  assert.deepEqual(transforms(first), transforms(second));
});

test('reduced motion hides pending construction and displays the exact finished scene on activation', t => {
  const root = bridge();
  t.after(() => disposeSceneGeometry(root));
  const home = transforms(root);
  const flight = createBrickFlight(root, false);
  flight.update(.05, false, false);
  flight.update(.05, false, true);
  assert.equal(root.visible, false);
  assert.deepEqual(transforms(root), home);
  flight.update(.05, true, true);
  assert.equal(root.visible, true);
  assert.deepEqual(transforms(root), home);
  flight.update(.05, true, false);
  assert.deepEqual(transforms(root), home);
});

test('restored active scenes stay settled unless a replay is explicitly requested', t => {
  const root = bridge();
  t.after(() => disposeSceneGeometry(root));
  const home = transforms(root);
  const restored = createBrickFlight(root, true);
  restored.update(.05, true, false);
  assert.deepEqual(transforms(root), home);
  const replay = createBrickFlight(root, true, true);
  replay.update(.05, true, false);
  assert.notDeepEqual(transforms(root).slice(1), home.slice(1));
  for (let frame = 0; frame < 300; frame++) replay.update(1 / 60, true, false);
  assert.deepEqual(transforms(root), home);
});

test('cancelling restores nested, rotated and scaled pieces without disposing shared art', t => {
  const root = new Group(), nested = new Group();
  root.position.set(8, 2, 11); root.rotation.y = .7;
  nested.position.set(1, .5, -2); nested.rotation.z = .2;
  const geometry = new BoxGeometry(), material = new MeshStandardMaterial();
  t.after(() => { geometry.dispose(); material.dispose(); });
  const first = new Mesh(geometry, material), second = new Mesh(geometry, material);
  first.position.set(2, 1, 3); first.rotation.set(.2, .4, .1); first.scale.set(3, .2, 2);
  second.position.set(-1, .5, .2); second.scale.set(.2, 1, .4);
  root.add(first, nested); nested.add(second);
  const home = transforms(root);
  let disposed = false;
  geometry.addEventListener('dispose', () => { disposed = true; });
  material.addEventListener('dispose', () => { disposed = true; });
  const flight = createBrickFlight(root, false);
  flight.update(.05, false, false);
  assert.notDeepEqual(transforms(root), home);
  assert.ok(transforms(root).flat().every(Number.isFinite));
  flight.restore();
  assert.deepEqual(transforms(root), home);
  assert.equal(disposed, false);
});
