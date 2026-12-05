// Opt-in. With all other game tabs closed, pass the ID of a local session with a prepared scene:
// node tests/browser/pending-scene-reload.mjs SESSION_ID
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const session = process.argv[2];
assert.match(session ?? '', /^[A-Za-z0-9_-]+$/, 'Pass the ID of a session awaiting browser readiness.');
const game = new URL(process.env.DARWIN_GAME_URL ?? 'http://127.0.0.1:5173');
const api = new URL(process.env.DARWIN_API_URL ?? 'http://127.0.0.1:8000');
for (const url of [game, api]) assert.ok(['localhost', '127.0.0.1', '[::1]'].includes(url.hostname), 'Use a local stack.');
const endpoint = new URL('/api/v1/sessions/' + session, api);
game.searchParams.set('session', session);

async function read(url) {
  const reply = await fetch(url);
  assert.equal(reply.status, 200, 'Expected a readable session or scene.');
  return reply.json();
}

const initial = await read(endpoint);
const pending = initial.scene_summaries.filter(s => s.status === 'awaiting_client');
assert.equal(pending.length, 1, 'Prepare one scene and leave the game closed until the test starts.');
const { scene_id: sceneId, generation_id: generationId } = pending[0];
const scenePath = endpoint.pathname + '/scenes/' + sceneId;
const reportPath = scenePath + '/client-result';
const require = createRequire(import.meta.url);
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE ?? require.resolve('playwright'));
const browser = await chromium.launch({
  executablePath: process.env.CHROME_PATH ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
});

try {
  const page = await browser.newPage();
  const reports = [];
  page.on('request', request => {
    if (request.method() === 'POST' && new URL(request.url()).pathname === reportPath) reports.push(request.postDataJSON());
  });
  const receipt = page.waitForResponse(r => new URL(r.url()).pathname === reportPath && r.request().method() === 'POST');
  await page.goto(game.href);
  const reply = await receipt;
  assert.equal(reply.status(), 202);
  assert.equal((await reply.json()).status, 'accepted');
  assert.deepEqual(reports.map(r => [r.generation_id, r.status, r.error_code]), [[generationId, 'ready', null]]);
  assert.equal((await read(new URL(scenePath, api))).status, 'active');

  let sawRecipe = false;
  const rebuiltPlan = page.waitForResponse(response => {
    if (response.request().method() !== 'GET' || response.status() !== 200) return false;
    const path = new URL(response.url()).pathname;
    if (path === scenePath) sawRecipe = true;
    return sawRecipe && path === endpoint.pathname + '/generations/' + generationId;
  });
  await page.reload();
  await (await rebuiltPlan).finished();
  await page.waitForFunction(() => {
    const world = document.querySelector('[aria-label="Live playable ruins"] canvas');
    const action = document.querySelector('[aria-label="Live world actions"] button[data-entity-id]:enabled');
    const gl = world?.getContext('webgl2');
    return action && gl && !gl.isContextLost();
  });
  await page.evaluate(() => new Promise(resolve => {
    requestAnimationFrame(() => requestAnimationFrame(() => resolve()));
  }));
  const restored = await read(endpoint);
  assert.ok(restored.scene_summaries.some(s => s.scene_id === sceneId && s.generation_id === generationId && s.status === 'active'));
  assert.equal(reports.length, 1, 'Reloading an active scene must not submit readiness again.');
  console.log('Passed pending and active reloads for session %s, scene %s.', session, sceneId);
} finally {
  await browser.close();
}
