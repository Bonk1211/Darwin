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

test('active generation continues observing late media tasks after initial completion', async () => {
 let next: (() => void) | undefined;
 let calls=0;
 const seen: number[]=[];
 const stop=observeAgentRun('g1',async()=>({ ...run, tasks: ++calls === 1 ? [] : [{task_id:'speech',status:'succeeded'}] } as AgentRunRecord),
   current=>seen.push(current?.tasks.length ?? 0),()=>{},callback=>{next=callback;return ()=>{next=undefined}},true);
 await new Promise(r=>setTimeout(r,0));
 assert.ok(next); next();
 await new Promise(r=>setTimeout(r,0));
 assert.deepEqual(seen,[0,1]);
 stop(); assert.equal(next,undefined);
});

test('failed core run keeps observing unfinished media tasks', async () => {
 let schedules=0;
 const stop=observeAgentRun('g1',async()=>({...run,status:'failed',tasks:[{task_id:'music',status:'running'}]} as AgentRunRecord),
   ()=>{},()=>{},()=>{schedules++;return ()=>{}});
 await new Promise(r=>setTimeout(r,0));stop();
 assert.equal(schedules,1);
});

test('contribution_summaries_show_the_actual_deliverable',async()=>{
 const {contributionLines}=await import('../src/evolution/agentEvidence.ts');
 const t={role:'narrative',output_artifact:{items:[{key:'a',lines:[{speaker_id:'dragon_1',text:'Use the crossing.',requires:[]}]}]}} as any;
 assert.deepEqual(contributionLines(t),['a · dragon_1: Use the crossing.']);
});

test('composer and narrative speech expose generated audio evidence', async () => {
 const {contributionLines}=await import('../src/evolution/agentEvidence.ts');
 assert.deepEqual(contributionLines({role:'composer',output_artifact:{kind:'music',audio_bytes:128,prompt:'{"objective":{"description":"Take the royal seal."}}'}} as any), ['Background score generated']);
 assert.deepEqual(contributionLines({role:'narrative',output_artifact:{kind:'speech',text:'The gate is open.'}} as any), ['The gate is open.']);
});
