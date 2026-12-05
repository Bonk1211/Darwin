import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app import audio_assets
from app.audio_assets import AudioAssets


def test_audio_is_content_addressed_and_survives_registry_recreation(tmp_path):
    data = b'generated audio content'
    assets = AudioAssets(tmp_path / 'audio')
    registered = assets.register(data)
    expected_id = 'audio_' + hashlib.sha256(data).hexdigest()
    assert registered.asset_id == expected_id
    assert registered.url == f'/assets/{expected_id}.mp3'
    assert AudioAssets(assets.root).path(expected_id).read_bytes() == data
    other = assets.register(b'different audio')
    assert other.asset_id != expected_id


def test_register_publishes_complete_file_by_atomic_replace(tmp_path, monkeypatch):
    data = b'complete audio before publication'
    replace = audio_assets.os.replace
    publications = []

    def inspect(source, destination):
        source, destination = Path(source), Path(destination)
        assert source.parent == destination.parent == tmp_path
        assert source.read_bytes() == data
        assert not destination.exists()
        publications.append(destination)
        replace(source, destination)

    monkeypatch.setattr(audio_assets.os, 'replace', inspect)
    assets = AudioAssets(tmp_path)
    registered = assets.register(data)
    assert publications == [assets.path(registered.asset_id)]
    assert list(tmp_path.iterdir()) == publications


def test_duplicate_content_does_not_rewrite_existing_asset(tmp_path, monkeypatch):
    assets = AudioAssets(tmp_path)
    first = assets.register(b'same audio')

    def unexpected(*args):
        raise AssertionError('An existing asset must not be republished')

    monkeypatch.setattr(audio_assets.os, 'replace', unexpected)
    assert assets.register(b'same audio') == first
    assert len(list(tmp_path.iterdir())) == 1


def test_failed_publish_cleans_temporary_file_and_can_retry(tmp_path, monkeypatch):
    assets = AudioAssets(tmp_path)

    def fail(*args):
        raise OSError('Disk write failed')

    with monkeypatch.context() as patch:
        patch.setattr(audio_assets.os, 'replace', fail)
        with pytest.raises(OSError, match='Disk write failed'):
            assets.register(b'audio')
    assert not list(tmp_path.iterdir())
    registered = assets.register(b'audio')
    assert assets.path(registered.asset_id).read_bytes() == b'audio'


@pytest.mark.parametrize('asset_id', [
    '../outside', '../../outside', 'audio_' + 'a' * 64 + '/../outside',
    'audio_' + 'a' * 64 + '.mp3', 'audio_' + 'A' * 64,
    'audio_' + 'a' * 63, 'audio_' + 'a' * 65, 'audio_%2e%2e%2foutside',
    '/etc/passwd', '',
])
def test_asset_lookup_rejects_paths_and_noncanonical_ids(tmp_path, asset_id):
    assert AudioAssets(tmp_path).path(asset_id) is None


def test_missing_asset_or_directory_is_not_served(tmp_path):
    assets = AudioAssets(tmp_path)
    asset_id = 'audio_' + 'a' * 64
    assert assets.path(asset_id) is None
    (tmp_path / f'{asset_id}.mp3').mkdir()
    assert assets.path(asset_id) is None


@pytest.mark.parametrize('data', [b'', bytes(20 * 1024 * 1024 + 1)])
def test_empty_and_oversized_audio_never_create_storage(tmp_path, data):
    root = tmp_path / 'audio'
    with pytest.raises(ValueError):
        AudioAssets(root).register(data)
    assert not root.exists()


def test_parallel_identical_assets_leave_one_complete_file(tmp_path):
    assets = AudioAssets(tmp_path)
    data = b'audio frame' * 1000
    with ThreadPoolExecutor(max_workers=4) as pool:
        registered = list(pool.map(assets.register, [data] * 8))
    assert len({entry.asset_id for entry in registered}) == 1
    path = assets.path(registered[0].asset_id)
    assert path.read_bytes() == data
    assert list(tmp_path.iterdir()) == [path]
