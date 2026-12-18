const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const assets = require('node:path').resolve(process.argv[2]);
(async()=>{
const browser=await chromium.launch({executablePath:process.env.CHROMIUM_EXECUTABLE || undefined, headless:true,args:['--no-sandbox','--disable-background-networking','--no-first-run']});
try {
const ctx=await browser.newContext({viewport:{width:360,height:740},hasTouch:true,isMobile:true, serviceWorkers:'block'});
const page=await ctx.newPage(); page.setDefaultTimeout(5000);
let status={mode:'preview',state:'idle',armed:false,stop_latched:false,left:0,right:0,nav_ready:false};
let commands=[], allowed=['/', '/app.js','/style.css','/api/control','/api/status']; let errors=[];
page.on('pageerror',error=>errors.push(error.message));
await ctx.route('**/*', async route=>{
 const req=route.request(); const url=new URL(req.url());
 if (url.origin!=='http://sirius.test' || !allowed.includes(url.pathname)) return route.abort();
 if (url.pathname==='/api/status') return route.fulfill({json:status});
 if (url.pathname==='/api/control') {
   assert.equal(req.method(),'POST');
   assert.equal(await req.headerValue('authorization'),'Bearer demo-token');
   assert.equal(await req.headerValue('origin'),'http://sirius.test');
   let cmd=req.postDataJSON(); commands.push(cmd);
   if(cmd.action==='arm')status.armed=true;
   if(['release','estop','reset'].includes(cmd.action))status.armed=false;
   if(cmd.action==='estop')status.stop_latched=true;
   if(cmd.action==='reset')status.stop_latched=false;
   return route.fulfill({json:status});
 }
 const key=url.pathname === '/' ? 'index.html' : url.pathname.slice(1);
 return route.fulfill({status:200,body:fs.readFileSync(assets+'/'+key),contentType:({'index.html':'text/html; charset=utf-8','style.css':'text/css','app.js':'application/javascript'})[key],
   headers:{'Content-Security-Policy':"default-src 'self'; style-src 'self'; script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'" }});
});
await page.goto('http://sirius.test/');
await page.waitForFunction(()=>/предпросмотр/i.test(document.getElementById('mode').textContent));
assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),360);
status.mode='lifted_bench'; 
await page.waitForFunction(()=>/uart/i.test(document.querySelector('#mode-note').textContent + document.querySelector('#mode').textContent));
assert.doesNotMatch(await page.locator('#mode').textContent(),/предпросмотр/i);
status.mode='preview';
await page.waitForFunction(()=>/предпросмотр/i.test(document.getElementById('mode').textContent));
await page.locator('#token').fill('demo-token'); await page.locator('#token-form button').click();
await page.locator('#arm').click();
let box=await page.locator('#pad').boundingBox();
await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
await page.mouse.down();
await page.waitForTimeout(95);
await page.mouse.move(box.x+box.width*.75,box.y+box.height*.29);
await page.waitForTimeout(150);
await page.mouse.up(); await page.waitForTimeout(100);
assert.equal(commands[0].action,'arm');
assert.equal(commands[1].action,'sample');assert.equal(commands[1].throttle,0);assert.equal(commands[1].turn,0);
assert(commands.slice(2).some(cmd=>cmd.action==='sample'&&cmd.throttle>.3&&cmd.turn>.3));
assert.equal(commands.at(-1).action,'release');
await page.locator('#estop').click(); await page.waitForTimeout(100);assert.equal(commands.at(-1).action,'estop');
await page.locator('#reset').click(); await page.waitForTimeout(60);assert.equal(commands.at(-1).action,'reset');
assert.equal(await page.locator('#token').inputValue(),'');
// Deliberate background event, with no actual Android or network traffic.
await page.locator('#arm').click();
await page.waitForFunction(()=>document.getElementById('pad').getAttribute('aria-disabled')==='false');
await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
await page.mouse.down();
await page.waitForTimeout(100);
await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:true});
  document.dispatchEvent(new Event('visibilitychange'));});
await page.waitForTimeout(120);
assert.equal(commands.at(-1).action,'release');
await page.mouse.up();
const after=commands.length;
await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:false});
  document.dispatchEvent(new Event('visibilitychange'));});
await page.waitForTimeout(440);
assert.equal(commands.length,after,'returning to foreground must not resume');
if(process.env.SIRIUS_UI_SCREENSHOT) await page.screenshot({path:process.env.SIRIUS_UI_SCREENSHOT,fullPage:true});
assert.equal(errors.length,0,errors.join('\n'));
console.log('PASS real Chromium 360 px; strict CSP, preview/lifted UART label, API headers, pointer center/steer/release, E-stop/reset. No network/hardware.');
}finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
