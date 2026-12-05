// Run with the monitor on 5174 and a local game server at LOCAL_ORIGIN (default 5185).
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const fixture = require('../../contracts/fixtures/demo.json');
const artifacts = path.resolve(__dirname, '../../runtime/ui-polish');
fs.mkdirSync(artifacts, { recursive: true });

async function run() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const errors = [];
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
    page.on('pageerror', error => errors.push(error.message));
    async function capture(name) {
      await page.evaluate(async () => {
        await document.fonts.ready;
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      });
      // Allow the first WebGL shader compilation to settle before capturing.
      await page.waitForTimeout(800);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), name + ': page fits viewport');
      // Full-page capture temporarily changes the viewport and can remount a
      // visibility-gated Canvas. Capture its settled viewport instead.
      const hasCanvas = await page.locator('canvas:visible').count() > 0;
      await page.screenshot({ path: path.join(artifacts, name + '.png'), fullPage: !hasCanvas });
    }
    await page.addInitScript(events => {
      window.EventSource = class extends EventTarget {
        constructor() { super(); setTimeout(() => { this.onopen?.(); for (const event of events) this.dispatchEvent(new MessageEvent('engine_event', { data: JSON.stringify(event) })); }, 50); }
        close() {}
      };
    }, fixture.events);
    await page.route('**/api/v1/**', route => {
      const pathname = new URL(route.request().url()).pathname;
      const json = pathname.endsWith('/health') ? { status: 'ok', contract_version: 3, renderer: 'threejs', demo_tools_enabled: false, director_status: 'configured' }
        : pathname.endsWith('/agents') ? null
          : pathname.includes('/generations/') ? fixture.generations.find(g => pathname.endsWith('/' + g.generation_id))
            : pathname.includes('/scenes/') ? fixture.scenes.find(s => pathname.endsWith('/' + s.recipe.scene_id))
              : fixture.snapshot;
      return route.fulfill({ json });
    });
    const monitorUrl = new URL(process.env.MONITOR_ORIGIN || 'http://127.0.0.1:5174/');
    monitorUrl.searchParams.set('session', fixture.snapshot.session_id);
    await page.goto(monitorUrl.href);
    await page.locator('.island-map-label').first().waitFor();
    await capture('island-desktop');
    const pixels = (await page.locator('.island-surface canvas').screenshot()).toString('base64');
    const colors = await page.evaluate(async encoded => {
      const img = new Image(); img.src = 'data:image/png;base64,' + encoded; await img.decode();
      const canvas = document.createElement('canvas'); canvas.width = 80; canvas.height = 60;
      const ctx = canvas.getContext('2d'); ctx.drawImage(img, 0, 0, 80, 60);
      const data = ctx.getImageData(0, 0, 80, 60).data;
      const colors = new Set();
      for (let i = 0; i < data.length; i += 4) colors.add([data[i] >> 4, data[i + 1] >> 4, data[i + 2] >> 4].join(','));
      return colors.size;
    }, pixels);
    assert.ok(colors > 20, 'Reduced-motion island must render terrain and figures, not just its background');
    const active = page.getByRole('tab', { name: 'Agent Island', exact: true });
    const inactive = page.getByRole('tab', { name: 'Overview', exact: true });
    assert.notEqual(await active.evaluate(e => getComputedStyle(e).color), await inactive.evaluate(e => getComputedStyle(e).color));
    await inactive.click();
    await capture('overview-desktop');
    await page.setViewportSize({ width: 390, height: 844 });
    await page.locator('.lineage-list').waitFor();
    await capture('overview-mobile');
    // A user's choice survives a resize and a presentation switch.
    await page.getByRole('button', { name: 'List view', exact: true }).click();
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await page.locator('.lineage-list').count(), 0);
    await active.click();
    await capture('island-mobile');
    await inactive.click();
    assert.equal(await page.locator('.lineage-list').count(), 0);
    await page.getByRole('button', { name: 'List view', exact: true }).click();
    await page.getByRole('tab', { name: 'Evidence', exact: true }).click();
    await capture('evidence-mobile');
    await page.setViewportSize({ width: 1440, height: 1000 });
    await capture('evidence-desktop');
    await page.getByRole('tab', { name: 'Build tools', exact: true }).click();
    await page.getByText('Persisted scene recipe', { exact: true }).evaluate(e => e.closest('details').open = true);
    await capture('tools-desktop');
    await page.setViewportSize({ width: 390, height: 844 });
    await capture('tools-mobile');
    await page.goto(process.env.LOCAL_ORIGIN || 'http://127.0.0.1:5185/');
    await page.getByRole('button', { name: 'Play', exact: true }).click();
    await page.locator('.local-surface canvas').waitFor();
    await page.getByText('Preparing the ruins…', { exact: true }).waitFor({ state: 'hidden' });
    await capture('game-mobile');
    await page.getByRole('button', { name: 'Demo', exact: true }).click();
    await page.locator('.island-surface').scrollIntoViewIfNeeded();
    await page.locator('.island-map-label').first().waitFor();
    await capture('demo-mobile');
    const world = await page.locator('.game-viewport').boundingBox();
    const sidebar = await page.locator('.game-sidebar').boundingBox();
    assert.ok(sidebar.y >= world.y + world.height, 'Mobile Demo stacks the inspector below the game');
    assert.ok((await page.locator('.local-surface').boundingBox()).height >= 350, 'Mobile game retains usable canvas space');
    assert.equal(await page.locator('.game-sidebar').evaluate(e => e.scrollHeight <= e.clientHeight + 1), true, 'No nested inspector scroll on mobile');
    await page.getByRole('button', { name: 'Inspect', exact: true }).click();
    await capture('inspect-mobile');
    await page.getByRole('button', { name: 'Play', exact: true }).click();
    assert.equal(await page.locator('.island-surface canvas').count(), 0);
    await page.setViewportSize({ width: 1440, height: 1000 });
    await capture('game-desktop');
    assert.deepEqual(errors, []);
    console.log('UI polish checks passed: responsive tree preference, selected controls, mobile game/inspector layout, hidden rendering, no page errors.');
  } finally { await browser.close(); }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
