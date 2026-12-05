// Isolated browser regression: fixture API/SSE transport, real React and WebGL.
// Run with the monitor dev server available: node tests/browser/agent-island.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const fixture = require('../../contracts/fixtures/demo.json');
const origin = process.env.MONITOR_ORIGIN || 'http://127.0.0.1:5174';
const sessionUrl = `${origin}/?session=${encodeURIComponent(fixture.snapshot.session_id)}`;
const artifacts = path.resolve(__dirname, '../../runtime/agent-island');
fs.mkdirSync(artifacts, { recursive: true });

function fixtureResponse(data, pathname, trace = null) {
  if (pathname.endsWith('/health')) return { status: 'ok', contract_version: 3, renderer: 'threejs', demo_tools_enabled: false, director_status: 'configured' };
  if (pathname.endsWith('/agents')) return trace;
  if (pathname.includes('/generations/')) return data.generations.find(g => pathname.endsWith('/' + g.generation_id));
  if (pathname.includes('/scenes/')) return data.scenes.find(s => pathname.endsWith('/' + s.recipe.scene_id));
  return data.snapshot;
}

async function attachFixture(context) {
  await context.addInitScript(() => {
    window.EventSource = class {
      constructor() { setTimeout(() => this.onopen?.(), 0); }
      addEventListener() {}
      close() {}
    };
  });
  await context.route('**/api/v1/**', route => route.fulfill({ json: fixtureResponse(fixture, new URL(route.request().url()).pathname) }));
}

async function run() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const errors = [];
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1100 }, reducedMotion: 'reduce' });
    const page = await context.newPage();
    page.on('pageerror', error => errors.push(error.message));
    const emptyRequests = [];
    page.on('request', request => { if (request.url().includes('/api/v1/')) emptyRequests.push(request.url()); });
    await page.goto(`${origin}/?sample=active`);
    await page.getByRole('textbox', { name: 'Game session ID' }).waitFor();
    assert.equal(await page.getByRole('link', { name: 'Explore mock tree' }).count(), 0);
    assert.equal(await page.getByRole('tab', { name: 'Agent Island' }).count(), 0);
    assert.deepEqual(emptyRequests, [], 'An empty dashboard must not create or fetch a session');
    await attachFixture(context);
    await page.getByRole('textbox', { name: 'Game session ID' }).fill(fixture.snapshot.session_id);
    await page.getByRole('button', { name: 'Open session' }).click();
    await page.locator('.island-map-label').first().waitFor();
    await page.screenshot({ path: path.join(artifacts, 'desktop.png'), fullPage: true });
    assert.equal(await page.getByRole('tab', { name: 'Agent Island', exact: true }).getAttribute('aria-selected'), 'true');
    await page.getByRole('heading', { name: 'Darwin Engine', level: 1 }).waitFor();
    assert.deepEqual(await page.getByRole('tab').allTextContents(), ['Overview', 'Agent Island', 'Evidence', 'Build tools']);
    await page.getByRole('tab', { name: 'Agent Island' }).press('ArrowRight');
    assert.equal(await page.getByRole('tab', { name: 'Evidence' }).getAttribute('aria-selected'), 'true');
    await page.getByRole('tab', { name: 'Evidence' }).press('ArrowLeft');
    const darwin = page.locator('.island-role-buttons button').nth(1);
    await darwin.focus(); await page.keyboard.press('Enter');
    assert.equal(await page.locator('#island-role-name').innerText(), 'Darwin');
    assert.equal(await page.locator('#island-role-details').evaluate(el => el === document.activeElement), true);
    // Keep picking independent of animation and label height. Switching tabs
    // recreates the canvas; allow asynchronous shader preparation to finish.
    for (let attempt = 0; attempt < 10; attempt++) {
      const label = await page.locator('.island-map-label').filter({ hasText: 'Builder' }).boundingBox();
      await page.mouse.click(label.x + label.width / 2, label.y + label.height / 2 + 40);
      if (await page.locator('#island-role-name').innerText() === 'Builder') break;
      await page.waitForTimeout(100);
    }
    assert.equal(await page.locator('#island-role-name').innerText(), 'Builder');

    await page.getByRole('tab', { name: 'Overview', exact: true }).click();
    assert.equal(await page.locator('.island-surface canvas').count(), 0);
    await page.getByRole('tab', { name: 'Evidence', exact: true }).click();
    await page.locator('[data-disclosure-key="proposals"] > summary').click();
    await page.getByRole('tab', { name: 'Agent Island', exact: true }).click();
    await page.getByRole('tab', { name: 'Evidence', exact: true }).click();
    assert.equal(await page.locator('[data-disclosure-key="proposals"]').getAttribute('open'), '');
    assert.equal(await page.getByRole('tab', { name: 'Evidence', exact: true }).getAttribute('aria-selected'), 'true');
    await page.screenshot({ path: path.join(artifacts, 'activity-desktop.png'), fullPage: true });
    await page.reload();
    assert.equal(await page.getByRole('tab', { name: 'Evidence', exact: true }).getAttribute('aria-selected'), 'true');
    await page.getByRole('tab', { name: 'Agent Island', exact: true }).click();
    await page.locator('#generation-select').selectOption('gen_initial');
    assert.equal(await page.locator('.view-bar').getByLabel('Inspect generation').inputValue(), 'gen_initial');
    await page.getByRole('tab', { name: 'Overview', exact: true }).click();
    assert.equal(await page.locator('#generation-select').inputValue(), 'gen_initial');
    await page.getByRole('tab', { name: 'Agent Island', exact: true }).click();
    await page.locator('.view-bar').getByText('Pinned generation gen_initial', { exact: true }).waitFor();
    await page.locator('.view-bar').getByRole('button', { name: 'Follow latest', exact: true }).click();
    assert.equal(await page.locator('#generation-select').inputValue(), '');
    assert.equal(await page.locator('.generation-pin').count(), 0);

    await page.setViewportSize({ width: 390, height: 844 });
    await page.locator('.island-map-label').first().waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    const surface = await page.locator('.island-map-column').boundingBox();
    const details = await page.locator('.island-details').boundingBox();
    assert.ok(details.y >= surface.y + surface.height - 1, 'Narrow details must be below the island');
    await page.screenshot({ path: path.join(artifacts, 'narrow.png'), fullPage: true });
    await page.getByRole('tab', { name: 'Overview', exact: true }).click();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.screenshot({ path: path.join(artifacts, 'activity-narrow.png'), fullPage: true });
    await context.close();

    // A controlled live transport lets the test count every read and mutation,
    // advance recorded stages, and deliver a late event from another generation.
    const live = await browser.newContext({ viewport: { width: 1440, height: 1100 } });
    const p = await live.newPage();
    p.on('pageerror', error => errors.push(error.message));
    const requests = [];
    let data = structuredClone(fixture);
    let trace = null;
    const latest = data.generations.at(-1);
    latest.status = 'planning'; latest.selection = null; latest.candidates = []; latest.validation = []; latest.scene_id = null;
    data.snapshot.generation_summaries.at(-1).status = 'planning';
    data.snapshot.scene_summaries = [];
    data.events = [];
    await live.addInitScript(() => {
      window.__streams = [];
      window.__draws = 0;
      window.__contexts = new Set();
      for (const ctor of [WebGLRenderingContext, WebGL2RenderingContext]) {
        for (const method of ['drawElements', 'drawArrays']) {
          const draw = ctor.prototype[method];
          ctor.prototype[method] = function (...args) { window.__draws++; window.__contexts.add(this); return draw.apply(this, args); };
        }
      }
      window.EventSource = class extends EventTarget {
        constructor(url) { super(); this.url = url; window.__streams.push(this); setTimeout(() => this.onopen?.(), 0); }
        close() { this.closed = true; }
      };
    });
    await live.route('**/api/v1/**', async route => {
      const request = route.request(); requests.push(`${request.method()} ${new URL(request.url()).pathname}`);
      await route.fulfill({ json: fixtureResponse(data, new URL(request.url()).pathname, trace) });
    });
    await p.goto(sessionUrl);
    await p.locator('.island-role-buttons button').first().filter({ hasText: 'Working' }).waitFor();
    await p.locator('.island-map-label').first().waitFor();
    await p.getByText('No agent trace recorded. This generation may use the single Director.').waitFor({ state: 'attached' });
    const before = requests.length;
    for (let i = 0; i < 3; i++) {
      await p.getByRole('tab', { name: 'Overview', exact: true }).click();
      assert.equal(await p.locator('.island-surface canvas').count(), 0);
      await p.getByRole('tab', { name: 'Agent Island', exact: true }).click();
    }
    assert.equal(requests.length, before, 'Toggling must not fetch or send commands');
    assert.equal(await p.evaluate(() => window.__streams.length), 1);
    const keeperLabel = name => p.locator('.island-map-label').filter({ hasText: name });
    await keeperLabel('Director').getByText('Reading evidence', { exact: true }).waitFor();
    const plinthPosition = await keeperLabel('Director').boundingBox();
    await keeperLabel('Director').getByText('Studying the map', { exact: true }).waitFor();
    const mapPosition = await keeperLabel('Director').boundingBox();
    assert.ok(Math.hypot(mapPosition.x - plinthPosition.x, mapPosition.y - plinthPosition.y) > 20, 'Director walks between evidence and map');
    await p.screenshot({ path: path.join(artifacts, 'director-working.png'), fullPage: true });
    async function emit(event) {
      await p.evaluate(e => window.__streams.at(-1).dispatchEvent(new MessageEvent('engine_event', { data: JSON.stringify(e) })), event);
    }
    data = structuredClone(fixture);
    data.generations.at(-1).status = 'selecting'; data.generations.at(-1).selection = null; data.generations.at(-1).scene_id = null;
    data.snapshot.generation_summaries.at(-1).status = 'selecting'; data.snapshot.scene_summaries = [];
    data.snapshot.last_event_id = 28;
    const proposed = { ...fixture.events.find(e => e.type === 'candidates.proposed' && e.generation_id === latest.generation_id), event_id: 28 };
    await emit(proposed);
    await p.locator('.island-role-buttons button').nth(1).filter({ hasText: 'Working' }).waitFor();
    await keeperLabel('Darwin').getByText('Reading evidence', { exact: true }).waitFor();
    await keeperLabel('Director').getByText('Handing over', { exact: true }).waitFor();
    const courierLabel = await keeperLabel('Director').boundingBox();
    const receiverLabel = await keeperLabel('Darwin').boundingBox();
    assert.ok(courierLabel.y + courierLabel.height <= receiverLabel.y || receiverLabel.y + receiverLabel.height <= courierLabel.y ||
      courierLabel.x + courierLabel.width <= receiverLabel.x || receiverLabel.x + receiverLabel.width <= courierLabel.x,
    'Courier and receiver names remain readable during handoff');
    await p.screenshot({ path: path.join(artifacts, 'handoff.png'), fullPage: true });
    const recorded = await p.locator('.island-role-buttons').innerText();
    await emit({ ...proposed, event_id: 29, generation_id: 'gen_initial', payload: { generation_id: 'gen_initial' } });
    assert.equal(await p.locator('.island-role-buttons').innerText(), recorded);
    data.generations.at(-1).selection = structuredClone(fixture.generations.at(-1).selection);
    data.snapshot.last_event_id = 30;
    await emit({ ...fixture.events.find(e => e.type === 'selection.completed' && e.generation_id === latest.generation_id), event_id: 30 });
    await p.locator('.island-role-buttons button').nth(2).filter({ hasText: 'Working' }).waitFor();
    await keeperLabel('Builder').getByText('Gathering materials', { exact: true }).waitFor();
    await keeperLabel('Builder').getByText('Preparing the scene', { exact: true }).waitFor();
    await p.screenshot({ path: path.join(artifacts, 'builder-working.png'), fullPage: true });
    await p.emulateMedia({ reducedMotion: 'reduce' });
    await p.getByText('Reduced motion enabled').waitFor();
    await p.waitForTimeout(150);
    const draws = await p.evaluate(() => window.__draws);
    await p.waitForTimeout(250);
    assert.equal(await p.evaluate(() => window.__draws), draws, 'Reduced motion must stop continuous drawing');
    await p.evaluate(() => { Object.defineProperty(document, 'hidden', { configurable: true, value: true }); document.dispatchEvent(new Event('visibilitychange')); });
    assert.equal(await p.locator('.island-surface canvas').count(), 0, 'Hidden tab must release island canvas');
    await p.evaluate(() => { Object.defineProperty(document, 'hidden', { configurable: true, value: false }); document.dispatchEvent(new Event('visibilitychange')); });
    await p.locator('.island-map-label').first().waitFor();
    await p.evaluate(() => window.dispatchEvent(new Event('offline')));
    await p.getByRole('status', { name: 'Connection: offline' }).waitFor();
    await p.locator('.island-role-buttons button').nth(2).filter({ hasText: 'Unavailable' }).waitFor();
    await p.evaluate(() => window.__streams.at(-1).onopen());
    data = structuredClone(fixture); data.snapshot.last_event_id = 31;
    await emit({ ...fixture.events.find(e => e.type === 'scene.prepared' && e.generation_id === latest.generation_id), event_id: 31 });
    await p.locator('.island-role-buttons button').nth(2).filter({ hasText: 'Completed' }).waitFor();
    await p.locator('.island-role-buttons button').nth(2).click();
    await p.locator('.island-details').getByText(/Persisted recipe:/).waitFor();
    const preparedReads = requests.length;
    await p.getByRole('tab', { name: 'Overview', exact: true }).click();
    await p.getByRole('tab', { name: 'Agent Island', exact: true }).click();
    assert.equal(requests.length, preparedReads, 'Both views share the same persisted scene read');
    await p.emulateMedia({ reducedMotion: 'no-preference' });
    await keeperLabel('Gateway').getByText('Awaiting activation', { exact: true }).waitFor();
    assert.match(await p.locator('.island-role-buttons button').nth(3).innerText(), /Waiting/);
    await p.screenshot({ path: path.join(artifacts, 'gateway-waiting.png'), fullPage: true });
    assert.ok(requests.every(r => r.startsWith('GET ')), 'Observation must not issue gameplay mutations');
    // Context loss must retain role inspection and an explicit Overview escape.
    await p.waitForFunction(() => [...window.__contexts].some(ctx => ctx.canvas === document.querySelector('.island-surface canvas')));
    await p.evaluate(() => {
      const canvas = document.querySelector('.island-surface canvas');
      const gl = [...window.__contexts].find(ctx => ctx.canvas === canvas);
      gl.getExtension('WEBGL_lose_context').loseContext();
    });
    await p.getByRole('button', { name: 'Open Overview', exact: true }).click();
    assert.equal(await p.getByRole('tab', { name: 'Overview', exact: true }).getAttribute('aria-selected'), 'true');
    // Controlled team evidence must survive the new presentation shell and remain read-only.
    const generation = data.generations.at(-1);
    trace = { schema_version: 1, mode: 'team', session_id: data.snapshot.session_id,
      generation_id: generation.generation_id, branch_id: generation.branch_id,
      source_revision: generation.source_revision, status: 'completed',
      tasks: ['router', 'director', 'builder', 'narrative'].map(role => ({
        task_id: `fixture_${role}`, parent_task_id: null, role, attempt: 1, status: 'succeeded',
        requested_model: 'controlled-fixture', actual_model: 'controlled-fixture',
        started_at: null, ended_at: null, duration_ms: 10, input_tokens: null, output_tokens: null,
        cost_usd: null, input_artifact: {}, output_artifact: { reason: `Controlled ${role} contribution` }, validation_errors: [],
      })) };
    await p.reload();
    await p.getByRole('tab', { name: 'Overview', exact: true }).click();
    for (const role of ['router', 'director', 'builder', 'narrative']) {
      await p.locator(`[data-agent-role="${role}"]`).getByText(`Controlled ${role} contribution`, { exact: true }).waitFor();
    }
    await p.setViewportSize({ width: 390, height: 844 });
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    assert.ok(requests.every(r => r.startsWith('GET ')), 'Team evidence must remain read-only');
    await p.screenshot({ path: path.join(artifacts, 'team-merged-narrow.png'), fullPage: true });
    await live.close();
    assert.deepEqual(errors, []);
    const unsupported = await browser.newContext();
    await attachFixture(unsupported);
    await unsupported.addInitScript(() => {
      const get = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function (type, ...args) { return /webgl/.test(type) ? null : get.call(this, type, ...args); };
    });
    const fallback = await unsupported.newPage();
    await fallback.goto(sessionUrl);
    await fallback.getByRole('button', { name: 'Open Overview', exact: true }).waitFor();
    await fallback.locator('.island-role-buttons button').nth(2).click();
    assert.equal(await fallback.locator('#island-role-name').innerText(), 'Builder');
    await fallback.getByRole('button', { name: 'Open Overview', exact: true }).click();
    assert.equal(await fallback.getByRole('tab', { name: 'Overview', exact: true }).getAttribute('aria-selected'), 'true');
    await unsupported.close();
    if (process.env.LOCAL_ORIGIN) {
      const local = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
      const game = await local.newPage();
      await game.goto(process.env.LOCAL_ORIGIN);
      await game.locator('.island-map-label').first().waitFor();
      const map = await game.locator('.island-map-column').boundingBox();
      const panel = await game.locator('.island-details').boundingBox();
      assert.ok(map.width > 300 && panel.y >= map.y + map.height - 1, 'Narrow embedded monitor uses stacked layout, even on a desktop viewport');
      await game.screenshot({ path: path.join(artifacts, 'game-reference.png') });
      await game.getByRole('button', { name: 'Inspect', exact: true }).click();
      assert.match(await game.locator('.island-context').innerText(), /No Game Master connected/);
      assert.equal(await game.locator('.island-role-buttons').getByText('Unavailable', { exact: false }).count(), 4);
      await game.screenshot({ path: path.join(artifacts, 'local-island.png'), fullPage: true });
      await game.getByRole('button', { name: 'Play', exact: true }).click();
      assert.equal(await game.locator('.island-surface canvas').count(), 0);
      await local.close();
    }
    console.log(JSON.stringify({ result: 'passed', checks: ['figure picking', 'keyboard', 'session preference', 'generation selection', 'dashboard disclosures', 'desktop and narrow layouts', 'no duplicate requests or mutations', 'live stage updates', 'team contribution cards', 'contextual station routines', 'courier handoffs and readable labels', 'late-generation events', 'reduced motion', 'hidden tab', 'disconnection', 'WebGL context loss'], artifacts }, null, 2));
  } finally { await browser.close(); }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
