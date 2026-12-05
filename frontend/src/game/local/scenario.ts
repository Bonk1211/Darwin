import type { Action, Cell, EntityId, LocalState, Vec3 } from './types.ts';

export interface GroundBounds {
  readonly x: Readonly<Cell>;
  readonly z: Readonly<Cell>;
}

export interface Region extends GroundBounds {
  readonly id: string;
  readonly heightAtZ0: number;
  readonly gradeZ: number;
  readonly requiresBridge: boolean;
}

export interface SolidFootprint extends GroundBounds {
  readonly id: EntityId;
}

export interface ScenarioEntity {
  readonly id: EntityId;
  readonly position: Readonly<Vec3>;
  readonly actions: readonly Action[];
}

export interface Scenario {
  readonly id: LocalState['scenarioId'];
  readonly regions: readonly Region[];
  readonly solidFootprints: readonly SolidFootprint[];
  readonly entities: readonly ScenarioEntity[];
  readonly spawn: Readonly<Vec3>;
  readonly rules: {
    readonly playerId: 'player_1';
    readonly gateEdge: { readonly x: Readonly<Cell>; readonly z: number };
    readonly guardEdge: { readonly x: Readonly<Cell>; readonly z: number };
    readonly bridgePreparationTicks: number;
    readonly arrivalCell: Readonly<Cell>;
    readonly playerSpeed: number;
    readonly playerRadius: number;
    readonly stepSeconds: number;
    readonly maxFrameTicks: number;
    readonly maxGrade: number;
    readonly maxSweepStep: number;
    readonly interactionDistance: number;
    readonly interactionHeightDelta: number;
    readonly alertDistance: number;
    readonly retreatDistance: number;
    readonly canHear: boolean;
    readonly stairRisers: number;
    readonly maxEvents: number;
    readonly maxReceipts: number;
  };
  readonly palette: Readonly<Record<'stone' | 'lightStone' | 'moss' | 'water' | 'bronze' | 'seal' | 'dragon' | 'bridge' | 'foliage' | 'cloak' | 'warmLight', string>>;
}

const allowedActions: Record<EntityId, readonly Action[]> = {
  dragon_1: ['inspect'],
  bell_1: ['inspect', 'ring'],
  gate_1: ['inspect', 'toggle'],
  seal_1: ['inspect', 'pickup'],
};

export const SCENARIO: Scenario = {
  id: 'ruin_v1',
  regions: [
    { id: 'courtyard', x: [0, 9], z: [0, 6], heightAtZ0: 0, gradeZ: 0, requiresBridge: false },
    { id: 'main_stairs', x: [5, 8], z: [6, 10], heightAtZ0: 0, gradeZ: 0.5, requiresBridge: false },
    { id: 'side_ramp', x: [0, 3], z: [6, 10], heightAtZ0: 0, gradeZ: 0.5, requiresBridge: false },
    { id: 'side_landing', x: [0, 4], z: [10, 13], heightAtZ0: 2, gradeZ: 0, requiresBridge: false },
    { id: 'seal_terrace', x: [4, 13], z: [10, 15], heightAtZ0: 2, gradeZ: 0, requiresBridge: false },
    { id: 'bridge_1', x: [13, 16], z: [11, 14], heightAtZ0: 2, gradeZ: 0, requiresBridge: true },
    { id: 'far_landing', x: [16, 20], z: [10, 15], heightAtZ0: 2, gradeZ: 0, requiresBridge: false },
  ],
  solidFootprints: [
    { id: 'bell_1', x: [7, 8], z: [4, 5] },
    { id: 'seal_1', x: [10, 11], z: [12, 13] },
    { id: 'dragon_1', x: [8, 10], z: [10, 12] },
  ],
  entities: [
    { id: 'dragon_1', position: [9, 2, 11], actions: allowedActions.dragon_1 },
    { id: 'bell_1', position: [7.5, 0, 4.5], actions: allowedActions.bell_1 },
    { id: 'gate_1', position: [1.5, 0, 5.5], actions: allowedActions.gate_1 },
    { id: 'seal_1', position: [10.5, 2, 12.5], actions: allowedActions.seal_1 },
  ],
  spawn: [4.5, 0, 2.5],
  rules: {
    playerId: 'player_1',
    gateEdge: { x: [0, 3], z: 6 },
    guardEdge: { x: [5, 8], z: 10 },
    arrivalCell: [18, 12],
    bridgePreparationTicks: 60,
    playerSpeed: 2.5,
    playerRadius: 0.22,
    stepSeconds: 1 / 60,
    maxFrameTicks: 6,
    maxGrade: 0.5,
    maxSweepStep: 0.05,
    interactionDistance: 1.25,
    interactionHeightDelta: 0.5,
    alertDistance: 2,
    retreatDistance: 3,
    canHear: true,
    stairRisers: 8,
    maxEvents: 200,
    maxReceipts: 256,
  },
  palette: {
    stone: '#9A9C83',
    lightStone: '#BCAD8D',
    moss: '#526B48',
    water: '#447774',
    bronze: '#a88043',
    seal: '#D9AF53',
    dragon: '#B86549',
    bridge: '#805e44',
    foliage: '#355B50',
    cloak: '#648EB5',
    warmLight: '#FFE1AA',
  },
};

function contains({ x, z }: GroundBounds, px: number, pz: number): boolean {
  return px >= x[0] && px < x[1] && pz >= z[0] && pz < z[1];
}

export function validateScenario(scenario: Scenario = SCENARIO): string[] {
  const errors: string[] = [];
  const { regions, solidFootprints, entities, spawn, rules } = scenario;
  const ids = new Set<string>([scenario.id, rules.playerId]);

  for (const { id } of [...regions, ...entities]) {
    if (!/^[a-z][a-z0-9_]*$/.test(id)) errors.push(`Invalid authored ID: ${id}`);
    if (ids.has(id)) errors.push(`Duplicate authored ID: ${id}`);
    ids.add(id);
  }

  for (const { id, x, z } of [...regions, ...solidFootprints]) {
    if (![...x, ...z].every(Number.isFinite) || x[0] >= x[1] || z[0] >= z[1]) {
      errors.push(`Invalid bounds: ${id}`);
    }
  }

  for (const [index, region] of regions.entries()) {
    const { id, x, z, heightAtZ0, gradeZ } = region;
    const endHeight = heightAtZ0 + gradeZ * (z[1] - z[0]);
    if (![heightAtZ0, gradeZ, endHeight].every(Number.isFinite)) errors.push(`Invalid height: ${id}`);
    for (const other of regions.slice(index + 1)) {
      if (x[0] < other.x[1] && other.x[0] < x[1] && z[0] < other.z[1] && other.z[0] < z[1]) {
        errors.push(`Region interiors overlap: ${id}, ${other.id}`);
      }
    }
  }

  const footprintIds = new Set<EntityId>();
  for (const { id } of solidFootprints) {
    if (footprintIds.has(id)) errors.push(`Duplicate footprint owner: ${id}`);
    if (!entities.some(entity => entity.id === id)) errors.push(`Unknown footprint owner: ${id}`);
    footprintIds.add(id);
  }

  function isSupported([x, y, z]: Readonly<Vec3>): boolean {
    return regions.some(region => !region.requiresBridge && contains(region, x, z)
      && Math.abs(y - (region.heightAtZ0 + region.gradeZ * (z - region.z[0]))) < 1e-9);
  }

  if (!isSupported(spawn)) errors.push('Spawn lacks initial surface support');
  const [spawnX, , spawnZ] = spawn;
  if (solidFootprints.some(({ x, z }) => Math.hypot(
    Math.max(x[0] - spawnX, 0, spawnX - x[1]),
    Math.max(z[0] - spawnZ, 0, spawnZ - z[1]),
  ) <= rules.playerRadius)) {
    errors.push('Spawn is obstructed by a solid footprint');
  }

  for (const { id, position, actions } of entities) {
    if (!isSupported(position)) errors.push(`Entity lacks initial surface support: ${id}`);
    if (solidFootprints.some(footprint => footprint.id !== id && contains(footprint, position[0], position[2]))) {
      errors.push(`Entity ${id} is obstructed by another footprint`);
    }
    for (const action of actions) {
      if (!Object.hasOwn(allowedActions, id) || !allowedActions[id].includes(action)) {
        errors.push(`Invalid action ${action} for entity ${id}`);
      }
    }
  }

  return errors;
}

export function initialState(runId: string): LocalState {
  if (runId.length === 0) throw new Error('Run ID must not be empty');

  return {
    version: 1,
    scenarioId: SCENARIO.id,
    runId,
    tick: 0,
    lastSequence: 0,
    revision: 0,
    player: { position: [...SCENARIO.spawn], inventory: [] },
    gateOpen: false,
    dragon: 'idle',
    sealOwned: false,
    sideEntered: false,
    objective: 'retrieve',
    motion: { direction: [0, 0], expiresAtTick: 0, path: [], pendingUse: null },
    bridge: 'absent',
    bridgeReadyTick: null,
    events: [],
    nextEventId: 0,
    receipts: [],
    notice: null,
  };
}
