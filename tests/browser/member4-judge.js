async (page) => {
  // Controlled contract-v3 UI regression, NOT a live judge/model rehearsal.
  // Requires the live game on 5173 and monitor on 5174; all test-session API/SSE traffic is stubbed.
  const context = await page.context().browser().newContext();
  const p = await context.newPage();
  p.setDefaultTimeout(10000);
  const errors = [];
  p.on('pageerror', e => errors.push(e.message));
  const mutations = [];
  const check = (condition, message) => { if (!condition) throw new Error(message); };
  let seed, record, generation, snapshot;
  let demoEnabled = true;
  let loseReplayResponse = true;
  let generationUnavailable = false;
  let stage = 'setup';
  function setStatus(status) {
    generation = { ...generation, status, selection: status === 'planning' ? null : record.selection };
    snapshot = { ...snapshot, last_event_id: snapshot.last_event_id + 1,
      generation_summaries: snapshot.generation_summaries.map(g => g.generation_id === generation.generation_id ? { ...g, status } : g) };
  }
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
    seed = fixture.snapshot;
    record = fixture.generations.find(g => g.generation_id === seed.generation_summaries.at(-1).generation_id);
    generation = { ...record, status: 'active' };
    snapshot = { ...seed, scene_summaries: [], active_generation_id: record.generation_id }; // Judge UI only; no scene preparation in this controlled test.
    await p.addInitScript(() => {
      window.EventSource = class {
        constructor() { setTimeout(() => this.onopen?.({}), 10); }
        addEventListener() {}
        close() {}
      };
    });
    await p.route('**/api/v1/**', async route => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      if (request.method() === 'POST') {
        mutations.push({ path, body: request.postDataJSON() });
        if (path.endsWith('/interventions')) {
          setStatus('active');
          return route.fulfill({ status: 409, json: { error: { code: 'ENCOUNTER_ALREADY_ACTIVE', message: 'Use a pre-selection replay.' } } });
        }
        if (path.endsWith('/replays')) {
          if (loseReplayResponse) { loseReplayResponse = false; return route.abort('connectionreset'); }
          return route.fulfill({ status: 201, json: { contract_version: 3, session_id: 'session_replay_test', branch_id: 'branch_replay_test' } });
        }
        throw new Error(`Unexpected mutation: ${path}`);
      }
      if (path.endsWith('/health')) return route.fulfill({ json: {
        contract_version: 3, status: 'ok', renderer: 'threejs', director_status: 'not_configured', demo_tools_enabled: demoEnabled,
      } });
      if (path.includes('/scenes/')) return route.fulfill({ json: fixture.scenes.find(scene => path.endsWith('/' + scene.recipe.scene_id)) });
      if (path.endsWith('/agents')) return route.fulfill({ json: null });
      if (path.includes('/generations/')) {
        if (generationUnavailable && path.endsWith('/' + generation.generation_id)) {
          return route.fulfill({ status: 503, json: { error: { code: 'UNAVAILABLE', message: 'Generation temporarily unavailable.' } } });
        }
        const requested = fixture.generations.find(item => path.endsWith('/' + item.generation_id));
        return route.fulfill({ json: requested?.generation_id === generation.generation_id ? generation : requested });
      }
      return route.fulfill({ json: snapshot });
    });
    async function open() {
      await p.goto('http://127.0.0.1:5173/?session=session_mock');
      await p.locator('.header-actions .pill').filter({ hasText: /^connected$/ }).waitFor();
      const details = p.locator('details').filter({ has: p.locator('summary', { hasText: /^Judge controls$/ }) });
      if (!await details.evaluate(node => node.open)) await details.locator('summary').click();
      return details;
    }
    stage = 'active replay';
    let controls = await open();
    const replay = controls.getByRole('button', { name: 'Create pre-selection replay' });
    await replay.click();
    const link = controls.getByRole('link', { name: 'Open labelled replay' });
    await link.waitFor();
    check(mutations.length === 2 && mutations.every(m => m.path.endsWith('/replays')), 'Active encounter must use only replay');
    check(mutations[0].body.command_id === mutations[1].body.command_id, 'Lost replay response must retry the same command ID');
    check(mutations[0].body.generation_id === generation.generation_id && !('expected_revision' in mutations[0].body), 'Replay request differs from the contract');
    const replayUrl = new URL(await link.getAttribute('href'));
    check(replayUrl.searchParams.get('session') === 'session_replay_test' && replayUrl.searchParams.get('original') === seed.session_id,
      'Replay link must preserve both session identities');

    stage = 'planning is unavailable';
    setStatus('planning');
    controls = await open();
    check(await controls.getByRole('button').isDisabled(), 'Planning must not allow intervention');

    stage = 'activation race';
    setStatus('awaiting_client');
    controls = await open();
    await controls.getByRole('button', { name: 'Apply fact intervention' }).click();
    await controls.getByRole('status').filter({ hasText: 'The encounter is already active.' }).waitFor();
    await controls.getByRole('button', { name: 'Create pre-selection replay' }).waitFor();
    check(!(await controls.innerText()).includes('World revision changed'), 'An active-encounter refusal is not a stale revision');

    stage = 'generation read recovers at the same cursor';
    generationUnavailable = true;
    controls = await open();
    await p.getByRole('alert').filter({ hasText: 'Generation temporarily unavailable.' }).waitFor();
    check(await controls.getByRole('button').isDisabled(), 'Judge controls require a loaded generation');
    const cursorBeforeRecovery = snapshot.last_event_id;
    generationUnavailable = false;
    await p.evaluate(() => window.dispatchEvent(new Event('offline')));
    await p.locator('.header-actions .pill').filter({ hasText: /^offline$/ }).waitFor();
    await p.locator('.header-actions .pill').filter({ hasText: /^connected$/ }).waitFor();
    const recoveredReplay = controls.getByRole('button', { name: 'Create pre-selection replay' });
    await recoveredReplay.waitFor();
    check(await recoveredReplay.isEnabled() && snapshot.last_event_id === cursorBeforeRecovery, 'Reconnect must restore judge actions at the same cursor');

    stage = 'backend gate';
    demoEnabled = false;
    controls = await open();
    check(await controls.getByRole('button').isDisabled() && await controls.getByLabel('Dragon can hear').isDisabled(), 'Backend gate must disable judge inputs');
    check(mutations.length === 3, 'Reloads or disabled controls issued extra mutations');
    check(errors.length === 0, errors.join('; '));
    return { scope: 'Controlled contract-v3 game judge UI regression', active_replay: true, retry_idempotency: true,
      planning_disabled: true, activation_race: true, unchanged_cursor_recovery: true, backend_gate: true, page_errors: errors };
  } catch (error) {
    throw new Error(`${stage}: ${error.message}`);
  } finally {
    await context.close();
  }
}
