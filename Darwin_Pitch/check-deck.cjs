const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL}=require('node:url');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(pathToFileURL(path.join(__dirname,'Darwin_Pitch.html')).href);
 const results=[];
 for(const [width,height] of [[1920,1080],[1440,900],[1280,720],[1024,768],[768,1024],[375,667],[414,896],[667,375],[896,414]]){
  await page.setViewportSize({width,height});console.error(`Checking ${width}x${height}`);
  for(let i=0;i<8;i++){
   await page.evaluate(i=>{deck.slides[i].scrollIntoView({behavior:'instant'});deck.activate(i);},i);await page.waitForTimeout(750);
   const problems=await page.evaluate(i=>{
    const s=deck.slides[i],box=s.querySelector('.slide-content').getBoundingClientRect(),issues=[];
    for(const el of s.querySelectorAll('.slide-content > *')){const r=el.getBoundingClientRect();if(!r.height)continue;if(r.top<box.top-1||r.bottom>box.bottom+1||r.left<box.left-1||r.right>box.right+1)issues.push(el.tagName+': '+el.textContent.trim().slice(0,45));}
    if(s.scrollWidth>s.clientWidth+1)issues.push('horizontal slide overflow');
    for(const el of s.querySelectorAll('.fact,.step,.company,.tree-node,.pitch-card')){const b=el.getBoundingClientRect();for(const t of el.querySelectorAll('h3,p')){const range=document.createRange();range.selectNodeContents(t);for(const r of range.getClientRects())if(r.right>b.right+1)issues.push('card text overflow');}}
    return issues;
   },i);
   results.push({width,height,slide:i+1,problems});
  }
 }
 await page.setViewportSize({width:1280,height:720});await page.keyboard.press('Home');await page.waitForTimeout(1000);assert.equal(await page.evaluate(()=>deck.current),0);
 await page.keyboard.press('ArrowRight');await page.waitForTimeout(1100);assert.equal(await page.evaluate(()=>deck.current),1);assert.equal(await page.evaluate(()=>deck.visual),3/7);
 await page.keyboard.press('n');assert.equal(await page.locator('dialog').evaluate(e=>e.open),true);await page.keyboard.press('Escape');
 await page.keyboard.press('End');await page.waitForTimeout(1200);assert.equal(await page.evaluate(()=>deck.current),7);
 await page.evaluate(()=>deck.go(4));await page.waitForTimeout(1200);
 assert.equal(await page.locator('.tree-play').evaluate(e=>getComputedStyle(e).opacity),'0');
 await page.waitForTimeout(8000);
 assert.equal(await page.locator('.tree-play').evaluate(e=>getComputedStyle(e).opacity),'1');
 assert.deepEqual(await page.locator('.tree-root .fact-chips span').allTextContents(),await page.locator('#slide-4 .carried-facts span').allTextContents());
 assert.deepEqual(await page.locator('.tree-play .fact-chips span').allTextContents(),await page.locator('#slide-4 .carried-facts span').allTextContents());
 await page.emulateMedia({reducedMotion:'reduce'});
 assert.equal(await page.locator('.tree-play').evaluate(e=>getComputedStyle(e).opacity),'1');await page.keyboard.press('Home');await page.waitForTimeout(250);assert.equal(await page.evaluate(()=>deck.visual),0);
 await page.mouse.wheel(0,200);await page.waitForTimeout(250);assert.equal(await page.evaluate(()=>deck.current),1);
 assert.deepEqual(errors,[]);console.log(JSON.stringify({layouts:results,interactionChecks:'keyboard, notes, wheel, reduced motion, pose transition, tree reveal, inherited facts passed',errors},null,2));
 await browser.close();assert.equal(results.filter(r=>r.problems.length).length,0,'Some slide layouts clip');
})().catch(e=>{console.error(e);process.exitCode=1});
