'use strict';
// No browser or network required. Pass the deployed asset directory as argv[2].
const assert=require('node:assert/strict'), vm=require('node:vm'),fs=require('node:fs');
const {webcrypto}=require('node:crypto'),{join}=require('node:path');
const el=()=>{
  const handlers={},captured=new Set();
  return {handlers,captured,classList:{toggle(){}},dataset:{},value:'',style:{},clientWidth:200,clientHeight:200,
    setAttribute(){},addEventListener(n,f){handlers[n]=f},focus(){},setPointerCapture(i){captured.add(i)},
    hasPointerCapture(i){return captured.has(i)},releasePointerCapture(i){captured.delete(i)},
    getBoundingClientRect(){return {left:0,top:0,width:200,height:200}}};
};
const ids=new Map(), id=x=>{if(!ids.has(x))ids.set(x,el());return ids.get(x)};
const doc=Object.assign(el(),{getElementById:id,hidden:false}), win=el(), intervals=[], posted=[];
const status={armed:false,stop_latched:false,mode:'preview',state:'ready',left:0,right:0,nav_ready:false};
let reject=false;
const ctx={document:doc,window:win,crypto:webcrypto,performance,AbortController,setTimeout,clearTimeout,
  setInterval:f=>{intervals.push(f)},fetch:async(p,o)=>{
    if(p==='/api/status')return {ok:true,json:async()=>({...status})};
    const b=JSON.parse(o.body);posted.push(b);
    assert.equal(o.headers.Authorization,'Bearer demo-token');
    assert.equal(o.headers['Content-Type'],'application/json');
    for(const a of ['throttle','turn'])assert(Math.abs(b[a])<=1);
    if(reject)return {status:401,ok:false};
    if(b.action==='arm')status.armed=true;
    if(['release','estop','reset'].includes(b.action))status.armed=false;
    if(b.action==='estop')status.stop_latched=true;
    if(b.action==='reset')status.stop_latched=false;
    return {status:200,ok:true};
}};
vm.runInNewContext(fs.readFileSync(join(process.argv[2],'app.js'),'utf8'),ctx);
const settle=()=>new Promise(r=>setImmediate(r));
(async()=>{
  await settle();
  assert.match(id('mode').textContent,/предпросмотр/i);
  status.mode='lifted_bench';intervals[1]();await settle();
  assert.doesNotMatch(id('mode').textContent,/предпросмотр/i);
  assert.match(id('mode').textContent+' '+id('mode-note').textContent,/uart/i);
  status.mode='preview';intervals[1]();await settle();
  assert(id('arm').disabled);
  id('token').value='demo-token';id('token-form').handlers.submit({preventDefault(){}});await settle();
  assert(!id('arm').disabled&&id('token').value==='');
  await id('arm').handlers.click();await settle();
  assert.deepEqual(posted[0],{action:'arm',client:posted[0].client,seq:1,throttle:0,turn:0,deadman:false});
  assert.match(posted[0].client,/^[a-f0-9]{32}$/);
  id('pad').handlers.pointerdown({button:0,pointerId:3,preventDefault(){}});await settle();
  assert.equal(posted[1].deadman,true);assert.equal(posted[1].throttle,0);
  id('pad').handlers.pointermove({pointerId:3,clientX:170,clientY:30});intervals[0]();await settle();
  assert(posted[2].throttle>.65&&posted[2].turn>.65);
  id('pad').handlers.pointercancel({pointerId:3});intervals[0]();await settle();
  assert.equal(posted[3].action,'release');assert.equal(posted.length,4);
  await id('estop').handlers.click();await settle();assert.equal(posted[4].action,'estop');assert(id('arm').disabled);
  await id('reset').handlers.click();await settle();assert.equal(posted[5].action,'reset');assert(!id('arm').disabled);
  await id('arm').handlers.click();await settle();
  const key=code=>({code,preventDefault(){}});
  id('pad').handlers.keydown(key('Space'));await settle();
  id('pad').handlers.keydown(key('ArrowLeft'));intervals[0]();await settle();
  assert.equal(posted.at(-1).turn,-1);
  doc.hidden=true;doc.handlers.visibilitychange();await settle();assert.equal(posted.at(-1).action,'release');
  doc.hidden=false;intervals[1]();await settle();
  reject=true;await id('arm').handlers.click();await settle();
  assert(id('arm').disabled&&id('token').value==='');assert.match(id('feedback').textContent,/Код отклонён/);
  assert(posted.every((e,i)=>e.seq===i+1&&e.client===posted[0].client));
  console.log('PASS: mode labels, neutral arm, pointer, heartbeat, E-stop/reset, keyboard, visibility, invalid token, sequences');
})().catch(e=>{console.error(e);process.exitCode=1});
