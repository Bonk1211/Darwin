async (page) => {
  // Navigate the supplied page to the attached monitor's origin before running.
  // Requires the real deterministic API through that origin's /api proxy.
  // Sends exact contract-v3 commands; no fixtures, mocked clocks, or database edits.
  // These API-driven routes do not prove graphical input, generation, or activation.
  const origin = new URL(page.url()).origin;
  if (!origin.startsWith('http')) throw new Error('Open the monitor before running this scenario.');
  const context = await page.context().browser().newContext({ viewport: { width: 500, height: 900 } });
  const p = await context.newPage();
  p.setDefaultTimeout(10000);
  const errors = [];
  const requests = [];
  p.on('pageerror', error => errors.push(error.message));
  p.on('request', request => {
    if (request.url().includes('/api/v1/')) requests.push({ method: request.method(), url: request.url() });
  });
  const check = (condition, message) => { if (!condition) throw new Error(message); };
  async function waitForTrail(eventId) {
    await p.getByRole('tab', { name: 'Agent Island', exact: true }).click();
    await p.getByText(`Event trail (${Math.min(100, eventId)})`, { exact: true }).waitFor();
    await p.getByRole('tab', { name: 'Evidence', exact: true }).click();
  }
  const results = [];
  let stage = 'health';
  try {
    const healthResponse = await context.request.get(`${origin}/api/v1/health`);
    check(healthResponse.ok(), 'Backend health request failed');
    const health = await healthResponse.json();
    check(health.contract_version === 3, 'Requires contract v3');
    for (const route of ['side_route', 'distraction']) {
      stage = `${route}: create session`;
      const commandPrefix = `m4_live_${route}_${Date.now()}`;
      const created = await context.request.post(`${origin}/api/v1/sessions`, {
        data: { command_id: `${commandPrefix}_create`, seed: 'dragon_demo' },
      });
      check(created.status() === 201, `Real session creation failed: ${await created.text()}`);
      const initial = await created.json();
      const api = `${origin}/api/v1/sessions/${encodeURIComponent(initial.session_id)}`;
      const requestStart = requests.length;
      await p.goto(`${origin}/?session=${encodeURIComponent(initial.session_id)}`);
      // An empty fresh session may flush proxy headers with the first 15-second heartbeat.
      await p.getByRole('status', { name: 'Connection: connected' }).waitFor({ timeout: 25000 });
      check(await p.evaluate(() => EventSource.toString().includes('[native code]')), 'EventSource must be native');
      await p.getByRole('tab', { name: 'Evidence' }).click();
      let inputSeq = initial.last_input_seq;
      const timings = [];
      let lastCommand;
      async function interact(entity, interaction, outcome) {
        stage = `${route}: ${interaction}`;
        lastCommand = {
          command_id: `${commandPrefix}_${++inputSeq}`, input_seq: inputSeq, type: 'interact',
          payload: { entity_id: entity, interaction_id: interaction, approach: true },
        };
        const started = Date.now();
        const response = await context.request.post(`${api}/commands`, { data: lastCommand });
        const receiptMs = Date.now() - started;
        check(response.status() === 202, `Command failed: ${await response.text()}`);
        const receipt = await response.json();
        check(receipt.status === 'accepted', `Command rejected: ${JSON.stringify(receipt.rejection)}`);
        // A receipt only accepts movement; the authoritative committed outcome must follow over SSE.
        await p.getByText(outcome, { exact: true }).waitFor({ timeout: 45000 });
        timings.push({ interaction, receipt_ms: receiptMs, visible_outcome_ms: Date.now() - started });
      }
      if (route === 'side_route') {
        await interact('gate_1', 'toggle_gate_1', 'player_1 opened gate_1.');
      } else {
        await interact('bell_1', 'ring_bell_1', 'player_1 rang bell_1; dragon_1 turned toward the sound and left the stairs unguarded.');
      }
      await interact('seal_1', 'pickup_seal_1', 'Objective completed: retrieve_seal');
      stage = `${route}: committed state`;
      const snapshot = await (await context.request.get(api)).json();
      check(snapshot.facts['seal.owner'] === 'player_1' && snapshot.player.inventory.includes('seal_1'), 'Seal ownership missing');
      check(snapshot.facts['dragon.alive'] === true && snapshot.active_objective === null, 'Completed achievement not retained');
      check(snapshot.facts['route.side_entered'] === (route === 'side_route'), 'Wrong route outcome');
      check(snapshot.facts['dragon.distracted'] === (route === 'distraction'), 'Wrong distraction outcome');
      check(!snapshot.evidence.some(item => item.kind === 'stated'), 'This run must not submit a stated goal');
      await waitForTrail(snapshot.last_event_id);
      const trail = await p.locator('[data-disclosure-key="events"] .session-event-log li').allTextContents();
      check(trail.filter(text => text.includes('objective.completed')).length === 1, 'Objective completion duplicated');
      const beforeRefresh = await p.locator('.monitor-flow').innerText();
      const initialRequests = requests.slice(requestStart);
      check(initialRequests.filter(request => request.url.includes('/events?')).length === 1, 'Expected one monitor SSE connection');
      check(initialRequests.every(request => request.method === 'GET'), 'Monitor issued a mutation');

      stage = `${route}: duplicate command`;
      const duplicate = await context.request.post(`${api}/commands`, { data: lastCommand });
      check(duplicate.status() === 202 && (await duplicate.json()).status === 'duplicate', 'Retry did not return saved receipt');
      const afterRetry = await (await context.request.get(api)).json();
      check(afterRetry.last_input_seq === snapshot.last_input_seq && afterRetry.movement_seq === snapshot.movement_seq,
        'Retry started another movement or input');

      stage = `${route}: persisted refresh`;
      const reloadStart = requests.length;
      await p.reload();
      await waitForTrail(afterRetry.last_event_id);
      check(await p.locator('.monitor-flow').innerText() === beforeRefresh, 'Refresh changed the causal evidence');
      check(JSON.stringify(await p.locator('[data-disclosure-key="events"] .session-event-log li').allTextContents()) === JSON.stringify(trail), 'Refresh or retry duplicated events');
      const reloadRequests = requests.slice(reloadStart);
      check(reloadRequests.filter(request => request.url.includes('/events?')).length === 1, 'Refresh opened multiple streams');
      check(reloadRequests.every(request => request.method === 'GET'), 'Refresh issued a mutation');
      check(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'Monitor overflows at 500px');
      if (!snapshot.generation_summaries.length) {
        check(await p.getByText('Waiting for a generation.', { exact: true }).isVisible(), 'Missing generation must stay explicit');
      }
      let reconnect = null;
      if (route === 'side_route') {
        stage = `${route}: disconnected monitor`;
        await context.setOffline(true);
        await p.getByRole('status', { name: /Connection: (offline|reconnecting)/ }).waitFor();
        check(await p.locator('.monitor-flow').innerText() === beforeRefresh, 'Disconnect discarded the last committed state');
        // Submit through the supplied page's separate, online context while this monitor is offline.
        const response = await page.request.post(`${api}/commands`, { data: {
          command_id: `${commandPrefix}_${++inputSeq}`, input_seq: inputSeq, type: 'interact',
          payload: { entity_id: 'gate_1', interaction_id: 'toggle_gate_1', approach: true },
        } });
        check(response.status() === 202 && (await response.json()).status === 'accepted', 'Offline-period command failed');
        await page.waitForFunction(async url => {
          const response = await fetch(url);
          return response.ok && (await response.json()).facts['gate.open'] === false;
        }, api, { timeout: 45000, polling: 300 });
        stage = `${route}: reconnect and replay`;
        await context.setOffline(false);
        await p.getByText('player_1 closed gate_1.', { exact: true }).waitFor({ timeout: 15000 });
        await p.getByRole('status', { name: 'Connection: connected' }).waitFor();
        const recovered = await (await context.request.get(api)).json();
        await waitForTrail(recovered.last_event_id);
        check(recovered.facts['seal.owner'] === 'player_1' && recovered.active_objective === null, 'Reconnect lost completed achievement');
        check((await p.locator('[data-disclosure-key="events"] .session-event-log li').allTextContents()).filter(text => text.includes('objective.completed')).length === 1,
          'Reconnect duplicated completion');
        check(requests.slice(requestStart).every(request => request.method === 'GET'), 'Reconnect issued a monitor mutation');
        reconnect = { event_count: recovered.last_event_id, missed_gate_close_replayed: true, seal_retained: true };
      }
      check(errors.length === 0, `Browser errors: ${errors.join('; ')}`);
      results.push({ route, session_id: snapshot.session_id, revision: snapshot.revision,
        event_count: snapshot.last_event_id, timings, facts: snapshot.facts,
        refresh: 'same persisted evidence', monitor_mutations: 0, streams_per_load: 1, overflow: false, reconnect });
    }
    return { scope: 'Real API commands and monitor; not a full gameplay/generation rehearsal', health, results };
  } catch (error) {
    throw new Error(`${stage}: ${error.message}\nBrowser errors: ${errors.join('; ')}\n${(await p.locator('body').innerText()).slice(0,2000)}`);
  } finally {
    await context.close();
  }
}
