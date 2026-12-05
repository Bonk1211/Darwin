import type { AgentRunRecord, AgentTaskRecord } from '../../../contracts/types';

export function agentContributions(run: AgentRunRecord | null): AgentTaskRecord[] { return run?.tasks ?? []; }
export function agentMetric(value: number | null | undefined): string { return value == null ? 'Not reported' : String(value); }

export function observeAgentRun(generationId: string,
  fetchRun: (signal: AbortSignal) => Promise<AgentRunRecord | null>,
  show: (run: AgentRunRecord | null) => void, fail: (error: string) => void,
  schedule: (next: () => void) => () => void = next => { const timer=setTimeout(next,1000); return ()=>clearTimeout(timer); },
  keepPolling = false) {
  const controller=new AbortController(); let clear=()=>{};
  async function poll() {
    try {
      const run=await fetchRun(controller.signal);
      if (controller.signal.aborted || run && run.generation_id!==generationId) return;
      show(run);
      if (keepPolling || run?.status==='running' || run?.tasks.some(task => task.status === 'pending' || task.status === 'running'))
        clear=schedule(()=>void poll());
    } catch (error) { if (!controller.signal.aborted) fail(error instanceof Error ? error.message : 'Agent evidence unavailable'); }
  }
  void poll();
  return ()=>{ controller.abort(); clear(); };
}

export function contributionLines(task: AgentTaskRecord): string[] {
  const output=task.output_artifact;
  if (output.kind === 'speech') return [typeof output.text === 'string' ? output.text : 'NPC speech generated'];
  if (task.role === 'composer') return [typeof output.reason === 'string' ? output.reason : output.audio_bytes ? 'Background score generated' : 'Composes instrumental music for the current scene'];
  const rows=output.candidates??output.items;
  if(task.role==='router' && output.choices && typeof output.choices==='object')
    return Object.entries(output.choices).map(([role,value])=>`${role} → ${String((value as {tier?:string}).tier)}`);
  if(!Array.isArray(rows)) return typeof output.reason==='string' ? [output.reason] : [];
  return rows.flatMap(row=>{
    if(task.role==='director') return [`${row.key} · ${row.title}: ${row.objective?.description??''}`];
    if(task.role==='builder') return [`${row.key} · ${row.scene_spec?.template}: ${row.scene_spec?.dimensions_m?.join(' × ')} m · opens ${row.navigation_patch?.activate_region_ids?.join(', ')||'no additional regions'}`];
    if(task.role==='narrative' && Array.isArray(row.lines)) return row.lines.map((line:{speaker_id:string;text:string})=>`${row.key} · ${line.speaker_id}: ${line.text}`);
    return [];
  });
}
