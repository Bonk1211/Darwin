"""Role-specific contracts and pure assembly into existing candidate drafts."""
from typing import Literal
from pydantic import Field, model_validator
from app.director import (DraftModel, DirectorDraft, CandidateDraft, ObjectiveDraft, PreconditionDraft,
    InteractionDraft, EntityDraft, NavigationPatchDraft, SceneSpecDraft, DialogueDraft, SYSTEM_PROMPT,
    DirectorContext, mechanic_problems, _predicate_reasons)
from app.contracts import MechanicTag, IntentTag

Key = Literal['a','b']

class GeometryBrief(DraftModel):
    template: Literal['bridge','bell']
    socket_id: str
    entity_id: str

class NarrativeBrief(DraftModel):
    speaker_id: str
    purpose: str = Field(max_length=500)

class CandidateBrief(DraftModel):
    key: Key
    title: str
    grounded_in_event_ids: list[int] = Field(max_length=32)
    objective: ObjectiveDraft
    mechanic_tags: list[MechanicTag] = Field(min_length=1,max_length=4)
    preconditions: list[PreconditionDraft] = Field(max_length=10)
    interactions: list[InteractionDraft] = Field(max_length=10)
    intent_matches: list[IntentTag] = Field(max_length=3)
    geometry: GeometryBrief | None
    narrative: NarrativeBrief | None

class BriefBatch(DraftModel):
    candidates: list[CandidateBrief] = Field(min_length=2,max_length=2)

    @model_validator(mode='after')
    def distinct(self):
        if [c.key for c in self.candidates] != ['a','b']:
            raise ValueError('Return ordered candidate keys a,b.')
        if set(self.candidates[0].mechanic_tags)==set(self.candidates[1].mechanic_tags):
            raise ValueError('Two different mechanisms are required.')
        return self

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
            if socket is None:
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
 'director': SYSTEM_PROMPT + '\nROLE OVERRIDE: Return BriefBatch, two candidates keyed a then b. Delegate geometry as geometry(template,socket_id,entity_id); do not author dimensions, entity placements or dialogue. Use geometry=null for authored reuse. For a candidate introducing generated geometry, delegate useful route-specific character guidance via narrative(speaker_id,purpose) to an existing non-player speaker. The narrative worker must have a concrete contribution: explain the changed route or react to the actual player choice, not a generic acknowledgement. Existing-content candidates may omit narrative if it adds nothing. All original rules apply to the final assembled plans. Use only supplied socket IDs. Your objective is independent of Builder choices. Include each mechanic\'s actual interaction in your own brief, even when reusing authored content: sound_distraction needs ring and switch_door needs toggle. Walking stairs or inspecting an already-distracted dragon alone is NOT sound_distraction; use a different backed mechanism instead. Be concise: titles <=8 words, objective descriptions <=20 words, narrative purpose <=20 words. Use only necessary preconditions; avoid player.region preconditions that become obsolete when the player walks.',
 'builder': SYSTEM_PROMPT.split('Hard rules:',1)[1] + '\nROLE OVERRIDE: Return BuildBatch only, one item per non-null geometry brief, keyed by candidate key. Preserve requested entity_id/template. Copy the requested authored socket position and navigation regions exactly. A bridge uses span_m, thickness 0.3, deck_width_m, yaw 0, no barrier updates. Do not change objectives, authored interactions or invent mechanics. SceneSpec has template, template_version, dimensions_m, detail. Entities have entity_id, template, position, yaw.',
 'narrative': SYSTEM_PROMPT.split('Hard rules:',1)[1] + '\nROLE OVERRIDE: Return NarrativeBatch only for the supplied narrative briefs, keyed by candidate key. At most two lines, each <=200 characters. Give useful route/objective guidance linked to the actual player history. Only the selected plan will speak after activation. Use the exact existing speaker from the brief. Never claim objective completion or an uncommitted consequence. Conditions use only supported predicate grammar. No world mutations or new character behaviours.'
}
