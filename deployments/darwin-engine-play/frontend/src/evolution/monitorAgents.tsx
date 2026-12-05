import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import type { AgentRunRecord } from '../../../contracts/types';
import { api } from '../shared/api';
import { useRuntime } from '../shared/runtime';

export interface MonitorAgents { run: AgentRunRecord | null; loading: boolean; error: string | null }
const empty: MonitorAgents = { run: null, loading: false, error: null };
const AgentContext = createContext<MonitorAgents>(empty);
export const useMonitorAgents = () => useContext(AgentContext);

/** One scoped, serialized read stream shared by the island and contribution cards. */
export function MonitorAgentProvider({ children }: { children: ReactNode }) {
  const { snapshot, generation, connection, dataMode } = useRuntime();
  const session = snapshot?.session_id;
  const branch = snapshot?.branch_id;
  const valid = !!generation && generation.branch_id === branch && generation.source_revision <= (snapshot?.revision ?? -1);
  const generationId = valid ? generation.generation_id : undefined;
  const revision = valid ? generation.source_revision : undefined;
  const status = valid ? generation.status : undefined;
  const key = JSON.stringify([session, branch, generationId, revision]);
  const [loaded, setLoaded] = useState<MonitorAgents & { key: string }>({ ...empty, key: '' });

  useEffect(() => {
    if (dataMode !== 'live' || connection !== 'connected' || !session || !generationId) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const planning = status === 'planning' || status === 'selecting';
    setLoaded(previous => previous.key === key ? previous : { ...empty, key, loading: true });
    async function poll() {
      try {
        const run = await api.agentRun(session!, generationId!, controller.signal);
        if (controller.signal.aborted) return;
        if (run && (run.generation_id !== generationId || run.branch_id !== branch || run.source_revision !== revision)) {
          throw new Error('Agent records do not match this generation.');
        }
        setLoaded(previous => previous.key === key && !previous.loading && !previous.error &&
          JSON.stringify(previous.run) === JSON.stringify(run) ? previous : { key, run, loading: false, error: null });
        // A generation can exist before its first task has been persisted.
        if (status === 'active' || run?.status === 'running' || run?.tasks.some(task => task.status === 'pending' || task.status === 'running') || planning && !run) timer = setTimeout(poll, 1000);
      } catch (cause) {
        if (controller.signal.aborted) return;
        setLoaded(previous => ({ key, run: previous.key === key ? previous.run : null, loading: false,
          error: cause instanceof Error ? cause.message : 'Agent evidence unavailable.' }));
        if (!['failed', 'rejected', 'superseded', 'completed'].includes(status ?? '')) timer = setTimeout(poll, 1000);
      }
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [key, session, branch, generationId, revision, status, connection, dataMode]);

  const value = loaded.key === key ? loaded : { ...empty, loading: !!generationId && connection === 'connected' };
  return <AgentContext.Provider value={value}>{children}</AgentContext.Provider>;
}
