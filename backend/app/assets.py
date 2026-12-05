"""Build-result validation, immutable publication and AssetManifest construction (Phase 4).

Trust boundary: a `BuildResult` is untrusted builder output. Before anything becomes visible it must
name the request's exact job/asset IDs, point at a regular file inside that job's server-chosen
output directory, stay within the byte/triangle budgets, report finite bounds that fit the approved
spec, and contain a structurally valid glTF 2.0 binary (GLB) whose header length matches the file.

Publication copies the bytes to `<asset_dir>/<asset_id>.glb` through a temporary file and an atomic
rename, so a reader never sees a partial file, then registers the SHA-256 in the store. Published
assets are immutable: the same ID with different bytes is refused.

The manifest's placement, anchors, collision boxes and walkable regions are derived from the
approved plan (socket/entity transform and asset spec), never from mesh appearance.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import struct
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.contracts import (
    Anchors, AssetManifest, BuildRequest, BuildResult, CandidatePlan, CollisionBox, Entity, Transform,
)
from app.scenario import SCENARIO, BridgeSocket

GLB_MAGIC = b'glTF'
GLB_VERSION = 2
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942
# Proposed fit tolerances between the approved spec and the builder's reported bounds (metres).
EXTENT_TOLERANCE_M = 0.25
BRIDGE_EXTRA_HEIGHT_M = 1.5  # railings may rise above the deck
ANCHOR_TOLERANCE_M = 0.05
RAILING_HEIGHT_M = 1.0
RAILING_THICKNESS_M = 0.1


class AssetRejected(Exception):
    """A build result that must not be published. `code` is stable; `message` is safe to show."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message[:1000]


@dataclass(frozen=True)
class PublishedAsset:
    asset_id: str
    sha256: str
    byte_size: int


def glb_problems(data: bytes) -> list[str]:
    """Structural GLB checks: header magic/version/length, a leading JSON chunk with asset.version
    2.0, chunk bounds and 4-byte alignment. Does not render or trust geometry."""
    if len(data) < 20:
        return ['file is too small to be a GLB']
    magic, version, length = data[:4], *struct.unpack_from('<II', data, 4)
    problems = []
    if magic != GLB_MAGIC:
        problems.append('GLB magic is not glTF')
    if version != GLB_VERSION:
        problems.append(f'GLB version is {version}, expected 2')
    if length != len(data):
        problems.append(f'GLB header length {length} does not match file size {len(data)}')
    if problems:
        return problems
    offset, index, saw_json = 12, 0, False
    while offset < len(data):
        if offset + 8 > len(data):
            return ['truncated GLB chunk header']
        chunk_length, chunk_type = struct.unpack_from('<II', data, offset)
        start, end = offset + 8, offset + 8 + chunk_length
        if end > len(data):
            return ['GLB chunk extends past the end of the file']
        if chunk_length % 4:
            return ['GLB chunk length is not 4-byte aligned']
        if index == 0:
            if chunk_type != CHUNK_JSON:
                return ['first GLB chunk is not JSON']
            try:
                document = json.loads(data[start:end].decode('utf-8'))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return ['GLB JSON chunk is not valid JSON']
            if not isinstance(document, dict) or not isinstance(document.get('asset'), dict) \
                    or document['asset'].get('version') != '2.0':
                return ['GLB JSON chunk does not declare asset.version 2.0']
            saw_json = True
        elif index == 1 and chunk_type != CHUNK_BIN:
            return ['second GLB chunk is not BIN']
        offset, index = end, index + 1
    return [] if saw_json else ['GLB has no JSON chunk']


def _within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _spec_entity(candidate: CandidatePlan) -> Entity:
    spec = candidate.asset_spec
    entity = next((e for e in candidate.entities if spec is not None and e.template == spec.kind), None)
    if entity is None:
        raise AssetRejected('ASSET_PLAN_MISMATCH', 'The selected plan has no new entity matching its asset_spec.')
    return entity


def _socket(entity: Entity) -> BridgeSocket | None:
    return next((s for s in SCENARIO.sockets if s.entity_id == entity.entity_id), None)


def validate_result(result: BuildResult, request: BuildRequest, candidate: CandidatePlan, *, job_dir: Path) -> bytes:
    """Check an untrusted BuildResult against its request and plan; return the file bytes."""
    if result.job_id != request.job_id or result.asset_id != request.asset_id:
        raise AssetRejected('ASSET_ID_MISMATCH', f'Build result names job {result.job_id}/asset {result.asset_id}, '
                                                 f'expected {request.job_id}/{request.asset_id}.')
    root = job_dir.resolve()
    raw = Path(result.local_path)
    if not raw.is_absolute():
        raw = job_dir / raw
    if raw.is_symlink():
        raise AssetRejected('ASSET_PATH_INVALID', 'Build output must be a regular file, not a symlink.')
    path = raw.resolve()
    if not _within(path, root) or path == root:
        raise AssetRejected('ASSET_PATH_INVALID', 'Build output is outside the job output directory.')
    if path.suffix.lower() != '.glb' or not path.is_file():
        raise AssetRejected('ASSET_PATH_INVALID', 'Build output is not an existing .glb file in the job output directory.')
    size = path.stat().st_size
    if size > request.limits.max_bytes:
        raise AssetRejected('ASSET_TOO_LARGE', f'GLB is {size} bytes; the limit is {request.limits.max_bytes}.')
    if size != result.byte_size:
        raise AssetRejected('ASSET_SIZE_MISMATCH', f'Build reported {result.byte_size} bytes but the file has {size}.')
    if result.triangle_count > request.limits.max_triangles:
        raise AssetRejected('ASSET_TOO_MANY_TRIANGLES',
                            f'Build reported {result.triangle_count} triangles; the limit is {request.limits.max_triangles}.')
    bounds = [*result.bounds_m.min, *result.bounds_m.max, *result.anchors.entry, *result.anchors.exit]
    if not all(math.isfinite(v) for v in bounds):
        raise AssetRejected('ASSET_BOUNDS_INVALID', 'Build bounds or anchors are not finite.')
    _check_fit(result, request, candidate)
    data = path.read_bytes()
    if len(data) != size:
        raise AssetRejected('ASSET_SIZE_MISMATCH', 'The GLB changed while it was being read.')
    problems = glb_problems(data)
    if problems:
        raise AssetRejected('ASSET_NOT_GLB', 'Build output is not a valid GLB: ' + '; '.join(problems) + '.')
    return data


def _check_fit(result: BuildResult, request: BuildRequest, candidate: CandidatePlan) -> None:
    spec = request.spec
    extents = [hi - lo for lo, hi in zip(result.bounds_m.min, result.bounds_m.max)]
    tol = EXTENT_TOLERANCE_M
    if spec.kind == 'bridge':
        length, thickness, width = spec.dimensions_m
        if abs(extents[0] - length) > tol or abs(extents[2] - width) > tol or extents[1] > thickness + BRIDGE_EXTRA_HEIGHT_M:
            raise AssetRejected('ASSET_BOUNDS_MISMATCH',
                                f'Bridge bounds {[round(e, 3) for e in extents]} m do not fit the approved spec '
                                f'{list(spec.dimensions_m)} m (tolerance {tol} m).')
        expected = _anchors(candidate)
        for name, got, want in (('entry', result.anchors.entry, expected.entry), ('exit', result.anchors.exit, expected.exit)):
            if any(abs(a - b) > ANCHOR_TOLERANCE_M for a, b in zip(got, want)):
                raise AssetRejected('ASSET_ANCHOR_MISMATCH', f'Bridge {name} anchor {list(got)} does not match the socket anchor {list(want)}.')
    elif any(e > d + tol for e, d in zip(extents, spec.dimensions_m)):
        raise AssetRejected('ASSET_BOUNDS_MISMATCH',
                            f'{spec.kind} bounds {[round(e, 3) for e in extents]} m exceed the approved spec {list(spec.dimensions_m)} m.')


def _anchors(candidate: CandidatePlan) -> Anchors:
    """Local (asset-space) entry/exit anchors from the approved plan; bridges use the reserved socket."""
    entity = _spec_entity(candidate)
    socket = _socket(entity)
    if candidate.asset_spec.kind == 'bridge' and socket is not None:
        px, py, pz = entity.position
        return Anchors(entry=(socket.entry[0] - px, socket.entry[1] - py, socket.entry[2] - pz),
                       exit=(socket.exit[0] - px, socket.exit[1] - py, socket.exit[2] - pz))
    return Anchors(entry=(0.0, 0.0, 0.0), exit=(0.0, 0.0, 0.0))


def publish(data: bytes, asset_id: str, asset_dir: Path) -> PublishedAsset:
    """Write `<asset_dir>/<asset_id>.glb` atomically (temp file + rename). Refuses to replace an
    existing file with different bytes (assets are immutable)."""
    digest = hashlib.sha256(data).hexdigest()
    asset_dir.mkdir(parents=True, exist_ok=True)
    target = asset_dir / f'{asset_id}.glb'
    if target.exists():
        if target.is_symlink() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise AssetRejected('ASSET_IMMUTABLE', f'Asset {asset_id} already exists with different content.')
        return PublishedAsset(asset_id, digest, len(data))
    fd, temp = tempfile.mkstemp(prefix=f'.{asset_id}.', suffix='.tmp', dir=asset_dir)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, target)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return PublishedAsset(asset_id, digest, len(data))


def build_manifest(result: BuildResult, request: BuildRequest, candidate: CandidatePlan, published: PublishedAsset) -> AssetManifest:
    """Public manifest. Transform comes from the plan entity (the reserved socket for bridges);
    collision boxes and walkable regions are derived from the approved spec and socket."""
    entity = _spec_entity(candidate)
    spec = request.spec
    x, y, z = entity.position
    collision: list[CollisionBox] = []
    walkable: list[str] = []
    socket = _socket(entity)
    if spec.kind == 'bridge' and socket is not None:
        deck = next(r for r in SCENARIO.navigation.regions if r.region_id == socket.deck_region_id)
        walkable = [socket.deck_region_id]
        if spec.detail == 'railings':
            for edge in (deck.z[0] - RAILING_THICKNESS_M / 2, deck.z[1] + RAILING_THICKNESS_M / 2):
                collision.append(CollisionBox(center=(x, y + RAILING_HEIGHT_M / 2, edge),
                                              size=(socket.span_m, RAILING_HEIGHT_M, RAILING_THICKNESS_M)))
    elif spec.kind == 'bell':
        w, h, d = spec.dimensions_m
        collision.append(CollisionBox(center=(x, y + h / 2, z), size=(w, h, d)))
    return AssetManifest(
        contract_version=2, asset_id=request.asset_id, job_id=request.job_id, generation_id=request.generation_id,
        candidate_id=request.candidate_id, url=f'/assets/{request.asset_id}.glb', sha256=published.sha256,
        byte_size=published.byte_size, triangle_count=result.triangle_count, bounds_m=result.bounds_m,
        transform=Transform(position=entity.position, yaw=entity.yaw, scale=1), anchors=_anchors(candidate),
        collision=collision, walkable_region_ids=walkable,
    )


def register(store, published: PublishedAsset, *, session_id: str, created_at: datetime) -> None:
    store.register_asset(published.asset_id, 'glb', sha256=published.sha256, byte_size=published.byte_size,
                         created_at=created_at, session_id=session_id)
