const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({reducedMotion:'reduce'});
 await page.goto(pathToFileURL(path.join(__dirname,'Darwin_Pitch.html')).href);
 for(const [width,height] of [[1920,1080],[1440,900],[1280,720],[1024,768],[768,1024],[375,667],[414,896],[667,375],[896,414]]){
  await page.setViewportSize({width,height});await page.waitForTimeout(100);
  for(let pose=0;pose<=3;pose+=.5){
   const result=await page.evaluate(pose=>{
    cancelAnimationFrame(deck.frame);deck.draw(pose);
    const line=document.querySelector('.bottomline').getBoundingClientRect().top;
    const svg=document.querySelector('.evolution svg'),foot=document.querySelector('#leg1');
    const transform=foot.getScreenCTM(),end=foot.getPointAtLength(foot.getTotalLength());
    const point=new DOMPoint(end.x,end.y+5.5).matrixTransform(transform);
    const track=new DOMPoint(50,99.5).matrixTransform(svg.getScreenCTM());
    return {foot:point.y,track:track.y,line};
   },pose);
   assert(Math.abs(result.foot-result.line)<1,JSON.stringify({width,height,pose,...result}));
   assert(Math.abs(result.track-result.line)<1,JSON.stringify(result));
  }
 }
 const markers=await page.evaluate(()=>{
  cancelAnimationFrame(deck.frame);
  return Array.from({length:deck.slides.length},(_,i)=>{
   deck.draw(i*3/(deck.slides.length-1));const g=document.querySelectorAll('#ghosts .ghost')[i];
   return {position:g.getAttribute('transform')===document.querySelector('#traveler').getAttribute('transform'),body:g.querySelector('path').getAttribute('d')===document.querySelector('#body').getAttribute('d'),hidden:g.style.visibility==='hidden'};
  });
 });
 assert.equal(markers.length,8);assert(markers.every(x=>x.position&&x.body&&x.hidden),JSON.stringify(markers));
 await page.setViewportSize({width:1280,height:720});await page.keyboard.press('End');await page.waitForTimeout(300);await page.screenshot({path:'/private/tmp/evolution-fixed-desktop.png'});
 await page.setViewportSize({width:375,height:667});await page.waitForTimeout(300);await page.screenshot({path:'/private/tmp/evolution-fixed-phone.png'});
 await browser.close();console.log('Baseline passed: 9 viewports × 7 poses; all 8 shadows match their slide position and body pose.');
})().catch(e=>{console.error(e);process.exitCode=1});
