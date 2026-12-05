"""Content-addressed MP3 files; generated audio never shares the frontend bundle directory."""
import hashlib
import os
from pathlib import Path
import re
import tempfile

from app.narration import RegisteredAudio


class AudioAssets:
    def __init__(self, root: Path | None = None):
        self.root = root or Path(__file__).resolve().parents[2] / 'runtime' / 'audio'

    def register(self, data: bytes) -> RegisteredAudio:
        if not data or len(data) > 20 * 1024 * 1024:
            raise ValueError('Audio asset must contain at most 20 MiB.')
        asset_id = 'audio_' + hashlib.sha256(data).hexdigest()
        self.root.mkdir(parents=True, exist_ok=True)
        destination = self.root / f'{asset_id}.mp3'
        if not destination.exists():
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as output:
                    temporary = Path(output.name)
                    output.write(data)
                os.replace(temporary, destination)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
        return RegisteredAudio(asset_id, f'/assets/{asset_id}.mp3')

    def path(self, asset_id: str) -> Path | None:
        if re.fullmatch(r'audio_[a-f0-9]{64}', asset_id) is None:
            return None
        path = self.root / f'{asset_id}.mp3'
        return path if path.is_file() else None
