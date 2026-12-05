import test from 'node:test';
import assert from 'node:assert/strict';
import { agentContributions, agentMetric, observeAgentRun } from '../src/evolution/agentEvidence.ts';
import type { AgentRunRecord } from '../../contracts/types.ts';

const run = {schema_version:1,generation_id:'g1',branch_id:'b1',source_revision:0,mode:'team',status:'completed',tasks:[]} as AgentRunRecord;
test('legacy_trace_is_not_a_fake_team',()=>assert.deepEqual(agentContributions(null),[]));
test('failed_attempt_remains_visible_after_repair',()=>{
 const r={...run,tasks:[{task_id:'first',status:'failed'},{task_id:'second',status:'succeeded'}]} as AgentRunRecord;
 assert.deepEqual(agentContributions(r).map(t=>t.task_id),['first','second']);
});
test('unknown_usage_is_not_zero',()=>assert.equal(agentMetric(null),'Not reported'));
test('pinned_generation_never_uses_latest_trace',async()=>{
 let shown=false;
 const stop=observeAgentRun('g1',async()=>({...run,generation_id:'g2'}),()=>{shown=true},()=>{});
 await new Promise(r=>setTimeout(r,0));stop();assert.equal(shown,false);
});
test('cancelled_run_stops_polling',async()=>{
 let calls=0,schedules=0;
 const stop=observeAgentRun('g1',async()=>{calls++;return {...run,status:'cancelled'}},()=>{},()=>{},()=>{schedules++;return ()=>{}});
 await new Promise(r=>setTimeout(r,0));stop();assert.equal(calls,1);assert.equal(schedules,0);
});

test('contribution_summaries_show_the_actual_deliverable',async()=>{
 const {contributionLines}=await import('../src/evolution/agentEvidence.ts');
 const t={role:'narrative',output_artifact:{items:[{key:'a',lines:[{speaker_id:'dragon_1',text:'Use the crossing.',requires:[]}]}]}} as any;
 assert.deepEqual(contributionLines(t),['a · dragon_1: Use the crossing.']);
});
