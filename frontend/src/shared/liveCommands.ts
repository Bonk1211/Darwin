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
