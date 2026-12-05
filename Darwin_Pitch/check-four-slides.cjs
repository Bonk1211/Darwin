// Run from any directory: node Darwin_Pitch/check-four-slides.cjs
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

(async () => {
  const artifacts = path.resolve(__dirname, '../runtime/pitch-four');
  fs.mkdirSync(artifacts, { recursive: true });
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  try {
    const page = await browser.newPage({ reducedMotion: 'reduce' });
    const errors = [], remoteRequests = [], layouts = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('request', r => { if (/^https?:/.test(r.url())) remoteRequests.push(r.url()); });
    await page.goto(pathToFileURL(path.join(__dirname, 'Darwin_Pitch_4_slides.html')).href);
    await page.evaluate(() => document.fonts.ready);
    assert.equal(await page.locator('main .slide').count(), 4);
    assert.equal(await page.locator('.stat').innerText(), '55.8%');
    for (const [width, height] of [[1920,1080], [1440,900], [1280,720], [1024,768], [768,1024], [375,667], [390,844], [667,375], [896,414]]) {
      await page.setViewportSize({ width, height });
      for (let i = 0; i < 4; i++) {
        await page.evaluate(i => {
          deck.slides[i].scrollIntoView({ behavior: 'instant' });
          deck.activate(i);
          deck.slides[i].classList.add('visible');
        }, i);
        await page.waitForTimeout(100);
        const issues = await page.evaluate(i => {
          const slide = deck.slides[i], content = slide.querySelector('.slide-content').getBoundingClientRect();
          const problems = [], footer = document.querySelector('.evolution').getBoundingClientRect();
          if (slide.scrollWidth > slide.clientWidth + 1) problems.push('Horizontal slide overflow');
          for (const child of slide.querySelectorAll('.slide-content > *')) {
            const r = child.getBoundingClientRect();
            if (r.top < content.top - 1 || r.bottom > content.bottom + 1 || r.right > content.right + 1 || r.left < content.left - 1)
              problems.push(`Outside content: ${child.textContent.trim().slice(0, 50)}`);
            if (r.bottom > footer.top + 1) problems.push('Content overlaps evolution rail');
          }
          for (const el of slide.querySelectorAll('h1,h2,h3,p,.tag,.tree-label,.fact-chips,.watch-item')) {
            const box = el.getBoundingClientRect(), range = document.createRange(); range.selectNodeContents(el);
            for (const rect of range.getClientRects()) {
              if (rect.right > box.right + 2 || rect.left < box.left - 2) problems.push(`Text overflow: ${el.textContent.trim().slice(0, 40)}`);
            }
            if (parseFloat(getComputedStyle(el).fontSize) < 11) problems.push('Text smaller than 11px');
          }
          for (const img of slide.querySelectorAll('img')) if (!img.complete || !img.naturalWidth) problems.push('Missing image');
          for (const item of slide.querySelectorAll('.tree-beat')) if (getComputedStyle(item).opacity !== '1') problems.push('Reduced motion hides evidence');
          return [...new Set(problems)];
        }, i);
        layouts.push({ width, height, slide: i + 1, issues });
        if (width === 1440 || width === 390 || width === 667)
          await page.screenshot({ path: path.join(artifacts, `after-${width}-${i + 1}.png`) });
      }
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.keyboard.press('Home'); await page.waitForFunction(() => deck.current === 0);
    await page.keyboard.press('ArrowRight'); await page.waitForFunction(() => deck.current === 1);
    await page.keyboard.press('n'); assert.equal(await page.locator('dialog').evaluate(el => el.open), true);
    assert.match(await page.locator('#notes-copy').innerText(), /seal is yours/);
    await page.keyboard.press('Escape');
    await page.keyboard.press('End'); await page.waitForFunction(() => deck.current === 3);
    assert.equal(await page.locator('#next').isDisabled(), true);
    assert.deepEqual(await page.locator('.tree-root .fact-chips span').allTextContents(), await page.locator('.tree-play .fact-chips span').allTextContents());
    await page.keyboard.press('Home'); await page.waitForFunction(() => deck.current === 0);
    await page.mouse.wheel(0, 200); await page.waitForFunction(() => deck.current === 1);
    await page.keyboard.press('Home'); await page.waitForFunction(() => deck.current === 0);
    await page.keyboard.press('Tab');
    assert.equal(await page.evaluate(() => document.activeElement.closest('.slide')?.id), 'slide-1', 'Keyboard focus stays in the visible slide');
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    await page.evaluate(() => deck.go(2)); await page.waitForFunction(() => deck.current === 2);
    assert.equal(await page.locator('.tree-play').evaluate(el => getComputedStyle(el).opacity), '0');
    await page.waitForTimeout(6500);
    assert.equal(await page.locator('.tree-play').evaluate(el => getComputedStyle(el).opacity), '1');
    await page.emulateMedia({ reducedMotion: 'reduce' });
    assert.equal(await page.evaluate(() => deck.visual), 2);
    await page.emulateMedia({ media: 'print' });
    assert.equal(await page.locator('.bottomline').evaluate(el => getComputedStyle(el).display), 'none');
    assert.equal(await page.locator('.tree-play').evaluate(el => getComputedStyle(el).opacity), '1');
    assert.deepEqual(errors, []);
    assert.deepEqual(remoteRequests, [], 'Deck assets remain available offline');
    const failures = layouts.filter(r => r.issues.length);
    fs.writeFileSync(path.join(artifacts, 'validation.json'), JSON.stringify({ layouts, errors, remoteRequests }, null, 2));
    console.log(JSON.stringify({ checks: '4 slides, 9 viewports, keyboard, notes, wheel, focus, reduced motion, branching reveal, print, offline assets', failures, artifacts }, null, 2));
    assert.deepEqual(failures, [], 'Some slide layouts need adjustment');
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
