"""Optional OpenRouter audio generation from already-approved game content."""
import asyncio
import base64
import binascii
import json
import re
from dataclasses import dataclass

import httpx2


SPEECH_MODEL = 'elevenlabs/eleven-v4'
MUSIC_MODEL = 'google/lyria-3-clip-preview'
MAX_SPEECH_BYTES = 2 * 1024 * 1024
MAX_MUSIC_BYTES = 20 * 1024 * 1024


class AudioError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class AudioResponse:
    data: bytes
    actual_model: str | None
    request_id: str | None
    usage: dict | None


def _check_deadline(deadline: float):
    if asyncio.get_running_loop().time() >= deadline:
        raise AudioError('AUDIO_TIMEOUT', 'Audio generation exceeded its deadline.')


def _validate_mp3(data: bytes) -> bytes:
    # shortcut: checks MP3 framing, not decoded sound; add decoding for audio quality validation.
    offset = 0
    if data.startswith(b'ID3'):
        if len(data) < 10 or data[3] not in (2, 3, 4) or any(byte & 128 for byte in data[6:10]):
            raise AudioError('AUDIO_MALFORMED', 'Audio contains an invalid MP3 tag.')
        offset = 10 + sum(byte << shift for byte, shift in zip(data[6:10], (21, 14, 7, 0)))
        if data[3] == 4 and data[5] & 16:
            offset += 10
    frames = 0
    while offset < len(data):
        if len(data) - offset == 128 and data[offset:offset + 3] == b'TAG':
            break
        header = data[offset:offset + 4]
        if len(header) != 4 or header[0] != 255 or header[1] & 224 != 224:
            raise AudioError('AUDIO_MALFORMED', 'Provider did not return a complete MP3.')
        version, layer = (header[1] >> 3) & 3, (header[1] >> 1) & 3
        bitrate_index, rate_index = header[2] >> 4, (header[2] >> 2) & 3
        if version == 1 or layer != 1 or bitrate_index in (0, 15) or rate_index == 3:
            raise AudioError('AUDIO_MALFORMED', 'Provider returned unsupported MP3 framing.')
        rates = (32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320) if version == 3 else (8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
        sample_rate = (44100, 48000, 32000)[rate_index] // (1 if version == 3 else 2 if version == 2 else 4)
        frame_size = (144 if version == 3 else 72) * rates[bitrate_index - 1] * 1000 // sample_rate + ((header[2] >> 1) & 1)
        offset += frame_size
        if offset > len(data):
            raise AudioError('AUDIO_MALFORMED', 'Provider returned a truncated MP3.')
        frames += 1
    if frames < 2:
        raise AudioError('AUDIO_MALFORMED', 'Provider returned no playable MP3 frames.')
    return data


def _music_result(body: bytes) -> tuple[bytes, dict]:
    try:
        text = body.decode('utf-8')
        events, pending, done = [], [], False
        for line in text.splitlines() + ['']:
            if not line:
                if pending:
                    value = '\n'.join(pending)
                    if value == '[DONE]':
                        done = True
                    else:
                        events.append(json.loads(value))
                    pending = []
            elif line.startswith('data:'):
                pending.append(line[5:].removeprefix(' '))
        chunks, metadata, stopped = [], {}, False
        for event in events:
            if not isinstance(event, dict) or event.get('error'):
                raise AudioError('AUDIO_UNAVAILABLE', 'Music provider could not complete the request.')
            for key in ('id', 'model', 'usage'):
                if event.get(key) is not None:
                    metadata[key] = event[key]
            for choice in event.get('choices', []):
                finish = choice.get('finish_reason')
                if finish and finish != 'stop':
                    raise AudioError('AUDIO_MALFORMED', 'Music generation ended before completion.')
                stopped = stopped or finish == 'stop'
                message = choice.get('delta') or choice.get('message') or {}
                audio = message.get('audio') or {}
                if audio.get('data'):
                    chunks.append(audio['data'])
        if not chunks or not (done or stopped):
            raise AudioError('AUDIO_MALFORMED', 'Music response contained no completed audio.')
        return _validate_mp3(base64.b64decode(''.join(chunks), validate=True)), metadata
    except (UnicodeError, ValueError, TypeError, AttributeError, RecursionError, binascii.Error):
        raise AudioError('AUDIO_MALFORMED', 'Music response was not valid streamed audio.') from None


class AudioClient:
    def __init__(self, api_key: str, *, transport=None):
        self._key = api_key
        self._http = httpx2.AsyncClient(transport=transport, timeout=60)

    async def close(self):
        await self._http.aclose()

    async def _request(self, path: str, payload: dict, *, deadline: float, limit: int):
        _check_deadline(deadline)
        try:
            async with asyncio.timeout_at(deadline):
                async with self._http.stream('POST', 'https://openrouter.ai/api/v1' + path,
                    headers={'Authorization': 'Bearer ' + self._key}, json=payload) as response:
                    response.raise_for_status()
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        if len(body) + len(chunk) > limit:
                            raise AudioError('AUDIO_TOO_LARGE', 'Audio response exceeded its size limit.')
                        body.extend(chunk)
                    return bytes(body), response.headers.get('X-Generation-Id')
        except (TimeoutError, httpx2.TimeoutException):
            raise AudioError('AUDIO_TIMEOUT', 'Audio generation exceeded its deadline.') from None
        except httpx2.HTTPError:
            raise AudioError('AUDIO_UNAVAILABLE', 'Audio provider request failed.') from None

    def _identifier(self, value) -> str | None:
        if isinstance(value, str) and self._key not in value and re.fullmatch(r'[\w./:-]{1,200}', value):
            return value
        return None

    async def synthesize(self, approved_text: str, *, deadline: float) -> AudioResponse:
        if not isinstance(approved_text, str) or not approved_text.strip() or len(approved_text) > 1000:
            raise ValueError('Approved dialogue must contain 1–1000 characters.')
        body, request_id = await self._request('/audio/speech', {
            'model': SPEECH_MODEL, 'input': approved_text, 'voice': 'george', 'response_format': 'mp3',
            'provider': {'only': ['elevenlabs'], 'allow_fallbacks': False},
        }, deadline=deadline, limit=MAX_SPEECH_BYTES)
        data = _validate_mp3(body)
        _check_deadline(deadline)
        return AudioResponse(data, SPEECH_MODEL, self._identifier(request_id), None)

    async def compose(self, approved_context: str, *, deadline: float) -> AudioResponse:
        if not isinstance(approved_context, str) or not approved_context.strip() or len(approved_context) > 4000:
            raise ValueError('Approved music context must contain 1–4000 characters.')
        body, request_id = await self._request('/chat/completions', {
            'model': MUSIC_MODEL,
            'messages': [{'role': 'user', 'content': 'Generate a 30-second instrumental fantasy game background cue for the scene below. No vocals or speech. Keep it unobtrusive under dialogue.\n\n' + approved_context}],
            'modalities': ['text', 'audio'], 'audio': {'format': 'wav'}, 'stream': True,
            'provider': {'only': ['google-ai-studio'], 'allow_fallbacks': False},
        }, deadline=deadline, limit=MAX_MUSIC_BYTES)
        data, metadata = _music_result(body)
        usage = metadata.get('usage')
        safe_usage = {key: value for key, value in usage.items()
                      if key in ('prompt_tokens', 'completion_tokens', 'total_tokens', 'cost')
                      and type(value) in (int, float) and 0 <= value <= 1e12} if isinstance(usage, dict) else None
        _check_deadline(deadline)
        return AudioResponse(data, self._identifier(metadata.get('model')) or MUSIC_MODEL,
                             self._identifier(metadata.get('id')) or self._identifier(request_id), safe_usage)
