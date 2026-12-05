async (page) => {
  // Controlled contract-v3 monitor test. Requires only the monitor dev server on 5174.
  // No scene readiness is submitted and no real renderer/model success is claimed.
  const context = await page.context().browser().newContext({ viewport: { width: 500, height: 900 } });
  const p = await context.newPage();
  p.setDefaultTimeout(10000);
  const errors = [];
  const requests = [];
  p.on('pageerror', error => errors.push(error.message));
  p.on('request', request => { if (request.url().includes('/api/v1/')) requests.push({ method: request.method(), url: request.url() }); });
  const check = (condition, message) => { if (!condition) throw new Error(message); };
  let stage = 'fixture';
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
    check(fixture.snapshot.contract_version === 3, 'Requires the published v3 fixture');
    const base = fixture.generations.at(-1);
    const baseScene = fixture.scenes.find(scene => scene.recipe.scene_id === base.scene_id);
    let generation = { ...base };
    let scene = structuredClone(baseScene);
    let failRequest = false;
    let snapshot = { ...fixture.snapshot, scene_summaries: [] };
    await p.addInitScript(() => {
      window.__audioCalls = 0;
      window.__streams = [];
      window.Audio = class { constructor() { window.__audioCalls++; } };
      window.EventSource = class {
        constructor(url) { window.__streams.push(url); setTimeout(() => this.onopen?.({}), 10); }
        addEventListener() {}
        close() {}
      };
    });
    await p.route('**/api/v1/**', async route => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      if (request.method() !== 'GET') throw new Error(`Monitor attempted mutation: ${path}`);
      if (path.endsWith('/health')) return route.fulfill({ json: {
        contract_version: 3, status: 'ok', renderer: 'threejs', demo_tools_enabled: false, director_status: 'not_configured',
      } });
      if (path.includes('/scenes/')) return failRequest
        ? route.fulfill({ status: 503, json: { error: { code: 'UNAVAILABLE', message: 'Scene storage unavailable.', retryable: true } } })
        : route.fulfill({ json: scene });
      if (path.endsWith('/agents')) return route.fulfill({ json: null });
      if (path.includes('/generations/')) return route.fulfill({ json: path.endsWith('/' + base.generation_id)
        ? generation : fixture.generations.find(record => path.endsWith('/' + record.generation_id)) });
      return route.fulfill({ json: snapshot });
    });
    const panel = p.getByRole('region', { name: 'Scene preparation and activation' });
    const connectionStatus = p.locator('.island-context').getByRole('status');
    async function open() {
      const start = requests.length;
      await p.goto('http://127.0.0.1:5174/?session=session_mock');
      await p.getByRole('button', { name: 'Activity View', exact: true }).click();
      await p.getByRole('button', { name: 'Build tools', exact: true }).click();
      await connectionStatus.filter({ hasText: 'Connection: connected.' }).waitFor();
      return start;
    }
    function setStatus(status) {
      scene = { ...baseScene, status, error_code: status === 'failed' ? 'WEBGL_CONTEXT_LOST' : null };
      generation = { ...base, status };
      snapshot = { ...snapshot, active_generation_id: status === 'active' ? base.generation_id : null,
        generation_summaries: snapshot.generation_summaries.map(record => record.generation_id === base.generation_id ? { ...record, status } : record) };
    }
    const verified = [];
    for (const status of ['awaiting_client', 'failed', 'active', 'superseded']) {
      stage = status;
      setStatus(status);
      const start = await open();
      await panel.getByText(`Scene ${scene.recipe.scene_id} · ${status}`, { exact: true }).waitFor();
      check(await panel.getByText('Persisted scene recipe', { exact: true }).count() === 1, 'Persisted recipe missing');
      if (status === 'failed') await panel.getByText('Preparation failed: WEBGL_CONTEXT_LOST. The scene was not activated.', { exact: true }).waitFor();
      if (status === 'awaiting_client') await panel.getByText('Recipe prepared; awaiting browser readiness and backend activation. Not yet playable.', { exact: true }).waitFor();
      if (status === 'superseded') await panel.getByText('Obsolete recipe; it can never activate.', { exact: true }).waitFor();
      check(!(await panel.innerText()).includes('reuses the prepared world'), 'Missing summary was misidentified as prepared reuse');
      check(requests.slice(start).some(request => request.url.endsWith('/scenes/' + scene.recipe.scene_id)), 'Generation scene reference was not fetched');
      check(await p.evaluate(() => window.__streams.length) === 1, 'Expected one SSE connection');
      check(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'Scene panel overflows at 500px');
      verified.push(status);
    }

    stage = 'record retrieval failure';
    failRequest = true;
    await open();
    await panel.getByRole('alert').filter({ hasText: 'Scene storage unavailable.' }).waitFor();
    check(!(await panel.innerText()).includes('reuses the prepared world'), 'Unavailable record must not imply prepared reuse');

    stage = 'record recovery at the same cursor';
    const cursorBeforeRecovery = snapshot.last_event_id;
    const requestsBeforeRecovery = requests.length;
    failRequest = false;
    await p.evaluate(() => window.dispatchEvent(new Event('offline')));
    await connectionStatus.filter({ hasText: 'Connection: offline.' }).waitFor();
    await connectionStatus.filter({ hasText: 'Connection: connected.' }).waitFor();
    await panel.getByText('Persisted scene recipe', { exact: true }).waitFor();
    check(snapshot.last_event_id === cursorBeforeRecovery, 'Recovery changed the test cursor');
    check(requests.slice(requestsBeforeRecovery).some(request => request.url.endsWith('/scenes/' + scene.recipe.scene_id)),
      'Reconnect did not retry the failed scene read at the same cursor');
    check(await panel.getByRole('alert').count() === 0, 'Recovered scene retained the read error');

    stage = 'wrong branch';
    failRequest = false;
    scene = { ...baseScene, recipe: { ...baseScene.recipe, branch_id: 'other_branch' } };
    await open();
    await panel.getByRole('alert').filter({ hasText: 'does not match this session branch and generation' }).waitFor();
    check(await panel.getByText('Persisted scene recipe', { exact: true }).count() === 0, 'Wrong-branch details leaked');

    stage = 'prepared reuse';
    const prepared = base.candidates.find(candidate => candidate.scene_spec === null);
    generation = { ...base, scene_id: null, status: 'active', selection: { ...base.selection, selected_candidate_id: prepared.candidate_id } };
    const start = await open();
    await panel.getByText('No scene recipe: the selected continuation reuses the prepared world.', { exact: true }).waitFor();
    check(!requests.slice(start).some(request => request.url.includes('/scenes/')), 'Prepared reuse fetched a fictional recipe');
    check(requests.every(request => request.method === 'GET'), 'Monitor submitted readiness or another mutation');
    check(await p.evaluate(() => window.__audioCalls) === 0, 'Monitor played audio');
    check(errors.length === 0, errors.join('; '));
    return { scope: 'Controlled v3 monitor presentation; no real scene activation', verified,
      record_without_snapshot_summary: true, persisted_failure_without_events: true, retrieval_failure: true, unchanged_cursor_recovery: true,
      wrong_branch_rejected: true, prepared_reuse: true, mutations: 0, audio: 0, overflow: false, page_errors: errors };
  } catch (error) {
    throw new Error(`${stage}: ${error.message}`);
  } finally {
    await context.close();
  }
}
