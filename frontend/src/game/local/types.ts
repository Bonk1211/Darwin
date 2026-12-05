import type { Vec3 } from '../../../../contracts/types.ts';

export type { Cell, Vec3 } from '../../../../contracts/types.ts';

export type EntityId = 'dragon_1' | 'bell_1' | 'gate_1' | 'seal_1';
export type Action = 'inspect' | 'ring' | 'toggle' | 'pickup';
export type Intent =
  | { type: 'direction'; x: number; z: number }
  | { type: 'destination'; point: Vec3 }
  | { type: 'use'; entityId: EntityId; action: Action }
  | { type: 'cancel' }
  | { type: 'suspend-input' }
  | { type: 'rehearse-bridge' };

export interface LocalCommand {
  runId: string;
  id: string;
  sequence: number;
  intent: Intent;
}

export type RejectCode = 'INVALID' | 'WRONG_RUN' | 'STALE_INPUT' | 'ID_REUSED'
  | 'UNREACHABLE' | 'OUT_OF_REACH' | 'UNAVAILABLE' | 'GATE_OCCUPIED';

export interface Receipt {
  id: string;
  status: 'accepted' | 'duplicate' | 'rejected';
  code?: RejectCode;
}

export interface LocalEvent {
  id: number;
  tick: number;
  type: string;
  text: string;
}

export interface LocalState {
  version: 1;
  scenarioId: 'ruin_v1';
  runId: string;
  tick: number;
  lastSequence: number;
  revision: number;
  player: { position: Vec3; inventory: string[] };
  gateOpen: boolean;
  dragon: 'idle' | 'alert' | 'distracted';
  sealOwned: boolean;
  sideEntered: boolean;
  objective: 'retrieve' | 'explore' | 'cross' | 'complete';
  motion: {
    direction: [number, number];
    expiresAtTick: number;
    path: Vec3[];
    pendingUse: { entityId: EntityId; action: Action } | null;
  };
  bridge: 'absent' | 'preparing' | 'active';
  bridgeReadyTick: number | null;
  events: LocalEvent[];
  nextEventId: number;
  receipts: { command: LocalCommand; receipt: Receipt }[];
  notice: string | null;
}
