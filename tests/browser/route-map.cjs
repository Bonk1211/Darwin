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
    let snapshot = fixture.snapshot;
    await page.route('**/api/v1/**', route => {
      const request = route.request();
      requests.push(request.method());
      const pathname = new URL(request.url()).pathname;
      const json = pathname.endsWith('/health') ? { status: 'ok', contract_version: 3, renderer: 'threejs', demo_tools_enabled: false, director_status: 'configured' }
        : pathname.endsWith('/agents') ? null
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
    assert.equal(await comparison.locator('[data-route="player"]').count(), 1);
    assert.equal(await comparison.locator('[data-route="expected"]').count(), 1);
    assert.equal(await comparison.locator('.route-entry').count(), 8);
    assert.equal(await comparison.locator('.route-map-pin').count(), 5);
    await comparison.getByRole('group', { name: 'Route color legend', exact: true }).waitFor();
    const regionTransform = await comparison.locator('[data-region="courtyard"]').getAttribute('transform');
    assert.match(regionTransform, /rotate\(45\)/, 'Floor geometry should use the same overhead heading as the routes');
    await comparison.getByText('Green · Player route', { exact: true }).waitFor();
    await comparison.getByText('Yellow · Expected route', { exact: true }).waitFor();
    await comparison.locator('svg').getByText('Expected route', { exact: true }).waitFor();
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
    await comparison.screenshot({ path: path.join(artifacts, 'mobile.png') });

    const [bellPlan, otherPlan] = fixture.snapshot.generation_summaries;
    snapshot = { ...fixture.snapshot, scene_summaries: [], active_generation_id: bellPlan.generation_id,
      generation_summaries: [{ ...otherPlan, status: 'completed' }, { ...bellPlan, status: 'active' }] };
    await page.reload();
    const expected = comparison.locator('[data-route="expected"]');
    await expected.waitFor();
    await page.locator('#generation-select').selectOption(otherPlan.generation_id);
    await page.locator('.generation-pin').getByText(otherPlan.generation_id, { exact: true }).waitFor();
    assert.equal(await expected.count(), 1, 'Pinning another generation should keep the expected route visible');
    assert.deepEqual(errors, []);
    assert.ok(requests.every(method => method === 'GET'), 'Route inspection must not mutate the session');
    console.log('Route map browser checks passed: desktop/mobile, both overlays, timeline linking, keyboard, proposal disclosure, no page errors.');
  } finally { await browser.close(); }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
