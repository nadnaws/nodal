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
   const details=obj.params.exceptionDetails;
   errors.push(details.exception?.description||details.text);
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
 if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);
 return r.result.value;
}
async function until(expr,label){
 for(let n=0;n<100;n++){
  if(await page(expr))return;
  await wait(100);
 }
 throw Error('Timed out waiting for '+label);
}
async function click(selector){
 // A hidden desktop-only control must not count as working mobile navigation.
 await until(`(()=>{
  const target=[...document.querySelectorAll(${JSON.stringify(selector)})]
   .find(el=>!el.disabled&&!el.closest('[inert]')&&el.getClientRects().length);
  if(!target)return false;
  target.scrollIntoView({block:'center',inline:'center',behavior:'instant'});
  const r=target.getBoundingClientRect();
  if(!target.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2)))return false;
  target.click();return true;
 })()`,'clickable '+selector);
}
async function input(selector,value,event='input'){
 await page(`(()=>{
  const field=document.querySelector(${JSON.stringify(selector)});
  field.value=${JSON.stringify(value)};
  field.dispatchEvent(new Event('${event}',{bubbles:true}));
 })()`);
}
async function dismiss(){
 await click('#layer[open] [data-action=close]');
 await until("!document.querySelector('#layer').open && !document.querySelector('#layer').innerHTML",'cleared dialog');
}
async function navigate(tab,width){
 const selector=(tab==='settings'?'.shell-actions':'#nav')+' [data-page="'+tab+'"]';
 await click(selector);
 await until(`!!document.querySelector('${selector}[aria-current="page"]')`,tab);
 await wait(170);
 const layout=await page(`(()=>{
  const screen=document.querySelector('#screen');
  return [document.documentElement.scrollWidth,document.documentElement.clientWidth,screen.innerText.length,
   document.querySelectorAll('.shell-header [aria-current="page"]').length];
 })()`);
 assert(layout[0]<=layout[1]+1 && layout[2]>40 && layout[3]===1,tab+' layout failed at '+width+': '+layout);
}
async function checkInboundPorts(quick=false){
 const result=await page(`(()=>{
  const port=document.querySelector('#record [name=port]'),hint=document.querySelector('#inboundPortHint');
  const initial=port.valueAsNumber;
  const valid=['',0,1,22,80,81,443,1023,1024,8765,18765,65535,65536].filter(value=>{
   port.value=value;
   port.dispatchEvent(new Event('input',{bubbles:true}));
   if(hint.textContent.includes('Certbot')!==(value===80))throw Error('Unexpected certificate warning at '+value);
   return port.checkValidity();
  });
  return {initial,valid};
 })()`);
 assert.deepEqual(result.valid,[...(quick?['']:[]),1,22,80,81,443,1023,1024,65535]);
 return result.initial;
}
async function quickProfile(width){
 const port=width===1440?80:443;
 await click('#screen [data-action="edit:quick::"]');
 await until("!!document.querySelector('#record [name=network]')",'quick profile form');
 assert(await checkInboundPorts(true)>=1024);
 const fields=await page(`(()=>{
  const form=document.querySelector('#record'),f=form.elements;
  const set=(name,value)=>{
   const input=f.namedItem(name);
   if(!input)throw Error('Missing field '+name);
   input.value=value;
   for(const event of ['input','change'])input.dispatchEvent(new Event(event,{bubbles:true}));
  };
  set('name','Test ${width}');set('clientName','Phone ${width}');set('port','${port}');
  if(f.sessionResumption.checked||f.sessionResumption.disabled)throw Error('Unexpected session ticket default');
  f.sessionResumption.checked=true;
  if(${width}===1440){
   set('network','ws');
   if(f.sessionResumption.checked||!f.sessionResumption.disabled)throw Error('Stale session setting');
   document.querySelector('#connectionOptions').open=true;
   set('address','192.0.2.44');set('sni','test.invalid');set('host','edge.example.org');set('path','/first');
  }
  const bad=Array.from(form.elements).filter(el=>!el.checkValidity()).map(el=>el.name);
  if(!bad.length)form.requestSubmit();
  return bad;
 })()`);
 assert.deepEqual(fields,[]);
 await until("!!document.querySelector('#layer #shareValue') || !!document.querySelector('#editError:not([hidden])')",'quick profile result');
 const details=await page(`(()=>{
  const field=document.querySelector('#shareValue');
  if(!field)return {error:document.querySelector('#editError')?.textContent};
  const u=new URL(field.value);
  return {protocol:u.protocol,host:u.hostname,port:u.port,security:u.searchParams.get('security'),
   sni:u.searchParams.get('sni'),httpHost:u.searchParams.get('host'),
   path:u.searchParams.get('path'),network:u.searchParams.get('type'),copy:!!document.querySelector('#copyLink')};
 })()`);
 assert(!details.error,details.error);
 assert.equal(details.protocol,'vless:');
 assert.equal(details.port,String(port));
 assert.equal(details.security,'tls');
 assert.equal(details.host,width===1440?'192.0.2.44':'test.invalid');
 assert.equal(details.sni,'test.invalid');
 assert.equal(details.network,width===1440?'ws':'tcp');
 if(width===1440){
  assert.equal(details.httpHost,'edge.example.org');
  assert.equal(details.path,'/first');
 }
 assert(details.copy);
 assert(await page("!!document.querySelector('#layer .profile-advice')"));
 await dismiss();
}
async function telemetry(width){
 const range=width<600?'5m':'15m';
 if(width<600)await input('#screen .live-ranges select',range,'change');
 else await click('#screen [data-action="telemetry:'+range+'"]');
 await until(`document.querySelector('#screen .live-ranges select')?.value==='${range}' &&
  !!document.querySelector('#screen [data-action="telemetry:${range}"][aria-pressed="true"]')`,'selected chart range');
 const readings=await page(`(()=>{
  const plot=document.querySelector('#screen .live-telemetry .live-plot');
  plot.focus();
  return ['Home','End'].map(key=>{
   plot.dispatchEvent(new KeyboardEvent('keydown',{key,bubbles:true}));
   return plot.querySelector('.live-hair:not([hidden]) .live-tip')?.innerText;
  });
 })()`);
 assert.match(readings[0],/↓ 1\.0 KiB\/s[\s\S]*↑ 2\.0 KiB\/s/);
 assert.match(readings[1],/↓ 2\.0 KiB\/s[\s\S]*↑ 1\.0 KiB\/s/);
 await click('#screen [data-action="telemetry:expand"]');
 await until("!!document.querySelector('#layer[open] .live-plot')",'expanded network chart');
 await dismiss();
}
async function inbounds(width){
 await quickProfile(width);
 await input('#find','phone '+width);
 await until(`document.querySelectorAll('#rows [data-row]').length===1 &&
  document.querySelector('#rows').innerText.includes('Test ${width}')`,'inbound filtered by client');
 await click('#rows [data-action^="edit:row:"]');
 await click('#layer [data-action^="edit:inbound:"]');
 assert.equal(await checkInboundPorts(),width===1440?80:443);
 await dismiss();
 await click('#rows [data-action^="edit:row:"]');
 await click('#layer [data-action^="edit:tools:"]');
 await click('#layer [data-action^="edit:clone:"]');
 assert(await checkInboundPorts()>=1024);
 await dismiss();
 const expand='#rows [data-action^="catalog:expand:"]';
 await until(`!!document.querySelector('${expand}[aria-expanded="true"]')`,'automatically expanded search match');
 await click(expand);
 await until(`!!document.querySelector('${expand}[aria-expanded="false"]') && !document.querySelector('#rows .lc-child')`,'collapsed clients');
 await click(expand);
 await until(`!!document.querySelector('${expand}[aria-expanded="true"]') &&
  document.querySelector('#rows .lc-child')?.innerText.includes('Phone ${width}')`,'expanded client row');
 await click('#rows .lc-child [data-action^="edit:details:"]');
 assert.equal(await page("document.querySelector('#dialog-title').textContent"),'Phone '+width);
 await dismiss();
 for(const checked of [false,true]){
  await click('#rows [role=switch]');
  await click('#record input[name=confirmed]');
  await click('#record [type=submit]');
  await until(`!!document.querySelector('#rows [role=switch][aria-checked="${checked}"]') &&
   !document.querySelector('#layer').open`,'persisted inbound switch '+checked);
 }
 await input('#find','');
 await click('#screen [data-action="catalog:filters"]');
 await until("!!document.querySelector('#record [name=state]') && !!document.querySelector('#record [name=protocol]')",'catalog filters');
 await input('#record [name=protocol]','vmess','change');
 await click('#record [type=submit]');
 await until("!document.querySelector('#rows [data-row]')",'protocol filter excludes VLESS');
 await click('#rows [data-action="catalog:clear"]');
 await until("document.querySelectorAll('#rows [data-row]').length>=2",'restored inbounds');
}
async function clients(width){
 const name='Tablet '+width;
 await click('#screen [data-action="catalog:tab:online"]');
 await until("!document.querySelector('#rows [data-row]')",'no online clients on idle test listeners');
 await click('#screen [data-action="catalog:tab:all"]');
 await until("document.querySelectorAll('#rows [data-row]').length>=2",'all clients');
 await click('#screen [data-action=add-client]');
 await until(`document.querySelectorAll('#layer [data-action^="edit:add:"]').length>=2`,'choose an inbound');
 await click('#layer [data-action^="edit:add:"]');
 await until("!!document.querySelector('#record [name=validity]')",'new-client form');
 await input('#record [name=name]',name);
 await input('#record [name=validity]','days','change');
 await input('#record [name=startDays]','7');
 assert(await page(`(()=>{
  const form=document.querySelector('#record'),f=form.elements;
  if(f.startDays.disabled||!f.expiry.disabled||!f.confirmed.required||form.checkValidity())return false;
  f.confirmed.click();
  if(!form.checkValidity())return false;
  form.requestSubmit();return true;
 })()`),'new client must require explicit confirmation before saving');
 await until(`document.querySelector('#clientRows')?.innerText.includes('${name}')`,'saved client on selected inbound');
 await dismiss();
 await input('#find',name.toLowerCase());
 await until(`document.querySelectorAll('#rows [data-row]').length===1 &&
  document.querySelector('#rows').innerText.includes('${name}')`,'saved client in searchable catalog');
 await click('#rows [data-action^="catalog:more:"]');
 await click('#layer [data-action^="catalog:toggle:"]');
 assert(await page("!!document.querySelector('#record input[name=confirmed]:required:not(:checked)')"),'client switch requires confirmation');
 await dismiss();
 await click('#rows [data-action^="edit:details:"]');
 assert.equal(await page("document.querySelector('#dialog-title').textContent"),name);
 await until("document.querySelector('#clientHistory')?.textContent.includes('No traffic')",'empty traffic sessions');
 await click('#layer [data-action^="edit:profile:"]');
 await until(`document.querySelector('#shareValue')?.value.startsWith('vless://') &&
  !!document.querySelector('#layer [aria-label="Scan to import"]')`,'active client profile after cancelling toggle');
 await dismiss();
 assert(!await page("document.querySelector('#screen').innerHTML.includes('vless://')"));
 await input('#find','');
}
async function dragRule(width){
 const [start,end]=await page(`(()=>{
  const nodes=[...document.querySelectorAll('[data-rule]')].slice(0,2);
  nodes[0].scrollIntoView({block:'center',behavior:'instant'});
  return nodes.map(el=>{
   const box=el.querySelector('.route-grab').getBoundingClientRect();
   return {x:Math.round(box.x+box.width/2),y:Math.round(box.y+box.height/2)};
  });
 })()`);
 if(width<600){
  await command('Emulation.setTouchEmulationEnabled',{enabled:true});
  await command('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[start]});
  await command('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[end]});
  await command('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
  await command('Emulation.setTouchEmulationEnabled',{enabled:false});
 }else{
  await command('Input.dispatchMouseEvent',{type:'mousePressed',...start,button:'left',buttons:1,clickCount:1});
  await command('Input.dispatchMouseEvent',{type:'mouseMoved',...end,button:'left',buttons:1});
  await command('Input.dispatchMouseEvent',{type:'mouseReleased',...end,button:'left',buttons:0,clickCount:1});
 }
 await until("document.querySelector('[data-rule=\"0\"] strong')?.innerText.includes('deny')",'drag reorder');
}
async function warpRouting(width,route,tab,submit){
 const preview=async()=>{
  await route('apply');
  const draft=await page("JSON.parse(document.querySelector('#record [name=preview]').value)");
  assert(await page("!!document.querySelector('#record [name=confirmed]:required:not(:checked)')"));
  await dismiss();
  return draft;
 };
 await tab('outbounds');
 assert(await page(`(()=>{
  const panel=document.querySelector('#warpGuard');
  const before=panel.innerHTML;
  panel.innerHTML=warpHealth({state:'busy',limit:96,burstLimit:1000,active:1000,effectiveLimit:1000,peak:1000,
   queued:15,rejectedLastMinute:11,rejected:15423,rescued:90231,retries:23,disconnects:4,recoveries:4});
  const cells=[...panel.querySelectorAll('.warp-metrics>div')];
  const fits=cells.length===9&&[panel,...cells].every(el=>el.scrollWidth<=el.clientWidth+1);
  panel.innerHTML=before;
  return fits;
 })()`),'WARP traffic readings at '+width);
 assert.equal(await page('window.warpCalls.length'),width===1440?0:1);
 await click('.warp-panel summary');
 assert.match(await page("document.querySelector('.warp-panel').innerText"),/WARP Free.*WARP\+ Unlimited.*Zero Trust.*sudo nodal warp setup.*127\.0\.0\.1:40000.*sudo nodal warp check/s);
 await route('compare');
 await until("document.querySelector('#warpResult')?.innerText.includes('WARP on')",'WARP trace');
 assert.equal(await page('window.warpCalls.length'),width===1440?1:2);
 assert.deepEqual(await page('window.warpCalls.at(-1)'),['POST','{}',true,'no-store']);
 assert(await page(`(()=>{
  const layer=document.querySelector('#layer');
  return layer.scrollWidth<=layer.clientWidth+1&&layer.innerText.includes('192.0.2.34')&&layer.innerText.includes('2001:db8:1234:5678');
 })()`),'exit comparison at '+width);
 await dismiss();
 assert(!await page("document.body.innerText.includes('192.0.2.34')"));
 await route('warp');
 assert(await page("!!document.querySelector('#warpOptions[hidden]')&&document.querySelector('[name=warpMode]').value==='keep'"));
 await submit();
 const base=await preview(),index=base.outbounds.length-1;
 assert.deepEqual(base.outbounds[index],{protocol:'warp',tag:'warp'});
 assert.deepEqual(base.warpSettings,{limit:32,burstLimit:48,privacy:true,recovery:true});
 assert.equal(base.rules.length,2);
 assert.equal(base.balancers.length,1);
 assert(!JSON.stringify(base).includes('192.0.2.34'));
 assert(await page(`!!document.querySelector('[data-action="route:test:tag:${index}"]:disabled')`));
 await route('remove:outbounds:'+index);
 const removed=await preview();
 assert(!removed.outbounds.some(o=>o.protocol==='warp')&&!('warpSettings' in removed));
 await route('warp');
 if(width===1440){
  await input('#record [name=warpMode]','all','change');
  assert(await page("document.querySelector('#record [name=directFailover]').disabled"));
  await click('#record [name=privacy]');
  for(const name of ['blockUDP','directFailover']){
   assert(!await page("document.querySelector('#record [name="+name+"]').checked"));
   await click('#record [name='+name+']');
  }
  await submit();
  const draft=await preview();
  assert.deepEqual(draft.rules.slice(-2),[{network:'udp',outboundTag:'deny'},{network:'tcp',balancerTag:'warp-failover'}]);
  assert.deepEqual(draft.balancers.at(-1),{tag:'warp-failover',strategy:'roundRobin',selector:['warp'],fallbackTag:'internet'});
  assert.equal(draft.warpSettings.privacy,false);
  await route('warp');
  await input('#record [name=warpMode]','domain','change');
  await input('#record [name=domain]','Example.org, full:www.example.net');
  await click('#record [name=privacy]');
  await input('#record [name=limit]','16');
  await input('#record [name=burstLimit]','15');
  assert(await page("document.querySelector('#record [name=burstLimit]').validity.rangeUnderflow"));
  await input('#record [name=burstLimit]','16');
  await submit();
  const hybrid=await preview();
  assert.deepEqual(hybrid.rules,[...draft.rules.slice(0,-1),{...draft.rules.at(-1),domain:['domain:example.org','full:www.example.net']}]);
  assert.equal(hybrid.balancers.at(-1).fallbackTag,'deny');
  assert.deepEqual(hybrid.warpSettings,{limit:16,burstLimit:16,privacy:true,recovery:true});
 }else{
  await submit();
  await tab('rules');
  await route('rules');
  await input('#record [name=target]','outboundTag:warp','change');
  assert.equal(await page("document.querySelector('#record [name=network]').value"),'tcp');
  await input('#record [name=domain]','example.org');
  await input('#record [name=network]','udp','change');
  await submit();
  await until("document.querySelector('#editError')?.innerText.includes('TCP')",'reject WARP UDP rule');
  await input('#record [name=network]','tcp','change');
  await submit();
  const draft=await preview();
  assert.deepEqual(draft.rules,[...base.rules,{network:'tcp',outboundTag:'warp',domain:['domain:example.org']}]);
  await tab('outbounds');
  await route('warp');
  await input('#record [name=warpMode]','all','change');
  await submit();
  assert.deepEqual((await preview()).rules,[...draft.rules,{network:'tcp',outboundTag:'warp'}]);
  await route('warp');
  await input('#record [name=warpMode]','clients','change');
  await click('#record [name=clients]');
  const client=await page("document.querySelector('#record [name=clients]:checked').value");
  await click('#record [name=blockUDP]');
  await click('#record [name=recovery]');
  await input('#record [name=burstLimit]','1001');
  assert(await page("document.querySelector('#record [name=burstLimit]').validity.rangeOverflow"));
  await input('#record [name=burstLimit]','1000');
  assert(await page("document.querySelector('#layer').scrollWidth<=document.querySelector('#layer').clientWidth+1"));
  await submit();
  const selected=await preview();
  assert.deepEqual(selected.rules,[...draft.rules,{network:'tcp',outboundTag:'warp',clients:[client]},{network:'udp',outboundTag:'deny',clients:[client]}]);
  assert.deepEqual(selected.warpSettings,{limit:32,burstLimit:1000,privacy:true,recovery:false});
 }
 await route('remove:outbounds:'+index);
 assert.match(await page("document.querySelector('#dialog-title').innerText"),/WARP is in use/);
 await dismiss();
 await route('discard');
 await submit();
 // Simulate an existing client-specific TCP route and QUIC block. Review
 // the drafts without provisioning a gateway or changing the fixture server.
 const client=await page('routeClients()[0][0]');
 const block={network:'udp',port:'443',outboundTag:'deny',clients:[client]};
 const tcp={network:'tcp',outboundTag:'warp',clients:[client]};
 await route('raw');
 await input('#record [name=routing]',JSON.stringify({...base,rules:[block,tcp]}));
 await submit();
 await route('warp');
 assert.equal(await page("document.querySelector('#record [name=warpTransport]').value"),'proxy');
 await input('#record [name=limit]','0');
 await input('#record [name=warpTransport]','tunnel','change');
 assert(await page(`(()=>{
  const form=document.querySelector('#record'),f=form.elements;
  return f.warpMode.value==='keep'&&f.limit.matches(':disabled')&&form.checkValidity()&&
    form.innerText.includes('sudo nodal tunnel setup')&&form.innerText.includes('sudo nodal tunnel status')&&
    !form.innerText.includes('Regular stream limit')&&!form.innerText.includes('Allow Direct failover')&&
    form.scrollWidth<=form.clientWidth+1;
 })()`),'tunnel options at '+width);
 await submit();
 const kept=await preview();
 assert.deepEqual(kept.rules,[block,tcp]);
 assert.deepEqual(kept.warpSettings,{...base.warpSettings,mode:'tunnel'});
 assert(!await page("!!document.querySelector('[data-action=\"route:compare\"],#warpGuard')"));
 await click('.warp-panel summary');
 assert.match(await page("document.querySelector('.warp-panel').innerText"),/upload 38.*upload 0/s);
 assert(await page(`(()=>{
  const panel=document.querySelector('#warpTunnel'),before=panel.innerHTML;
  panel.innerHTML=warpTunnelHealth({ready:true,latencyMs:123.4,jitterMs:0,lossPct:50,uploadMbps:10000,recoveries:12,
   history:[{at:1700000000000,latencyMs:null},{at:1700000010000,latencyMs:123.4}],checkedAt:1700000010000});
  const cells=[...panel.querySelectorAll('.warp-metrics>div')];
  const fits=cells.length===6&&panel.querySelector('.health-trend')&&panel.innerText.includes('Ready')&&
   [panel,...cells].every(el=>el.scrollWidth<=el.clientWidth+1);
  panel.innerHTML=before;
  return fits;
 })()`),'tunnel readings at '+width);
 await route('warp');
 await input('#record [name=warpMode]','migrate','change');
 assert.match(await page("document.querySelector('#record').innerText"),/UDP 443 blocks/);
 await submit();
 const migrated=await preview();
 assert.deepEqual(migrated.rules,[{...tcp,network:'tcp,udp'}]);
 await route('warp');
 await input('#record [name=warpTransport]','proxy','change');
 await submit();
 await until("document.querySelector('#editError')?.innerText.includes('TCP')",'protect tunnel UDP on switch to proxy');
 await dismiss();
 await tab('rules');
 await route('rules');
 await input('#record [name=target]','outboundTag:warp','change');
 assert.equal(await page("document.querySelector('#record [name=network]').value"),'tcp,udp');
 await input('#record [name=network]','udp','change');
 await input('#record [name=port]','53');
 await submit();
 assert.deepEqual((await preview()).rules.at(-1),{network:'udp',port:'53',outboundTag:'warp'});
 await route('discard');
 await submit();
}
async function routing(width){
 const route=key=>click('#screen [data-action="route:'+key+'"]');
 const submit=()=>click('#record [type=submit]');
 async function tab(key){
  await route('tab:'+key);
  const fits=await page(`(()=>{
   const root=document.documentElement;
   return root.scrollWidth<=root.clientWidth+1&&[...document.querySelectorAll('.route-tabs button')].every(b=>b.scrollWidth<=b.clientWidth+1);
  })()`);
  assert(fits,key+' routing layout at '+width);
 }
 await until("document.querySelector('#routeReadings')?.innerText.includes('internet')",'saved outbound readings');
 await tab('health');
 await until("document.querySelector('#healthReadings')?.innerText.includes('internet')",'passive health readings');
 if(width===1440)await route('check');
 await until("document.querySelector('#healthReadings')?.innerText.includes('IPv6') && document.querySelector('#healthReadings')?.innerText.includes('25 ms')",'mock IPv4 and IPv6 probes');
 assert(await page(`(()=>{
  const panel=document.querySelector('#healthReadings'),root=document.documentElement;
  return root.scrollWidth<=root.clientWidth+1&&panel.innerText.includes('Inbound TCP quality')&&panel.innerText.includes('TCP 12 ms')&&
    panel.innerText.includes('TLS 8 ms')&&panel.querySelectorAll('svg.health-trend').length>=3;
 })()`),'health indicators and responsive sparklines at '+width);
 await page(`(()=>{
  const old=URL.createObjectURL,click=HTMLAnchorElement.prototype.click;
  URL.createObjectURL=blob=>{blob.text().then(text=>window.reportData=JSON.parse(text));URL.createObjectURL=old;return old(blob)};
  HTMLAnchorElement.prototype.click=function(){window.reportName=this.download;HTMLAnchorElement.prototype.click=click};
 })()`);
 await route('report');
 await until("window.reportData?.paths.length===2&&window.reportName==='nodal-network-report.json'",'health report');
 assert(!await page("JSON.stringify(window.reportData).includes('internet')||JSON.stringify(window.reportData).includes('1.1.1.1')"));
 await page("delete window.reportData;delete window.reportName");
 await route('preset:custom');
 assert(!await page("document.querySelector('#record [name=autoBenchmark]').checked"));
 await click('#record [name=autoBenchmark]');
 await submit();
 await tab('rules');
 await route('rules');
 await input('#record [name=domain]','Example.org');
 await input('#record [name=target]','outboundTag:deny','change');
 await click('#record [name=clients]');
 await submit();
 await until("document.querySelector('[data-rule=\"2\"]')?.innerText.includes('domain:example.org')",'safe default domain match');
 await route('toggle:2');
 assert.equal(await page("document.querySelector('[data-rule=\"2\"] [role=switch]').getAttribute('aria-checked')"),'false');
 await route('rules:2');
 await input('#record [name=domain]','one.example.org');
 await input('#record [name=match]','full','change');
 await submit();
 await until("document.querySelector('[data-rule=\"2\"]')?.innerText.includes('full:one.example.org')",'exact domain match');
 await dragRule(width);
 await route('split');
 await input('#record [name=domains]','bypass.example.org');
 await input('#record [name=ip]','192.0.2.0/24');
 await submit();
 await tab('outbounds');
 await route('balancers:0');
 await input('#record [name=strategy]','leastPing','change');
 await input('#record [name=fallbackTag]','deny','change');
 await submit();
 await until("document.querySelector('[data-action=\"route:balancers:0\"]')?.innerText.includes('Lowest latency')",'latency balancer');
 assert(await page("!!document.querySelector('[data-action=\"route:test:tag:-1\"]:enabled')"));
 await route('balancers:0');
 assert(await page("document.querySelector('#record [name=cooldown]').disabled"));
 await input('#record [name=strategy]','sticky','change');
 assert(await page(`(()=>{const f=document.querySelector('#record').elements;
  return !f.cooldown.disabled&&f.cooldown.value==='120'&&f.marginMs.value==='25'})()`));
 await input('#record [name=cooldown]','90');
 await input('#record [name=marginMs]','15');
 await submit();
 await until(`document.querySelector('[data-action="route:balancers:0"]')?.innerText.includes('Sticky latency')`,'sticky balancer');
 await tab('dns');
 await route('dns');
 await input('#record [name=dns]','1.1.1.1\n9.9.9.9');
 await click('#record [name=dnsCache]');
 await click('#record [name=adaptiveDns]');
 await submit();
 await route('dnsRules');
 await input('#record [name=domain]','example.org');
 await input('#record [name=server]','8.8.8.8');
 await submit();
 await until("!!document.querySelector('[data-action=\"route:test:dns:0\"]:enabled') && !!document.querySelector('[data-action=\"route:test:dns:1\"]:disabled')",'saved and draft resolvers');
 await tab('overview');
 await route('preset:privacy');
 await submit();
 await route('apply');
 const draft=await page("JSON.parse(document.querySelector('#record [name=preview]').value)");
 assert.equal(draft.ipStrategy,'ForceIP');
 assert.equal(draft.dnsFallback,false);
 assert(draft.dns.every(url=>url.startsWith('https://')));
 assert.equal(draft.dnsRules[0].server,'https://8.8.8.8/dns-query');
 assert.equal(draft.autoBenchmark,true);
 assert.equal(draft.adaptiveDns,true);
 assert.equal(draft.balancers[0].strategy,'sticky');
 assert.equal(draft.balancers[0].cooldown,90);
 assert.equal(draft.balancers[0].marginMs,15);
 assert.equal(draft.balancers[0].fallbackTag,'deny');
 assert.equal(draft.rules[2].enabled,false);
 assert.equal(draft.rules[2].clients.length,1);
 assert.deepEqual(draft.split,{domains:[],ip:[]});
 assert(await page("!!document.querySelector('#record [name=confirmed]:required:not(:checked)')"));
 await dismiss();
 await tab('diagnostics');
 await route('lint');
 await until("document.querySelector('#ruleIssues')?.innerText.includes('No conflicts')",'diagnose draft');
 await input('#simulateRoute [name=domain]','https://invalid.example');
 await click('#simulateRoute [type=submit]');
 await until("document.querySelector('#simulationResult')?.innerText.includes('without a URL')",'simulator validation');
 await click('#screen [data-action="guide:geo"]');
 assert.match(await page("document.querySelector('#layer').innerText"),/geo enable --yes/);
 await dismiss();
 await route('discard');
 await submit();
 await warpRouting(width,route,tab,submit);
 await tab('overview');
 assert(!await page("!!document.querySelector('.draft-bar')"));
}
async function activity(){
 await until("!!document.querySelector('#screen #downloadEvents') && !!document.querySelector('#screen #events li')",'activity history');
 await click('#changes [data-action^="rollback:"]');
 assert(await page("!!document.querySelector('#record [name=confirmed]:required:not(:checked)') && document.querySelector('#record').innerText.includes('before revision')"));
 await dismiss();
 await input('#eventLimit','100','change');
 await input('#eventFilter','failed','change');
 await until(`[...document.querySelectorAll('#events li')].some(row=>/unlock/i.test(row.innerText)) &&
  !/success/i.test(document.querySelector('#events').innerText)`,'failed PIN in activity history');
 await input('#eventFilter','ok','change');
 await input('#eventLimit','10','change');
 await until(`document.querySelectorAll('#events li').length===10 &&
  [...document.querySelectorAll('#events li')].every(row=>/success/i.test(row.innerText))`,'ten successful events');
}
async function main(){
 const {targetId}=await command('Target.createTarget',{url:'about:blank'});
 sessionId=(await command('Target.attachToTarget',{targetId,flatten:true})).sessionId;
 await command('Runtime.enable');
 await command('Page.navigate',{url:process.argv[2]});
 await until("typeof document.querySelector('#authForm')?.onsubmit==='function'",'form');
 // Set up the trace stub in the active document, before the first unlock.
 await page(`(()=>{
  const original=window.fetch;
  window.warpCalls=[];
  window.fetch=(url,options={})=>{
   if(!new URL(url,location.href).pathname.endsWith('/api/warp'))return original(url,options);
   window.warpCalls.push([options.method,options.body,!!options.headers?.Authorization,options.cache]);
   return Promise.resolve(Response.json({
    direct:{ok:true,warp:false,ip:'192.0.2.34',country:'DE',ms:20},
    warp:{ok:true,warp:true,ip:'2001:db8:1234:5678:9abc:def0:1234:5678',country:'NL',ms:37}
   }));
  };
 })()`);
 assert.equal(await page('window.warpCalls.length'),0);
 assert(await page("document.querySelector('#consoleApp').hidden && document.querySelector('#authSecret').type==='password'"));
 const wrongPin=String((Number(process.argv[3])+1)%1000000).padStart(6,'0');
 await input('#authSecret',wrongPin);
 await page("document.querySelector('#authForm').requestSubmit()");
 await until("document.querySelector('#authError').textContent.includes('Incorrect PIN') && document.querySelector('#consoleApp').hidden",'reject incorrect PIN');
 await page("document.querySelector('#authSecret').value="+JSON.stringify(process.argv[3])+";document.querySelector('#authForm').requestSubmit()");
 await until("!document.querySelector('#consoleApp').hidden && !document.querySelector('#consoleApp').inert && document.querySelector('#screen').innerText.length>40",'dashboard');
 for(const [width,height] of [[1440,960],[375,812]]){
  await command('Emulation.setDeviceMetricsOverride',{width,height,mobile:width<600,deviceScaleFactor:1});
  const theme=width<600?'dark':'light';
  await click('.shell-actions [data-action=theme]');
  await click('#layer [data-action=theme-'+theme+']');
  assert.equal(await page("document.documentElement.dataset.theme"),theme);
  for(const tab of ['inbounds','clients','routing','activity','xray','settings','overview']){
   await navigate(tab,width);
   if(tab==='inbounds')await inbounds(width);
   if(tab==='clients')await clients(width);
   if(tab==='routing')await routing(width);
   if(tab==='activity')await activity();
   if(tab==='overview'){
    await telemetry(width);
    await click('#screen [data-action=network-health]');
    await until("!!document.querySelector('#healthReadings')",'overview network health shortcut');
    await click('#screen [data-action="route:tab:overview"]');
    await navigate('overview',width);
   }
   if(tab==='settings'){
    await click('#screen [data-action="connection-check"]');
    await click('#layer [data-action="measure-panel"]');
    await until("document.querySelector('#probeResult')?.textContent.includes('5 of 5')",'panel response time');
    assert(await page("document.querySelector('#probeResult').textContent.includes('Median response')"));
    await dismiss();
   }
   const form={inbounds:['edit:new::','protocol']}[tab];
   if(form){
    const [action,name]=form;
    await click('#screen [data-action="'+action+'"]');
    await until(`!!document.querySelector('#layer[open] #record [name="${name}"]')`,action);
    if(tab==='inbounds'){
     assert(await checkInboundPorts()>=1024);
     await input('#record [name=port]','80');
     const transport=await page(`(()=>{const f=document.querySelector('#record').elements;f.protocol.value='hysteria';
       f.protocol.dispatchEvent(new Event('change',{bubbles:true}));return f.network.value})()`);
     assert.equal(transport,'hysteria');
     assert(await page("document.querySelector('#record [name=port]').checkValidity() && !document.querySelector('#inboundPortHint').textContent.includes('Certbot')"));
    }
    await dismiss();
   }
  }
  await click('.shell-actions [data-action=command]');
  await input('#commands','Tablet '+width);
  await click('#search-results [data-action^="edit:details:"]');
  assert.equal(await page("document.querySelector('#dialog-title').textContent"),'Tablet '+width);
  await dismiss();
  await click('.shell-actions [data-action=command]');
  await input('#commands','Clients');
  await click('#search-results [data-action=clients]');
  await until(`!!document.querySelector('#nav [data-page=clients][aria-current="page"]') &&
   !document.querySelector('#layer').open`,'command search navigation');
 }
 await click('.shell-actions [data-action=operations]');
 await click('#layer [data-action=lock]');
 await until(`document.querySelector('#consoleApp').hidden && !document.querySelector('#screen').innerHTML &&
  !document.querySelector('#layer').innerHTML && !document.querySelector('#authSecret').value`,'session cleanup');
 assert.deepEqual(errors,[]);
 console.log('PASS Chrome PIN, desktop and mobile navigation, themes, traffic charts, quick profiles, SNI and Host, client creation and filtering, routing drafts, mouse and touch reordering, DNS, health charts, report download, sticky failover, diagnostics, rollback review, activity, search, layout and lock.');
}
main().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>{
 closing=true;
 browser.kill();
 browser.on('close',()=>rmSync(profile,{recursive:true,force:true,maxRetries:3}));
});
