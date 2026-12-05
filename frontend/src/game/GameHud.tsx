import { nearestUse } from './input';
import type { Action, EntityId, LocalState } from './local/types';
import type { GameView } from '../shared/liveSession';

const objectives: Record<LocalState['objective'], string> = {
  retrieve: 'Retrieve the royal seal',
  explore: 'Seal recovered — explore the ruins',
  cross: 'Reach the gold floor marker on the far landing',
  complete: 'Far landing reached',
};

/** `onReset`/`onRehearse` exist only for the labelled local simulator; a live session can't be reset
 * from the game and has no scripted continuation. */
export function GameHud({ state, onUse, onCancel, onReset, onRehearse, interactionEnabled = true }: {
  state: GameView;
  interactionEnabled?: boolean;
  onUse: (id: EntityId, action: Action) => void;
  onCancel: () => void;
  onReset?: () => void;
  onRehearse?: () => void;
}) {
  const nearby = interactionEnabled ? nearestUse(state) : null;
  const labels = {
    dragon_1: 'Inspect dragon',
    bell_1: 'Ring bell',
    gate_1: state.gateOpen ? 'Close gate' : 'Open gate',
    seal_1: 'Pick up seal',
  };

  return <>
    <div className="ruin-objective">
      <h2 id="local-world-title">{state.objectiveText ?? objectives[state.objective]}</h2>
      <span className={state.sealOwned ? 'seal-owned' : undefined}>Royal seal <strong>{state.player.inventory.includes('seal_1') ? '1' : '0'} / 1</strong></span>
    </div>
    <div className="world-footer ruin-hud">
      <div className="ruin-feedback">
        <p role="status">{state.notice ?? state.events.at(-1)?.text ?? 'Explore the courtyard and upper ruins.'}</p>
        <div className="local-actions" role="group" aria-label="World actions">
          {onRehearse && state.sealOwned && <>
            <strong>SCRIPTED CONTINUATION</strong>
            {state.bridge === 'absent' && interactionEnabled && <button onClick={onRehearse}>Preview scripted bridge</button>}
          </>}
          {nearby && <button className="ruin-use" onClick={() => onUse(nearby.entityId, nearby.action)}>
            <kbd aria-hidden="true">E</kbd> {labels[nearby.entityId]}
          </button>}
          {state.motion.path.length > 0 && <button onClick={onCancel}>
            {state.motion.pendingUse ? 'Cancel approach' : 'Cancel walk'}
          </button>}
        </div>
      </div>
      <div className="ruin-help">
        <p id="local-controls">WASD / arrows · Click to walk · E to use · Esc to cancel</p>
        {onReset && <button onClick={onReset}>Reset scenario</button>}
      </div>
    </div>
  </>;
}
