"""Internal authoritative world state (never sent to clients directly).

WorldState is a strict, JSON round-trippable Pydantic model: persist it with
`state.model_dump_json()` and restore with `WorldState.model_validate_json(raw)`.
Pure module: no I/O.

Invariants maintained by the rules engine (rules.py):
* `player_position` is the authoritative position at `simulated_at`. While `movement` is set,
  it equals the movement's integrated position at `simulated_at`.
* `revision` increments only on committed world changes; motion alone never bumps it.
  `movement_seq` increments whenever the movement plan changes (start, redirect, stop, settle).
* `facts['gate.open']` equals the gate barrier's `open`; the guard barrier is open exactly when
  the dragon is distracted or freed; `facts['bridge.active']` equals activation of the reserved regions.
* `facts['player.region']` is the last committed region; it is updated by region-crossing commits.
"""
from __future__ import annotations

import math
from typing import Literal

from app.contracts import (
    CONTRACT_VERSION, Contract, Count, Entity, Evidence, Facts, GenerationSummary, Id, Movement,
    MusicReadyPayload, Navigation, Objective, Player, SceneSummary, UtcDatetime, Vec3, WorldSnapshot,
)
from app.navigation import region_at

STATE_VERSION = 1


class WorldState(Contract):
    state_version: Literal[1]
    scenario_id: Id
    session_id: Id
    branch_id: Id
    revision: Count
    movement_seq: Count
    last_input_seq: Count  # highest accepted input_seq; stale inputs are rejected
    simulated_at: UtcDatetime
    player_id: Id
    player_position: Vec3
    inventory: list[Id]
    movement: Movement | None
    entities: list[Entity]  # world entities; the player is not listed
    facts: Facts
    evidence: list[Evidence]
    navigation: Navigation
    active_objective: Objective | None
    active_generation_id: Id | None
    activated_interaction_ids: list[Id]  # committed interaction_activated predicates
    # Private bookkeeping (not in the snapshot):
    completed_objective_ids: list[Id]  # completed objectives can never be reissued
    recorded_milestone_ids: list[Id]  # one-shot milestones already recorded (dedupe key)


def to_snapshot(state: WorldState, *, last_event_id: int, scene_summaries: list[SceneSummary],
                generation_summaries: list[GenerationSummary], background_music: MusicReadyPayload | None = None) -> WorldSnapshot:
    """Public view of the state. `last_event_id` must be read in the same transaction as the state."""
    x, y, z = state.player_position
    region = region_at(x, z, state.navigation)
    if region is None:
        raise ValueError('Player position is not on an active navigation region.')
    return WorldSnapshot(
        contract_version=CONTRACT_VERSION,
        session_id=state.session_id,
        branch_id=state.branch_id,
        scenario_id=state.scenario_id,
        revision=state.revision,
        movement_seq=state.movement_seq,
        last_input_seq=state.last_input_seq,
        last_event_id=last_event_id,
        simulated_at=state.simulated_at,
        active_generation_id=state.active_generation_id,
        background_music=background_music,
        player=Player(entity_id=state.player_id, position=(x, y, z), cell=(math.floor(x), math.floor(z)),
                      region_id=region.region_id, inventory=list(state.inventory)),
        entities=[entity.model_copy(deep=True) for entity in state.entities],
        facts=dict(state.facts),
        evidence=[item.model_copy(deep=True) for item in state.evidence],
        activated_interaction_ids=list(state.activated_interaction_ids),
        active_objective=state.active_objective.model_copy(deep=True) if state.active_objective else None,
        scene_summaries=list(scene_summaries),
        generation_summaries=list(generation_summaries),
        navigation=state.navigation.model_copy(deep=True),
        movement=state.movement.model_copy(deep=True) if state.movement else None,
    )
