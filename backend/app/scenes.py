"""Scene recipes: the only bridge between a selected candidate and trusted Three.js templates.

`prepare_scene` turns a validated, selected CandidatePlan into an immutable SceneRecipe. It is pure
(no I/O, no clock, no randomness) and never invents gameplay: every recipe value is copied from the
candidate, and the server supplies the scene/generation identities. Geometry, materials and code
live in versioned frontend templates; the recipe carries only bounded template inputs.

Checks (independent of darwin.validate_candidate, so a bug upstream cannot reach the renderer):
* the candidate declares exactly one new entity, pending, whose template matches spec.template;
* template/version are supported (bridge/bell, template_version 1 only);
* dimensions are finite and within 0.1–12 m (contract) and the template's own bounds
  (bridge: fits the authored socket span/width/anchors and activates its regions; bell: ≤ 2×3×2 m);
* the serialized recipe is ≤ 65536 bytes.

A candidate without a scene_spec is a prepared-world reuse: `prepare_scene` returns None and the
engine activates it through the same server recheck, without any browser acknowledgment.
"""
from __future__ import annotations

import math

from app import darwin
from app.contracts import MAX_RECIPE_BYTES, CandidatePlan, SceneLimits, SceneRecipe
from app.scenario import SCENARIO

SUPPORTED_TEMPLATES: dict[str, tuple[int, ...]] = dict(darwin.SUPPORTED_TEMPLATE_VERSIONS)
MIN_DIMENSION_M = 0.1
MAX_DIMENSION_M = 12.0


class SceneRejected(ValueError):
    """The selected candidate cannot become a renderable recipe. `code` is a stable ID."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def prepare_scene(candidate: CandidatePlan, generation_id: str, scene_id: str) -> SceneRecipe | None:
    """Immutable recipe for `candidate`'s new content, or None for a prepared-world reuse.

    Raises SceneRejected (never returns a partial recipe) when the candidate does not fit a trusted
    template. `generation_id`/`scene_id` are server-generated identities.
    """
    spec = candidate.scene_spec
    if spec is None:
        if candidate.entities:
            raise SceneRejected('SCENE_SPEC_MISSING', f'Candidate {candidate.candidate_id} adds an entity without a scene_spec.')
        return None
    versions = SUPPORTED_TEMPLATES.get(spec.template)
    if versions is None:
        raise SceneRejected('SCENE_TEMPLATE_UNSUPPORTED', f'Scene template {spec.template} is not supported.')
    if type(spec.template_version) is not int or spec.template_version not in versions:
        raise SceneRejected('SCENE_TEMPLATE_VERSION_UNSUPPORTED',
                            f'Scene template {spec.template} version {spec.template_version} is not supported.')
    if len(spec.dimensions_m) != 3 or not all(isinstance(v, float) and math.isfinite(v) and MIN_DIMENSION_M <= v <= MAX_DIMENSION_M for v in spec.dimensions_m):
        raise SceneRejected('SCENE_DIMENSIONS_INVALID', f'Scene dimensions {list(spec.dimensions_m)} must be finite and within '
                                                        f'{MIN_DIMENSION_M:g}-{MAX_DIMENSION_M:g} m.')
    if len(candidate.entities) != 1:
        raise SceneRejected('SCENE_ENTITY_COUNT', f'A scene recipe needs exactly one new entity; candidate {candidate.candidate_id} '
                                                  f'declares {len(candidate.entities)}.')
    [entity] = candidate.entities
    if entity.template != spec.template:
        raise SceneRejected('SCENE_ENTITY_MISMATCH', f'New entity {entity.entity_id} is a {entity.template}, not a {spec.template}.')
    if entity.status != 'pending':
        raise SceneRejected('SCENE_ENTITY_MISMATCH', f'New entity {entity.entity_id} must be pending until activation.')
    if spec.template == 'bridge':
        problems = darwin.bridge_fit_problems(entity, candidate)
        if problems:
            raise SceneRejected('SCENE_SOCKET_MISMATCH', '; '.join(problems) + '.')
    elif spec.template == 'shackle':
        if (not darwin.is_rescue(candidate) or entity.position != darwin.SHACKLE_POSITION
                or tuple(spec.dimensions_m) != (1, 1.2, 1) or entity.yaw != 0):
            raise SceneRejected('SCENE_SOCKET_MISMATCH', 'Shackle must match the guardian binding and its terrace anchor.')
    else:
        problems = darwin.bell_dimension_problems(spec.dimensions_m)
        if problems:
            raise SceneRejected('SCENE_DIMENSIONS_INVALID', '; '.join(problems) + '.')
        if any(s.entity_id == entity.entity_id for s in SCENARIO.sockets):
            raise SceneRejected('SCENE_SOCKET_MISMATCH', f'{entity.entity_id} is a reserved bridge socket, not a bell.')
    objects, triangles = (15, 180) if spec.template == 'bridge' else (5, 120)
    if spec.template == 'shackle':
        objects, triangles = 7, 1700
    limits = SceneLimits()
    if objects > limits.max_objects or triangles > limits.max_triangles:
        raise SceneRejected('SCENE_BUDGET_EXCEEDED', 'Scene exceeds the trusted template budget.')
    try:
        # Revalidate nested objects even when a caller bypassed their model constructors.
        candidate = CandidatePlan.model_validate(candidate.model_dump())
        recipe = SceneRecipe(scene_id=scene_id, generation_id=generation_id, candidate_id=candidate.candidate_id,
                             branch_id=candidate.branch_id, source_revision=candidate.source_revision,
                             entity_id=entity.entity_id, spec=candidate.scene_spec)
    except ValueError as error:  # pydantic.ValidationError (identity grammar or size)
        raise SceneRejected('SCENE_RECIPE_INVALID', f'Scene recipe failed contract validation ({type(error).__name__}).') from None
    if len(recipe.model_dump_json().encode()) > MAX_RECIPE_BYTES:  # defence in depth; the contract checks too
        raise SceneRejected('SCENE_RECIPE_TOO_LARGE', f'Scene recipe exceeds {MAX_RECIPE_BYTES} bytes.')
    return recipe
