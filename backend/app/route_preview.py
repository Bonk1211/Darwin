"""Read-only forecast of a selected proposal from its recorded planning checkpoint."""
from __future__ import annotations

from collections import deque

from app import rules
from app.darwin import _opens
from app.contracts import CandidatePlan, InteractCommand, InteractPayload, MoveToCommand, MoveToPayload, Vec3
from app.state import WorldState


def proposal_route(state: WorldState, candidate: CandidatePlan) -> list[Vec3]:
    """Return one rules-checked walk, or [] if the proposal cannot supply one.

    A candidate declares mechanics and goals rather than a unique trajectory.
    Use its barrier-opening interactions first, then fulfill the objective. Every
    waypoint comes from a movement command on a private simulation of activation.
    """
    activated = rules.activate_continuation(state, candidate, state.simulated_at)
    if not activated.accepted:
        return []
    world = activated.state
    objective = candidate.objective

    def perform(world, points, payload: InteractPayload | MoveToPayload):
        # Command and settle return private copies. Competing routes share no mutable state.
        seq = world.last_input_seq + 1
        cmd_id = f'preview_{seq}'
        command = (InteractCommand(type='interact', command_id=cmd_id, input_seq=seq, payload=payload)
                   if isinstance(payload, InteractPayload)
                   else MoveToCommand(type='move_to', command_id=cmd_id, input_seq=seq, payload=payload))
        result = rules.apply_command(world, command, world.simulated_at)
        if not result.accepted:
            return None
        motion = result.state.movement
        if motion is not None:
            if motion.mode != 'route' or motion.command_id != cmd_id:
                return None
            result = rules.advance(result.state, motion.arrives_at)
            if result.arrival_rejections:
                return None
            points = points.copy()
            for point in motion.path:
                if point != points[-1]:
                    points.append(point)
        return result.state, points

    present = [interaction for e in world.entities if e.status not in ('pending', 'carried')
               for interaction in e.interactions]
    declared = [*candidate.interactions, *(i for e in candidate.entities for i in e.interactions)]
    steps = {}
    for i in declared:
        # An already open gate should only be toggled if activation is itself a goal.
        # Prefer the chosen proposal's mechanism over other available world actions.
        if (i.type == 'ring' and not world.facts.get('dragon.distracted')) or (
            i.type == 'toggle' and any(b.kind == 'gate' and not b.open
                                       and b.entity_id == i.parameters.target_entity_id
                                       for b in world.navigation.barriers)
        ):
            steps[i.interaction_id] = i
    cells = []
    for pred in objective.all_of:
        params = pred.parameters
        if pred.type == 'at_cell':
            if params.entity_id == world.player_id:
                cells.append(params.cell)
        elif pred.type == 'interaction_activated' and params.interaction_id not in world.activated_interaction_ids:
            match = next((i for i in present if i.interaction_id == params.interaction_id), None)
            if match is None:
                return []
            steps[match.interaction_id] = match
        elif pred.type == 'owns_item' and params.owner_id == world.player_id and params.item_id not in world.inventory:
            match = next((i for i in [*declared, *present]
                          if i.type == 'pickup' and i.parameters.item_id == params.item_id), None)
            if match is None:
                return []
            steps[match.interaction_id] = match

    def use(world, points, interaction):
        payload = InteractPayload(entity_id=interaction.entity_id, interaction_id=interaction.interaction_id, approach=True)
        return perform(world, points, payload)

    # Try the proposal itself first. When its next step is blocked, test actual
    # world mechanisms admitted by the validator, using the fewest extra uses.
    queue = deque([(world, [world.player_position], list(steps.values()))])
    seen = set()
    while queue:
        world, points, pending = queue.popleft()
        while pending and objective.objective_id not in world.completed_objective_ids:
            for i, interaction in enumerate(pending):
                advanced = use(world, points, interaction)
                if advanced is not None:
                    world, points = advanced
                    pending = pending[:i] + pending[i + 1:]
                    break
            else:
                break
        if not pending:
            for x, z in cells:
                if objective.objective_id in world.completed_objective_ids:
                    break
                advanced = perform(world, points, MoveToPayload(destination=(x + .5, 0., z + .5)))
                if advanced is None:
                    break
                world, points = advanced
        if objective.objective_id in world.completed_objective_ids:
            return points

        entities = {e.entity_id: e for e in world.entities if e.status not in ('pending', 'carried')}
        for entity in entities.values():
            for interaction in entity.interactions:
                opens = _opens(interaction, entities, world.navigation, world.facts)
                if not opens:
                    continue
                advanced = use(world, points, interaction)
                if advanced is None:
                    continue
                after, path = advanced
                opened = frozenset(b.barrier_id for b in after.navigation.barriers if b.open)
                key = (opened, tuple(i.interaction_id for i in pending), after.player_position)
                if set(opens) <= opened and key not in seen and len(seen) < 16:
                    seen.add(key)
                    queue.append((after, path, pending))
    return []
