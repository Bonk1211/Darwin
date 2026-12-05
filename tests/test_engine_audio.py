import asyncio
from unittest.mock import AsyncMock

from app.agent_team import AgentTeam
from app.agents import NarrativeBatch
from app.audio import AudioError, AudioResponse, MUSIC_MODEL, SPEECH_MODEL
from app.audio_assets import AudioAssets
from app.contracts import AgentTaskRecord
from app.engine import rec
from app.model_router import ModelPool
from test_audio import mp3
from test_engine import LINE_NOW, awaiting, gens, load, make, of_type


class Audio:
    def __init__(self, *, failure=False, during_music=None):
        self.failure = failure
        self.during_music = during_music
        self.speech_calls = []
        self.music_calls = []

    async def synthesize(self, text, *, deadline):
        self.speech_calls.append(text)
        if self.failure:
            raise AudioError('AUDIO_UNAVAILABLE', 'Audio provider request failed.')
        return AudioResponse(mp3(), SPEECH_MODEL, 'speech-test', None)

    async def compose(self, context, *, deadline):
        self.music_calls.append(context)
        if self.failure:
            raise AudioError('AUDIO_UNAVAILABLE', 'Audio provider request failed.')
        if self.during_music:
            await self.during_music()
        return AudioResponse(mp3(), MUSIC_MODEL, 'music-test', {'cost': .04})

    async def close(self):
        pass


def attach_audio(api, tmp_path, audio):
    api.engine.audio_assets = AudioAssets(tmp_path / 'audio')
    api.engine.team = AgentTeam(AsyncMock(), ModelPool(), audio=audio)


def add_line(api, generation):
    index = next(i for i, candidate in enumerate(generation.candidates)
                 if candidate.candidate_id == generation.selection.selected_candidate_id)
    batch = NarrativeBatch(items=[{'key': ('a', 'b')[index], 'lines': [LINE_NOW]}])
    api.run(api.engine._accept_agent_narrative, api.sid, generation.generation_id, batch)


def activation(api):
    return next(event for event in api.run(api.store.events_after, api.sid, 0, 10000)
                if event.type == 'scene.activated')


def trace(api, generation):
    return api.client.get(f'{api.base}/generations/{generation.generation_id}/agents').json()


def test_caption_is_immediate_then_upgraded_and_audio_is_served(make, tmp_path):
    api = make(); api.create(); api.drain(); generation = gens(api)[0]
    audio = Audio(); attach_audio(api, tmp_path, audio)
    before = api.snapshot()['revision']
    add_line(api, generation)
    [caption] = of_type(api, 'dialogue.ready')
    assert caption['payload']['audio_url'] is None and audio.speech_calls == []
    api.drain()
    first, upgrade = of_type(api, 'dialogue.ready')
    assert first['payload']['dialogue_id'] == upgrade['payload']['dialogue_id']
    assert upgrade['payload']['text'] == LINE_NOW['text']
    response = api.client.get(upgrade['payload']['audio_url'])
    assert response.status_code == 200 and response.content == mp3()
    assert response.headers['content-type'] == 'audio/mpeg'
    assert 'immutable' in response.headers['cache-control']
    assert api.client.get('/assets/audio_missing.mp3').status_code == 404
    assert api.snapshot()['revision'] == before
    assert len(audio.speech_calls) == 1
    assert trace(api, generation)['tasks'][-1]['requested_model'] == SPEECH_MODEL


def test_music_survives_snapshot_refresh_without_new_generation(make, tmp_path):
    api = make(); api.create(); api.drain(); generation = gens(api)[0]
    audio = Audio(); attach_audio(api, tmp_path, audio)
    before = api.snapshot()['revision']
    api.run(api.engine._compose_music, api.sid, activation(api))
    [ready] = of_type(api, 'music.ready')
    assert api.snapshot()['background_music'] == ready['payload']
    assert api.snapshot()['background_music']['generation_id'] == generation.generation_id
    assert len(audio.music_calls) == 1
    assert api.snapshot()['revision'] == before
    assert api.client.get(ready['payload']['audio_url']).content == mp3()
    assert trace(api, generation)['tasks'][-1]['cost_usd'] == .04


def test_optional_audio_failures_preserve_captions_and_active_world(make, tmp_path):
    api = make(); api.create(); api.drain(); generation = gens(api)[0]
    attach_audio(api, tmp_path, Audio(failure=True))
    before = api.snapshot()['revision']
    add_line(api, generation); api.drain()
    api.run(api.engine._compose_music, api.sid, activation(api))
    [caption] = of_type(api, 'dialogue.ready')
    assert caption['payload']['audio_url'] is None
    assert of_type(api, 'music.ready') == []
    snapshot = api.snapshot()
    assert snapshot['revision'] == before and snapshot['active_generation_id'] == generation.generation_id
    assert snapshot['background_music'] is None
    assert all(task['status'] == 'failed' for task in trace(api, generation)['tasks'])
    assert trace(api, generation)['status'] == 'completed'


def test_completed_generation_audio_is_cancelled_on_replacement_activation(make):
    api = make(); pending = awaiting(api); old = gens(api)[0]

    async def mark_completed(state, now):
        return None, [await api.engine._commit(api.sid, state, None, [], now, reason='agent_trace',
                                              generations=[rec(old, status='completed', superseded_reason=None)])]

    api.run(api.engine._locked, api.sid, mark_completed)
    started, cancelled = asyncio.Event(), asyncio.Event()

    async def long_audio():
        started.set()
        try:
            await asyncio.Future()
        finally:
            cancelled.set()

    async def start():
        api.engine.autorun = True
        api.engine._schedule_audio(api.sid, old.generation_id, 'music', long_audio)
        await asyncio.wait_for(started.wait(), 1)

    async def wait_cancelled():
        await asyncio.wait_for(cancelled.wait(), 1)

    api.run(start)
    assert load(api, pending).status_code == 202
    api.run(wait_cancelled)
    assert not any(key[1] == old.generation_id for key in api.engine._audio_tasks)


def test_late_music_result_is_discarded_after_supersession(make, tmp_path):
    api = make(); api.create(); api.drain(); generation = gens(api)[0]

    async def supersede():
        async def change(state, now):
            return None, [await api.engine._supersede(api.sid, state, now, generation, 'Test supersession')]
        await api.engine._locked(api.sid, change)

    audio = Audio(during_music=supersede); attach_audio(api, tmp_path, audio)
    api.run(api.engine._compose_music, api.sid, activation(api))
    assert len(audio.music_calls) == 1 and of_type(api, 'music.ready') == []
    assert api.snapshot()['background_music'] is None
    assert not api.engine.audio_assets.root.exists()
    assert trace(api, generation)['status'] == 'cancelled'


def test_media_cannot_erase_failed_core_trace(make):
    api = make(); api.create(); api.drain(); generation = gens(api)[0]
    core = AgentTaskRecord(task_id='core', role='narrative', attempt=1, status='failed', requested_model='openai/test')
    api.run(api.engine._record_agent_task, api.sid, generation.generation_id, core)
    api.run(api.engine._team_status, api.sid, generation.generation_id, 'failed')
    media = AgentTaskRecord(task_id='music', role='composer', attempt=1, status='running', requested_model=MUSIC_MODEL)
    api.run(api.engine._record_agent_task, api.sid, generation.generation_id, media)
    assert trace(api, generation)['status'] == 'failed'
    api.run(api.engine._record_agent_task, api.sid, generation.generation_id, media.model_copy(update={'status': 'succeeded'}))
    assert trace(api, generation)['status'] == 'failed'


def test_speech_parent_is_narrative_writer_not_earlier_speech(make):
    api = make(); api.create(); api.drain(); generation = gens(api)[0]
    for task_id, model in [('writer', 'openai/test'), ('first_speech', SPEECH_MODEL)]:
        task = AgentTaskRecord(task_id=task_id, role='narrative', attempt=1, status='succeeded', requested_model=model)
        api.run(api.engine._record_agent_task, api.sid, generation.generation_id, task)
    assert api.run(api.engine._audio_parent, api.sid, generation.generation_id, 'narrative') == 'writer'
