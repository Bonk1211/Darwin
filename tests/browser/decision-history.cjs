// Controlled transport checks retained proposals across progression and refresh.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const fixture = require('../../contracts/fixtures/demo.json');
(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    await context.addInitScript(() => {
      sessionStorage.setItem('darwin.monitor.presentation', 'Overview');
      window.__streams = [];
      window.EventSource = class extends EventTarget {
        constructor() { super(); window.__streams.push(this); setTimeout(() => this.onopen?.(), 0); }
        close() {}
      };
    });
    const data = structuredClone(fixture);
    data.generations.forEach(record => { record.status = 'completed'; });
    data.snapshot.generation_summaries.forEach(record => { record.status = 'completed'; });
    let progressed = false;
    await context.route('**/api/v1/**', route => {
      const pathname = new URL(route.request().url()).pathname;
      let json;
      if (pathname.endsWith('/health')) json = { status: 'ok', contract_version: 3, renderer: 'threejs', director_status: 'configured', demo_tools_enabled: false };
      else if (pathname.endsWith('/agents')) json = null;
      else if (pathname.includes('/generations/')) {
        json = data.generations.find(record => pathname.endsWith('/' + record.generation_id));
        if (!json) return route.fulfill({status:404,json:{message:'No test route'}});
      } else {
        json = structuredClone(data.snapshot);
        if (!progressed) { json.generation_summaries = json.generation_summaries.slice(0,1); json.active_generation_id = data.generations[0].generation_id; }
      }
      return route.fulfill({ json });
    });
    const page = await context.newPage();
    await page.goto('http://127.0.0.1:5174/?session=' + data.snapshot.session_id);
    const oldTitle = data.generations[0].candidates[0].title;
    const oldProposal = page.locator('.lineage-item').filter({hasText:oldTitle});
    await oldProposal.waitFor();
    progressed = true;
    data.snapshot.last_event_id += 1;
    data.snapshot.revision += 1;
    const event = structuredClone(data.events.find(event => event.generation_id) || data.events[0]);
    event.event_id = data.snapshot.last_event_id;
    event.revision = data.snapshot.revision;
    await page.evaluate(event => window.__streams.at(-1).dispatchEvent(new MessageEvent('engine_event',{data:JSON.stringify(event)})), event);
    await page.locator('.lineage-item').filter({hasText:data.generations.at(-1).candidates[0].title}).waitFor();
    assert.equal(await oldProposal.count(),1);
    await page.reload();
    await oldProposal.waitFor();
    await page.waitForFunction(count => [...document.querySelectorAll('.lineage-item small')].filter(node=>node.textContent==='Proposal').length === count,
      data.generations.reduce((sum,record)=>sum+record.candidates.length,0));
    await oldProposal.click();
    await page.getByRole('tab', {name:'Overview', exact:true}).click();
    await page.locator('.lineage').screenshot({path:'runtime/decision-history.png'});
    console.log('PASS: completed proposals survive progression, refresh, and historical selection.');
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
