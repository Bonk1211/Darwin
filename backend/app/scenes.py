"""Prepare immutable data for trusted frontend templates; never generate executable content."""
from app.contracts import CandidatePlan, SceneLimits, SceneRecipe
from app import darwin


def prepare_scene(candidate: CandidatePlan, generation_id: str, scene_id: str) -> SceneRecipe | None:
    """Copy a validated candidate into a bounded recipe; current-world legality is rechecked at activation."""
    candidate = CandidatePlan.model_validate(candidate.model_dump())
    if candidate.scene_spec is None:
        if candidate.entities:
            raise ValueError('A new entity requires a scene specification.')
        return None
    if len(candidate.entities) != 1:
        raise ValueError('A scene requires exactly one new entity.')
    entity = candidate.entities[0]
    spec = candidate.scene_spec
    if entity.template != spec.template or entity.status != 'pending':
        raise ValueError('Scene must match its pending entity.')
    if spec.template == 'bridge':
        problems = darwin._bridge_fit(entity, candidate)
        if problems:
            raise ValueError('; '.join(problems))
    elif any(value > bound for value, bound in zip(spec.dimensions_m, darwin.BELL_MAX_DIMENSIONS_M)):
        raise ValueError('Bell dimensions exceed the authored template bounds.')
    # Fixed template subdivision budgets are also measured in frontend geometry tests.
    objects, triangles = (15, 180) if spec.template == 'bridge' else (5, 120)
    limits = SceneLimits()
    if objects > limits.max_objects or triangles > limits.max_triangles:
        raise ValueError('Scene exceeds the trusted template budget.')
    recipe = SceneRecipe(scene_id=scene_id, generation_id=generation_id, candidate_id=candidate.candidate_id,
                         branch_id=candidate.branch_id, source_revision=candidate.source_revision,
                         entity_id=entity.entity_id, spec=spec.model_copy(deep=True))
    if len(recipe.model_dump_json().encode()) > SceneLimits().max_bytes:
        raise ValueError('Scene recipe exceeds the preparation budget.')
    return recipe
