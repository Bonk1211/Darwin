"""Bounded game-agent jobs. The Engine owns each job and its durable effects."""
import asyncio
import json
import os
import uuid
from datetime import datetime, timezone

from pydantic import ValidationError
from app.audio import AudioClient, AudioError, MUSIC_MODEL, SPEECH_MODEL
from app.agents import (BuildBatch, NarrativeBatch, NarrativeBrief, ROLE_PROMPTS, assemble, available_actions,
    action_batch_schema, resolve_briefs, brief_problems)
from app.contracts import AgentTaskRecord
from app.director import DirectorError, _redact, _secret_values, _predicate_reasons
from app.model_client import ModelClient
from app.model_router import ModelPool, ModelRouter


def artifact(value):
    if hasattr(value,'model_dump'): value=value.model_dump(mode='json')
    value=_redact(value,_secret_values())
    encoded=json.dumps(value,default=str)
    return value if len(encoded.encode())<=2500 else {'truncated':True,'preview':encoded[:1800]}


class AgentTeam:
    def __init__(self,client,pool,router_model='openai/gpt-6-luna-decisions', *, audio=None):
        self.client,self.pool=client,pool
        self.router=ModelRouter(client,pool,router_model)
        self.audio=audio

    @classmethod
    def from_env(cls):
        enabled=os.environ.get('DARWIN_AGENT_TEAM_ENABLED','false').lower()
        if enabled not in ('true','false'): raise ValueError('DARWIN_AGENT_TEAM_ENABLED must be true or false')
        if enabled=='false': return None
        key=os.environ.get('OPENROUTER_API_KEY','').strip()
        if not key: raise ValueError('OPENROUTER_API_KEY is required for the agent team')
        return cls(ModelClient(key),ModelPool(os.environ.get('DARWIN_FAST_MODEL','openai/gpt-6-luna'),
            os.environ.get('DARWIN_REASONING_MODEL','openai/gpt-6-astra')),
            os.environ.get('DARWIN_ROUTER_MODEL','openai/gpt-6-luna-decisions'), audio=AudioClient(key))

    def start(self,ctx,*,validate,report):
        return TeamJob(self,ctx,validate,report)

    async def speech(self,text,*,report,parent_task_id=None):
        return await self._media('narrative',SPEECH_MODEL,{'text':text},report,parent_task_id,
                                 lambda deadline:self.audio.synthesize(text,deadline=deadline),20)

    async def compose(self,prompt,*,report,parent_task_id=None):
        return await self._media('composer',MUSIC_MODEL,{'prompt':prompt},report,parent_task_id,
                                 lambda deadline:self.audio.compose(prompt,deadline=deadline),60)

    async def _media(self,role,model,payload,report,parent_task_id,operation,timeout_seconds):
        if self.audio is None:
            raise AudioError('AUDIO_NOT_CONFIGURED','Audio generation is not configured.')
        record=AgentTaskRecord(task_id='agent_'+uuid.uuid4().hex[:20],parent_task_id=parent_task_id,
            role=role,attempt=1,status='running',requested_model=model,
            started_at=datetime.now(timezone.utc),input_artifact=artifact(payload))
        start=asyncio.get_running_loop().time()
        try:
            await report(record)
            async with asyncio.timeout_at(start+timeout_seconds):
                result=await operation(start+timeout_seconds)
            usage=result.usage or {}
            record=record.model_copy(update={'status':'succeeded','actual_model':result.actual_model,
                'request_id':result.request_id,'input_tokens':usage.get('input_tokens',usage.get('prompt_tokens')),
                'output_tokens':usage.get('output_tokens',usage.get('completion_tokens')),'cost_usd':usage.get('cost'),
                'output_artifact':artifact({'kind':'music' if role=='composer' else 'speech',**payload,
                                           'audio_bytes':len(result.data),'request_id':result.request_id})})
            return result
        except asyncio.CancelledError:
            record=record.model_copy(update={'status':'cancelled'}); raise
        except TimeoutError:
            message=f'{role.capitalize()} audio exceeded its {timeout_seconds}s deadline.'
            record=record.model_copy(update={'status':'failed','validation_errors':[message]})
            raise AudioError('AUDIO_TIMEOUT',message) from None
        except Exception as error:
            message=str(error) if isinstance(error,AudioError) else 'Audio generation failed.'
            record=record.model_copy(update={'status':'failed','validation_errors':[message]})
            raise AudioError(error.code if isinstance(error,AudioError) else 'AUDIO_UNAVAILABLE',message) from None
        finally:
            record=record.model_copy(update={'ended_at':datetime.now(timezone.utc),
                'duration_ms':(asyncio.get_running_loop().time()-start)*1000})
            await report(record)

    async def close(self):
        try: await self.client.close()
        finally:
            if self.audio is not None: await self.audio.close()


class TeamJob:
    def __init__(self,team,ctx,validate,report):
        self.team,self.ctx,self.validate,self.report=team,ctx,validate,report
        self.deadline=asyncio.get_running_loop().time()+60
        self.attempt=1
        self.choices={}
        self.tasks=set()
        self.narrative_task=None
        self.briefs=None
        self.action_choices=None
        self.available_actions = available_actions(ctx)
        self.cancelled=False
        self.parent=None
        self.repair_used=False
        self.rejected_reasons=[]
        self.records={}

    def spawn(self,coro):
        task=asyncio.create_task(coro); self.tasks.add(task)
        return task

    def signal_cancel(self):
        self.cancelled=True
        for task in self.tasks:
            if not task.done(): task.cancel()

    async def cancel(self):
        self.signal_cancel()
        await asyncio.gather(*self.tasks,return_exceptions=True)

    async def _call(self,role,model,payload,operation):
        if self.cancelled: raise asyncio.CancelledError()
        record=AgentTaskRecord(task_id='agent_'+uuid.uuid4().hex[:20],parent_task_id=self.parent,
            role=role,attempt=self.attempt,status='running',requested_model=model,
            started_at=datetime.now(timezone.utc),input_artifact=artifact(payload))
        start=asyncio.get_running_loop().time()
        await self.report(record)
        try:
            if asyncio.get_running_loop().time() >= self.deadline:
                raise TimeoutError()
            async with asyncio.timeout_at(self.deadline): result=await operation()
            if role=='router':
                output={'choices':{k:{'tier':v.tier,'probabilities':v.probabilities} for k,v in result.choices.items()},'questions':result.questions}
                usage=result.response.get('usage') or {}; actual=result.response.get('model'); request_id=result.response.get('id')
            else:
                output=result.parsed.model_dump(mode='json'); usage=result.usage or {}; actual=result.actual_model; request_id=result.request_id
            record=record.model_copy(update={'status':'succeeded','actual_model':actual,'output_artifact':artifact(output),
                'request_id':request_id,
                'input_tokens':usage.get('input_tokens'),'output_tokens':usage.get('output_tokens'),
                'cost_usd':usage.get('cost')})
            return result
        except asyncio.CancelledError:
            record=record.model_copy(update={'status':'cancelled'}); raise
        except TimeoutError:
            message = f'{role.capitalize()} attempt {record.attempt} exceeded the shared proposal deadline.'
            record = record.model_copy(update={'status': 'failed', 'validation_errors': [message]})
            raise DirectorError('DIRECTOR_TIMEOUT', message) from None
        except Exception as e:
            message=e.message if isinstance(e,DirectorError) else 'Agent output failed validation.'
            record=record.model_copy(update={'status':'failed','validation_errors':[message]})
            raise
        finally:
            record=record.model_copy(update={'ended_at':datetime.now(timezone.utc),
                'duration_ms':(asyncio.get_running_loop().time()-start)*1000})
            self.records[role]=record
            await self.report(record)
            if role=='director': self.parent=record.task_id

    async def _route(self,roles,feedback):
        decision=await self._call('router',self.team.router.model,{'roles':list(roles),'feedback':feedback},
            lambda:self.team.router.route(self.ctx,roles=roles,feedback=feedback,deadline=self.deadline))
        self.choices.update(decision.choices)

    async def _generate(self,role,output_type,briefs=None,feedback=()):
        model=self.team.pool.model(self.choices[role].tier)
        payload={'context':self.ctx.model_dump(mode='json'),'repair_feedback':list(feedback)}
        if role=='narrative':
            payload['npc_speech_required']=self.team.audio is not None
        if role == 'director':
            payload['available_actions'] = {key: action.model_dump(mode='json', exclude_none=True)
                                            for key, action in self.available_actions.items()}
            if feedback and self.action_choices is not None:
                payload['previous_briefs'] = self.action_choices.model_dump(mode='json')
        if briefs is not None:
            field = 'geometry' if role == 'builder' else 'narrative'
            payload['briefs'] = {'candidates':[b.model_dump(mode='json') for b in briefs.candidates if getattr(b,field) is not None]}
        result=await self._call(role,model,payload,lambda:self.team.client.generate(model,ROLE_PROMPTS[role],payload,output_type,deadline=self.deadline))
        return result.parsed

    async def _skip(self,role):
        await self.report(AgentTaskRecord(task_id='agent_'+uuid.uuid4().hex[:20],parent_task_id=self.parent,
            role=role,attempt=self.attempt,status='skipped',requested_model=self.team.pool.model(self.choices[role].tier),
            output_artifact={'reason':'Director did not request this specialist.'}))

    async def _narrate(self,briefs,feedback=()):
        if self.team.audio is not None:
            speaker=next((e for e in self.ctx.entities if e.template in ('npc','dragon')
                and e.status in ('active','prepared')
                and not (e.template=='dragon' and self.ctx.facts.get('dragon.alive') is False)),None)
            if speaker is not None:
                briefs=briefs.model_copy(deep=True)
                for brief in briefs.candidates:
                    if brief.narrative is None:
                        brief.narrative=NarrativeBrief(speaker_id=speaker.entity_id,
                            purpose=f'Give short in-character guidance for this objective: {brief.objective.description}'[:500])
        if not any(b.narrative for b in briefs.candidates):
            await self._skip('narrative'); return NarrativeBatch(items=[])
        batch = await self._generate('narrative',NarrativeBatch,briefs,feedback)
        expected={b.key:b.narrative for b in briefs.candidates if b.narrative}
        entities={e.entity_id for e in self.ctx.entities}
        interactions={i.interaction_id for e in self.ctx.entities for i in e.interactions}
        bad = len(batch.items)!=len(expected) or {i.key for i in batch.items}!=set(expected)
        for item in batch.items:
            brief=expected.get(item.key)
            if self.team.audio is not None:
                bad = bad or not any(line.text.strip() and not line.requires for line in item.lines)
            for line in item.lines:
                bad = bad or brief is None or line.speaker_id != brief.speaker_id or line.speaker_id not in entities
                bad = bad or bool(_predicate_reasons('narrative',line.requires,entities|{self.ctx.player.entity_id},interactions))
        if bad:
            error=f'Narrative expected keys {sorted(expected)}, received {[i.key for i in batch.items]}. Return only requested keys, no empty placeholders; preserve requested speakers and existing predicate references.'
            if self.team.audio is not None:
                error+=' Each item must include a short nonempty line with requires=[] to speak immediately after activation.'
            await self.report(self.records['narrative'].model_copy(update={'status':'failed','validation_errors':[error]}))
            raise DirectorError('DIRECTOR_MALFORMED',error)
        return batch

    async def proposals(self):
        if len({action.mechanic for action in self.available_actions.values()}) < 2:
            raise DirectorError('TEAM_REJECTED', 'The current world has fewer than two available mechanisms.')
        await self._route(('director','builder','narrative'),[])
        feedback=[]; redo_director=True
        for attempt in (1,2):
            self.attempt=attempt
            failed_role='director'
            try:
                if redo_director:
                    if self.narrative_task:
                        self.narrative_task.cancel()
                        await asyncio.gather(self.narrative_task,return_exceptions=True)
                    schema = action_batch_schema(tuple(self.available_actions), tuple(self.ctx.reachable_destinations))
                    self.action_choices = await self._generate('director', schema, feedback=feedback)
                    self.briefs = resolve_briefs(self.action_choices, self.available_actions, self.ctx)
                    problems=brief_problems(self.briefs,self.ctx)
                    if problems:
                        raise DirectorError('DIRECTOR_MALFORMED','; '.join(problems)[:1500])
                    self.narrative_task=self.spawn(self._narrate(self.briefs))
                failed_role='builder'
                if any(c.geometry for c in self.briefs.candidates):
                    built=await self._generate('builder',BuildBatch,self.briefs,feedback)
                else:
                    await self._skip('builder'); built=BuildBatch(items=[])
                draft=assemble(self.briefs,built)
                feedback=self.validate(draft)
                if not feedback: return draft
                # Geometry errors are owned by Builder; ambiguous/shared errors require a new Director brief.
                failed_role='builder' if feedback and all('SCENE_SPEC_FIT' in f or 'scene_spec' in f or 'navigation_patch' in f or 'dimensions_m' in f for f in feedback) else 'director'
            except (ValidationError,ValueError) as error:
                feedback=[str(error)[:1000]]
            except DirectorError as error:
                if error.code!='DIRECTOR_MALFORMED': raise
                feedback=[error.message]
            prior=self.records.get(failed_role)
            if prior is not None:
                await self.report(prior.model_copy(update={'status':'failed','validation_errors':feedback}))
            self.rejected_reasons+=feedback
            if attempt==2: raise DirectorError('TEAM_REJECTED','; '.join(feedback)[:1000])
            self.repair_used=True
            redo_director=failed_role=='director'
            self.attempt=2
            await self._route(('director','builder','narrative') if redo_director else ('builder',),feedback)
        raise AssertionError('unreachable')

    async def narrative(self):
        if self.narrative_task is None: return NarrativeBatch(items=[])
        try:
            return await self.narrative_task
        except DirectorError as error:
            if error.code!='DIRECTOR_MALFORMED' or self.repair_used: raise
            self.repair_used=True; self.attempt=2
            await self._route(('narrative',),[error.message])
            self.narrative_task=self.spawn(self._narrate(self.briefs,[error.message]))
            return await self.narrative_task
