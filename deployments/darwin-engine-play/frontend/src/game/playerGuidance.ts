import type { Cell, Entity, Interaction, Region, Vec3, WorldSnapshot } from '../../../contracts/types';

export interface GuidanceTarget {
  id: string;
  position: Vec3;
  interaction?: Interaction;
}

export interface PlayerGuidance {
  text: string;
  target?: GuidanceTarget;
}

const usable = (entity: Entity) => entity.status === 'active' || entity.status === 'prepared';

function regionPoint(region: Region, x: number, z: number): Vec3 {
  return [x, region.height_at_z0 + region.grade_z * (z - region.z[0]), z];
}

function cellTarget(position: Vec3): GuidanceTarget {
  return { id: `cell:${Math.floor(position[0])},${Math.floor(position[2])}`, position };
}

function cellGuidance(world: WorldSnapshot, [cx, cz]: Cell): PlayerGuidance | undefined {
  const x = cx + .5, z = cz + .5;
  const region = world.navigation.regions.find(r => r.active && x >= r.x[0] && x < r.x[1] && z >= r.z[0] && z < r.z[1]);
  if (!region) return;
  const text = region.region_id === 'far_landing'
    ? 'Cross the bridge and stand on the gold marker on the far landing.'
    : `Walk to the gold marker in the ${region.region_id.replaceAll('_', ' ')}.`;
  return { text, target: cellTarget(regionPoint(region, x, z)) };
}

function entityTarget(entity: Entity, interaction: Interaction): GuidanceTarget {
  return { id: entity.entity_id, position: entity.position, interaction };
}

export function actionLabel(entity: Entity, interaction: Interaction, world: WorldSnapshot): string {
  if (interaction.type === 'release') return 'Use seal';
  if (interaction.type === 'inspect' && entity.template === 'dragon' && world.player.inventory.includes('seal_1') && !world.facts['dragon.freed']) return 'Inspect dragon with seal';
  if (interaction.type === 'ring' && entity.template === 'bell' && entity.entity_id !== 'bell_1') return 'Ring new bell';
  if (interaction.type === 'toggle' && entity.template === 'gate') return world.facts['gate.open'] ? 'Close gate' : 'Open gate';
  return `${interaction.type} ${entity.template}`;
}

function guardCanReact(world: WorldSnapshot): boolean {
  return !!world.facts['dragon.alive'] && !!world.facts['dragon.can_hear'] && !world.facts['dragon.distracted']
    && !world.player.inventory.includes('seal_1') && !world.evidence.some(e => e.kind === 'stated' && !e.superseded);
}

export function guardedStairsApproach(world: WorldSnapshot, alreadyAlerted: boolean): Vec3 | undefined {
  if (alreadyAlerted || world.facts['dragon.alert'] || !guardCanReact(world)
    || !['courtyard', 'main_stairs'].includes(world.player.region_id)) return;
  const stairs = world.navigation.regions.find(r => r.active && r.region_id === 'main_stairs');
  if (stairs) return regionPoint(stairs, (stairs.x[0] + stairs.x[1]) / 2, stairs.z[1] - 1.5);
}

function retrievalGuidance(world: WorldSnapshot, itemId: string): PlayerGuidance | undefined {
  const item = world.entities.find(entity => usable(entity) && entity.interactions.some(i => i.type === 'pickup' && i.parameters.item_id === itemId));
  const pickup = item?.interactions.find(i => i.type === 'pickup' && i.parameters.item_id === itemId);
  if (!item || !pickup) return;
  if (itemId === 'seal_1' && ['courtyard', 'main_stairs'].includes(world.player.region_id) && !world.facts['dragon.distracted']) {
    if (!world.facts['gate.open']) {
      const gate = world.entities.find(e => usable(e) && e.template === 'gate');
      const toggle = gate?.interactions.find(i => i.type === 'toggle');
      if (gate && toggle) return { text: 'Open the marked side gate to reach the royal seal.', target: entityTarget(gate, toggle) };
    } else {
      const ramp = world.navigation.regions.find(r => r.active && r.region_id === 'side_ramp');
      if (ramp) return {
        text: 'Walk through the open gate onto the marked side passage.',
        target: cellTarget(regionPoint(ramp, (ramp.x[0] + ramp.x[1]) / 2, ramp.z[0] + .5)),
      };
    }
  }
  const text = itemId !== 'seal_1' ? `Pick up the marked ${item.template}.` : world.facts['dragon.distracted']
    ? 'The dragon is looking away. Take the marked seal on the upper terrace.'
    : 'Follow the side passage up to the terrace and take the marked seal.';
  return { text, target: entityTarget(item, pickup) };
}

/** Resolve the next unsatisfied, playable step in the committed objective. */
export function playerGuidance(world: WorldSnapshot, alreadyAlerted: boolean): PlayerGuidance {
  const planning = world.generation_summaries.some(g => ['planning', 'selecting', 'awaiting_client'].includes(g.status));
  const hasSeal = world.player.inventory.includes('seal_1');
  if (world.facts['dragon.freed'] && !world.active_objective) return { text: 'The binding is broken. The dragon is free and the stairs are open.' };
  if (planning && (world.facts['dragon.alert'] || alreadyAlerted) && guardCanReact(world)) {
    return { text: 'The dragon spotted you. Darwin is preparing your next move.' };
  }
  const stairs = guardedStairsApproach(world, alreadyAlerted);
  const destination = world.movement?.mode === 'route' && !world.movement.pending_interaction ? world.movement.path.at(-1) : undefined;
  if (stairs && destination && Math.hypot(destination[0] - stairs[0], destination[2] - stairs[2]) < .5) {
    return { text: 'You are heading up the main stairs. The dragon guards the top.', target: cellTarget(stairs) };
  }
  const goal = world.active_objective;
  if (!goal) {
    if (planning) return { text: hasSeal ? 'Seal secured. Darwin is preparing your next objective.' : 'Darwin is preparing your next objective.' };
    if (!hasSeal && (world.facts['dragon.distracted'] || alreadyAlerted)) {
      const next = retrievalGuidance(world, 'seal_1');
      if (next) return next;
    }
    return { text: hasSeal ? 'Seal secured. You can keep exploring the ruins.' : 'Click the ground to explore the ruins.' };
  }
  for (const p of goal.all_of) {
    if (p.type !== 'interaction_activated' || world.activated_interaction_ids?.includes(p.parameters.interaction_id)) continue;
    const entity = world.entities.find(e => usable(e) && e.interactions.some(i => i.interaction_id === p.parameters.interaction_id));
    const interaction = entity?.interactions.find(i => i.interaction_id === p.parameters.interaction_id);
    if (!entity || !interaction) continue;
    if (interaction.type === 'release') return { text: 'The seal fits the glowing shackle. Use it to free the dragon.', target: entityTarget(entity, interaction) };
    const text = interaction.type === 'ring' ? (entity.entity_id === 'bell_1'
      ? 'Ring the marked courtyard bell to draw the dragon away.' : 'A new bell appeared. Ring the marked bell to draw the dragon away.')
      : `${actionLabel(entity, interaction, world)} at the gold marker.`;
    return { text, target: entityTarget(entity, interaction) };
  }
  for (const p of goal.all_of) {
    if (p.type === 'owns_item' && p.parameters.owner_id === world.player.entity_id && !world.player.inventory.includes(p.parameters.item_id)) {
      const next = retrievalGuidance(world, p.parameters.item_id);
      if (next) {
        if (p.parameters.item_id === 'seal_1' && stairs) next.text += ' Or approach the guarded stairs.';
        return next;
      }
    }
    if (p.type === 'at_cell' && p.parameters.entity_id === world.player.entity_id
      && !world.player.cell.every((v, i) => v === p.parameters.cell[i])) {
      const next = cellGuidance(world, p.parameters.cell);
      if (next) return next;
    }
  }
  return { text: planning ? 'Darwin is preparing your next objective.' : 'Explore the ruins while your objective updates.' };
}
