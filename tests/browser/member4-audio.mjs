// Controlled playback test; no model requests or real audio are generated.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_MODULE ?? 'playwright');
const fixture = JSON.parse(await readFile(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8'));
const game = process.env.DARWIN_GAME_URL ?? 'http://127.0.0.1:5173';
const monitorURL = process.env.DARWIN_MONITOR_URL ?? 'http://127.0.0.1:5174';
const generation = fixture.generations.at(-1).generation_id;
const roles = ['router', 'director', 'builder', 'narrative', 'composer'];
const agentRun = { schema_version: 1, generation_id: generation, branch_id: fixture.snapshot.branch_id,
  source_revision: fixture.snapshot.revision, mode: 'team', status: 'completed',
  tasks: roles.map(role => ({ task_id: 'task_' + role, parent_task_id: null, role, attempt: 1, status: 'succeeded',
    requested_model: role === 'composer' ? 'google/lyria-3-clip-preview' : 'test/model', actual_model: null,
    started_at: null, ended_at: null, duration_ms: 1200, input_tokens: null, output_tokens: null, cost_usd: null,
    input_artifact: {}, output_artifact: role === 'composer' ? { kind: 'music', audio_bytes: 1024,
      prompt: 'An instrumental background score for a quiet forest and a distant dragon, with gentle strings and no vocals.' } : {},
    validation_errors: [] })) };
let snapshot = { ...fixture.snapshot, active_generation_id: generation, scene_summaries: [],
  generation_summaries: fixture.snapshot.generation_summaries.map(g => g.generation_id === generation ? { ...g, status: 'active' } : g),
  background_music: { music_id: 'music_1', generation_id: generation, branch_id: fixture.snapshot.branch_id,
    requires_revision: fixture.snapshot.revision, audio_url: '/assets/music_1.mp3' } };
let cursor = snapshot.last_event_id;
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true,
  args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
const page = await context.newPage();
const errors = [];
page.on('pageerror', e => errors.push(e.message));
await context.addInitScript(() => {
  window.__audio = [];
  window.EventSource = class {
    constructor() { setTimeout(() => this.onopen?.(), 0); }
    addEventListener(name, callback) { if (name === 'engine_event') window.__emit = event => callback({ data: JSON.stringify(event) }); }
    close() {}
  };
  window.Audio = class {
    constructor(url) { this.url = url; this.paused = true; this.volume = 1; this.loop = false; window.__audio.push(this); }
    play() { this.paused = false; return Promise.resolve(); }
    pause() { this.paused = true; }
  };
});
await context.route('**/api/v1/**', async route => {
  const path = new URL(route.request().url()).pathname;
  if (path.endsWith('/health')) return route.fulfill({ json: { status: 'ok', contract_version: 3, renderer: 'threejs', demo_tools_enabled: false, director_status: 'configured' } });
  if (path.endsWith('/agents')) return route.fulfill({ json: agentRun });
  const record = fixture.generations.find(g => path.endsWith('/' + g.generation_id));
  return route.fulfill({ json: record ?? snapshot });
});
async function emit(type, payload, generationId = generation) {
  const event = { ...fixture.events[0], session_id: snapshot.session_id, branch_id: snapshot.branch_id,
    revision: snapshot.revision, event_id: ++cursor, generation_id: generationId, scene_id: null, type, payload };
  snapshot = { ...snapshot, last_event_id: cursor };
  await page.evaluate(event => window.__emit(event), event);
}
const line = (id, audio = null) => ({ dialogue_id: id, speaker_id: 'guide', text: 'The path is open.', audio_url: audio,
  requires_revision: snapshot.revision, branch_id: snapshot.branch_id });
const audioState = () => page.evaluate(() => window.__audio.map(a => ({ url: a.url, paused: a.paused, volume: a.volume, loop: a.loop })));
try {
  await page.goto(game + '/?session=' + snapshot.session_id);
  await page.waitForFunction(() => typeof window.__emit === 'function');
  const controls = page.getByRole('region', { name: 'Narration and captions' });
  await controls.getByRole('button', { name: 'Start demo audio' }).waitFor();
  assert.equal((await audioState()).length, 0, 'Snapshot music must wait for a click');
  await emit('dialogue.ready', line('old'));
  await controls.locator('.caption').filter({ hasText: 'The path is open.' }).waitFor();
  await controls.getByRole('button', { name: 'Start demo audio' }).click();
  await page.waitForFunction(() => window.__audio.some(a => a.url === '/assets/music_1.mp3' && !a.paused));
  assert.equal((await audioState())[0].loop, true);
  await emit('dialogue.ready', line('old', '/assets/old.mp3'));
  await emit('dialogue.ready', line('new'));
  await emit('dialogue.ready', line('new', '/assets/new.mp3'));
  await page.waitForFunction(() => window.__audio.some(a => a.url === '/assets/new.mp3' && !a.paused));
  let audio = await audioState();
  assert.ok(!audio.some(a => a.url === '/assets/old.mp3'), 'Late audio for pre-Start caption must not replay');
  assert.equal(audio.filter(a => a.url === '/assets/new.mp3').length, 1);
  assert.equal(audio.find(a => a.url === '/assets/music_1.mp3').volume, .05, 'Speech ducks background music');
  await page.evaluate(() => window.__audio.find(a => a.url === '/assets/new.mp3').onended());
  await page.waitForFunction(() => window.__audio.find(a => a.url === '/assets/music_1.mp3').volume === .22);
  await controls.getByRole('button', { name: 'Mute', exact: true }).click();
  assert.ok((await audioState()).filter(a => a.loop).every(a => a.paused), 'Mute stops background music');
  await controls.getByRole('button', { name: 'Unmute', exact: true }).click();
  await page.waitForFunction(() => window.__audio.filter(a => a.url === '/assets/music_1.mp3' && !a.paused).length === 1);
  snapshot = { ...snapshot, background_music: null };
  await emit('world.changed', { revision: snapshot.revision });
  await page.waitForFunction(() => window.__audio.filter(a => a.loop).every(a => a.paused));
  snapshot = { ...snapshot, background_music: { ...fixture.snapshot.background_music, music_id: 'music_2', generation_id: generation,
    branch_id: snapshot.branch_id, requires_revision: snapshot.revision, audio_url: '/assets/music_2.mp3' } };
  await emit('music.ready', snapshot.background_music);
  await page.waitForFunction(() => window.__audio.some(a => a.url === '/assets/music_2.mp3' && !a.paused));
  await emit('dialogue.ready', line('cancelled', '/assets/cancelled.mp3'));
  await page.waitForFunction(() => window.__audio.some(a => a.url === '/assets/cancelled.mp3' && !a.paused));
  await emit('generation.superseded', { generation_id: generation, reason: 'Scene replaced' });
  await page.waitForFunction(() => window.__audio.filter(a => ['/assets/music_2.mp3', '/assets/cancelled.mp3'].includes(a.url)).every(a => a.paused));
  snapshot = { ...snapshot, branch_id: 'branch_audio_replay', revision: snapshot.revision + 1, background_music: null };
  await emit('world.changed', { revision: snapshot.revision });
  await page.waitForFunction(() => !document.querySelector('section[aria-label="Narration and captions"] button').disabled);
  snapshot = { ...snapshot, branch_id: fixture.snapshot.branch_id };
  agentRun.status = 'running';
  const monitor = await context.newPage();
  monitor.on('pageerror', e => errors.push(e.message));
  await monitor.goto(monitorURL + '/?session=' + snapshot.session_id);
  await monitor.getByRole('tab', { name: 'Overview', exact: true }).click();
  assert.equal(await monitor.getByRole('region', { name: 'Agent team contributions' }).count(), 0, 'Overview omits agent contributions');
  await monitor.getByRole('tab', { name: 'Agent Island', exact: true }).click();
  await monitor.locator('[data-agent-bubble="director"]').waitFor();
  assert.equal(await monitor.locator('[data-agent-bubble]').count(), 5, 'Every island agent has a bubble');
  agentRun.tasks.find(task => task.role === 'director').output_artifact = { reason: 'Live objective update from the Director' };
  await monitor.waitForFunction(() => document.querySelector('[data-agent-bubble="director"]').textContent.includes('Live objective update from the Director'));
  await monitor.locator('[data-agent-bubble="director"]').click();
  assert.equal(await monitor.locator('#island-role-name').textContent(), 'Director');
  for (const width of [1280, 390]) {
    await monitor.setViewportSize({ width, height: 900 });
    await monitor.screenshot({ path: '/private/tmp/island-bubbles-' + width + '.png', fullPage: true });
    assert.ok(await monitor.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'Monitor fits at ' + width + 'px');
  }
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ autoplayGate: true, lateSpeech: true, noHistoricalReplay: true, musicLoop: true, speechDucking: true,
    mute: true, authoritativeMusicRemoval: true, musicEvent: true, supersessionStopsAudio: true, branchReset: true,
    overviewOmitsAgentContributions: true, narrowMonitor: true }));
} finally {
  await context.close();
  await browser.close();
}
