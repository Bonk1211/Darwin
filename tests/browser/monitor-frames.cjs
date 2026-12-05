// Run against the monitor dev server. Fixture reads never mutate a real session.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const fixture = require('../../contracts/fixtures/demo.json');
const origin = process.env.MONITOR_ORIGIN || 'http://127.0.0.1:5174';
function teamTrace(path) {
  const generation = fixture.generations.find(g => path.endsWith('/' + g.generation_id + '/agents'));
  if (!generation) return null;
  return { schema_version: 1, mode: 'team', session_id: fixture.snapshot.session_id,
    generation_id: generation.generation_id, branch_id: generation.branch_id,
    source_revision: generation.source_revision, status: 'completed',
    tasks: [{ task_id: 't1', parent_task_id: null, role: 'director', attempt: 1, status: 'succeeded',
      requested_model: 'fixture', actual_model: 'fixture', started_at: null, ended_at: null, duration_ms: 1,
      input_tokens: null, output_tokens: null, cost_usd: null, input_artifact: {}, output_artifact: {}, validation_errors: [] }] };
}
const brass = 'rgb(119, 105, 74)', pine = 'rgb(24, 30, 25)';

async function run() {
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL || 'chrome' });
  try {
    const page = await browser.newPage();
    await page.addInitScript(events => {
      window.EventSource = class extends EventTarget {
        constructor() {
          super();
          setTimeout(() => {
            this.onopen?.();
            for (const e of events) this.dispatchEvent(new MessageEvent('engine_event', { data: JSON.stringify(e) }));
          }, 0);
        }
        close() {}
      };
    }, fixture.events);
    await page.route('**/api/v1/**', route => {
      const path = new URL(route.request().url()).pathname;
      const id = path.split('/').at(-1);
      const data = id === 'health' ? { status: 'ok', contract_version: 3, renderer: 'threejs', director_status: 'configured', demo_tools_enabled: false }
        : id === 'agents' ? teamTrace(path)
        : path.includes('/generations/') ? fixture.generations.find(g => g.generation_id === id)
        : path.includes('/scenes/') ? fixture.scenes.find(s => s.recipe.scene_id === id)
        : fixture.snapshot;
      return route.fulfill({ contentType: 'application/json', body: JSON.stringify(data) });
    });
    async function check(selector, framed = false) {
      const box = page.locator(selector).first();
      await box.waitFor();
      const style = await box.evaluate(el => {
        const css = getComputedStyle(el), trim = getComputedStyle(el, '::before'), corners = getComputedStyle(el, '::after');
        return [css.backgroundColor, css.borderTopColor, css.borderTopWidth, css.borderRadius,
          trim.content !== 'none' && trim.borderTopWidth === '1px' && trim.top === '5px' && trim.pointerEvents === 'none',
          corners.borderImageSource !== 'none' && corners.pointerEvents === 'none'];
      });
      assert.deepEqual(style, [pine, brass, '1px', '12px', framed, framed], selector);
    }
    await page.goto(origin);
    await check('.session-body', true);
    await page.goto(origin + '/?session=' + fixture.snapshot.session_id);
    const picker = page.getByLabel('Inspect generation');
    await picker.selectOption(fixture.generations[0].generation_id);
    const follow = page.locator('.view-bar').getByRole('button', { name: 'Follow latest' });
    for (const control of [picker, follow]) {
      assert.deepEqual(await control.evaluate(el => {
        const css = getComputedStyle(el);
        return [css.borderTopColor, css.borderRadius];
      }), [brass, '8px']);
    }
    await follow.click();
    for (const [width, height, zoom] of [[1920, 1080, 1], [1280, 720, 1], [1280, 720, 2], [390, 844, 1]]) {
      await page.setViewportSize({ width, height });
      await page.evaluate(z => { document.documentElement.style.zoom = String(z); }, zoom);
      for (const [tab, checks] of [
        ['Overview', [['.lineage'], ['.monitor-storyline']]],
        ['Agent Island', [['.agent-island'], ['.island-stage'], ['[data-disclosure-key="events"]']]],
        ['Evidence', [['.route-comparison'], ['.route-plan-caption'], ['.monitor-world-events'], ['[data-disclosure-key="proposals"]', true]]],
        ['Build tools', [['.monitor-tools', true]]],
      ]) {
        await page.getByRole('tab', { name: tab, exact: true }).click();
        for (const args of checks) await check(...args);
        if (tab === 'Overview' && await page.locator('.agent-team').count()) {
          await check('.agent-team');
          await check('.agent-contribution');
        }
        if (tab === 'Evidence') {
          const action = page.locator('.route-event-button').first();
          await action.click();
          assert.equal(await action.getAttribute('aria-pressed'), 'true');
          assert.deepEqual(await action.evaluate(el => {
            const s = getComputedStyle(el);
            return [s.borderRadius, s.borderTopColor, s.backgroundColor];
          }), ['8px', brass, 'rgb(37, 43, 35)']);
          const detail = page.locator('[data-disclosure-key="proposals"]');
          if (!(await detail.evaluate(el => el.open))) await detail.locator(':scope > summary').click();
          await check('.candidate[data-candidate-id]');
          assert.equal(await page.locator('[data-disclosure-key="events"]').isVisible(), false);
        }
        if (tab === 'Agent Island') {
          const trail = page.locator('[data-disclosure-key="events"]');
          if (!(await trail.evaluate(el => el.open))) await trail.locator(':scope > summary').click();
          await check('[data-disclosure-key="events"] .session-event-log');
        }
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), tab + ' overflow at ' + width);
      }
    }
    await page.getByRole('tab', { name: 'Build tools' }).press('ArrowLeft');
    assert.equal(await page.getByRole('tab', { name: 'Evidence' }).evaluate(el => getComputedStyle(el).outlineColor), 'rgb(248, 222, 163)');
    console.log('Dashboard frames, responsive layout, disclosures and keyboard focus passed.');
  } finally { await browser.close(); }
}
run().catch(e => { console.error(e); process.exitCode = 1; });
