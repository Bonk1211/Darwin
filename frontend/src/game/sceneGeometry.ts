/**
 * Trusted Three.js construction for validated scene recipes, plus a prepare-once cache.
 *
 * `createSceneGeometry` allocates only after `sceneRecipes.ts` validated the data and checked the
 * budget. Each scene owns fresh instances of the authored geometry factories (fixed subdivisions)
 * so it can release them when superseded or failed; materials are the shared authored palette and
 * are never disposed here. Meshes are never raycast targets, and pending content stays hidden.
 */
import { Group, Mesh, type BufferGeometry, type Material, type Object3D } from 'three';
import type { SceneClientErrorCode, SceneRecipe, SceneRecord } from '../../../contracts/types.ts';
import { geometryFactory } from './sceneArtResources.ts';
import {
  prepareSceneDescription, sceneErrorCode, SceneRecipeError, sceneVisible, TEMPLATE_TINTS,
  type SceneDescription, type ScenePlacement, type TemplateShape, type TemplateTint,
} from './sceneRecipes.ts';

export type TemplateMaterials = Readonly<Record<TemplateTint, Material>>;

export interface SceneGeometry {
  readonly group: Group;
  /** Geometries created for this scene only (released by dispose). */
  readonly ownedGeometries: readonly BufferGeometry[];
  readonly meshCount: number;
  readonly triangleCount: number;
  readonly disposed: boolean;
  dispose(): void;
}

const noRaycast = () => {};

/** Pick the shared authored materials a template may use (e.g. from SceneArt's `art.material`). */
export function templateMaterials(materials: Readonly<Record<TemplateTint, Material>>): TemplateMaterials {
  return Object.fromEntries(TEMPLATE_TINTS.map(tint => [tint, materials[tint]])) as TemplateMaterials;
}

/** Triangles actually held by the meshes under `root` (indexed or not). */
export function countTriangles(root: Object3D): { meshes: number; triangles: number } {
  let meshes = 0;
  let triangles = 0;
  root.traverse(object => {
    if (!(object instanceof Mesh)) return;
    const geometry = object.geometry as BufferGeometry;
    meshes++;
    triangles += (geometry.index ? geometry.index.count : geometry.getAttribute('position').count) / 3;
  });
  return { meshes, triangles };
}

/** Build the trusted group for an already validated recipe/description at its entity placement. */
export function createSceneGeometry(recipe: SceneRecipe, description: SceneDescription, placement: ScenePlacement,
  materials: TemplateMaterials): SceneGeometry {
  const group = new Group();
  group.name = `generated:${recipe.scene_id}`;
  group.position.set(...placement.position);
  group.rotation.set(0, placement.yaw, 0);
  group.userData = { sceneId: recipe.scene_id, entityId: recipe.entity_id, template: recipe.spec.template };
  const geometries = new Map<TemplateShape, BufferGeometry>();
  for (const part of description.parts) {
    let geometry = geometries.get(part.shape);
    if (!geometry) {
      geometry = geometryFactory[part.shape]();
      geometries.set(part.shape, geometry);
    }
    const mesh = new Mesh(geometry, materials[part.tint]);
    mesh.position.set(...part.at);
    mesh.scale.set(...part.size);
    if (part.turn) mesh.rotation.set(...part.turn);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    mesh.raycast = noRaycast;
    group.add(mesh);
  }
  const ownedGeometries = [...geometries.values()];
  let disposed = false;
  return {
    group,
    ownedGeometries,
    meshCount: description.meshCount,
    triangleCount: description.triangleCount,
    get disposed() { return disposed; },
    dispose() {
      if (disposed) return;
      disposed = true;
      group.removeFromParent();
      group.clear();
      for (const geometry of ownedGeometries) geometry.dispose();
    },
  };
}

export type PreparedScene =
  | { readonly status: 'prepared'; readonly sceneId: string; readonly record: SceneRecord; readonly geometry: SceneGeometry }
  | { readonly status: 'failed'; readonly sceneId: string; readonly code: SceneClientErrorCode };

/**
 * One preparation per scene ID. Validation runs before allocation; a repeated `prepare` for the same
 * scene returns the existing result (no duplicate geometry); `retain` releases superseded/failed
 * scenes' owned geometry and leaves the shared materials alone.
 */
export class SceneCache {
  private readonly entries = new Map<string, PreparedScene>();
  /** Number of groups ever allocated (test/diagnostic counter). */
  allocations = 0;

  private readonly materials: TemplateMaterials;

  constructor(materials: TemplateMaterials) {
    this.materials = materials;
  }

  get(sceneId: string): PreparedScene | undefined {
    return this.entries.get(sceneId);
  }

  prepare(sceneId: string, record: unknown, entity: unknown): PreparedScene {
    const existing = this.entries.get(sceneId);
    if (existing) return existing;
    let prepared: PreparedScene;
    try {
      const { record: valid, placement, description } = prepareSceneDescription(record, entity);
      if (valid.recipe.scene_id !== sceneId) throw new SceneRecipeError('INVALID_RECIPE', 'Scene record does not match the requested scene.');
      this.allocations++;
      const geometry = createSceneGeometry(valid.recipe, description, placement, this.materials);
      geometry.group.visible = sceneVisible(valid.status);
      prepared = { status: 'prepared', sceneId, record: valid, geometry };
    } catch (error) {
      prepared = { status: 'failed', sceneId, code: sceneErrorCode(error) };
    }
    this.entries.set(sceneId, prepared);
    return prepared;
  }

  /** Server status changes never rebuild geometry: only visibility follows the record. */
  setStatus(sceneId: string, status: SceneRecord['status']): void {
    const entry = this.entries.get(sceneId);
    if (entry?.status === 'prepared') entry.geometry.group.visible = sceneVisible(status);
  }

  dispose(sceneId: string): void {
    const entry = this.entries.get(sceneId);
    if (entry?.status === 'prepared') entry.geometry.dispose();
    this.entries.delete(sceneId);
  }

  /** Keep only these scenes (current awaiting/active); dispose everything else. */
  retain(sceneIds: Iterable<string>): void {
    const keep = new Set(sceneIds);
    for (const sceneId of [...this.entries.keys()]) if (!keep.has(sceneId)) this.dispose(sceneId);
  }

  clear(): void {
    this.retain([]);
  }
}
