import pytest
from pydantic import ValidationError
from app.agents import BriefBatch, BuildBatch, NarrativeBatch, assemble
from test_director import named_objective, seal_owned_ctx
from app.director import rehearsal_drafts


def split_draft():
    draft=rehearsal_drafts(seal_owned_ctx())
    briefs=[]; builds=[]
    for key,c in zip(('a','b'),draft.candidates):
        d=c.model_dump()
        entities=d.pop('entities'); nav=d.pop('navigation_patch'); scene=d.pop('scene_spec'); d.pop('dialogue')
        d.update(key=key, geometry={'template':scene['template'],'socket_id':seal_owned_ctx().sockets[0].socket_id,'entity_id':entities[0]['entity_id']} if scene else None, narrative=None)
        briefs.append(d)
        if scene: builds.append(dict(key=key,entities=entities,navigation_patch=nav,scene_spec=scene))
    return BriefBatch(candidates=briefs), BuildBatch(items=builds)


def test_assembly_preserves_director_objectives():
    briefs,built=split_draft()
    result=assemble(briefs,built)
    assert result.candidates[0].objective==briefs.candidates[0].objective
    assert result.candidates[0].dialogue==[]
    assert result.candidates[0].scene_spec==built.items[0].scene_spec


@pytest.mark.parametrize('kind',['missing','extra','duplicate'])
def test_builder_key_mismatch_rejected(kind):
    briefs,built=split_draft()
    items=list(built.items)
    if kind=='missing': items=[]
    if kind=='extra': items.append(items[0].model_copy(update={'key':'b'}))
    if kind=='duplicate': items.append(items[0])
    with pytest.raises(ValueError): assemble(briefs,BuildBatch(items=items))


def test_authored_reuse_needs_no_build():
    briefs,built=split_draft()
    reused=assemble(briefs,built).candidates[1]
    assert reused.entities==[] and reused.scene_spec is None
    assert reused.navigation_patch.activate_region_ids==[]


def test_two_mechanisms_still_required():
    briefs,_=split_draft()
    data=briefs.model_dump()
    data['candidates'][1]['mechanic_tags']=data['candidates'][0]['mechanic_tags']
    with pytest.raises(ValueError): BriefBatch.model_validate(data)


@pytest.mark.parametrize('lines',[ [{'speaker_id':'dragon_1','text':'x'*201,'requires':[]}], [{'speaker_id':'dragon_1','text':'hi','requires':[]}]*3])
def test_narrative_cannot_change_gameplay(lines):
    with pytest.raises(ValidationError): NarrativeBatch(items=[{'key':'a','lines':lines}])
    with pytest.raises(ValidationError): NarrativeBatch(items=[],objective={})


def test_agent_evidence_roundtrip():
    from app.contracts import AgentRunRecord, AgentTaskRecord
    task=AgentTaskRecord(task_id='t1',role='director',attempt=1,status='succeeded',requested_model='openai/test',duration_ms=1.0)
    record=AgentRunRecord(generation_id='g1',branch_id='b1',source_revision=0,tasks=[task])
    assert AgentRunRecord.model_validate_json(record.model_dump_json())==record
    with pytest.raises(ValidationError): task.model_validate({**task.model_dump(),'duration_ms':float('nan')})
    with pytest.raises(ValidationError): record.model_validate({**record.model_dump(),'tasks':[task]*25})


def test_brief_problems_accepts_valid_roles_before_building():
    from app.agents import brief_problems, NarrativeBrief
    briefs,_=split_draft()
    briefs.candidates[0].narrative=NarrativeBrief(speaker_id='dragon_1',purpose='Guide the crossing')
    assert brief_problems(briefs,seal_owned_ctx())==[]


def test_brief_problems_rejects_unbacked_sound_distraction():
    from app.agents import brief_problems
    briefs,_=split_draft()
    briefs.candidates[1].interactions=[]
    assert 'candidate[b]: sound_distraction requires a ring interaction.' in brief_problems(briefs,seal_owned_ctx())


@pytest.mark.parametrize('problem',['grounding','objective','socket','socket_entity','entity_collision','speaker','authored_interaction'])
def test_brief_problems_rejects_unknown_references_before_building(problem):
    from app.agents import brief_problems, NarrativeBrief
    briefs,_=split_draft(); first=briefs.candidates[0]
    if problem=='grounding': first.grounded_in_event_ids=[99999]
    elif problem=='objective': first.objective.all_of[0].parameters.entity_id='unknown'
    elif problem=='socket': first.geometry.socket_id='unknown'
    elif problem=='socket_entity': first.geometry.entity_id='another_bridge'
    elif problem=='entity_collision': first.geometry.entity_id='dragon_1'
    elif problem=='speaker': first.narrative=NarrativeBrief(speaker_id='player_1',purpose='Guide')
    else: briefs.candidates[1].interactions[0].interaction_id='invented_ring'
    assert brief_problems(briefs,seal_owned_ctx())

def test_post_bell_director_schema_and_canonical_binding():
    from app.agents import action_batch_schema, available_actions, resolve_briefs

    ctx = seal_owned_ctx()
    ctx.facts['dragon.distracted'] = True
    next(b for b in ctx.barriers if b.kind == 'gate').open = True
    actions = available_actions(ctx)
    assert set(actions) == {'cross_bridge_1', 'toggle_gate_1'}
    assert actions['toggle_gate_1'].description.startswith('Close')
    schema = action_batch_schema(tuple(actions), tuple(ctx.reachable_destinations))
    briefs, _ = split_draft()
    candidates = [
        dict(**b.model_dump(exclude={'mechanic_tags', 'interactions', 'geometry', 'objective'}),
             objective=named_objective(b.objective, ctx), action_ids=[action])
        for b, action in zip(briefs.candidates, ('cross_bridge_1', 'toggle_gate_1'))
    ]
    bound = resolve_briefs(schema(candidates=candidates), actions, ctx)
    assert bound.candidates[0].geometry.entity_id == ctx.sockets[0].entity_id
    assert bound.candidates[0].objective.all_of[0].parameters.cell == list(ctx.sockets[0].arrival_cell)
    assert bound.candidates[1].mechanic_tags == ['switch_door']
    assert bound.candidates[1].interactions[0].interaction_id == 'toggle_gate_1'
    # A far-landing objective cannot be paired with gate reuse before the bridge is built.
    candidates[1]['objective'] = candidates[0]['objective']
    with pytest.raises(ValueError, match='requires the bridge'):
        resolve_briefs(schema(candidates=candidates), actions, ctx)
    candidates[1]['objective'] = briefs.candidates[1].objective.model_dump()
    with pytest.raises(ValidationError):
        schema(candidates=candidates)  # raw coordinates cannot enter via the model
    candidates[1]['objective'] = named_objective(briefs.candidates[1].objective, ctx)
    candidates[1]['action_ids'] = ['ring_bell_1']
    with pytest.raises(ValidationError):
        schema(candidates=candidates)


def test_new_bell_and_authored_interactions_can_be_combined():
    from app.agents import available_actions, action_batch_schema, resolve_briefs
    from test_director import start_ctx

    ctx = start_ctx()
    actions = available_actions(ctx)
    assert 'cross_bridge_1' not in actions
    briefs, _ = split_draft()
    candidates = [
        dict(**b.model_dump(exclude={'mechanic_tags','interactions','geometry','objective'}),
             objective=rehearsal_drafts(ctx).candidates[0].objective.model_dump(), action_ids=ids)
        for b, ids in zip(briefs.candidates, (['place_bell_2','pickup_seal_1'], ['toggle_gate_1']))
    ]
    resolved = resolve_briefs(action_batch_schema(tuple(actions), tuple(ctx.reachable_destinations))(candidates=candidates),
                              actions, ctx)
    first = resolved.candidates[0]
    assert first.mechanic_tags == ['sound_distraction', 'item_retrieval']
    assert first.geometry.template == 'bell'
    assert first.interactions[0].entity_id == first.geometry.entity_id
    assert first.interactions[1].interaction_id == 'pickup_seal_1'


@pytest.mark.parametrize('facts', [{'bridge.active': True}, {}])
def test_bridge_requires_an_unused_socket_and_missing_dragon_facts_offer_no_distraction(facts):
    from app.agents import available_actions

    ctx = seal_owned_ctx()
    ctx.facts = facts
    actions = available_actions(ctx)
    assert 'cross_bridge_1' not in actions
    assert 'ring_bell_1' not in actions


def test_canonical_generated_bell_without_socket_passes_early_validation():
    from app.agents import action_batch_schema, available_actions, brief_problems, resolve_briefs
    from test_director import start_ctx

    ctx = start_ctx()
    actions = available_actions(ctx)
    candidates = [dict(
        key=key, title=title, grounded_in_event_ids=[], preconditions=[], intent_matches=[], narrative=None,
        action_ids=[action], objective={'objective_id': action, 'description': title,
            'all_of': [{'type': 'interaction_activated', 'parameters': {'interaction_id': interaction}}]},
    ) for key, title, action, interaction in (
        ('a', 'Ring the new bell', 'place_bell_2', 'ring_bell_2'),
        ('b', 'Open the side gate', 'toggle_gate_1', 'toggle_gate_1'),
    )]
    briefs = resolve_briefs(action_batch_schema(tuple(actions), tuple(ctx.reachable_destinations))(candidates=candidates),
                             actions, ctx)
    assert briefs.candidates[0].geometry.template == 'bell'
    assert briefs.candidates[0].geometry.socket_id is None
    assert brief_problems(briefs, ctx) == []
