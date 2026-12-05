import asyncio
import pytest
from app.agent_team import AgentTeam
from app.agents import ActionBatch, BuildBatch, NarrativeBatch
from app.model_client import ModelResponse
from app.model_router import ModelPool
from test_agents import split_draft
from test_director import seal_owned_ctx
from test_model_router import answer


class Client:
    def __init__(self):
        self.started=asyncio.Event(); self.release=asyncio.Event(); self.calls=[]; self.decisions=0
    async def decide(self,payload,*,deadline):
        self.decisions+=1
        a=answer(); a['answers']={k:v for k,v in a['answers'].items() if k in payload['questions']}
        return a
    async def generate(self,model,instructions,payload,output_type,*,deadline):
        self.calls.append((output_type,deadline))
        briefs,build=split_draft()
        if issubclass(output_type, ActionBatch):
            from app.agents import NarrativeBrief
            briefs.candidates[0].narrative=NarrativeBrief(speaker_id='dragon_1',purpose='Guide the crossing')
            result=output_type(candidates=[dict(
                **brief.model_dump(exclude={'mechanic_tags','interactions','geometry'}),
                action_ids=[i.interaction_id for i in brief.interactions] + (['cross_bridge_1'] if brief.geometry else []),
            ) for brief in briefs.candidates])
        elif output_type is BuildBatch:
            await self.started.wait(); result=build
        else:
            self.started.set(); await self.release.wait(); result=NarrativeBatch(items=[{'key':'a','lines':[]}])
        return ModelResponse(result,model,'req',None)


async def report(record): pass

@pytest.mark.asyncio
async def test_builder_and_narrative_overlap():
    c=Client(); job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=report)
    result=await asyncio.wait_for(job.proposals(),1)
    assert len(result.candidates)==2 and c.started.is_set()
    assert not job.narrative_task.done()
    c.release.set(); await job.narrative()
    await job.cancel()

@pytest.mark.asyncio
async def test_proposals_do_not_wait_for_narrative():
    await test_builder_and_narrative_overlap()

@pytest.mark.asyncio
async def test_one_repair_cycle_and_shared_deadline():
    c=Client(); c.release.set(); checks=0
    def validate(d):
        nonlocal checks
        checks+=1
        return ['SCENE_SPEC_FIT: width invalid'] if checks==1 else []
    job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=validate,report=report)
    await job.proposals(); await job.narrative()
    assert c.decisions==2
    assert sum(t is BuildBatch for t,_ in c.calls)==2
    assert len({deadline for _,deadline in c.calls})==1
    await job.cancel()

@pytest.mark.asyncio
async def test_director_repair_invalidates_dependents():
    c=Client(); checks=0
    def validate(d):
        nonlocal checks
        checks+=1
        return ['OBJECTIVE_REACHABLE: impossible goal'] if checks==1 else []
    job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=validate,report=report)
    await job.proposals()
    assert sum(issubclass(t, ActionBatch) for t,_ in c.calls)==2
    c.release.set(); await job.narrative(); await job.cancel()

@pytest.mark.asyncio
async def test_supersession_cancels_children():
    c=Client(); job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=report)
    await job.proposals(); await job.cancel()
    assert job.narrative_task.cancelled()

@pytest.mark.asyncio
async def test_two_sessions_do_not_share_trace():
    traces=[[],[]]; clients=[Client(),Client()]
    async def report0(r): traces[0].append(r)
    async def report1(r): traces[1].append(r)
    jobs=[AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=r) for c,r in zip(clients,[report0,report1])]
    await asyncio.gather(*(j.proposals() for j in jobs))
    assert {r.task_id for r in traces[0]}.isdisjoint(r.task_id for r in traces[1])
    await asyncio.gather(*(j.cancel() for j in jobs))


def test_agent_trace_redacts_secrets_and_bounds_size(monkeypatch):
    from app.agent_team import artifact
    import json
    monkeypatch.setenv('OPENROUTER_API_KEY','super-secret-test-value')
    result=artifact({'x':'super-secret-test-value'*2000})
    assert 'super-secret-test-value' not in json.dumps(result)
    assert len(json.dumps(result).encode())<3000 and result['truncated']

@pytest.mark.asyncio
async def test_semantic_repair_records_failed_contribution():
    c=Client();c.release.set();trace=[];checks=0
    async def capture(r): trace.append(r)
    def validate(d):
        nonlocal checks
        checks+=1
        return ['SCENE_SPEC_FIT: width invalid'] if checks==1 else []
    job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=validate,report=capture)
    await job.proposals();await job.narrative();await job.cancel()
    assert any(t.role=='builder' and t.status=='failed' and t.validation_errors for t in trace)

@pytest.mark.asyncio
async def test_narrative_validation_uses_remaining_repair_once():
    class BadNarrative(Client):
        def __init__(self): super().__init__();self.n=0
        async def generate(self,model,instructions,payload,output_type,*,deadline):
            if output_type is NarrativeBatch:
                self.started.set();self.n+=1
                output=NarrativeBatch(items=[{'key':'a','lines':[{'speaker_id':'invented' if self.n==1 else 'dragon_1','text':'Use the crossing.', 'requires':[]}]}])
                return ModelResponse(output,model,'req',None)
            return await super().generate(model,instructions,payload,output_type,deadline=deadline)
    c=BadNarrative();job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=report)
    await job.proposals();lines=await job.narrative()
    assert lines.items[0].lines[0].speaker_id=='dragon_1'
    assert c.n==2 and c.decisions==2
    await job.cancel()

@pytest.mark.asyncio
async def test_director_grounding_errors_repair_director():
    c=Client();c.release.set();checks=0
    def validate(d):
        nonlocal checks
        checks+=1
        return ['candidate[0]: grounded_in_event_ids cites unknown events [999].'] if checks==1 else []
    job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=validate,report=report)
    await job.proposals();await job.narrative();await job.cancel()
    assert sum(issubclass(t, ActionBatch) for t,_ in c.calls)==2

@pytest.mark.asyncio
async def test_specialists_receive_only_delegated_briefs():
    class Capture(Client):
        async def generate(self,model,instructions,payload,output_type,*,deadline):
            if output_type in (BuildBatch,NarrativeBatch):
                assert [b['key'] for b in payload['briefs']['candidates']]==['a']
            return await super().generate(model,instructions,payload,output_type,deadline=deadline)
    c=Capture();c.release.set();job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=report)
    await job.proposals();await job.narrative();await job.cancel()

@pytest.mark.asyncio
async def test_invalid_director_brief_repairs_before_specialists():
    class InvalidFirst(Client):
        async def generate(self,model,instructions,payload,output_type,*,deadline):
            result=await super().generate(model,instructions,payload,output_type,deadline=deadline)
            if issubclass(output_type, ActionBatch) and sum(issubclass(t, ActionBatch) for t,_ in self.calls)==1:
                result.parsed.candidates[1].grounded_in_event_ids=[99999]
            return result
    c=InvalidFirst();c.release.set();trace=[]
    async def capture(record): trace.append(record)
    job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=capture)
    await job.proposals();await job.narrative();await job.cancel()
    assert sum(issubclass(t, ActionBatch) for t,_ in c.calls)==2
    assert sum(t is BuildBatch for t,_ in c.calls)==1
    assert sum(t is NarrativeBatch for t,_ in c.calls)==1
    assert any(t.role=='director' and t.status=='failed' and 'grounded_in_event_ids' in str(t.validation_errors) for t in trace)

@pytest.mark.asyncio
async def test_repair_budget_is_bounded_and_deadline_error_is_truthful():
    from app.director import DirectorError
    c=Client();trace=[]
    async def capture(record):trace.append(record)
    before=asyncio.get_running_loop().time()
    job=AgentTeam(c,ModelPool()).start(seal_owned_ctx(),validate=lambda d:[],report=capture)
    assert 59 <= job.deadline-before <= 60.1
    job.deadline=before-1
    with pytest.raises(DirectorError,match='deadline'):
        await job.proposals()
    assert trace[-1].status=='failed' and 'deadline' in trace[-1].validation_errors[0]
    assert c.decisions<=1


@pytest.mark.asyncio
async def test_repair_unknown_action_before_dispatching_specialists():
    class UnknownAction(Client):
        async def generate(self, model, instructions, payload, output_type, *, deadline):
            result = await super().generate(model, instructions, payload, output_type, deadline=deadline)
            if issubclass(output_type, ActionBatch):
                if not payload['repair_feedback']:
                    candidate = result.parsed.candidates[1]
                    candidate.action_ids = ['invented_action']
                else:
                    assert payload['repair_feedback'] == ['candidate b: select distinct IDs from available_actions.']
                    assert payload['previous_briefs']['candidates'][1]['action_ids'] == ['invented_action']
            return result

    client = UnknownAction()
    client.release.set()
    job = AgentTeam(client, ModelPool()).start(seal_owned_ctx(), validate=lambda _: [], report=report)
    await job.proposals()
    await job.narrative()
    assert all(issubclass(output, ActionBatch) for output, _ in client.calls[:2])
    assert [output for output, _ in client.calls].count(BuildBatch) == 1
    await job.cancel()


@pytest.mark.asyncio
async def test_timeout_records_role_and_attempt():
    from app.director import DirectorError

    records = []

    async def capture(task):
        records.append(task)

    job = AgentTeam(Client(), ModelPool()).start(seal_owned_ctx(), validate=lambda _: [], report=capture)
    job.attempt = 2
    job.deadline = asyncio.get_running_loop().time()
    with pytest.raises(DirectorError) as caught:
        await job._call('director', 'test', {}, lambda: asyncio.sleep(5))
    assert caught.value.code == 'DIRECTOR_TIMEOUT'
    assert caught.value.message == 'Director attempt 2 exceeded the shared proposal deadline.'
    assert records[-1].status == 'failed'
    assert records[-1].validation_errors == [caught.value.message]



@pytest.mark.asyncio
async def test_completed_bridge_and_bell_stop_before_any_paid_calls():
    from app.director import DirectorError

    ctx = seal_owned_ctx()
    ctx.facts.update({'bridge.active': True, 'dragon.distracted': True})
    client = Client()
    job = AgentTeam(client, ModelPool()).start(ctx, validate=lambda _: [], report=report)
    with pytest.raises(DirectorError, match='fewer than two available mechanisms') as caught:
        await job.proposals()
    assert caught.value.code == 'TEAM_REJECTED'
    assert client.decisions == 0
    assert client.calls == []
