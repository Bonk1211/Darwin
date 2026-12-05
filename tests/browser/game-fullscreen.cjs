const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const fixture = require('../../contracts/fixtures/demo.json');
(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: false });
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    await context.addInitScript(() => {
      window.EventSource = class extends EventTarget { constructor() { super(); setTimeout(()=>this.onopen?.(),0); } close() {} };
    });
    await context.route('**/api/v1/**', route => {
      const path = new URL(route.request().url()).pathname;
      const json = path.endsWith('/health') ? {status:'ok',contract_version:3,renderer:'threejs',director_status:'configured',demo_tools_enabled:false}
        : path.includes('/generations/') ? fixture.generations.find(record=>path.endsWith(record.generation_id)) ?? null
        : {...fixture.snapshot,scene_summaries:[]};
      return route.fulfill({json});
    });
    const page = await context.newPage();
    await page.goto('http://127.0.0.1:5173/?session='+fixture.snapshot.session_id);
    await page.locator('.game-viewport canvas').waitFor();
    assert.equal(await page.locator('#game-session-controls').isVisible(), false);
    assert.ok((await page.locator('.game-viewport').boundingBox()).width > 1400);
    await page.getByRole('button',{name:'Session controls',exact:true}).click();
    await page.getByLabel('Your next goal').fill('Keep the dragon safe');
    await page.getByRole('button',{name:'Hide controls',exact:true}).click();
    await page.bringToFront();
    await page.getByRole('button',{name:'Full screen',exact:true}).click();
    await page.waitForFunction(()=>document.fullscreenElement?.matches('.game-page'));
    await page.getByRole('button',{name:'Exit full screen',exact:true}).click();
    await page.waitForFunction(()=>document.fullscreenElement === null);
    await page.getByRole('button',{name:'Session controls',exact:true}).click();
    assert.equal(await page.getByLabel('Your next goal').inputValue(),'Keep the dragon safe');
    await page.getByRole('button',{name:'Hide controls',exact:true}).click();
    await page.screenshot({path:'runtime/game-fullscreen.png'});
    await page.setViewportSize({width:390,height:844});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    assert.ok((await page.locator('.game-viewport canvas').boundingBox()).height >= 300);
    console.log('PASS: full-width game, fullscreen entry/exit, preserved session controls, and mobile layout.');
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
