"""Luna makes tier choices; application code only validates their shape."""
import math
import asyncio
from dataclasses import dataclass, field
from typing import Literal
from app.director import DirectorContext, DirectorError
from app.model_client import ModelClient

Role = Literal['director','builder','narrative']
ModelTier = Literal['fast','reasoning']

# At most one initial decision and one repair decision share a 30s team job.
INITIAL_ROUTING_SECONDS = 5.0
REPAIR_ROUTING_SECONDS = 2.0


@dataclass(frozen=True)
class ModelPool:
    fast: str = 'openai/gpt-6-luna'
    reasoning: str = 'openai/gpt-6-astra'

    def model(self, tier: ModelTier) -> str:
        return getattr(self, tier)


@dataclass
class RouteChoice:
    tier: ModelTier
    probabilities: dict[str,float] | None


@dataclass
class RoutingDecision:
    choices: dict[Role,RouteChoice]
    response: dict = field(default_factory=dict)
    questions: dict = field(default_factory=dict)


class ModelRouter:
    def __init__(self, client: ModelClient, pool: ModelPool, model='openai/gpt-6-luna-decisions'):
        self.client, self.pool, self.model = client, pool, model

    async def route(self, ctx: DirectorContext, *, roles: tuple[Role,...], feedback: list[str], deadline: float) -> RoutingDecision:
        questions = {role: {'type':'choice', 'instructions':
            f'Choose the model tier for the {role} task in this constrained game adaptation. Balance reliability with time to playable. Assess the actual context, repair feedback and shared remaining deadline. Prefer the fastest adequate model; deeper reasoning must justify its latency for this task.',
            'criteria': {'fast':f'{self.pool.fast}: fast response for bounded structured generation.',
                         'reasoning':f'{self.pool.reasoning}: deeper reasoning for interdependent constraints.'}}
                     for role in roles}
        # The router assigns workers. Those workers receive the full world and geometry.
        world = ctx.model_dump(mode='json', include={
            'trigger', 'facts', 'player', 'active_objective', 'completed_objective_ids',
            'activated_interaction_ids', 'stated_intents',
        })
        world['recent_outcomes'] = [outcome.kind for outcome in ctx.recent_outcomes]
        world['available_sockets'] = [socket.kind for socket in ctx.sockets]
        now = asyncio.get_running_loop().time()
        routing_seconds = REPAIR_ROUTING_SECONDS if feedback else INITIAL_ROUTING_SECONDS
        routing_deadline = min(now + routing_seconds, deadline)
        if routing_deadline <= now:
            raise DirectorError('DIRECTOR_TIMEOUT', 'The shared deadline expired before routing.')
        response = await self.client.decide({'model':self.model,'state':{'world':world,
            'roles':{'director':'Design two different playable objectives', 'builder':'Build bounded bridge/bell geometry for those objectives',
                     'narrative':'Write short fact-consistent guidance from existing characters'}, 'feedback':feedback, 'remaining_seconds':deadline-now},
            'questions':questions}, deadline=routing_deadline)
        choices = {}
        try:
            for role in roles:
                value=response['answers'][role]
                if value['type']!='choice' or value['choice'] not in ('fast','reasoning'):
                    raise ValueError()
                probs=value.get('probabilities')
                if probs is not None:
                    if set(probs)!= {'fast','reasoning'}: raise ValueError()
                    probs={k:float(v) for k,v in probs.items()}
                    if any(not math.isfinite(v) or not 0<=v<=1 for v in probs.values()) or abs(sum(probs.values())-1)>.01:
                        raise ValueError()
                choices[role]=RouteChoice(value['choice'],probs)
        except (KeyError,TypeError,ValueError):
            raise DirectorError('ROUTING_INVALID', 'Luna did not return a valid assignment for every requested role.') from None
        return RoutingDecision(choices,response,questions)
