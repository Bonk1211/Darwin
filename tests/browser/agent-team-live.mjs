// Run explicitly against a real configured backend. One session per invocation; no paid retry loop.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { writeFile } from 'node:fs/promises';
const require=createRequire(import.meta.url);
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE ?? require.resolve('playwright'));
const {OrthographicCamera,Vector3}=await import('../../frontend/node_modules/three/build/three.module.js');
const game=process.env.DARWIN_GAME_URL??'http://127.0.0.1:5173';
const monitorURL=process.env.DARWIN_MONITOR_URL??'http://127.0.0.1:5174';
const apiURL=process.env.DARWIN_API_URL??'http://127.0.0.1:8000';
const evidence=process.env.DARWIN_EVIDENCE_PATH??'/private/tmp/darwin-agent-team.json';
const expectedMode=process.env.DARWIN_RUN_LABEL??'team';
const browser=await chromium.launch({executablePath:process.env.CHROME_PATH??'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true,args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
const context=await browser.newContext({viewport:{width:1280,height:900}});
await context.addInitScript(()=>{
 const Source=window.EventSource;window.__darwinEvents=[];
 window.EventSource=class extends Source {constructor(...args){super(...args);this.addEventListener('engine_event',e=>{window.__darwinEvents.push({event:JSON.parse(e.data),received:Date.now()});});}};
});
const page=await context.newPage();const errors=[],requests=[],responses=[];let session;
page.on('response',r=>{if(r.url().endsWith('/client-result'))responses.push({url:r.url(),status:r.status()});});
page.on('pageerror',e=>errors.push(e.message));
page.on('request',r=>{if(r.url().includes('/api/'))requests.push({url:r.url(),method:r.method(),body:r.postData(),at:Date.now()});});
const result={label:expectedMode,started_at:new Date().toISOString(),status:'failed',errors,stages:[]};
const wait=ms=>new Promise(r=>setTimeout(r,ms));
async function get(path){const r=await page.request.get(apiURL+'/api/v1/'+path,{timeout:20000});assert.equal(r.status(),200);return r.json();}
async function snap(){return get('sessions/'+session);}
async function until(fn,label,timeout=120000){const start=Date.now();while(Date.now()-start<timeout){const r=await fn();if(r)return r;await wait(750);}throw Error('Timed out: '+label);}
async function settled(){await until(async()=>!(await snap()).movement,'movement settled');}
async function pulse(axis,target){
 const surface=page.getByRole('group',{name:'Live playable ruins',exact:true});await surface.focus();
 for(let i=0;i<25;i++){
  const s=await snap(),d=target-s.player.position[axis];if(Math.abs(d)<.85)return;
  const keys=axis===0?(d>0?['KeyD','KeyS']:['KeyA','KeyW']):(d>0?['KeyA','KeyS']:['KeyD','KeyW']);
  for(const key of keys)await page.keyboard.down(key);
  await wait(Math.min(600,Math.max(60,Math.abs(d)/2.5*600)));
  const stop=page.waitForResponse(r=>r.url().endsWith('/commands')&&r.request().method()==='POST'&&JSON.parse(r.request().postData()).type==='stop',{timeout:60000});
  for(const key of keys)await page.keyboard.up(key);
  await stop;await settled();
 }
 throw Error('Keyboard waypoint did not converge');
}
async function clickGround(target){
 await wait(1200);const s=await snap(),[x,y,z]=s.player.position,b=await page.locator('canvas').boundingBox();
 const cam=new OrthographicCamera(-b.width/2,b.width/2,b.height/2,-b.height/2,.1,100);cam.zoom=Math.max(12,Math.min(b.width/14,b.height/11,72));cam.position.set(x+14,y+14.35,z+14);cam.lookAt(x,y+.35,z);cam.updateProjectionMatrix();cam.updateMatrixWorld();
 const p=new Vector3(...target).project(cam);assert.ok(Math.abs(p.x)<1&&Math.abs(p.y)<1,'ground target visible');
 await page.mouse.click(b.x+(p.x+1)*b.width/2,b.y+(1-p.y)*b.height/2);
 await until(async()=>{const q=await snap();return Math.hypot(q.player.position[0]-target[0],q.player.position[2]-target[2])<.6},'walk to '+target);
}
try{
 const health=await get('health');assert.equal(health.status,'ok','Real-provider test refuses mock or degraded backend');
 session=process.env.DARWIN_SESSION;
 if(!session){const created=await page.request.post(apiURL+'/api/v1/sessions',{data:{command_id:'browser_'+Date.now(),seed:'dragon_demo'},timeout:30000});assert.equal(created.status(),201);session=(await created.json()).session_id;}
 result.session=session;console.log('Session',session);
 await page.goto(game+'/?session='+session);
 await page.getByRole('button',{name:/Open gate|Close gate/,exact:true}).waitFor({timeout:60000});

 let s=await snap();
 if(!s.facts['gate.open']){await page.getByRole('button',{name:'Open gate',exact:true}).click();await until(async()=>(await snap()).facts['gate.open'],'gate opens');}
 s=await snap();
 if(!s.player.inventory.includes('seal_1')){await page.getByRole('button',{name:'pickup seal',exact:true}).click();await until(async()=>(await snap()).player.inventory.includes('seal_1'),'seal pickup');}
 console.log('Seal collected');
 let rang=false;
 const active=await until(async()=>{
  const s=await snap();
  if(s.facts['bridge.active'])return s;
  const latest=s.generation_summaries.at(-1);
  if(latest&&['failed','rejected'].includes(latest.status)){
   result.failed_generation=await get('sessions/'+session+'/generations/'+latest.generation_id);
   result.trace=await get('sessions/'+session+'/generations/'+latest.generation_id+'/agents');
   throw Error('Generation '+latest.status);
  }
  if(!rang&&!s.facts['dragon.distracted']&&latest?.status==='active'){
   rang=true;await page.getByRole('button',{name:'ring bell',exact:true}).click();console.log('Playing selected bell objective');
  }
  return null;
 },'generated bridge activates');
 result.activated_at=new Date().toISOString();
 const scene=active.scene_summaries.find(s=>s.status==='active');result.scene=scene.scene_id;result.generation=scene.generation_id;
 console.log('Bridge active',scene.generation_id);
 await settled();
 await pulse(0,6.5);await pulse(2,12.9);
 await clickGround([12,2,13.5]);await clickGround([18.5,2,12.5]);
 const final=await snap();assert.equal(final.player.region_id,'far_landing');
 const generation=await get('sessions/'+session+'/generations/'+scene.generation_id);assert.equal(generation.status,'completed');result.generation_record=generation;
 result.trace=await until(async()=>{const r=await get('sessions/'+session+'/generations/'+scene.generation_id+'/agents');return r?.status!=='running'?{value:r}:null},'agent evidence final');result.trace=result.trace.value;
 if(expectedMode==='team')for(const role of ['router','director','builder','narrative'])assert.ok(result.trace?.tasks.some(t=>t.role===role&&t.status==='succeeded'),'actual '+role+' contribution');
 const recorded=await page.evaluate(()=>window.__darwinEvents);result.events=recorded;
 const activated=recorded.find(x=>x.event.type==='scene.activated'&&x.event.scene_id===scene.scene_id);
 assert.ok(activated,'actual scene activation event');
 assert.ok(requests.some(r=>r.url.endsWith('/scenes/'+scene.scene_id+'/client-result')&&JSON.parse(r.body).status==='ready'&&r.at<=activated.received),'ready request before activation event');
 assert.ok(responses.some(r=>r.url.endsWith('/scenes/'+scene.scene_id+'/client-result')&&r.status===202),'readiness accepted by backend');
 if(expectedMode==='team'){
  const selectedKey=['a','b'][generation.candidates.findIndex(c=>c.candidate_id===generation.selection.selected_candidate_id)];
  const lines=result.trace.tasks.filter(t=>t.role==='narrative'&&t.status==='succeeded').flatMap(t=>(t.output_artifact.items??[]).filter(i=>i.key===selectedKey).flatMap(i=>i.lines));
  assert.ok(lines.length>0,'nonempty selected narrative contribution');
  const delivered=recorded.find(x=>x.event.type==='dialogue.ready'&&x.event.generation_id===scene.generation_id&&x.event.event_id>activated.event.event_id&&lines.some(l=>l.text===x.event.payload.text));
  assert.ok(delivered,'selected narrative actually delivered after activation');result.delivered_dialogue=delivered.event;
 }
 const monitor=await context.newPage();const monitorPosts=[];monitor.on('pageerror',e=>errors.push(e.message));monitor.on('request',r=>{if(r.method()==='POST'&&r.url().includes('/api/'))monitorPosts.push(r.url())});
 await monitor.goto(monitorURL+'/?session='+session);
 await monitor.getByRole('button',{name:'Activity View',exact:true}).click();
 await monitor.getByRole('button',{name:'Overview',exact:true}).click();
 await monitor.locator('#generation-select').selectOption(scene.generation_id);
 if(expectedMode==='team'){
  await monitor.getByRole('heading',{name:'Agent team contributions'}).waitFor();
  for(const role of ['router','director','builder','narrative'])await until(async()=>await monitor.locator('[data-agent-role="'+role+'"]').count(),role+' contribution');
  await monitor.getByRole('heading',{name:'Agent team contributions'}).scrollIntoViewIfNeeded();
 }
 await monitor.screenshot({path:evidence+'.dashboard.png',fullPage:true});
 await monitor.setViewportSize({width:390,height:844});
 assert.ok(await monitor.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),'narrow dashboard has no horizontal overflow');
 await monitor.screenshot({path:evidence+'.narrow.png',fullPage:true});
 await page.reload();await page.getByRole('button',{name:'Close gate',exact:true}).waitFor();
 assert.equal((await snap()).player.region_id,'far_landing');assert.equal((await snap()).facts['bridge.active'],true);
 await page.screenshot({path:evidence+'.game.png',fullPage:true});
 assert.deepEqual(monitorPosts,[]);assert.deepEqual(errors,[]);
 result.status='passed';result.position=final.player.position;result.monitor_posts=monitorPosts;
 console.log('PASS',JSON.stringify({session,generation:result.generation,position:result.position}));
}catch(e){result.error=e.message;console.error(e.message);if(session){result.last_snapshot=await snap().catch(()=>null);}process.exitCode=1;}
finally{result.events=await page.evaluate(()=>window.__darwinEvents??[]).catch(()=>[]);result.ended_at=new Date().toISOString();result.readiness=requests.filter(r=>r.url.endsWith('/client-result'));await writeFile(evidence,JSON.stringify(result,null,2));await browser.close();}
