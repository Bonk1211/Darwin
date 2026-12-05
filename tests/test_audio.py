import asyncio
import base64
import json

import httpx2
import pytest

from app import audio
from app.audio import AudioClient, AudioError, MUSIC_MODEL, SPEECH_MODEL


def mp3():
    # Two complete MPEG-1 Layer III frames at 128 kbps / 44.1 kHz.
    return (b'\xff\xfb\x90\x00' + bytes(413)) * 2


def sse(*events, done=True):
    body = ''.join('data: ' + json.dumps(event) + '\r\n\r\n' for event in events)
    return (body + ('data: [DONE]\r\n\r\n' if done else '')).encode()


def music_event(data, **extra):
    return {'choices': [{'delta': {'audio': {'data': data}}}], **extra}


class Chunks(httpx2.AsyncByteStream):
    def __init__(self, chunks):
        self.chunks = chunks

    async def __aiter__(self):
        for chunk in self.chunks:
            yield chunk


def deadline():
    return asyncio.get_running_loop().time() + 5


@pytest.mark.asyncio
async def test_speech_uses_approved_text_fixed_provider_and_returns_validated_mp3():
    def handle(request):
        assert str(request.url) == 'https://openrouter.ai/api/v1/audio/speech'
        assert request.headers['authorization'] == 'Bearer secret'
        assert json.loads(request.content) == {
            'model': SPEECH_MODEL, 'input': 'The bridge is yours.', 'voice': 'george',
            'response_format': 'mp3', 'provider': {'only': ['elevenlabs'], 'allow_fallbacks': False},
        }
        return httpx2.Response(200, content=mp3(), headers={'X-Generation-Id': 'gen-tts-123'})
    client = AudioClient('secret', transport=httpx2.MockTransport(handle))
    try:
        result = await client.synthesize('The bridge is yours.', deadline=deadline())
        assert result.data == mp3()
        assert (result.actual_model, result.request_id, result.usage) == (SPEECH_MODEL, 'gen-tts-123', None)
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_music_handles_fragmented_sse_and_base64_and_detects_mp3_despite_requested_wav():
    encoded = base64.b64encode(mp3()).decode()
    body = b': keepalive\r\n\r\n' + sse(
        music_event(encoded[:5], id='gen-music-123', model=MUSIC_MODEL),
        music_event(encoded[5:]),
        {'choices': [{'delta': {}, 'finish_reason': 'stop'}],
         'usage': {'prompt_tokens': 20, 'cost': .04, 'raw': 'secret', 'total_tokens': float('inf')}},
    )
    def handle(request):
        assert request.url.path == '/api/v1/chat/completions'
        payload = json.loads(request.content)
        assert payload['model'] == MUSIC_MODEL
        assert payload['provider'] == {'only': ['google-ai-studio'], 'allow_fallbacks': False}
        assert payload['stream'] and payload['modalities'] == ['text', 'audio']
        assert payload['audio'] == {'format': 'wav'}
        assert payload['messages'][0]['content'].endswith('A calm ruined temple.')
        return httpx2.Response(200, stream=Chunks([body[i:i + 7] for i in range(0, len(body), 7)]))
    client = AudioClient('secret', transport=httpx2.MockTransport(handle))
    try:
        result = await client.compose('A calm ruined temple.', deadline=deadline())
        assert result.data == mp3()
        assert result.actual_model == MUSIC_MODEL and result.request_id == 'gen-music-123'
        assert result.usage == {'prompt_tokens': 20, 'cost': .04}
    finally:
        await client.close()


def test_multiline_sse_event_and_id3_tag_are_supported():
    tagged = b'ID3\x04\x00\x00\x00\x00\x00\x03abc' + mp3()
    event = json.dumps(music_event(base64.b64encode(tagged).decode()), indent=2)
    body = ('\n'.join('data: ' + line for line in event.splitlines()) + '\n\ndata: [DONE]\n\n').encode()
    assert audio._music_result(body)[0] == tagged


@pytest.mark.parametrize('body', [
    b'', b'RIFF' + bytes(1000), b'ID3', b'ID3\x04\x00\x00\x80\x00\x00\x00',
    mp3()[:-1], mp3()[:417], b'\xff\xfb\xf0\x00' + bytes(1000),
    b'{"error":"secret"}',
])
def test_invalid_or_truncated_mp3_is_rejected(body):
    with pytest.raises(AudioError) as error:
        audio._validate_mp3(body)
    assert error.value.code == 'AUDIO_MALFORMED'
    assert 'secret' not in error.value.message


@pytest.mark.parametrize('body', [
    sse(music_event('not base64!')),
    sse(music_event(base64.b64encode(mp3()).decode()), done=False),
    sse({'error': {'message': 'secret'}}),
    sse({'choices': [{'finish_reason': 'length'}]}),
    sse({'choices': [{'delta': {'audio': {'data': ['secret']}}}]}),
    b'data: {invalid}\n\n', b'data: \xff\n\n',
])
def test_music_errors_and_incomplete_streams_are_rejected_without_provider_details(body):
    with pytest.raises(AudioError) as error:
        audio._music_result(body)
    assert 'secret' not in error.value.message


@pytest.mark.asyncio
@pytest.mark.parametrize('method,limit_name', [('synthesize', 'MAX_SPEECH_BYTES'), ('compose', 'MAX_MUSIC_BYTES')])
async def test_response_byte_limit_stops_stream(method, limit_name, monkeypatch):
    monkeypatch.setattr(audio, limit_name, 10)
    client = AudioClient('secret', transport=httpx2.MockTransport(
        lambda request: httpx2.Response(200, stream=Chunks([b'123456', b'789012']))))
    try:
        with pytest.raises(AudioError) as error:
            await getattr(client, method)('Approved content.', deadline=deadline())
        assert error.value.code == 'AUDIO_TOO_LARGE'
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_slow_response_obeys_total_deadline():
    async def stall(request):
        await asyncio.sleep(1)
    client = AudioClient('secret', transport=httpx2.MockTransport(stall))
    try:
        with pytest.raises(AudioError) as error:
            await asyncio.wait_for(client.compose('Approved context.', deadline=asyncio.get_running_loop().time() + .01), .5)
        assert error.value.code == 'AUDIO_TIMEOUT'
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_expired_deadline_never_calls_provider():
    def unexpected(request):
        raise AssertionError('No provider request expected')
    client = AudioClient('secret', transport=httpx2.MockTransport(unexpected))
    try:
        with pytest.raises(AudioError) as error:
            await client.synthesize('Approved line.', deadline=0)
        assert error.value.code == 'AUDIO_TIMEOUT'
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_provider_failure_is_not_retried_or_exposed():
    requests = []
    def handle(request):
        requests.append(request)
        return httpx2.Response(503, json={'error': 'secret raw provider payload'})
    client = AudioClient('secret', transport=httpx2.MockTransport(handle))
    try:
        with pytest.raises(AudioError) as error:
            await client.synthesize('Approved line.', deadline=deadline())
        assert error.value.code == 'AUDIO_UNAVAILABLE'
        assert 'secret' not in error.value.message and len(requests) == 1
    finally:
        await client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('method,text', [('synthesize', ''), ('synthesize', 'a' * 1001), ('compose', ' '), ('compose', 'a' * 4001)])
async def test_invalid_inputs_never_call_provider(method, text):
    def unexpected(request):
        raise AssertionError('No provider request expected')
    client = AudioClient('secret', transport=httpx2.MockTransport(unexpected))
    try:
        with pytest.raises(ValueError):
            await getattr(client, method)(text, deadline=deadline())
    finally:
        await client.close()
