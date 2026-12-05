// Run against the monitor dev server: node tests/browser/route-map.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const fixture = require('../../contracts/fixtures/demo.json');

async function run() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const errors = [];
  const artifacts = path.resolve(__dirname, '../../runtime/route-map');
  fs.mkdirSync(artifacts, { recursive: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1100 } });
    page.on('pageerror', error => errors.push(error.message));
    // The dashboard requires a session. Supply controlled HTTP and retained SSE
    // evidence without introducing a product mock mode or touching live state.
    await page.addInitScript(events => {
      window.EventSource = class extends EventTarget {
        constructor() {
          super();
          setTimeout(() => {
            this.onopen?.();
            for (const event of events) this.dispatchEvent(new MessageEvent('engine_event', { data: JSON.stringify(event) }));
          }, 50);
        }
        close() {}
      };
    }, fixture.events);
    const requests = [];
    const snapshot = fixture.snapshot;
    const [initial, continuation] = fixture.generations;
    const checkpoint = record => {
      const historical = record.generation_id === initial.generation_id;
      return {
        revision: record.pre_selection_revision, navigation: snapshot.navigation,
        entities: snapshot.entities.map(e => e.template === 'seal' && historical ? { ...e, status: 'prepared' } : e),
        player_position: historical ? [4.5, 0, 2.5] : snapshot.player.position,
      };
    };
    const preview = record => ({
      contract_version: 3, session_id: snapshot.session_id, branch_id: snapshot.branch_id,
      generation_id: record.generation_id, candidate_id: record.selection.selected_candidate_id,
      checkpoint: checkpoint(record),
      path: record === initial ? [[4.5, 0, 2.5], [6.5, 0, 4.5], [10.5, 2, 12.5]]
        : [[10.5, 2, 12.5], [14.5, 2, 12.5], [17.5, 2, 12.5]],
    });
    await page.route('**/api/v1/**', route => {
      const request = route.request();
      requests.push(request.method());
      const pathname = new URL(request.url()).pathname;
      const json = pathname.endsWith('/health') ? { status: 'ok', contract_version: 3, renderer: 'threejs', demo_tools_enabled: false, director_status: 'configured' }
        : pathname.endsWith('/agents') ? null
          : pathname.endsWith('/route-map') ? preview(fixture.generations.find(g => pathname.includes('/generations/' + g.generation_id + '/')))
          : pathname.includes('/generations/') ? fixture.generations.find(item => pathname.endsWith('/' + item.generation_id))
            : pathname.includes('/scenes/') ? fixture.scenes.find(item => pathname.endsWith('/' + item.recipe.scene_id))
              : snapshot;
      return route.fulfill({ json });
    });
    const url = new URL(process.env.MONITOR_ORIGIN || 'http://127.0.0.1:5174/');
    url.searchParams.set('session', fixture.snapshot.session_id);
    await page.goto(url.href);
    await page.getByRole('tab', { name: 'Evidence', exact: true }).click();
    const comparison = page.locator('.route-comparison');
    await comparison.waitFor();
    await page.evaluate(() => document.fonts.ready);
    const expected = comparison.locator('[data-route="expected"]');
    await expected.waitFor();
    assert.equal(await comparison.locator('[data-route="player"]').count(), 0, 'A new generation must not inherit earlier milestones');
    assert.equal(await comparison.locator('[data-entity="seal_1"]').count(), 0, 'Carried seal is absent in live state');
    const continuationPath = await expected.getAttribute('d');
    const livePlayer = await comparison.locator('[data-player]').getAttribute('transform');
    await page.locator('#generation-select').selectOption(initial.generation_id);
    await comparison.locator('[data-entity="seal_1"]').waitFor();
    await comparison.locator('[data-route="player"]').waitFor();
    assert.notEqual(await expected.getAttribute('d'), continuationPath, 'Different selections receive different planned paths');
    assert.notEqual(await comparison.locator('[data-player]').getAttribute('transform'), livePlayer, 'Pinned player position comes from the checkpoint');
    assert.equal(await comparison.locator('[data-route="expected"]').count(), 1);
    assert.ok(await comparison.locator('.route-entry').count() >= 7);
    assert.equal(await comparison.locator('.route-map-pin').count(), 5);
    await comparison.getByText('The ruins / top view', { exact: true }).waitFor();
    assert.ok(await comparison.locator('[data-route-arrow="expected"]').count() > 0);
    assert.ok(await comparison.locator('[data-region="main_stairs"] line').count() > 0);
    assert.equal(await comparison.locator('[data-entity="dragon_1"] ellipse').count(), 1);
    await comparison.getByRole('group', { name: 'Route color legend', exact: true }).waitFor();
    const regionTransform = await comparison.locator('[data-region="courtyard"]').getAttribute('transform');
    assert.match(regionTransform, /rotate\(45\)/, 'Floor geometry should use the same overhead heading as the routes');
    await comparison.getByText('Green · Player milestones', { exact: true }).waitFor();
    await comparison.getByText('Yellow · Expected route', { exact: true }).waitFor();
    assert.equal(await comparison.locator('[data-region="bridge_deck"]').count(), 0, 'Inactive bridge provides no terrain');
    const map = await comparison.locator('.route-map-column').boundingBox();
    const timeline = await comparison.locator('.route-evidence').boundingBox();
    assert.ok(timeline.x >= map.x + map.width - 1, 'Desktop timeline belongs beside the map');
    await comparison.locator('[data-event-id="9"] button').click();
    assert.equal(await comparison.locator('.route-map-pin[aria-pressed="true"]').getAttribute('aria-label'), 'Event #9: player_1 crossed the open gate onto the side ramp.');
    await comparison.locator('.route-map-pin').filter({ has: page.locator('text', { hasText: /^12$/ }) }).focus();
    await page.keyboard.press('Enter');
    assert.equal(await comparison.locator('[data-event-id="12"] button').getAttribute('aria-pressed'), 'true');
    await comparison.locator('[data-event-id="3"] button').click();
    assert.equal(await comparison.locator('[data-route="expected"]').getAttribute('class'), 'route-map-line is-selected');
    await comparison.locator('.route-proposals > summary').click();
    assert.equal(await comparison.locator('.route-options > li').count(), 2);
    await comparison.locator('.route-proposals > summary').click();
    await comparison.locator('[data-event-id="9"] button').click();
    await comparison.screenshot({ path: path.join(artifacts, 'desktop.png') });
    await page.setViewportSize({ width: 390, height: 844 });
    const narrowMap = await comparison.locator('.route-map-column').boundingBox();
    const narrowTimeline = await comparison.locator('.route-evidence').boundingBox();
    assert.ok(narrowTimeline.y >= narrowMap.y + narrowMap.height - 1, 'Mobile timeline belongs below the map');
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'No horizontal page overflow');
    const overlappingLabels = await comparison.locator('.route-map svg').evaluate(svg => {
      const labels = [...svg.querySelectorAll('.route-map-object, .route-map-region')].map(el => ({ text: el.textContent, box: el.getBoundingClientRect() }));
      return labels.flatMap((a, i) => labels.slice(i + 1).filter(b => a.box.left < b.box.right && b.box.left < a.box.right && a.box.top < b.box.bottom && b.box.top < a.box.bottom).map(b => [a.text, b.text]));
    });
    assert.deepEqual(overlappingLabels, [], 'Region and entity labels must not overlap on narrow screens');
    await comparison.screenshot({ path: path.join(artifacts, 'mobile.png') });

    await page.locator('#generation-select').selectOption('');
    await comparison.locator('[data-entity="seal_1"]').waitFor({ state: 'hidden' });
    await comparison.locator('[data-event-id="26"]').waitFor();
    await expected.waitFor();
    assert.equal(await expected.getAttribute('d'), continuationPath);
    assert.equal(await comparison.locator('[data-route="player"]').count(), 0);
    assert.equal(await comparison.locator('[data-player]').getAttribute('transform'), livePlayer);
    assert.deepEqual(errors, []);
    assert.ok(requests.every(method => method === 'GET'), 'Route inspection must not mutate the session');
    console.log('Route map browser checks passed: desktop/mobile, both overlays, timeline linking, keyboard, proposal disclosure, no page errors.');
  } finally { await browser.close(); }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
