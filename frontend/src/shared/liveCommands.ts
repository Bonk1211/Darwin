import type { InputCommand, SceneClientResult, SceneErrorCode } from '../../../contracts/types.ts';

export type InputIntent = InputCommand extends infer T ? T extends InputCommand ? Pick<T, 'type' | 'payload'> : never : never;
export function createInputSequencer() {
  let sequence = 0;
  return (intent: InputIntent, serverSequence: number, commandId: string = crypto.randomUUID()): InputCommand => {
    sequence = Math.max(sequence, serverSequence) + 1;
    if (!Number.isSafeInteger(sequence)) throw new Error('Input sequence exhausted. Start a new session.');
    return { ...intent, command_id: commandId, input_seq: sequence } as InputCommand;
  };
}

// Input numbers are allocated at dispatch. A later POST must never overtake an
// earlier one, including while the transport is retrying that same command ID.
export function createInputQueue() {
  let running = false;
  type Job = { intent: InputIntent; run: () => Promise<void>; skip: () => void };
  const pending: Job[] = [];
  async function drain() {
    if (running) return;
    running = true;
    try {
      while (pending.length) await pending.shift()!.run();
    } finally { running = false; }
  }
  return function enqueue<T>(intent: InputIntent, dispatch: () => Promise<T>): Promise<T | null> {
    return new Promise((resolve, reject) => {
      // Only the newest unsent keyboard direction matters. A stop or interaction
      // also supersedes it, but explicit actions retain their relative order.
      if (pending.at(-1)?.intent.type === 'move_input') pending.pop()!.skip();
      pending.push({ intent, skip: () => resolve(null), run: async () => {
        try { resolve(await dispatch()); } catch (cause) { reject(cause); }
      } });
      void drain();
    });
  };
}

type StorageLike = Pick<Storage, 'getItem' | 'setItem'>;
export function sceneResultCommand(storage: StorageLike, sessionId: string, sceneId: string, generationId: string,
  status: 'ready' | 'failed', errorCode: SceneErrorCode | null, newId: () => string = () => crypto.randomUUID()): SceneClientResult {
  const key = `darwin.scene-result.${sessionId}.${sceneId}`;
  const previous = storage.getItem(key);
  if (previous) {
    try {
      const saved = JSON.parse(previous) as SceneClientResult;
      if (saved.generation_id === generationId && typeof saved.command_id === 'string' && typeof saved.client_id === 'string'
        && (saved.status === 'ready' && saved.error_code === null || saved.status === 'failed' && typeof saved.error_code === 'string')) return saved;
    } catch { /* Replace only malformed optional local metadata. */ }
  }
  const clientKey = 'darwin.renderer-client';
  const clientId = storage.getItem(clientKey) ?? newId();
  storage.setItem(clientKey, clientId);
  const result: SceneClientResult = { command_id: newId(), client_id: clientId, generation_id: generationId, status, error_code: errorCode };
  storage.setItem(key, JSON.stringify(result));
  return result;
}
