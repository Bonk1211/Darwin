// Real WebGL, controlled read-only transport: connection poses and idle motion.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const fixture = require('../../contracts/fixtures/demo.json');
const origin = process.env.MONITOR_ORIGIN || 'http://127.0.0.1:5174';
const artifacts = path.resolve(__dirname, '../../runtime/island-presence');
fs.mkdirSync(artifacts, { recursive: true });

async function run() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const errors = [], requests = [];
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1100 } });
    await context.addInitScript(() => {
      window.__streams = [];
      window.EventSource = class extends EventTarget {
        constructor() { super(); window.__streams.push(this); setTimeout(() => this.onopen?.(), 0); }
        close() {}
      };
    });
    let unavailable = true;
    const data = structuredClone(fixture);
    const generation = data.generations.at(-1);
    generation.status = 'planning'; generation.candidates = []; generation.validation = []; generation.selection = null; generation.scene_id = null;
    data.snapshot.generation_summaries.at(-1).status = 'planning'; data.snapshot.scene_summaries = [];
    let taskStatus = 'pending';
    await context.route('**/api/v1/**', route => {
      const request = route.request(), pathname = new URL(request.url()).pathname;
      requests.push(request.method());
      if (unavailable) return route.fulfill({ status: 503, json: { message: 'Connection unavailable' } });
      let json = data.snapshot;
      if (pathname.endsWith('/health')) json = { status: 'ok', contract_version: 3, renderer: 'threejs', demo_tools_enabled: false, director_status: 'configured' };
      else if (pathname.endsWith('/agents')) json = {
        schema_version: 1, mode: 'team', generation_id: generation.generation_id, branch_id: generation.branch_id,
        source_revision: generation.source_revision, status: 'running', tasks: [{
          task_id: 'presence-director', parent_task_id: null, role: 'director', attempt: 1, status: taskStatus,
          requested_model: 'fixture', actual_model: 'fixture', started_at: null, ended_at: null, duration_ms: null,
          input_tokens: null, output_tokens: null, cost_usd: null, input_artifact: {}, output_artifact: {},
          validation_errors: taskStatus === 'failed' ? ['Recorded test failure'] : [],
        }],
      };
      else if (pathname.endsWith('/route-map')) {
        const record = data.generations.find(g => pathname.includes(`/generations/${g.generation_id}/`));
        json = { contract_version: 3, session_id: data.snapshot.session_id, branch_id: data.snapshot.branch_id,
          generation_id: record.generation_id, candidate_id: record.selection?.selected_candidate_id ?? null, path: [],
          checkpoint: { revision: data.snapshot.revision, player_position: data.snapshot.player.position, entities: data.snapshot.entities, navigation: data.snapshot.navigation } };
      } else if (pathname.includes('/generations/')) json = data.generations.find(g => pathname.endsWith('/' + g.generation_id));
      else if (pathname.includes('/scenes/')) json = data.scenes.find(s => pathname.endsWith('/' + s.recipe.scene_id));
      return route.fulfill({ json });
    });
    const p = await context.newPage();
    p.on('pageerror', error => errors.push(error.message));
    const url = `${origin}/?session=${encodeURIComponent(fixture.snapshot.session_id)}`;
    async function keeper() {
      return p.evaluate(async () => {
        const url = performance.getEntriesByType('resource').map(r => r.name).find(url => url.includes('/@react-three_fiber.js'));
        const fiber = await import(url);
        const figure = fiber._roots.get(document.querySelector('.island-surface canvas')).store.getState().scene.getObjectByName('keeper-director');
        const body = figure.children.find(c => c.type === 'Group');
        return { ...figure.userData, position: figure.position.toArray(), lean: body.rotation.x, yaw: figure.rotation.y };
      });
    }
    async function waitMood(mood) {
      await p.locator('.island-surface canvas').waitFor();
      await p.evaluate(async () => {
        const url = performance.getEntriesByType('resource').map(r => r.name).find(url => url.includes('/@react-three_fiber.js'));
        window.__fiber = await import(url);
      });
      await p.waitForFunction(mood => window.__fiber._roots.get(document.querySelector('.island-surface canvas'))?.store.getState().scene.getObjectByName('keeper-director')?.userData.mood === mood, mood);
    }
    await p.goto(url);
    await p.locator('.agent-island[data-presence="disconnected"]').waitFor();
    await waitMood('disconnected');
    assert.ok((await keeper()).lean >= .1, 'Failed initial connection lowers the figure');
    await p.screenshot({ path: path.join(artifacts, 'disconnected.png') });
    unavailable = false;
    await p.reload();
    await waitMood('idle');
    assert.equal(await p.locator('.island-map-label small').count(), 0, 'Names have no movement captions');
    assert.deepEqual(await p.locator('.island-map-label').allTextContents(), ['Director'], 'Only the selected figure is labeled at rest');
    assert.equal(await p.locator('.island-map-label').evaluate(el => getComputedStyle(el).backgroundColor), 'rgba(0, 0, 0, 0)', 'Labels have no opaque badge');
    assert.equal(await p.locator('[data-island-role="narrative"] strong').innerText(), 'Narrator');
    assert.equal((await keeper()).lean, 0, 'Connected idle stands upright');
    const start = await keeper();
    await p.waitForFunction(() => window.__fiber._roots.get(document.querySelector('.island-surface canvas'))?.store.getState().scene.getObjectByName('keeper-director')?.userData.action === 'stretch');
    assert.notDeepEqual((await keeper()).position, start.position, 'Idle walks a short distance before stretching');
    await p.screenshot({ path: path.join(artifacts, 'connected-idle.png') });
    taskStatus = 'running';
    await waitMood('working');
    taskStatus = 'failed';
    await waitMood('failed');
    const failed = await keeper();
    await p.waitForTimeout(400);
    assert.deepEqual((await keeper()).position, failed.position, 'Failure stops movement immediately');
    assert.ok(failed.lean > .1);
    taskStatus = 'succeeded';
    await waitMood('success');
    await p.locator('[data-island-role="director"]').filter({ hasText: 'Completed' }).waitFor();
    await p.evaluate(() => {
      Object.defineProperty(navigator, 'onLine', { configurable: true, value: false });
      window.dispatchEvent(new Event('offline'));
    });
    await waitMood('disconnected');
    const stopped = await keeper();
    await p.waitForTimeout(500);
    assert.deepEqual((await keeper()).position, stopped.position);
    await p.evaluate(() => {
      Object.defineProperty(navigator, 'onLine', { configurable: true, value: true });
      window.__streams.at(-1).onerror?.();
    });
    await waitMood('connecting');
    assert.notEqual((await keeper()).yaw, stopped.yaw, 'Connecting looks toward the gateway');
    await p.evaluate(() => window.__streams.at(-1).onopen?.());
    await waitMood('success');
    await p.emulateMedia({ reducedMotion: 'reduce' });
    await p.waitForTimeout(400);
    const reduced = await keeper();
    await p.waitForTimeout(400);
    assert.deepEqual(await keeper(), reduced, 'Reduced motion keeps all pose transforms static');
    await p.setViewportSize({ width: 390, height: 844 });
    await p.waitForTimeout(600);
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await p.screenshot({ path: path.join(artifacts, 'narrow.png') });
    assert.ok(requests.every(method => method === 'GET'));
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ result: 'passed', checks: ['initial connection failure', 'idle stroll and stretch', 'working/failure/success poses', 'disconnect/reconnect', 'reduced motion', 'names only', 'narrow layout', 'no commands'], artifacts }));
  } finally { await browser.close(); }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
