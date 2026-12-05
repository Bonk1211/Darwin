async (page) => {
  // Run with the Playwright browser tool's filename option, or call this function
  // with a Playwright Page. Requires game on 5173 and monitor dev server on 5174.
  // This is a controlled component test, not a live generation demonstration.
  let initial, records, snapshot;
  const context = await page.context().browser().newContext();
  const p = await context.newPage();
  p.setDefaultTimeout(10000);
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  const check = (condition, message) => { if (!condition) throw new Error(message); };
  let stage = 'setup';
  try {
    await p.goto('http://127.0.0.1:5174/');
    await p.getByRole('heading', { name: 'Evolution Monitor' }).waitFor();
    const fixture = await p.evaluate(async () => {
      const runtimeUrl = performance.getEntriesByType('resource').find(entry => new URL(entry.name).pathname.endsWith('/frontend/src/shared/runtime.tsx'))?.name;
      if (!runtimeUrl) throw new Error('Start the monitor dev server to load the test fixture.');
      const fixtureUrl = new URL(runtimeUrl);
      fixtureUrl.pathname = fixtureUrl.pathname.replace('/frontend/src/shared/runtime.tsx', '/contracts/fixtures/demo.json');
      fixtureUrl.search = '?import';
      return (await import(fixtureUrl.href)).default;
    });
    initial = { ...fixture.snapshot, scene_summaries: [] }; // Controlled audio test; scene readiness is tested separately.
    records = fixture.generations;
    snapshot = initial;
    await p.addInitScript(() => {
      window.__plays = []; window.__pauses = [];
      window.EventSource = class {
        constructor() { setTimeout(() => this.onopen?.({}), 10); }
        addEventListener(name, callback) { if (name === 'engine_event') window.__emit = event => callback({ data: JSON.stringify(event) }); }
        close() {}
      };
      window.Audio = class {
        constructor(url) { this.url = url; }
        play() { window.__plays.push(this.url); return Promise.resolve(); }
        pause() { window.__pauses.push(this.url); }
      };
    });
    await p.route('**/api/v1/**', async route => {
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith('/agents')) return route.fulfill({ json: null });
      const record = records.find(item => path.endsWith('/' + item.generation_id));
      await route.fulfill({ json: path.endsWith('/health')
        ? { status: 'ok', contract_version: initial.contract_version, renderer: 'threejs', demo_tools_enabled: false, director_status: 'not_configured' }
        : record ?? snapshot });
    });
    await p.goto('http://127.0.0.1:5173/?session=' + encodeURIComponent(initial.session_id));
    stage = 'stream ready';
    await p.waitForFunction(() => typeof window.__emit === 'function');
    const root = p.getByRole('region', { name: 'Narration and captions' });
    const base = {
      contract_version: initial.contract_version, event_id: initial.last_event_id,
      session_id: initial.session_id, branch_id: initial.branch_id, revision: initial.revision,
      timestamp: '2026-12-05T12:00:00Z', command_id: null, generation_id: null, scene_id: null,
    };
    const line = (offset, text, branch = initial.branch_id, revision = initial.revision) => ({
      ...base, event_id: base.event_id + offset, branch_id: branch, revision, type: 'dialogue.ready',
      payload: { dialogue_id: `line_${offset}`, speaker_id: 'guide', text,
        audio_url: `/assets/line_${offset}.mp3`, requires_revision: revision, branch_id: branch },
    });
    await p.evaluate(event => window.__emit(event), line(1, 'Already received'));
    await root.locator('.caption').filter({ hasText: 'Already received' }).waitFor();
    await root.getByRole('button', { name: 'Start demo audio' }).click();
    await p.evaluate(events => events.forEach(event => window.__emit(event)), [line(2, 'First queued'), line(3, 'Second queued')]);
    stage = 'first playback';
    await p.waitForFunction(() => window.__plays.length === 1);
    check(await root.locator('.caption').innerText() === 'guide: First queued', 'Caption must match the playing line');
    check((await p.evaluate(() => window.__plays))[0] === '/assets/line_2.mp3', 'Start must skip previously received dialogue');
    await p.evaluate(event => window.__emit(event), { ...base, event_id: base.event_id + 4, type: 'dialogue.cancelled', payload: { dialogue_id: 'line_2' } });
    stage = 'second playback after cancellation';
    await p.waitForFunction(() => window.__plays.length === 2);
    snapshot = { ...initial, branch_id: 'branch_test_replay', revision: initial.revision + 1, last_event_id: base.event_id + 5 };
    await p.evaluate(event => window.__emit(event), { ...base, event_id: base.event_id + 5, branch_id: snapshot.branch_id, revision: snapshot.revision, type: 'world.changed', payload: { revision: snapshot.revision } });
    stage = 'branch stop';
    await p.waitForFunction(() => window.__pauses.includes('/assets/line_3.mp3'));
    await p.evaluate(event => window.__emit(event), line(6, 'New branch', snapshot.branch_id, snapshot.revision));
    await root.locator('.caption').filter({ hasText: 'New branch' }).waitFor();
    check(await root.getByRole('button', { name: 'Start demo audio' }).isEnabled(), 'Branch change must require a new Start');
    check((await p.evaluate(() => window.__plays)).length === 2, 'Branch change must not autoplay');
    await root.getByRole('button', { name: 'Start demo audio' }).click();
    await p.evaluate(event => window.__emit(event), line(7, 'Fresh branch line', snapshot.branch_id, snapshot.revision));
    stage = 'new branch playback';
    await p.waitForFunction(() => window.__plays.length === 3);
    await root.getByRole('button', { name: 'Mute', exact: true }).click();
    check((await p.evaluate(() => window.__pauses)).includes('/assets/line_7.mp3'), 'Mute must stop active playback');
    return { historicalAudioSkipped: true, captionsMatchPlayback: true, serialPlayback: true, cancellation: true, branchReset: true, mute: true };
  } catch (error) { throw new Error(stage + ': ' + error.message + ' errors=' + errors.join(';') + ' ' + JSON.stringify(await p.evaluate(() => ({plays:window.__plays,pauses:window.__pauses,caption:document.querySelector('section[aria-label="Narration and captions"] .caption')?.textContent})))); } finally { await context.close(); }
}
