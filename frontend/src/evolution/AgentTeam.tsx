import type { GenerationRecord } from '../../../contracts/types';
import { agentContributions, agentMetric, contributionLines } from './agentEvidence';
import { useMonitorAgents } from './monitorAgents';

const titles = {router:'Luna · Model routing',director:'Director · Gameplay objective',builder:'World Builder · Playable geometry',narrative:'Character / Narrative · NPC speech',composer:'Music Composer · Background score'};
export function AgentTeam({generation}:{sessionId:string;generation:GenerationRecord}) {
  const {run, loading, error} = useMonitorAgents();
  return <section aria-labelledby="agent-team-title" className="panel agent-team">
    <h3 id="agent-team-title">Agent team contributions</h3>
    <p>Generation {generation.generation_id} · {generation.status.replaceAll('_',' ')}{run ? ` · agents ${run.status}` : ''}</p>
    {error && <p role="status">{error}</p>}
    {loading && !error && <p className="muted">Loading agent evidence…</p>}
    {!loading && !error && !run && <p className="muted">No agent trace recorded. This generation may use the single Director.</p>}
    {agentContributions(run??null).map(task=><article key={task.task_id} className="agent-contribution" data-agent-role={task.role}>
      <h4>{titles[task.role]} · {task.status}</h4>
      <p>Attempt {task.attempt} · {task.actual_model ?? task.requested_model} · {task.duration_ms==null ? 'No duration yet' : `${(task.duration_ms/1000).toFixed(2)} s`}</p>
      {task.validation_errors.length>0 && <p role="status">{task.validation_errors.join('; ')}</p>}
      <ul>{contributionLines(task).map((line,i)=><li key={i}>{line}</li>)}</ul>
      <details><summary>Structured output and validation evidence</summary><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',maxHeight:240,overflow:'auto'}}>{JSON.stringify(task.output_artifact,null,2)}</pre></details>
      <details><summary>Task evidence and usage</summary>
        <p>Input tokens: {agentMetric(task.input_tokens)} · Output tokens: {agentMetric(task.output_tokens)} · Reported cost: {agentMetric(task.cost_usd)}</p>
        <pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{JSON.stringify(task.input_artifact,null,2)}</pre>
      </details>
    </article>)}
    {run && <p>Scene: {generation.scene_id??'Authored content'} · {generation.status==='completed'?'Objective completed':generation.status==='active'?'Activated; objective in progress':'Activation follows validation and renderer readiness.'}</p>}
  </section>;
}
