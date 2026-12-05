"""Member 4 optional narration adapter; no credentials or provider calls in the browser.

Member 2 supplies the approved text, synthesis provider, asset registry and event
publisher. This module does not activate scenes or mutate gameplay.
"""
import asyncio
from app.contracts import DialogueReadyPayload, DialogueCancelledPayload
from collections.abc import Awaitable, Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class RegisteredAudio:
    asset_id: str
    url: str


async def publish_narration(
    *, approved_text: str, dialogue_id: str, speaker_id: str,
    branch_id: str, requires_revision: int,
    synthesize: Callable[[str], Awaitable[bytes]],
    register: Callable[[bytes], Awaitable[RegisteredAudio]],
    is_current: Callable[[], Awaitable[bool]],
    publish: Callable[[str, dict], Awaitable[None]],
    timeout_seconds: float = 15,
) -> RegisteredAudio | None:
    """Publish captions even when TTS fails; suppress superseded dialogue.

    The caller owns idempotency by dialogue_id and serializes publication with
    branch supersession. register must return a browser-accessible asset URL.
    No raw provider error or credential is published.
    """
    if not approved_text.strip() or len(approved_text) > 1000:
        raise ValueError("Approved dialogue must contain 1–1000 characters")
    if not await is_current():
        return None
    caption = DialogueReadyPayload(
        dialogue_id=dialogue_id, speaker_id=speaker_id, text=approved_text,
        audio_url=None, requires_revision=requires_revision, branch_id=branch_id,
    )
    audio = None
    try:
        async with asyncio.timeout(timeout_seconds):
            data = await synthesize(approved_text)
            if not data:
                raise ValueError("Empty audio")
            audio = await register(data)
            caption = DialogueReadyPayload(**{**caption.model_dump(), "audio_url": audio.url})
    except Exception:
        # Optional audio never turns a valid caption into a scene failure.
        audio = None
    if not await is_current():
        await publish("dialogue.cancelled", DialogueCancelledPayload(dialogue_id=dialogue_id).model_dump())
        return None
    await publish("dialogue.ready", caption.model_dump())
    return audio
