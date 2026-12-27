// Run a clean headless Chrome over inherited pipes. No debugging port or browser profile reuse.
const {spawn}=require('node:child_process');
const {mkdtempSync,rmSync}=require('node:fs');
const {tmpdir}=require('node:os');
const {join}=require('node:path');
const assert=require('node:assert/strict');
const profile=mkdtempSync(join(tmpdir(),'nodal-chrome-'));
const browser=spawn('google-chrome',['--headless',...(process.env.GITHUB_ACTIONS==='true'?['--no-sandbox']:[]),'--remote-debugging-pipe','--no-first-run',
 '--disable-background-networking','--disable-default-apps','--disable-extensions',
 '--disable-gpu','--disable-dev-shm-usage','--user-data-dir='+profile,'about:blank'],
 {stdio:['ignore','ignore','inherit','pipe','pipe']});
let serial=0,buffer='',sessionId,closing=false;
for(const pipe of [browser.stdio[3],browser.stdio[4]]){
 pipe.on('error',err=>{
  if(!closing){console.error('Browser channel failed',err.code);process.exitCode=1;}
 });
}
const pending=new Map(),errors=[];
browser.stdio[4].setEncoding('utf8');
browser.stdio[4].on('data',part=>{
 buffer+=part;
 for(let i;(i=buffer.indexOf('\0'))>=0;){
  const obj=JSON.parse(buffer.slice(0,i));buffer=buffer.slice(i+1);
  if(pending.has(obj.id)){
   pending.get(obj.id)(obj);
   pending.delete(obj.id);
  }else if(obj.method==='Runtime.exceptionThrown'){
   errors.push(obj.params.exceptionDetails.text);
  }
 }
});
function command(method,params={}){
 return new Promise((resolve,reject)=>{
  const id=++serial;
  const timer=setTimeout(()=>reject(Error('Chrome timeout '+method)),method==='Target.createTarget'?35000:10000);
  pending.set(id,r=>{clearTimeout(timer);r.error?reject(Error(r.error.message)):resolve(r.result)});
  browser.stdio[3].write(JSON.stringify({id,method,params,sessionId})+'\0');
 });
}
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function page(expression){
 const r=await command('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
 if(r.exceptionDetails)throw Error(r.exceptionDetails.text);
 return r.result.value;
}
async function until(expr,label){
 for(let n=0;n<100;n++){
  if(await page(expr))return;
  await wait(100);
 }
 throw Error('Timed out waiting for '+label);
}
async function main(){
 const {targetId}=await command('Target.createTarget',{url:'about:blank'});
 sessionId=(await command('Target.attachToTarget',{targetId,flatten:true})).sessionId;
 await command('Runtime.enable');
 await command('Page.navigate',{url:process.argv[2]});
 await until("typeof document.querySelector('#authForm')?.onsubmit==='function'",'form');
 await page("document.querySelector('#authSecret').value="+JSON.stringify(process.argv[3])+";document.querySelector('#authForm').requestSubmit()");
 await until("!document.querySelector('#consoleApp').hidden && !document.querySelector('#consoleApp').inert && document.querySelector('#screen').innerText.length>40",'dashboard');
 for(const [width,height] of [[1440,960],[375,812]]){
  await command('Emulation.setDeviceMetricsOverride',{width,height,mobile:width<600,deviceScaleFactor:1});
  for(const tab of ['inbounds','xray','settings','overview']){
   await page(`document.querySelector('#nav [data-page="${tab}"]').click()`);
   await until(`document.querySelector('#nav [aria-current="page"]')?.dataset.page==='${tab}'`,tab);
   await wait(170);
   const layout=await page('[document.documentElement.scrollWidth,innerWidth,document.querySelector("#screen").innerText.length]');
   assert(layout[0]<=layout[1]+1 && layout[2]>40,tab+' layout failed at '+width+': '+layout);
   const form={inbounds:['edit:new::','protocol'],xray:['route:dns','dns']}[tab];
   if(form){
    const [action,name]=form;
    await page(`document.querySelector('#screen [data-action="${action}"]').click()`);
    await until(`!!document.querySelector('#layer[open] #record [name="${name}"]')`,action);
    if(tab==='inbounds'){
     const transport=await page(`(()=>{const f=document.querySelector('#record').elements;f.protocol.value='hysteria';
       f.protocol.dispatchEvent(new Event('change',{bubbles:true}));return f.network.value})()`);
     assert.equal(transport,'hysteria');
    }
    await page("document.querySelector('#layer [data-action=close]').click()");
    await until("!document.querySelector('#layer').open",'dismiss form');
   }
  }
 }
 await page("document.querySelector('[data-action=operations]').click()");
 await until("!!document.querySelector('[data-action=lock]')",'lock option');
 await page("document.querySelector('[data-action=lock]').click()");
 await until("document.querySelector('#consoleApp').hidden && !document.querySelector('#screen').innerHTML",'session cleanup');
 assert.deepEqual(errors,[]);
 console.log('PASS Chrome PIN unlock, desktop and mobile navigation, layout and lock.');
}
main().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>{
 closing=true;
 browser.kill();
 browser.on('close',()=>rmSync(profile,{recursive:true,force:true,maxRetries:3}));
});
