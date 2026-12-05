import asyncio
import copy
import json
import httpx2
import pytest
from pydantic import BaseModel

from app.model_client import ModelClient
from app.model_router import ModelPool, ModelRouter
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
    assert set(json.loads(requests[0].content)['questions'])=={'director','builder','narrative'}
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
