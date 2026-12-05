import { initialState, SCENARIO } from '../game/local/scenario.ts';
import { advance, applyCommand } from '../game/local/simulation.ts';
import type { Intent, LocalState, Receipt } from '../game/local/types.ts';

export interface LocalRuntime {
  getState(): LocalState;
  subscribe(listener: () => void): () => void;
  send(intent: Intent): Receipt;
  elapse(milliseconds: number): void;
  reset(runId: string): void;
  dispose(): void;
}

const stepMs = SCENARIO.rules.stepSeconds * 1000;
const { maxFrameTicks } = SCENARIO.rules;

export function createLocalRunId(): string {
  return Array.from(crypto.getRandomValues(new Uint32Array(4)), value =>
    value.toString(16).padStart(8, '0')).join('');
}

export function createLocalRuntime(runId: string, restored?: LocalState): LocalRuntime {
  let state = restored ?? initialState(runId);
  let elapsed = 0;
  let disposed = false;
  const listeners = new Set<() => void>();

  function update(next: LocalState) {
    if (next === state) return;
    state = next;
    for (const listener of listeners) listener();
  }

  return {
    getState: () => state,
    subscribe(listener) {
      if (!disposed) listeners.add(listener);
      return () => { listeners.delete(listener); };
    },
    send(intent) {
      if (disposed) return { id: '', status: 'rejected', code: 'UNAVAILABLE' };
      const sequence = state.lastSequence + 1;
      const id = `${state.runId}:${sequence}`;
      const result = applyCommand(state, { runId: state.runId, id, sequence, intent });
      update(result.state);
      return result.receipt;
    },
    elapse(milliseconds) {
      if (disposed || !Number.isFinite(milliseconds) || milliseconds <= 0) return;
      elapsed += milliseconds;
      const ticks = Math.min(maxFrameTicks, Math.floor(elapsed / stepMs));
      if (!ticks) return;
      elapsed = elapsed > maxFrameTicks * stepMs ? 0 : elapsed - ticks * stepMs;
      update(advance(state, ticks));
    },
    reset(nextRunId) {
      if (disposed || nextRunId === state.runId) return;
      const next = initialState(nextRunId);
      elapsed = 0;
      update(next);
    },
    dispose() {
      disposed = true;
      listeners.clear();
    },
  };
}
