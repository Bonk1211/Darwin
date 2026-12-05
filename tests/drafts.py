"""Scripted Director drafts for engine tests (FAKE content: tests only, never shown as model output)."""
from app.director import DirectorDraft
from app.scenario import SCENARIO

SOCKET = SCENARIO.sockets[0]
PLAYER = 'player_1'
RING = {'interaction_id': 'ring_bell_1', 'entity_id': 'bell_1', 'type': 'ring', 'parameters': {'target_entity_id': 'dragon_1'}}
PICKUP = {'interaction_id': 'pickup_seal_1', 'entity_id': 'seal_1', 'type': 'pickup', 'parameters': {'item_id': 'seal_1'}}
RETRIEVE = {'objective_id': 'retrieve_seal', 'description': 'Retrieve the royal seal',
            'all_of': [{'type': 'owns_item', 'parameters': {'owner_id': PLAYER, 'item_id': 'seal_1'}}]}
FAR = {'type': 'at_cell', 'parameters': {'entity_id': PLAYER, 'cell': list(SOCKET.arrival_cell)}}
NO_PATCH = {'activate_region_ids': [], 'barrier_updates': []}


def pre(key, value):
    return {'fact_key': key, 'op': 'eq', 'value': value}


def bridge_far(*preconditions, dialogue=(), title='[test] Bridge the gap to the far landing'):
    return {'title': title, 'grounded_in_event_ids': [],
            'objective': {'objective_id': 'reach_far_landing', 'description': 'Reach the far landing', 'all_of': [FAR]},
            'mechanic_tags': ['bridge_crossing'], 'preconditions': [pre('bridge.active', False), *preconditions],
            'entities': [{'entity_id': SOCKET.entity_id, 'template': 'bridge', 'position': list(SOCKET.position), 'yaw': 0.0}],
            'interactions': [],
            'navigation_patch': {'activate_region_ids': list(SOCKET.activates_region_ids), 'barrier_updates': []},
            'asset_spec': {'kind': 'bridge', 'dimensions_m': [SOCKET.span_m, 0.4, SOCKET.deck_width_m], 'color_hex': '#8B643E',
                           'style': 'low_poly', 'detail': 'railings'},
            'dialogue': list(dialogue), 'intent_matches': []}


def bridge_to_seal():
    """Never eligible in ruin_v1: the seal is already reachable without a bridge (OBJECTIVE_NEW_PLAYABLE)."""
    draft = bridge_far(title='[test] Span the eastern gap to approach the seal')
    return {**draft, 'objective': RETRIEVE, 'mechanic_tags': ['bridge_crossing', 'item_retrieval'], 'interactions': [PICKUP]}


def prepared_bell():
    return {'title': '[test] Ring the old bell to lure the dragon', 'grounded_in_event_ids': [], 'objective': RETRIEVE,
            'mechanic_tags': ['sound_distraction', 'item_retrieval'],
            'preconditions': [pre('dragon.can_hear', True), pre('dragon.alive', True)],
            'entities': [], 'interactions': [RING, PICKUP], 'navigation_patch': NO_PATCH, 'asset_spec': None,
            'dialogue': [], 'intent_matches': []}


def built_bell(position=(2.5, 0.0, 2.5)):
    """A generated bell (1 build unit) that serves a sound distraction."""
    ring = {'interaction_id': 'ring_bell_2', 'entity_id': 'bell_2', 'type': 'ring', 'parameters': {'target_entity_id': 'dragon_1'}}
    return {'title': '[test] Hang a new bell by the gate', 'grounded_in_event_ids': [], 'objective': RETRIEVE,
            'mechanic_tags': ['sound_distraction', 'item_retrieval'],
            'preconditions': [pre('dragon.can_hear', True), pre('dragon.alive', True)],
            'entities': [{'entity_id': 'bell_2', 'template': 'bell', 'position': list(position), 'yaw': 0.0}],
            'interactions': [ring, PICKUP], 'navigation_patch': NO_PATCH,
            'asset_spec': {'kind': 'bell', 'dimensions_m': [1.0, 2.0, 1.0], 'color_hex': '#D9AF53', 'style': 'low_poly', 'detail': 'none'},
            'dialogue': [], 'intent_matches': []}


def draft(*candidates) -> DirectorDraft:
    return DirectorDraft.model_validate({'candidates': list(candidates)})
