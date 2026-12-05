"""Shared OpenRouter transport; every paid request is explicit and bounded."""
import asyncio
from dataclasses import dataclass
from typing import Any

import httpx2
from openai import AsyncOpenAI, OpenAIError
from pydantic import BaseModel, ValidationError
from app.director import DirectorError, _redact, _secret_values


@dataclass
class ModelResponse:
    parsed: BaseModel
    actual_model: str | None
    request_id: str | None
    usage: dict[str, Any] | None


class ModelClient:
    def __init__(self, api_key: str, *, transport=None):
        self._key = api_key
        self._http = httpx2.AsyncClient(transport=transport, timeout=30)
        self._sdk = AsyncOpenAI(api_key=api_key, base_url='https://openrouter.ai/api/v1',
                                http_client=self._http, max_retries=0)

    async def close(self):
        await self._sdk.close()

    async def decide(self, payload: dict, *, deadline: float) -> dict:
        try:
            async with asyncio.timeout_at(deadline):
                response = await self._http.post('https://openrouter.ai/api/alpha/decisions',
                    headers={'Authorization': f'Bearer {self._key}'}, json=payload)
                response.raise_for_status()
                return response.json()
        except TimeoutError:
            raise DirectorError('DIRECTOR_TIMEOUT', 'OpenRouter Decisions exceeded its routing deadline.') from None
        except (httpx2.HTTPError, ValueError):
            raise DirectorError('DIRECTOR_UNAVAILABLE', 'OpenRouter Decisions request failed.') from None

    async def generate(self, model: str, instructions: str, payload: dict, output_type: type[BaseModel], *, deadline: float) -> ModelResponse:
        import json
        try:
            async with asyncio.timeout_at(deadline):
                response = await self._sdk.responses.parse(model=model, instructions=instructions,
                    input=[{'role':'user','content':json.dumps(payload)}], text_format=output_type,
                    store=False, max_output_tokens=3500)
        except TimeoutError:
            raise DirectorError('DIRECTOR_TIMEOUT', 'Agent exceeded the shared deadline.') from None
        except ValidationError as error:
            errors = error.errors(include_input=False, include_context=False, include_url=False)
            details = '; '.join(f"{'.'.join(map(str, item['loc'])) or 'output'}: {item['msg']}" for item in errors[:6])
            details = _redact(details, [self._key, *_secret_values()])
            raise DirectorError('DIRECTOR_MALFORMED', ('Agent output did not match its schema: ' + details)[:1000]) from None
        except ValueError:
            raise DirectorError('DIRECTOR_MALFORMED', 'Agent output was not valid structured JSON.') from None
        except OpenAIError:
            raise DirectorError('DIRECTOR_UNAVAILABLE', 'OpenRouter agent request failed.') from None
        for item in getattr(response, 'output', []) or []:
            if getattr(item, 'type', None) == 'message':
                if any(getattr(part, 'type', None) == 'refusal' for part in item.content):
                    raise DirectorError('DIRECTOR_REFUSED', 'Agent refused the request.')
        if getattr(response, 'status', None) == 'incomplete':
            reason = getattr(getattr(response, 'incomplete_details', None), 'reason', None)
            reason = reason if reason in ('max_output_tokens', 'content_filter') else 'unknown'
            if reason == 'content_filter':
                raise DirectorError('DIRECTOR_REFUSED', 'Agent response was blocked (content_filter).')
            raise DirectorError('DIRECTOR_MALFORMED', f'Agent response was incomplete ({reason}).')
        if response.output_parsed is None:
            raise DirectorError('DIRECTOR_MALFORMED', 'Agent returned no structured output.')
        return ModelResponse(response.output_parsed, response.model, response.id,
                             response.usage.model_dump() if response.usage else None)
