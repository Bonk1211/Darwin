import asyncio
import copy
import json
import httpx2
import pytest
from pydantic import BaseModel

from app.model_client import ModelClient
from app.model_router import INITIAL_ROUTING_SECONDS, REPAIR_ROUTING_SECONDS, ModelPool, ModelRouter
from app.director import DirectorError
from test_director import start_ctx


def answer():
    return {'model': 'openai/gpt-6-luna-decisions', 'answers': {
        role: {'type': 'choice', 'choice': tier, 'probabilities': {'fast': .8 if tier == 'fast' else .2, 'reasoning': .2 if tier == 'fast' else .8}}
        for role, tier in [('director', 'reasoning'), ('builder', 'fast'), ('narrative', 'fast')]}, 'usage': {'input_tokens': 10, 'output_tokens': 0}}


@pytest.mark.asyncio
async def test_routes_three_roles_in_one_request():
    requests = []
    def handle(r):
        requests.append(r)
        return httpx2.Response(200, json=answer())
    client = ModelClient('secret', transport=httpx2.MockTransport(handle))
    router = ModelRouter(client, ModelPool())
    result = await router.route(start_ctx(), roles=('director','builder','narrative'), feedback=[], deadline=asyncio.get_running_loop().time()+10)
    assert result.choices['director'].tier == 'reasoning'
    assert result.choices['builder'].tier == 'fast'
    assert len(requests)==1
    assert str(requests[0].url)=='https://openrouter.ai/api/alpha/decisions'
    body = json.loads(requests[0].content)
    assert set(body['questions']) == {'director', 'builder', 'narrative'}
    assert body['state']['world']['facts'] == start_ctx().facts
    assert 'regions' not in body['state']['world']
    await client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(('feedback', 'remaining', 'limit'), [
    ([], 30, INITIAL_ROUTING_SECONDS),
    (['Repair invalid ring'], 20, REPAIR_ROUTING_SECONDS),
    (['Repair invalid ring'], 0.5, 0.5),
])
async def test_routing_caps_its_deadline(feedback, remaining, limit):
    from unittest.mock import AsyncMock

    client = AsyncMock(spec=ModelClient)
    client.decide.return_value = answer()
    clock = asyncio.get_running_loop()
    start = clock.time()
    await ModelRouter(client, ModelPool()).route(start_ctx(), roles=('director',), feedback=feedback,
                                               deadline=start + remaining)
    client.decide.assert_awaited_once()
    forwarded = client.decide.await_args.kwargs['deadline']
    assert start + limit <= forwarded <= min(clock.time() + limit, start + remaining)


@pytest.mark.asyncio
async def test_slow_router_fails_before_workers_use_the_shared_budget(monkeypatch):
    from app import model_router

    async def stall(request):
        await asyncio.sleep(30)

    monkeypatch.setattr(model_router, 'INITIAL_ROUTING_SECONDS', 0.01)
    client = ModelClient('test', transport=httpx2.MockTransport(stall))
    try:
        shared_deadline = asyncio.get_running_loop().time() + 30
        with pytest.raises(DirectorError, match='routing deadline') as exc:
            await asyncio.wait_for(ModelRouter(client, ModelPool()).route(
                start_ctx(), roles=('director',), feedback=[], deadline=shared_deadline), timeout=1)
        assert exc.value.code == 'DIRECTOR_TIMEOUT'
    finally:
        await client.close()


@pytest.mark.parametrize('bad', ['missing','refusal','unknown','nan','sum'])
@pytest.mark.asyncio
async def test_invalid_route_starts_no_workers(bad):
    data = copy.deepcopy(answer())
    a = data['answers']['builder']
    if bad=='missing': del data['answers']['builder']
    if bad=='refusal': a['type']='refusal'
    if bad=='unknown': a['choice']='other'
    if bad=='nan': a['probabilities']['fast']='NaN'
    if bad=='sum': a['probabilities']={'fast':.8,'reasoning':.8}
    client=ModelClient('secret',transport=httpx2.MockTransport(lambda r:httpx2.Response(200,json=data)))
    with pytest.raises(DirectorError):
        await ModelRouter(client, ModelPool()).route(start_ctx(),roles=('director','builder','narrative'),feedback=[],deadline=asyncio.get_running_loop().time()+10)
    await client.close()


@pytest.mark.asyncio
async def test_all_model_urls_are_openrouter():
    class Output(BaseModel):
        ok: bool
    requests=[]
    def handle(r):
        requests.append(r)
        return httpx2.Response(503,json={'error':{'message':'secret'}})
    client=ModelClient('secret',transport=httpx2.MockTransport(handle))
    with pytest.raises(DirectorError) as exc:
        await client.generate('openai/gpt-6-luna','test',{},Output,deadline=asyncio.get_running_loop().time()+10)
    assert 'secret' not in str(exc.value)
    assert len(requests)==1
    assert str(requests[0].url)=='https://openrouter.ai/api/v1/responses'
    await client.close()

@pytest.mark.asyncio
async def test_worker_refusal_is_terminal():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    class Out(BaseModel): ok: bool
    client=ModelClient('secret')
    client._sdk.responses.parse=AsyncMock(return_value=SimpleNamespace(output_parsed=None,output=[SimpleNamespace(type='message',content=[SimpleNamespace(type='refusal',refusal='no')])]))
    with pytest.raises(DirectorError) as exc:
        await client.generate('openai/gpt-6-luna','test',{},Out,deadline=asyncio.get_running_loop().time()+10)
    assert exc.value.code=='DIRECTOR_REFUSED'
    assert client._sdk.responses.parse.await_count==1
    await client.close()


@pytest.mark.asyncio
async def test_worker_schema_feedback_has_bounded_paths_without_raw_inputs_or_secrets(monkeypatch):
    from unittest.mock import AsyncMock
    from pydantic import ValidationError, field_validator
    key = 'transport-secret-value'
    monkeypatch.setenv('OPENROUTER_API_KEY', 'environment-secret-value')

    class Item(BaseModel):
        width: float
        title: str

        @field_validator('title')
        @classmethod
        def title_is_supported(cls, value):
            raise ValueError('Unsupported title: transport-secret-value environment-secret-value')

    class Output(BaseModel):
        items: list[Item]

    with pytest.raises(ValidationError) as invalid:
        Output.model_validate({'items': [{'width': 'private raw scene notes', 'title': 'raw title'}] * 20})
    client = ModelClient(key)
    client._sdk.responses.parse = AsyncMock(side_effect=invalid.value)
    try:
        with pytest.raises(DirectorError) as exc:
            await client.generate('openai/gpt-6-luna', 'test', {}, Output, deadline=asyncio.get_running_loop().time()+10)
        assert exc.value.code == 'DIRECTOR_MALFORMED'
        assert 'items.0.width' in exc.value.message
        assert 'valid number' in exc.value.message
        assert 'Unsupported title' in exc.value.message
        assert '[REDACTED]' in exc.value.message
        assert all(secret not in exc.value.message for secret in (key, 'environment-secret-value', 'private raw scene notes', 'raw title'))
        assert len(exc.value.message) <= 1000
        assert client._sdk.responses.parse.await_count == 1
    finally:
        await client.close()


@pytest.mark.parametrize(('reason', 'code'), [('max_output_tokens', 'DIRECTOR_MALFORMED'), ('content_filter', 'DIRECTOR_REFUSED')])
@pytest.mark.asyncio
async def test_worker_incomplete_response_reports_the_cause(reason, code):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    class Output(BaseModel): ok: bool
    client = ModelClient('secret')
    client._sdk.responses.parse = AsyncMock(return_value=SimpleNamespace(
        output_parsed=None, output=[], status='incomplete',
        incomplete_details=SimpleNamespace(reason=reason)))
    try:
        with pytest.raises(DirectorError) as exc:
            await client.generate('openai/gpt-6-luna', 'test', {}, Output, deadline=asyncio.get_running_loop().time()+10)
        assert exc.value.code == code
        assert reason in exc.value.message
        assert client._sdk.responses.parse.await_count == 1
    finally:
        await client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(('status', 'headers', 'attempts'), [
    (503, {'Retry-After': '0'}, 2), (429, {'Retry-After': '90'}, 1), (401, {}, 1),
])
async def test_decisions_recovers_within_budget_and_preserves_safe_failure(status, headers, attempts):
    calls = []
    def handle(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx2.Response(status, headers=headers, json={'error': 'private provider detail'})
        return httpx2.Response(200, json=answer())
    client = ModelClient('secret', transport=httpx2.MockTransport(handle))
    try:
        decision = client.decide({}, deadline=asyncio.get_running_loop().time() + 3)
        if attempts == 2:
            assert await decision == answer()
        else:
            with pytest.raises(DirectorError) as exc:
                await decision
            assert exc.value.message == f'OpenRouter Decisions returned HTTP {status}. Attempts: 1.'
        assert len(calls) == attempts
    finally:
        await client.close()
