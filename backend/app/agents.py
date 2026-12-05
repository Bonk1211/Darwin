"""Role-specific contracts and pure assembly into existing candidate drafts."""
from functools import lru_cache
from typing import Literal
from pydantic import Field, create_model, model_validator
from app.director import (DraftModel, DirectorDraft, CandidateDraft, ObjectiveDraft, PreconditionDraft,
    DirectorContext, InteractionDraft, EntityDraft, NavigationPatchDraft, SceneSpecDraft, DialogueDraft, SYSTEM_PROMPT,
    destination_objective_schema, bind_objective, mechanic_problems, _predicate_reasons)
from app.scenario import DRAGON_ID, INSPECT_WITH_SEAL, RELEASE_ID, SHACKLE_ID
from app.contracts import MechanicTag, IntentTag

Key = Literal['a','b']

class GeometryBrief(DraftModel):
    template: Literal['bridge','bell','shackle']
    socket_id: str | None
    entity_id: str

class NarrativeBrief(DraftModel):
    speaker_id: str
    purpose: str = Field(max_length=500)

class BeatBrief(DraftModel):
    key: Key
    title: str
    grounded_in_event_ids: list[int] = Field(max_length=32)
    objective: ObjectiveDraft
    preconditions: list[PreconditionDraft] = Field(max_length=10)
    intent_matches: list[IntentTag] = Field(max_length=3)
    narrative: NarrativeBrief | None


class ActionBrief(BeatBrief):
    action_ids: list[str] = Field(min_length=1, max_length=4)


class ActionBatch(DraftModel):
    candidates: list[ActionBrief] = Field(min_length=2, max_length=2)


@lru_cache(maxsize=64)
def action_batch_schema(action_ids: tuple[str, ...], destination_ids: tuple[str, ...]) -> type[ActionBatch]:
    """The provider can emit only the IDs available in this committed world."""
    action_id = Literal.__getitem__(action_ids)
    choice = create_model('DirectorActionBrief', __base__=ActionBrief,
                          objective=(destination_objective_schema(destination_ids), ...),
                          action_ids=(list[action_id], Field(min_length=1, max_length=4)))
    return create_model('DirectorActionBatch', __base__=ActionBatch,
                        candidates=(list[choice], Field(min_length=2, max_length=2)))


class CandidateBrief(BeatBrief):
    mechanic_tags: list[MechanicTag] = Field(min_length=1, max_length=4)
    interactions: list[InteractionDraft] = Field(max_length=10)
    geometry: GeometryBrief | None

class BriefBatch(DraftModel):
    candidates: list[CandidateBrief] = Field(min_length=2,max_length=2)

    @model_validator(mode='after')
    def distinct(self):
        if [c.key for c in self.candidates] != ['a','b']:
            raise ValueError('Return ordered candidate keys a,b.')
        if set(self.candidates[0].mechanic_tags)==set(self.candidates[1].mechanic_tags):
            raise ValueError('Two different mechanisms are required.')
        return self

class AvailableAction(DraftModel):
    mechanic: MechanicTag
    description: str
    interaction: InteractionDraft | None = None
    geometry: GeometryBrief | None = None


def available_actions(ctx: DirectorContext) -> dict[str, AvailableAction]:
    actions = {}
    can_distract = (ctx.facts.get('dragon.alive') is True and ctx.facts.get('dragon.can_hear') is True
                    and ctx.facts.get('dragon.distracted') is False)
    entities = {e.entity_id for e in ctx.entities}
    for entity in ctx.entities:
        if entity.status in ('pending', 'carried'):
            continue
        for item in entity.interactions:
            if item.type == 'ring' and can_distract:
                tag, effect = 'sound_distraction', 'Ring the bell to distract its target.'
            elif item.type == 'pickup' and item.parameters.item_id not in ctx.player.inventory:
                tag, effect = 'item_retrieval', 'Pick up the item.'
            elif item.type == 'toggle':
                gate = next((b for b in ctx.barriers if b.kind == 'gate' and b.entity_id == item.parameters.target_entity_id), None)
                if gate is None:
                    continue
                direction = 'Close' if gate.open else 'Open'
                tag, effect = 'switch_door', f'{direction} the gate from its current state.'
            else:
                continue
            actions[item.interaction_id] = AvailableAction(mechanic=tag, description=effect,
                                                           interaction=item.model_dump())
            if item.type == 'ring':
                # A generated bell reuses the supported ring effect with its own entity and interaction.
                n = 1
                while f'bell_{n}' in entities:
                    n += 1
                new_id = f'bell_{n}'
                interaction = item.model_dump()
                interaction.update(entity_id=new_id, interaction_id=f'ring_{new_id}')
                actions[f'place_{new_id}'] = AvailableAction(
                    mechanic=tag, description='Place and ring a new bell on active ground.',
                    interaction=interaction,
                    geometry=GeometryBrief(template='bell', socket_id=None, entity_id=new_id))
    if (INSPECT_WITH_SEAL in ctx.trigger.milestone_ids and ctx.facts.get('seal.owner') == ctx.player.entity_id
            and ctx.facts.get('dragon.alive') and not ctx.facts.get('dragon.freed') and SHACKLE_ID not in entities):
        actions[RELEASE_ID] = AvailableAction(
            mechanic='guardian_rescue', description='Unlock the guardian shackle with the carried royal seal.',
            interaction={'type': 'release', 'entity_id': SHACKLE_ID, 'interaction_id': RELEASE_ID,
                         'parameters': {'target_entity_id': DRAGON_ID}},
            geometry=GeometryBrief(template='shackle', entity_id=SHACKLE_ID, socket_id=None))
    for socket in ctx.sockets:
        if (socket.kind != 'bridge' or ctx.facts.get('bridge.active') is not False or socket.entity_id in entities
                or not any(d.requires_bridge_socket == socket.socket_id for d in ctx.reachable_destinations.values())):
            continue
        geometry = GeometryBrief(
            template='bridge', socket_id=socket.socket_id, entity_id=socket.entity_id)
        actions[f'cross_{socket.socket_id}'] = AvailableAction(
            mechanic='bridge_crossing', description=f'Cross to arrival cell {list(socket.arrival_cell)}.',
            geometry=geometry)
    return actions


def resolve_briefs(choices: ActionBatch, actions: dict[str, AvailableAction], ctx: DirectorContext) -> BriefBatch:
    candidates = []
    for choice in choices.candidates:
        if len(set(choice.action_ids)) != len(choice.action_ids) or any(i not in actions for i in choice.action_ids):
            raise ValueError(f'candidate {choice.key}: select distinct IDs from available_actions.')
        selected = [actions[i] for i in choice.action_ids]
        geometry = [a.geometry for a in selected if a.geometry is not None]
        if len(geometry) > 1:
            raise ValueError(f'candidate {choice.key}: select at most one action that adds geometry.')
        bridge_socket = geometry[0].socket_id if geometry and geometry[0].template == 'bridge' else None
        candidates.append(CandidateBrief(
            **choice.model_dump(exclude={'action_ids', 'objective'}),
            objective=bind_objective(choice.objective, ctx, bridge_socket),
            mechanic_tags=list(dict.fromkeys(a.mechanic for a in selected)),
            interactions=[a.interaction for a in selected if a.interaction is not None],
            geometry=geometry[0] if geometry else None))
    return BriefBatch(candidates=candidates)


class BuildOutput(DraftModel):
    key: Key
    entities: list[EntityDraft] = Field(min_length=1,max_length=1)
    navigation_patch: NavigationPatchDraft
    scene_spec: SceneSpecDraft

class BuildBatch(DraftModel):
    items: list[BuildOutput] = Field(max_length=2)

class NarrativeLine(DialogueDraft):
    text: str = Field(min_length=1,max_length=200)

class NarrativeOutput(DraftModel):
    key: Key
    lines: list[NarrativeLine] = Field(max_length=2)

class NarrativeBatch(DraftModel):
    items: list[NarrativeOutput] = Field(max_length=2)


def brief_problems(briefs: BriefBatch, ctx: DirectorContext) -> list[str]:
    """Reject Director-owned errors before spending calls on dependent specialists."""
    reasons = []
    existing = {e.entity_id for e in ctx.entities}
    authored = {i.interaction_id: i for e in ctx.entities for i in e.interactions}
    sockets = {s.socket_id: s for s in ctx.sockets}
    if INSPECT_WITH_SEAL in ctx.trigger.milestone_ids:
        def rescue_brief(brief):
            predicates = brief.objective.all_of
            return (brief.geometry is not None and brief.geometry.template == 'shackle'
                    and [i.interaction_id for i in brief.interactions] == [RELEASE_ID]
                    and len(predicates) == 1 and predicates[0].type == 'interaction_activated'
                    and predicates[0].parameters.interaction_id == RELEASE_ID)
        if not any(rescue_brief(brief) for brief in briefs.candidates):
            reasons.append('Select release_guardian alone for one candidate; its objective requires interaction_activated(release_guardian).')
    for brief in briefs.candidates:
        prefix = f'candidate[{brief.key}]'
        geometry = brief.geometry
        known = existing | {ctx.player.entity_id} | ({geometry.entity_id} if geometry else set())
        interactions = set(authored) | {i.interaction_id for i in brief.interactions}
        reasons += mechanic_problems(brief.mechanic_tags, brief.interactions, brief.objective, prefix=prefix,
            has_bridge=(geometry is not None and geometry.template == 'bridge') or ctx.facts.get('bridge.active') is True)
        reasons += _predicate_reasons(f'{prefix} objective', brief.objective.all_of, known, interactions)
        unknown = sorted(set(brief.grounded_in_event_ids) - ctx.known_event_ids())
        if unknown:
            reasons.append(f'{prefix}: grounded_in_event_ids cites unknown events {unknown[:5]}.')
        if geometry:
            socket = sockets.get(geometry.socket_id)
            if socket is None and (geometry.template == 'bridge' or geometry.socket_id is not None):
                reasons.append(f'{prefix}: geometry references unknown socket {geometry.socket_id!r}.')
            elif geometry.template == 'bridge' and (socket.kind != 'bridge' or socket.entity_id != geometry.entity_id):
                reasons.append(f'{prefix}: bridge must preserve its socket entity_id {socket.entity_id!r}.')
            if geometry.entity_id in existing | {ctx.player.entity_id}:
                reasons.append(f'{prefix}: new geometry entity collides with an existing entity.')
        if brief.narrative and brief.narrative.speaker_id not in existing:
            reasons.append(f'{prefix}: narrative speaker must be an existing non-player entity.')
        for interaction in brief.interactions:
            if interaction.entity_id in existing:
                original = authored.get(interaction.interaction_id)
                if original is None or original.model_dump() != interaction.model_dump():
                    reasons.append(f'{prefix}: interaction {interaction.interaction_id!r} must copy its authored definition exactly.')
            elif interaction.entity_id not in known:
                reasons.append(f'{prefix}: interaction references unknown entity {interaction.entity_id!r}.')
    return reasons


def assemble(briefs: BriefBatch, built: BuildBatch) -> DirectorDraft:
    expected={c.key for c in briefs.candidates if c.geometry is not None}
    if len(built.items)!=len(expected) or {i.key for i in built.items}!=expected:
        raise ValueError('Builder keys must exactly match requested geometry.')
    by_key={i.key:i for i in built.items}
    result=[]
    for brief in briefs.candidates:
        data=brief.model_dump(exclude={'key','geometry','narrative'})
        build=by_key.get(brief.key)
        if build:
            if build.entities[0].entity_id!=brief.geometry.entity_id or build.scene_spec.template!=brief.geometry.template:
                raise ValueError('Builder must preserve requested entity ID and template.')
            data.update(build.model_dump(exclude={'key'}))
        else:
            data.update(entities=[],navigation_patch={'activate_region_ids':[],'barrier_updates':[]},scene_spec=None)
        result.append(CandidateDraft(**data,dialogue=[]))
    return DirectorDraft(candidates=result)


ROLE_PROMPTS = {
 'director': SYSTEM_PROMPT + """
ROLE OVERRIDE: Select action_ids from available_actions for two distinct candidates keyed a then b.
Each ID binds the exact executable interaction, mechanic and optional geometry. Use those bindings when
writing the objective. Include only actions the player will actually perform. The different candidates
must have different sets of bound mechanics. Facts and past interaction IDs describe what already happened.
An already activated interaction cannot serve as a new completion predicate. A gate toggle is repeatable,
but its old activation flag cannot measure another toggle. Pick movement objectives solely from context.reachable_destinations.
For a new crossing, select its cross action and matching far_landing destination. Describe how this player's past choices motivate
the next action. When adding geometry, request route guidance via narrative from an existing speaker.
Keep titles and objectives short. Return only the action brief fields. On repair, revise the cited error.""",
 'builder': SYSTEM_PROMPT.split('Hard rules:',1)[1] + '\nROLE OVERRIDE: Return BuildBatch only, one item per non-null geometry brief, keyed by candidate key. Preserve requested entity_id/template. For a bridge copy the authored socket position and navigation regions exactly, using span_m, thickness 0.3, deck_width_m, yaw 0 and no barrier updates. For a bell use suggested_bell_position from the context when provided, a compact bell-sized footprint, detail "none" and an empty navigation patch. Do not change objectives, authored interactions or invent mechanics. SceneSpec has template, template_version, dimensions_m, detail. Entities have entity_id, template, position, yaw.',
 'narrative': SYSTEM_PROMPT.split('Hard rules:',1)[1] + '\nROLE OVERRIDE: Return NarrativeBatch only for the supplied narrative briefs, keyed by candidate key. At most two lines, each <=200 characters. Give useful route/objective guidance linked to the actual player history. Only the selected plan will speak after activation. Use the exact existing speaker from the brief. When npc_speech_required is true, every item must start with a short nonempty line with requires=[] so the NPC speaks immediately after activation. Never claim objective completion or an uncommitted consequence. Conditions use only supported predicate grammar. No world mutations or new character behaviours.'
}
