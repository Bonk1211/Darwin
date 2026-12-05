import asyncio
from app.narration import RegisteredAudio, publish_narration


def run_case(*, failure=False, obsolete=False, audio_url="/assets/audio_1.mp3"):
    emitted = []
    checks = 0
    async def current():
        nonlocal checks
        checks += 1
        return not (obsolete and checks > 1)
    async def synthesize(text):
        assert text == 'The seal is yours.'
        if failure:
            raise RuntimeError('Provider unavailable')
        return b'audio'
    async def register(data):
        assert data == b'audio'
        return RegisteredAudio('audio_1', audio_url)
    async def publish(kind, payload):
        emitted.append((kind, payload))
    result = asyncio.run(publish_narration(
        approved_text='The seal is yours.', dialogue_id='line1', speaker_id='guide',
        branch_id='branch1', requires_revision=5, synthesize=synthesize,
        register=register, is_current=current, publish=publish,
    ))
    return result, emitted


def test_narration_registers_audio():
    result, emitted = run_case()
    assert result.asset_id == 'audio_1'
    assert emitted[0][1]['audio_url'] == '/assets/audio_1.mp3'


def test_narration_failure_preserves_caption():
    result, emitted = run_case(failure=True)
    assert result is None
    assert emitted[0][0] == 'dialogue.ready'
    assert emitted[0][1]['audio_url'] is None
    assert emitted[0][1]['text'] == 'The seal is yours.'


def test_obsolete_narration_is_cancelled():
    result, emitted = run_case(obsolete=True)
    assert result is None
    assert emitted == [('dialogue.cancelled', {'dialogue_id': 'line1'})]


def test_non_contract_audio_url_falls_back_to_caption():
    result, emitted = run_case(audio_url='https://external.invalid/voice.mp3')
    assert result is None
    assert emitted[0][1]['audio_url'] is None
