// Run against an ephemeral local fixture service only, using a small DOM double.
const vm=require('node:vm'),assert=require('node:assert/strict');
const base=process.argv[2], key=process.argv[3];
const nodes={};
function element(){
 return {value:'',style:{setProperty(){}},classList:{add(){},remove(){},toggle(){}},dataset:{},setAttribute(){},focus(){},select(){},contains(){return false},querySelector(){return null},querySelectorAll(){return[]},showModal(){this.open=true},close(){this.open=false}};
}
const document={documentElement:element(),body:element(),querySelector:s=>nodes[s]||null,querySelectorAll:()=>[],addEventListener(){}};
const window={matchMedia:()=>({matches:true}),scrollTo(){},addEventListener(){}};
let requests=[],activation='';
async function request(path,options){
 const url=new URL(path,base+'/');
 requests.push(url.pathname);
 if(url.pathname==='/api/warp')throw Error('Unmocked WARP comparison');
 if(activation&&url.pathname==='/api/manage'){
  // The fixture core does not run Xray. Supply its activation report once.
  const mode=activation;
  activation='';
  const response=await fetch(url,options);
  if(!response.ok)return response;
  return {ok:true,json:async()=>({...await response.json(),activation:mode})};
 }
 return fetch(url,options);
}
async function testWarp(){
 const read=expr=>JSON.parse(run('JSON.stringify('+expr+')'));
 const original=read('routes()'),draft=read('withWarp(routes(),false,true,true)');
 const outbound={protocol:'warp',tag:'warp'};
 assert.deepEqual(draft,{...original,outbounds:[...original.outbounds,outbound]});
 assert.deepEqual(read('routes()'),original);
 assert(!requests.includes('/api/warp'));
 assert.match(run('warpPanel(routes())'),/Local proxy mode.*MASQUE.*127\.0\.0\.1:40000.*sudo nodal warp check/s);
 const validate=value=>run('validateRouteShape('+JSON.stringify(value)+')');
 validate(draft);
 for(const invalid of [{...outbound,tag:'other'},{...outbound,port:40000},{...outbound,address:'127.0.0.1'}]){
  assert.throws(()=>validate({...original,outbounds:[invalid]}));
 }
 assert.throws(()=>validate({...draft,outbounds:[outbound,outbound]}));
 const legacy={...original,outbounds:[{protocol:'freedom',tag:'warp'}],balancers:[],rules:[{network:'udp',outboundTag:'warp'}]};
 validate(legacy);
 assert.throws(()=>run('withWarp('+JSON.stringify(legacy)+',false)'),/in use/);
 assert.doesNotMatch(run('warpPanel('+JSON.stringify(legacy)+')'),/Add WARP/);
 assert.throws(()=>run("withWarp({...routes(),balancers:[{tag:'warp',selector:['internet']}]},true)"),/in use/);
 assert.throws(()=>run("withWarp({...routes(),balancers:[{tag:'pool',selector:['wa']}]},true)"),/prefix/);
 assert.throws(()=>run("withWarp({...routes(),outbounds:[{tag:'warp-eu',protocol:'freedom'}]},true,false,true)"),/Rename/);
 const closed=read('withWarp(routes(),true,false,false)');
 assert.deepEqual(closed.rules,[...original.rules,{network:'tcp',outboundTag:'warp'}]);
 assert.deepEqual(closed.balancers,original.balancers);
 validate(closed);
 assert.throws(()=>run('withWarp('+JSON.stringify(closed)+',true)'),/existing rule/);
 const open=read('withWarp(routes(),true,true,true)');
 const pool=open.balancers.at(-1);
 assert.deepEqual(pool,{tag:'warp-failover',strategy:'roundRobin',selector:['warp'],fallbackTag:'internet'});
 assert.deepEqual(open.rules,[...original.rules,{network:'udp',outboundTag:'deny'},{network:'tcp',balancerTag:pool.tag}]);
 validate(open);
 const guarded={privacy:true,recovery:true,limit:32};
 validate({...draft,warpSettings:guarded});
 validate({...open,warpSettings:{limit:4}});
 const settings=value=>read('warpSettings('+JSON.stringify({...draft,warpSettings:value})+')');
 assert.deepEqual(settings(),{...guarded,burstLimit:48});
 assert.deepEqual(settings(guarded),{...guarded,burstLimit:48});
 for(const limit of [4,16,64,128])assert.equal(settings({limit}).burstLimit,limit);
 for(const burstLimit of [32,48,128,129,1000]){
  validate({...draft,warpSettings:{burstLimit}});
  assert.equal(settings({burstLimit}).burstLimit,burstLimit);
 }
 for(const burstLimit of [31,1001,48.5,'48',null,true,[]]){
  assert.throws(()=>validate({...draft,warpSettings:{burstLimit}}),/adaptive maximum/);
 }
 assert.throws(()=>validate({...draft,warpSettings:{limit:64,burstLimit:48}}),/64 to 1000/);
 const tuningOnly=(value,saved=draft)=>run('warpTuningOnly('+JSON.stringify(value)+','+JSON.stringify(saved)+')');
 const tuned={...draft,warpSettings:{limit:16,burstLimit:22,recovery:false}};
 assert(tuningOnly(tuned));
 assert(tuningOnly({...read('routeDefaults()'),outbounds:[outbound],warpSettings:{burstLimit:64}},{outbounds:[outbound]}));
 assert(!tuningOnly(tuned,original));
 assert(!tuningOnly({...tuned,dns:['9.9.9.9']}));
 assert(!tuningOnly({...tuned,warpSettings:{privacy:false}}));
 assert.equal(read('warpSettings('+JSON.stringify(open)+')').privacy,false);
 assert.throws(()=>validate({...original,warpSettings:guarded}),/WARP outbound/);
 for(const value of [null,[],false,{limit:3},{limit:129},{limit:5.5},{limit:'32'},{privacy:0},{recovery:'true'},{unknown:1}]){
  assert.throws(()=>validate({...draft,warpSettings:value}));
 }
 for(const change of [{},{selector:['warp','internet'],fallbackTag:'deny'},{selector:['internet'],fallbackTag:'warp'}]){
  assert.throws(()=>validate({...open,warpSettings:guarded,balancers:[{...pool,...change}]}),/privacy/);
 }
 const configure=(data,query)=>read('warpDraft('+JSON.stringify(data)+',new URLSearchParams('+JSON.stringify('limit=12&burstLimit=19&recovery=on&'+query)+'))');
 assert.throws(()=>configure(draft,'warpMode=domain'),/domain/);
 assert.throws(()=>configure(draft,'warpMode=domain&domain=https://example.org'),/without URLs/);
 assert.throws(()=>configure(draft,'warpMode=clients&clients=missing'),/missing/);
 assert.throws(()=>configure(draft,'warpMode=clients'),/client/);
 const client=run('routeClients()[0][0]');
 assert.throws(()=>configure({...closed,rules:[...closed.rules,original.rules[0]]},'warpMode=domain&domain=example.org'),/existing rule/);
 assert.throws(()=>configure({...draft,rules:[{network:'tcp',outboundTag:'internet'}]},'warpMode=clients&clients='+client),/existing rule/);
 const selected=configure(closed,'warpMode=domain&domain=Example.org,example.org&privacy=on&directFailover=on&blockUDP=on');
 assert.deepEqual(selected.rules,[...original.rules,{network:'tcp',outboundTag:'warp',domain:['domain:example.org']},
  {network:'udp',outboundTag:'deny',domain:['domain:example.org']}]);
 assert.deepEqual(selected.balancers,original.balancers);
 assert.deepEqual(selected.warpSettings,{...guarded,limit:12,burstLimit:19});
 const migrated=configure(open,'warpMode=clients&domain=stale&clients='+client);
 assert.deepEqual(migrated.balancers,open.balancers);
 assert.deepEqual(migrated.rules,[...open.rules.slice(0,-1),{...open.rules.at(-1),clients:[client]}]);
 const hardened=configure(open,'warpMode=keep&privacy=on');
 assert.deepEqual(hardened.balancers,[...original.balancers,{...pool,fallbackTag:'deny'}]);
 validate(hardened);
 // Tunnel mode is explicit. Reusing the fixed "warp" tag must not turn a
 // mode change into a guard-only update or send an old proxy probe.
 const tunnel=(data,mode)=>configure(data,'warpTransport=tunnel&warpMode='+mode);
 const gateway=tunnel(original,'keep');
 assert.deepEqual(gateway,{...draft,warpSettings:{mode:'tunnel',privacy:true}});
 assert(!tuningOnly(gateway,draft)&&!tuningOnly(draft,gateway));
 assert.deepEqual(tunnel(tuned,'keep').warpSettings,{...tuned.warpSettings,mode:'tunnel',privacy:true});
 validate(gateway);
 validate({...draft,warpSettings:{mode:'proxy'}});
 for(const mode of ['other',false,null,{}])assert.throws(()=>validate({...draft,warpSettings:{mode}}),/mode/);
 assert.throws(()=>validate({...draft,warpSettings:{mode:'tunnel',privacy:false}}),/privacy/);
 assert.throws(()=>validate({...open,warpSettings:gateway.warpSettings}),/privacy/);
 assert.throws(()=>tunnel(open,'keep'),/Direct fallback/);
 for(const network of ['udp','tcp','tcp,udp',undefined]){
  for(const target of [{outboundTag:'warp'},{balancerTag:pool.tag}]){
   const rules=[{...target,network,port:'443'}];
   validate({...hardened,warpSettings:gateway.warpSettings,rules});
   if(network!=='tcp')assert.throws(()=>validate({...hardened,warpSettings:{mode:'proxy'},rules}),/TCP/);
  }
 }
 assert.throws(()=>validate({...gateway,rules:[{network:'sctp',outboundTag:'warp'}]}),/network/);
 const both={network:'tcp,udp',outboundTag:'warp'};
 assert.deepEqual(tunnel(original,'all&blockUDP=on&directFailover=on').rules,[...original.rules,both]);
 assert.deepEqual(tunnel(original,'clients&clients='+client).rules.at(-1),{...both,clients:[client]});
 assert.deepEqual(tunnel(original,'domain&domain=Example.org').rules.at(-1),{...both,domain:['domain:example.org']});
 assert.throws(()=>tunnel(closed,'all'),/existing rule/);
 assert.throws(()=>tunnel({...gateway,rules:[{network:'udp',outboundTag:'deny'}]},'clients&clients='+client),/existing rule/);
 const tcp={network:'tcp',outboundTag:'warp',clients:[client]};
 const quic={network:'udp',port:'443',outboundTag:'deny',clients:[client]};
 const other={network:'udp',outboundTag:'internet',clients:['other']};
 const disabled={...quic,enabled:false};
 const source={...tuned,rules:[other,quic,disabled,tcp]};
 assert.deepEqual(tunnel(source,'keep').rules,source.rules);
 const converted=tunnel(source,'migrate');
 assert.deepEqual(converted.rules,[other,disabled,{...both,clients:[client]}]);
 assert.deepEqual(converted.balancers,source.balancers);
 validate(converted);
 assert.throws(()=>configure(source,'warpMode=migrate'),/traffic/);
 assert.throws(()=>validate(configure(converted,'warpMode=keep&privacy=on')),/TCP/);
 const peer={...tcp,clients:['peer']};
 assert.deepEqual(tunnel({...draft,rules:[tcp,quic,peer]},'migrate').rules,[{...both,clients:[client]},{...both,clients:['peer']}]);
 assert.deepEqual(tunnel({...hardened,rules:[quic,{network:'tcp',balancerTag:pool.tag,clients:[client]}]},'migrate').rules,
  [{network:'tcp,udp',balancerTag:pool.tag,clients:[client]}]);
 for(const rules of [[disabled,{...tcp,enabled:false}],[quic,{...tcp,protocol:['tls']}],
    [quic,{...tcp,port:'80'}],[quic,{...tcp,domain:['domain:example.org']}],[quic,quic,tcp],
    [quic,{network:'udp',outboundTag:'internet'},tcp],[{...quic,port:undefined},tcp],
    [{...quic,clients:[client,'other']},tcp],[{...tcp,outboundTag:'internet'},tcp]]){
  assert.throws(()=>tunnel({...source,rules},'migrate'),/Review/);
 }
 assert.deepEqual(read('routes()'),original);
 const setup=run('warpPanel('+JSON.stringify(gateway)+')');
 assert.match(setup,/Tunnel gateway.*Not ready.*additional WARP device.*sudo nodal tunnel setup.*sudo nodal tunnel status.*upload 38.*upload 0/s);
 assert.doesNotMatch(setup,/Compare exits|Live proxy|SOCKS5/);
 assert.equal(run('warpHealth(null)'),'');
 const guard={state:'recovering',active:3,limit:32,burstLimit:48,effectiveLimit:8,queued:1,peak:26,rejected:8,
  rejectedLastMinute:4,rescued:12,retries:3,disconnects:1,lastReason:'<img>',latencyMs:0,checkedAt:1700000000000,retryIn:6,privacy:true,recovery:true,recoveries:2};
 const status=run('warpHealth('+JSON.stringify(guard)+')');
 assert.match(status,/Recovering · retry in 6 s.*3 \/ 8.*reduced from 32.*&lt;img&gt;.*0 ms/s);
 assert.match(status,/Regular limit 32 · Adaptive maximum 48/);
 assert.match(run('warpHealth('+JSON.stringify({...guard,burstLimit:32})+')'),/Fixed cap 32/);
 for(const [label,n] of [['Peak',26],['Queued',1],['Rescued',12],['Rejected · 1m',4],['Rejected total',8],['Retries',3]]){
  assert(status.includes('<small>'+label+'</small><strong>'+n+'</strong>'),label);
 }
 assert.doesNotMatch(status,/<img>/);
 const live=nodes['#warpGuard']=element();
 const tunnelPanel=nodes['#warpTunnel']=element(),statusLabel=nodes['#gatewayStatus']=element();
 let warpGuard=guard,warpTunnel={ready:true,latencyMs:0,jitterMs:1.5,lossPct:25,checkedAt:1700000000000,uploadMbps:38,recoveries:2,
  history:[{at:1699999990000,latencyMs:null},{at:1700000000000,latencyMs:0}]};
 ctx.fetch=async()=>({ok:true,json:async()=>({outbounds:[],warpGuard,warpTunnel})});
 try{
  const before=run('screenEl.innerHTML');
  await run('loadRouting()');
  assert.equal(live.innerHTML,status);
  assert.match(tunnelPanel.innerHTML,/Ready.*0 ms.*1.5 ms.*25%.*38 Mbps.*Recoveries.*2.*Failed, 0 ms.*gateway HTTPS probes/s);
  assert(tunnelPanel.innerHTML.includes(run('dateTime(1700000000000)')));
  assert.equal(statusLabel.textContent,'Gateway ready.');
  warpTunnel={...warpTunnel,ready:false,latencyMs:null,jitterMs:null,lossPct:null,history:[],uploadMbps:0};
  warpGuard={...guard,state:'ready',retryIn:0,active:34,effectiveLimit:38,peak:37,rejectedLastMinute:0};
  await run('loadRouting()');
  assert.match(live.innerHTML,/34 \/ 38.*Rejected · 1m<\/small><strong>0</s);
  assert.doesNotMatch(live.innerHTML,/reduced from/);
  assert.match(tunnelPanel.innerHTML,/Not ready.*Latency.*—.*Upload cap.*Off/s);
  assert.doesNotMatch(tunnelPanel.innerHTML,/null ms|health-trend/);
  assert.match(statusLabel.textContent,/not ready/);
  warpTunnel.shapingError=true;
  warpGuard=null;
  await run('loadRouting()');
  assert.match(tunnelPanel.innerHTML,/Upload cap.*Error.*could not apply/s);
  assert.equal(live.innerHTML,'');
  assert.equal(run('screenEl.innerHTML'),before);
 }finally{
  run('routeStatus=null');
  delete nodes['#warpGuard'];
  delete nodes['#warpTunnel'];
  delete nodes['#gatewayStatus'];
  ctx.fetch=request;
 }
 assert.deepEqual(read('routes()'),original);
 for(const network of [undefined,'udp','tcp,udp']){
  for(const target of [{outboundTag:'warp'},{balancerTag:pool.tag}]){
   const rules=[{...target,port:'443',network,enabled:false}];
   assert.throws(()=>validate({...open,rules}),/TCP/);
   assert.throws(()=>validate({...open,rules,balancers:[{...pool,selector:['internet'],fallbackTag:'warp'}]}),/TCP/);
  }
 }
 const trace={ok:true,ms:0,ip:'192.0.2.34',country:'DE',warp:false};
 const results=(direct,warp)=>run('warpResults('+JSON.stringify({direct,warp})+')');
 const offline={ok:false,ms:null,ip:'',country:'',warp:false};
 assert.match(results(trace,trace),/WARP off.*same public IP/s);
 assert.match(results({...trace,warp:true},offline),/Unreachable.*already uses WARP/s);
 assert.doesNotMatch(results(offline,{...offline,warp:true}),/WARP on|same public IP/);
 assert.doesNotMatch(results(trace,{...trace,country:'<img>'}),/<img>/);
 assert.match(results(trace,{...trace,warp:true}),/0 ms/);
 const result=nodes['#warpResult']={...element(),isConnected:true};
 const calls=[];
 ctx.fetch=async(path,options)=>{
  calls.push([path,options.method,options.body,options.cache,options.headers.Authorization===run("'Bearer '+token")]);
  return {ok:true,json:async()=>({direct:trace,warp:{...trace,warp:true,ip:'192.0.2.35'}})};
 };
 try{
  await run("routeAction('route:compare')");
  assert.deepEqual(calls,[['api/warp','POST','{}','no-store',true]]);
  assert.match(result.innerHTML,/192\.0\.2\.34.*WARP on.*192\.0\.2\.35/s);
  assert.doesNotMatch(run('JSON.stringify([routes(),routeStatus,healthData,inventory.routing])'),/192\.0\.2\.3[45]/);
  result.innerHTML='';result.isConnected=false;
  await run("routeAction('route:compare')");
  assert.equal(result.innerHTML,'');
  // Only an applied WARP row can use the ordinary saved outbound probe.
  nodes['#routeTestResult']=result;
  await run(`(async()=>{
   const saved=inventory.routing,prior=routingDraft;
   try{
    const value=withWarp(routes(),false);
    routingDraft={value,revision:inventory.revision};
    const probe='route:test:tag:'+(value.outbounds.length-1);
    await routeAction(probe);
    inventory.routing=value;
    await routeAction(probe);
    routingDraft.value={...value,warpSettings:{mode:'tunnel',privacy:true}};
    await routeAction(probe);
   }finally{inventory.routing=saved;routingDraft=prior}
  })()`);
  assert.deepEqual(calls.slice(2),[['api/probe','POST','{"tag":"warp"}','no-store',true]]);
 }finally{
  run('closeSheet()');
  delete nodes['#routeTestResult'];
  delete nodes['#warpResult'];
  ctx.fetch=request;
 }
}
const ctx=vm.createContext({document,window,localStorage:{getItem(){},setItem(){}},console,performance,fetch:request,URL,URLSearchParams,AbortController,setTimeout,clearTimeout,setInterval,clearInterval});
const run=s=>vm.runInContext(s,ctx);
function testInboundPorts(){
 const row="{id:'existing',protocol:'vless',network:'tcp',port:80}";
 const payload=(action,port,protocol='vless')=>{
  const data=`new URLSearchParams('name=A&clientName=B&protocol=${protocol}&network=tcp&tlsMin=1.2&port=${port}')`;
  if(action==='quick')return run(`quickPayload(${data})`);
  if(action==='clone')return run(`clonePayload(${data},${row})`);
  return run(`recordPayload(${data},${action==='edit'?row:'null'},null,false)`);
 };
 for(const action of ['new','edit','clone','quick']){
  for(const port of [1,22,80,81,443,444,1023,1024,8443,65535])assert.equal(payload(action,port).port,port);
  for(const port of [-1,0,80.5,8765,18765,65536])assert.throws(()=>payload(action,port),/1–65535/);
  if(action==='quick')assert.equal(payload(action,'').port,0);
  else assert.throws(()=>payload(action,''),/1–65535/);
 }
 for(const protocol of run('Object.keys(protocols)')){
  const config=payload('quick',443,protocol);
  assert.equal(config.port,443);
  assert.equal(config.tlsMin,protocol==='hysteria'?'1.3':'1.2');
 }
 assert.equal(run('nextFreePort()'),8444);
 for(const start of [2,81,444,1023])assert.equal(run(`nextFreePort(${start})`),8444);
 for(const start of [8765,9443,18765])assert.equal(run(`nextFreePort(${start})`),start+1);
 assert.equal(run('nextFreePort(65536)'),1024);
}
function testSessionResumption(){
 for(const quick of [false,true]){
  const markup=run('inboundFields({},'+quick+')');
  assert.match(markup,/name="sessionResumption"\s+aria-describedby="sessionResumptionHint"/);
  assert.match(markup,/native Go TLS.*Xray JSON.*Certificate checks stay on.*ping/);
 }
 assert.match(run('inboundFields({sessionResumption:true})'),/name="sessionResumption" checked/);
 const base='protocol=vless&network=tcp';
 const opt='&sessionResumption=on';
 const config=query=>run("transportPayload(new URLSearchParams('port=443&"+query+"')).sessionResumption");
 assert.equal(config(base),false);
 assert.equal(config(base+opt),true);
 for(const query of ['protocol=vmess&network=tcp','protocol=vless&network=ws',base+'&fingerprint=chrome']){
  assert.equal(config(query+opt),false);
 }
 assert.equal(run("quickPayload(new URLSearchParams('name=A&clientName=B&port=443&"+base+opt+"')).sessionResumption"),true);
 const row="{protocol:'vless',network:'tcp',sessionResumption:true}";
 assert.equal(run("recordPayload(new URLSearchParams('port=443&network=tcp"+opt+"'),"+row+",null,false).sessionResumption"),true);
 assert.equal(run("clonePayload(new URLSearchParams('port=443"+opt+"'),"+row+").sessionResumption"),true);
 assert.equal(run("clonePayload(new URLSearchParams('port=443'),"+row+").sessionResumption"),false);
 assert.equal(run("clonePayload(new URLSearchParams('port=443"+opt+"'),{..."+row+",fingerprint:'chrome'}).sessionResumption"),false);
 // Clearing the option must survive switching back to a compatible connection.
 const ids=['#sessionResumptionOptions','#sniHint','#endpointHint','#networkHint','#networkOptions','#pathOptions','#inboundPortHint'];
 for(const id of ids)nodes[id]=element();
 const fields={};
 for(const key of ['protocol','network','tlsMin','alpn','sni','host','authority','fingerprint','address','sessionResumption',
  'vision','path','multiMode','method','udpIdleTimeout'])fields[key]={...element(),parentElement:{firstChild:{}}};
 fields.protocol.value='vless';fields.network.value='tcp';
 fields.port={value:'443',setCustomValidity(message){this.error=message}};
 ctx.resumptionForm={elements:fields};
 run('wireTransport(resumptionForm,{})');
 for(const [key,value] of [['fingerprint','chrome'],['network','ws'],['protocol','vmess']]){
  const input=fields[key],original=input.value;
  fields.sessionResumption.checked=true;
  input.value=value;input.onchange();
  assert(nodes['#sessionResumptionOptions'].hidden&&fields.sessionResumption.disabled);
  input.value=original;input.onchange();
  assert(!nodes['#sessionResumptionOptions'].hidden&&!fields.sessionResumption.disabled);
  assert.equal(fields.sessionResumption.checked,false);
 }
 delete ctx.resumptionForm;
 for(const id of ids)delete nodes[id];
}
async function test(){
 const html=await (await fetch(base+'/')).text();
 for(const [,id] of html.matchAll(/ id="([^"]+)"/g))nodes['#'+id]=element();
 const script=await (await fetch(base+'/app.js')).text();
 run(script);
 assert(nodes['#consoleApp'].hidden);
 assert.equal(requests.length,0);
 const submit=async value=>{nodes['#authSecret'].value=value;await nodes['#authForm'].onsubmit({preventDefault(){}})};
 const challenge=(ray,status=403)=>new Response('<html>challenge</html>',{status,headers:{'cf-mitigated':'challenge','cf-ray':ray}});
 ctx.fetch=async()=>challenge('1234567890abcdef-SIN');
 await submit('293000');
 assert.match(nodes['#authError'].textContent,/Cloudflare.*1234567890abcdef-SIN/);
 ctx.fetch=request;
 await submit('293000');
 assert.equal(nodes['#authError'].textContent,'Incorrect PIN. Try again.');
 assert(nodes['#consoleApp'].hidden);
 await submit(key);
 assert(!nodes['#consoleApp'].hidden);
 await run('refresh(true)');
 assert.deepEqual(JSON.parse(run('JSON.stringify(liveReadings().map(p=>[p.x,p.down,p.up]))')),[[0,1,2],[1,2,1]]);
 assert.equal(run('host.history[1][0]-host.history[0][0]'),5);
 const calls=requests.length;
 await run('Promise.all([pollDashboard(),pollDashboard()])');
 assert.equal(requests.length,calls+1);
 assert.match(requests.at(-1),/^\/api\/live\//);
 assert.equal(run("host.history.length"),2);
 assert.equal(run("inventory.state"),'ready');
 assert.equal(run("error"),'');
 assert(run('overview()').includes('Network activity'));
 run(`mergeReadings({revision:inventory.revision,updates:[[0,-1,9,11,9,11,100,0,0,0,'Active',true]]})`);
 assert.equal(run("inventory.items[0].down"),11);
 assert.throws(()=>run("mergeReadings({revision:-1,updates:[]})"));
 await run('refresh(true)');
 assert.equal(run("inventory.items[0].down"),0);
 assert.equal(run("mergeHistory({history:[[9,1]],since:8},{history:[[8,2]]}).history.length"),2);
 const qualityHtml=run(`tcpHealth({sampled:1,items:{[inventory.items[0].id]:{status:'ok',connections:3,rttMs:40.9,retransmissions:9,congested:1,cwnd:12}}})`);
 assert.match(qualityHtml,/Inbound TCP quality.*41 ms.*Retransmits/s);
 assert.doesNotMatch(qualityHtml,/<script>|NaN/);
 assert(run('overview()').includes('data-action="network-health"'));
 assert(run('overview()').includes('2 logical CPUs'));
 assert(run('overview()').includes('Xray process'));
 assert(run('overview()').includes('class="line download-line"'));
 assert(run('overview()').includes('class="line upload-line"'));
 assert(!run('overview()').includes('NaN'));
 assert(run('liveGraph([],false)').includes('Collecting'));
 const idleGraph=run('liveGraph([{time:100,x:0,down:0,up:0},{time:105,x:1,down:0,up:0}],false)');
 assert(idleGraph.includes('No traffic'));
 assert.doesNotMatch(idleGraph,/NaN|Infinity/);
 assert(!run('inboundView()').includes('<script>'));
 assert(run('inboundView()').includes('&lt;script&gt;'));
 assert(run('processesView()').includes('Running'));
 assert(run('settingsView()').includes('Lock now'));
 assert(run('inboundView()').includes('New inbound'));
 assert(run('settingsView()').includes('HTTPS panel'));
 assert(run('settingsView()').includes('Connection check'));
 nodes['#probeResult']=element();
 run("act('connection-check')");
 assert.match(nodes['#layer'].innerHTML,/sudo nodal cloudflare-check/);
 await run("act('measure-panel')");
 assert.equal(requests.filter(path=>path==='/api/ping').length,5);
 assert.match(nodes['#probeResult'].innerHTML,/5 of 5.*Median response/s);
 let probes=0;
 ctx.fetch=async()=>{probes++;return challenge('<bad>',200)};
 await run("act('measure-panel')");
 assert.equal(probes,1);
 assert.match(nodes['#probeResult'].textContent,/Cloudflare/);
 assert.doesNotMatch(nodes['#probeResult'].textContent,/bad|html/);
 assert(run('challengePaused'));
 run("act('close')");
 ctx.fetch=async()=>new Response('Forbidden',{status:403});
 await assert.rejects(run("request('ping')"),e=>e.status===403&&!e.challenge);
 ctx.fetch=request;
 await run('refresh(true)');
 assert(!run('challengePaused'));
 assert(run('processesView()').includes('Routing and DNS'));
 assert(run('overview()').includes('5 hours'));
 assert(run('inboundFields({})').includes('Hysteria 2'));
 assert(run('inboundFields({})').includes('XHTTP'));
 assert.deepEqual(Array.from(run('Object.keys(names)')).sort(),['activity','clients','inbounds','overview','routing','settings','xray']);
 assert(run("commands('Clients')").includes('data-action="clients"'));
 assert(!run("liveCatalog('clients')").includes('edit:details:'));
 for(const view of ['overview()','inboundView()']){
  const markup=run(view);
  for(const action of ['edit:quick::','edit:new::','add-client']){
   assert(markup.includes('data-action="'+action+'"'),view+' missing '+action);
  }
  assert(markup.includes('Create your first profile'));
 }
 for(const name of ['address','sni','alpn','host','authority','multiMode','fingerprint']){
  assert(run('inboundFields({})').includes('name="'+name+'"'));
 }
 assert(run('inboundFields({},true)').includes('name="vision" checked'));
 testInboundPorts();
 testSessionResumption();
 run("const beforeNames=inventory;inventory={...inventory,tlsNames:['test.invalid','Alias.Example.org','*.edge.example.org']}");
 for(const quick of [false,true]){
  const markup=run('inboundFields({},'+quick+')');
  assert.match(markup,/name="sni"[^>]*list="sniNames"[^>]*aria-describedby="sniHint"/);
  const choices=markup.match(/<datalist id="sniNames">(.*?)<\/datalist>/)[1];
  assert.deepEqual(Array.from(choices.matchAll(/value="([^"]+)"/g),m=>m[1]),['test.invalid','alias.example.org']);
 }
 const sni=value=>run('sniFeedback('+JSON.stringify(value)+')');
 assert.match(sni('')[1],/test\.invalid.*single DNS label/);
 for(const value of ['test.invalid',' Alias.Example.Org. ','front.edge.example.org'])assert.equal(sni(value)[0],'ok',value);
 for(const value of ['*.edge.example.org','deep.front.edge.example.org','edge.example.org','-bad.edge.example.org',
   '.edge.example.org','front.edge.example.org:443','elsewhere.invalid'])assert.equal(sni(value)[0],'warn',value);
 run('inventory=beforeNames');
 assert.equal(sni('test.invalid')[0],'ok');
 assert.equal(sni('unlisted.invalid')[0],'');
 const payload=values=>run("transportPayload(new URLSearchParams('"+values+"&port=443&host=web.example.org&authority=rpc.example.org&fingerprint=chrome&alpn=h2&vision=on&multiMode=on&address=192.0.2.30'))");
 for(const network of ['ws','xhttp','httpupgrade']){
  const config=payload('protocol=vless&network='+network);
  assert.equal(config.host,'web.example.org');
  assert.equal(config.authority,'');
  assert.equal(config.alpn,'');
  assert.equal(config.vision,false);
  assert.equal(config.multiMode,false);
 }
 const grpc=payload('protocol=vless&network=grpc');
 assert.equal(grpc.authority,'rpc.example.org');
 assert.equal(grpc.multiMode,true);
 assert.equal(grpc.host,'');
 assert.equal(payload('protocol=vmess&network=tcp').alpn,'h2');
 assert.equal(payload('protocol=vless&network=tcp').vision,true);
 assert.equal(payload('protocol=vless&network=kcp').fingerprint,'');
 for(const proto of ['http','mixed']){
  const config=payload('protocol='+proto+'&network=tcp');
  assert.equal(config.address,'');
  assert.equal(config.fingerprint,'');
  assert.equal(config.alpn,'');
 }
 // TLS help must leave the current edit form and user input in place.
 run("const originalInventory=inventory,originalStatus=statusInfo;inventory={...inventory,domain:''};statusInfo={panel:'https://test.invalid:54321'};render()");
 assert(nodes['#screen'].innerHTML.includes('sudo nodal setup'));
 assert(!run('overview()').includes('edit:quick::'));
 run("act('edit:quick::')");
 assert(nodes['#layer'].innerHTML.includes('sudo nodal setup'));
 assert(nodes['#layer'].innerHTML.includes('sudo nodal clients-from-panel'));
 assert.throws(()=>run("accessPayload(new URLSearchParams('enabled=on'),true,inventory.items[0])"));
 const fields=run("accessFields({name:'Device'},true,inventory.items[0])");
 assert.match(fields,/name="enabled"[^>]*disabled/);
 nodes['#clientTLSHelp']={...element(),hidden:true,scrollIntoView(){}};
 nodes['#layer [aria-controls="clientTLSHelp"]']=element();
 run("dialog('New client',field('name','Name','Device')+accessFields({},true,inventory.items[0]))");
 const originalForm=nodes['#layer'].innerHTML;
 run("act('guide:clients')");
 assert(nodes['#clientTLSHelp'].innerHTML.includes('sudo nodal setup'));
 assert.equal(nodes['#layer'].innerHTML,originalForm);
 run("act('guide:clients')");
 assert(nodes['#clientTLSHelp'].hidden);
 delete nodes['#clientTLSHelp'];
 delete nodes['#layer [aria-controls="clientTLSHelp"]'];
 run("act('close');inventory=originalInventory;statusInfo=originalStatus;render()");
 assert.deepEqual(Array.from(run("Object.keys(networksFor('mixed'))")),['tcp']);
 assert.deepEqual(Array.from(run("Object.keys(networksFor('hysteria'))")),['hysteria']);
 assert.equal(run("recordPayload(new URLSearchParams('protocol=hysteria&network=hysteria&port=443&udpIdleTimeout=120'),null,null,false).tlsMin"),'1.3');
 assert.equal(run("sniffPayload(new URLSearchParams('sniff=on&sniffProtocols=quic&sniffExcludedIps=192.0.2.0/24')).sniffExcludedIps[0]"),'192.0.2.0/24');
 assert.throws(()=>run("sniffPayload(new URLSearchParams('sniff=on'))"));
 assert.equal(run("accessPayload(new URLSearchParams('validity=days&startDays=5&expiry=invalid'),true).expiry"),0);
 assert.equal(run("accessPayload(new URLSearchParams('validity=days&startDays=5&expiry=invalid'),true).startDays"),5);
 run("act('host')");
 assert(nodes['#layer'].innerHTML.includes('TCP sockets'));
 run("act('guide:panel')");
 assert(nodes['#layer'].innerHTML.includes('sudo nodal panel DOMAIN'));
 assert(nodes['#layer'].innerHTML.includes('sudo nodal base-path /'));
 assert.equal(run(`(()=>{const previous=statusInfo;statusInfo={panel:'https://test.invalid:8444/PaNel-Path/'};
  try{return nextFreePort(8444)}finally{statusInfo=previous}})()`),8445);
 run("act('close')");
 const rid=run('inventory.items[0].id');
 run("act('edit:row:"+rid+"')");
 assert(nodes['#layer'].innerHTML.includes('Add client'));
 run("act('close')");
 activation='live';
 await run("manage({action:'new-client',id:inventory.items[0].id,revision:inventory.revision,name:'<img>',enabled:true,limit:0,expiry:0,confirmed:true})");
 assert.equal(nodes['#feedback'].textContent,'Applied without restarting Xray.');
 assert.equal(nodes['#feedback'].hidden,false);
 assert(nodes['#layer'].innerHTML.includes('&lt;img&gt;'));
 assert(!run('JSON.stringify(inventory)').includes('secret'));
 const uid=run('inventory.items[0].clients[0].id');
 for(const view of ['overview()','inboundView()',"liveCatalog('clients')"]){
  const markup=run(view);
  assert(markup.includes('edit:profile:'+rid+':'+uid),view+' missing single-client profile');
  assert(markup.includes('&lt;img&gt;'),view+' missing escaped client');
  assert.doesNotMatch(markup,/<img>|<script>|vless:\/\//i);
 }
 assert(run("liveCatalog('clients')").includes('edit:details:'+rid+':'+uid));
 nodes['#clientHistory']=element();
 await run("act('edit:details:"+rid+":"+uid+"')");
 assert.match(nodes['#clientHistory'].innerHTML,/No traffic/);
 assert.match(run("sessionRows({sessions:[{start:100,end:130,up:2048,down:3000,active:true}]})"),/Active.*2 KiB/s);
 assert.match(nodes['#layer'].innerHTML,/Traffic sessions/);
 delete nodes['#clientHistory'];
 assert(nodes['#layer'].innerHTML.includes('Subscription QR'));
 run("act('close')");
 nodes['#copyLink']=element();
 await run("editAction('edit:profile:"+rid+":"+uid+"')");
 assert(nodes['#layer'].innerHTML.includes('vless://'));
 assert(nodes['#layer'].innerHTML.includes('Scan to import'));
 assert(nodes['#layer'].innerHTML.includes('profile-advice'));
 assert.match(run("profileAdvice({compatibility:{level:'limited',note:'<img>',tips:['<script>']}})"),/&lt;img&gt;.*&lt;script&gt;/s);
 run("act('close')");
 assert(!nodes['#layer'].innerHTML.includes('vless://'));
 await run("editAction('edit:profile-json:"+rid+":"+uid+"')");
 assert(nodes['#layer'].innerHTML.includes('nodal-client.json'));
 await run("act('edit:subscription-json:"+rid+":"+uid+"')");
 assert(nodes['#layer'].innerHTML.includes('/xray'));
 await run("act('edit:profile-clash:"+rid+":"+uid+"')");
 assert(nodes['#layer'].innerHTML.includes('nodal-client.yaml'));
 assert(nodes['#layer'].innerHTML.includes('mixed-port:'));
 await run("act('edit:subscription-clash:"+rid+":"+uid+"')");
 assert(nodes['#layer'].innerHTML.includes('/clash'));
 run("act('close')");
 await run("manage({action:'export-inbound',id:inventory.items[0].id,confirmed:true,revision:inventory.revision})");
 assert(nodes['#layer'].innerHTML.includes('nodal-inbound.json'));
 assert(!nodes['#layer'].innerHTML.includes('secret'));
 run("act('close')");
 await run("manage({action:'export-links',confirmed:true,revision:inventory.revision})");
 assert(nodes['#layer'].innerHTML.includes('vless://'));
 await run("act('config')");
 assert(nodes['#layer'].innerHTML.includes('[redacted]'));
 assert(!nodes['#layer'].innerHTML.includes('vless://'));
 await run("act('events')");
 assert(nodes['#layer'].innerHTML.includes('Activity log'));
 assert(nodes['#layer'].innerHTML.includes('new client'));
 run("act('close')");
 const rev=run('inventory.revision');
 await run(`manage({...quickPayload(new URLSearchParams('name=Quick&clientName=Phone&protocol=vless&network=ws&port=8500&tlsMin=1.2&address=192.0.2.30&host=web.example.org&sni=test.invalid&path=/app&fingerprint=chrome')),confirmed:true,revision:inventory.revision})`);
 assert.equal(run('inventory.revision'),rev+1,run('error'));
 assert.equal(run("inventory.items.find(i=>i.name==='Quick').clients.length"),1);
 for(const text of ['Scan to import','Copy link','Xray JSON','Subscription QR','vless://','@192.0.2.30:8500','host=web.example.org','sni=test.invalid','fp=chrome']){
  assert(nodes['#layer'].innerHTML.includes(text),'Missing quick profile field '+text);
 }
 run("act('close')");
 assert(!nodes['#screen'].innerHTML.includes('vless://'));
 assert(!nodes['#layer'].innerHTML.includes('vless://'));
 // A dismissed quick-create form must never reopen to reveal a credential.
 await run(`(async()=>{const save=manage({...quickPayload(new URLSearchParams('name=Dismissed&clientName=Tablet&protocol=vless&network=tcp&port=8501&tlsMin=1.3&vision=on')),confirmed:true,revision:inventory.revision});closeSheet();await save})()`);
 assert.equal(run('inventory.revision'),rev+2);
 assert(!nodes['#layer'].open);
 // Exercise sorting and filtering on three real records without rewriting
 // server order or requesting fresh credentials.
 const ports=()=>Array.from(run("catalogData('inbounds').entries.map(e=>e.row.port)"));
 const unsorted=Array.from(run("inventory.items.map(r=>r.port)"));
 const previousRequests=requests.length;
 run("liveCatalogAct('catalog:sort:port')");
 assert.deepEqual(ports(),[8443,8500,8501]);
 run("liveCatalogAct('catalog:sort:port')");
 assert.deepEqual(ports(),[8501,8500,8443]);
 run("catalogState.text=' pHoNe '");
 assert.deepEqual(ports(),[8500]);
 assert.deepEqual(Array.from(run("catalogData('clients').entries.map(e=>e.client.name)")),['Phone']);
 run("liveCatalogAct('catalog:clear')");
 assert.deepEqual(ports(),unsorted);
 assert.equal(requests.length,previousRequests);
 for(const name of ['Dismissed','Quick']){
  const row=run("inventory.items.find(i=>i.name==='"+name+"')");
  activation='restart';
  await run(`manage({action:'delete-client',id:'${row.id}',client:'${row.clients[0].id}',confirmed:true,revision:inventory.revision})`);
  assert.equal(nodes['#feedback'].textContent,'Xray restarted to apply changes.');
  run("act('close')");
  await run(`manage({action:'delete-inbound',id:'${row.id}',confirmed:true,revision:inventory.revision})`);
 }
 assert.equal(run('inventory.items.length'),1);
 const before=requests.length;
 run(`stageRoutes({
  dns:['1.1.1.1'],hosts:parseHosts('example.org 192.0.2.1'),
  outbounds:[routeRecord('outbounds',new URLSearchParams('protocol=freedom&tag=secondary&strategy=UseIPv4'))],
  balancers:[routeRecord('balancers',new URLSearchParams('tag=pool&selector=internet&selector=secondary&strategy=random'))],
  rules:[
   routeRecord('rules',new URLSearchParams('target=outboundTag:deny&domain=domain:example.com')),
   routeRecord('rules',new URLSearchParams('target=balancerTag:pool&network=tcp&port=443'))
  ]
 },inventory.revision);routeAction('route:up:1')`);
 assert.equal(requests.length,before);
 assert.equal(run('routes().rules[0].balancerTag'),'pool');
 assert.equal(run('page'),'routing');
 assert(run('routingView()').includes('Unapplied changes'));
 assert(!run('processesView()').includes('route:raw'));
 assert(run("commands('Routing')").includes('data-action="routing"'));
 for(const tab of ['overview','rules','outbounds','dns','health','diagnostics']){
  run("routeTab='"+tab+"'");
  const markup=run('routingView()');
  assert.match(markup,new RegExp('route:tab:'+tab+'" aria-current="page"'));
  assert.doesNotMatch(markup,/<script>/);
 }
 await testWarp();
 const newRule=query=>run("routeRecord('rules',new URLSearchParams('target=outboundTag:deny&"+query+"'))");
 assert.equal(newRule('domain=Example.org').domain[0],'domain:example.org');
 assert.equal(newRule('domain=Example.org&match=full').domain[0],'full:example.org');
 assert.equal(newRule('domain=domain:example.org&match=full').domain[0],'domain:example.org');
 assert.equal(newRule('domain=geosite:TEST').domain[0],'geosite:TEST');
 assert.equal(newRule('clients='+uid).clients[0],uid);
 const legacy=run("routeRecord('rules',new URLSearchParams('target=outboundTag:deny&domain=example.org'),{enabled:false,domain:['example.org']})");
 assert.equal(legacy.domain[0],'example.org');
 assert.equal(legacy.enabled,false);
 assert.throws(()=>run("routeRecord('balancers',new URLSearchParams('tag=test&selector=internet&fallbackTag=internet'))"));
 const sticky=run("routeRecord('balancers',new URLSearchParams('tag=test&selector=internet&strategy=sticky'))");
 assert.equal(sticky.cooldown,120);
 assert.equal(sticky.marginMs,25);
 assert.equal(run('routes().autoBenchmark'),false);
 assert.throws(()=>run("validateRouteShape({...routes(),autoBenchmark:'false'})"));
 for(const value of ['marginMs:1001','cooldown:3601','marginMs:2.5','cooldown:-1']){
  assert.throws(()=>run("validateRouteShape({...routes(),balancers:[{tag:'pool',selector:['internet'],strategy:'sticky',"+value+"}]})"));
 }
 assert.match(run("healthTrend([30,null,20])"),/30 ms, Failed, 20 ms/);
 assert.match(run("healthRow({tag:'<img>',history:[{at:10,alive:false,latencyMs:null}],alive:false})"),/&lt;img&gt;.*Failed.*1 \/ 1/s);
 assert.doesNotMatch(run("healthTrend([null,null])"),/undefined|NaN/);
 run("routeAction('route:toggle:0')");
 assert.equal(run('routes().rules[0].enabled'),false);
 run("routeAction('route:toggle:0')");
 assert.equal(run('routes().rules[0].enabled'),true);
 run("const presets=JSON.parse(JSON.stringify(routes()));presets.dnsRules=[{domains:['domain:example.org'],server:'9.9.9.9'}];applyPreset(presets,'privacy')");
 assert.equal(run('presets.ipStrategy'),'ForceIP');
 assert.equal(run('presets.dnsFallback'),false);
 assert.equal(run('presets.balancers[0].fallbackTag'),'deny');
 assert.equal(run('presets.dns[0]'),'https://1.1.1.1/dns-query');
 assert.equal(run('presets.dnsRules[0].server'),'https://9.9.9.9/dns-query');
 assert.equal(run('presets.hosts["example.org"]'),'192.0.2.1');
 assert.equal(run('presets.rules[0].balancerTag'),'pool');
 run("applyPreset(presets,'latency')");
 assert.equal(run('presets.balancers[0].strategy'),'leastPing');
 assert.equal(run('presets.probeInterval'),15);
 run("applyPreset(presets,'balanced')");
 assert.equal(run('presets.balancers[0].strategy'),'roundRobin');
 assert.equal(run('presets.probeInterval'),60);
 assert.throws(()=>run("validateRouteShape({...routes(),split:{ip:42}})"));
 assert.throws(()=>run("validateRouteShape({...routes(),dnsRules:[null]})"));
 assert.throws(()=>run("validateRouteShape({...routes(),rules:[{clients:42}]})"));
 run("routeTab='overview'");
 await run("loadRouting()");
 assert(run("routeStatus.outbounds.some(r=>r.tag==='internet')"));
 assert.doesNotMatch(run('routeReadings()'),/undefined|NaN/);
 assert.match(run("routeReadings()"),/Download.*Upload.*Failures/s);
 assert.throws(()=>run("parseHosts('malformed')"));
 assert.throws(()=>run("validateRouteShape({})"));
 await run("manage({action:'routing',routing:routes(),revision:routingDraft.revision,confirmed:true})");
 assert.equal(run('routingDraft'),null);
 assert.equal(run('inventory.routing.hosts["example.org"]'),'192.0.2.1');
 assert.equal(run('inventory.routing.rules[0].balancerTag'),'pool');
 await run("routeAction('route:tab:health')");
 assert.equal(run("healthData.checkedAt"),0);
 assert(run("healthData.quality.sampled>0"));
 run(`(()=>{
  const original=inventory.routing;
  const prior=healthData;
  try{
   inventory.routing={...original,adaptiveDns:true,dnsFallback:true,dns:['1.1.1.1','9.9.9.9']};
   const current=[...inventory.routing.dns],order=[...current].reverse();
   healthData={...prior,adaptiveDns:{current,order,reason:'Good'}};
   if(!healthReadings().includes('Use suggested order'))throw Error('No ranking action');
   routeAction('route:rank');
   if(routes().dns[0]!==order[0]||inventory.routing.dns[0]!==current[0])throw Error('Unsafe DNS staging');
   if(canRank(routes(),healthData.adaptiveDns))throw Error('Stale rank');
   if(canRank({...routes(),dns:current,dnsFallback:false},healthData.adaptiveDns))throw Error('Fallback disabled');
  }finally{inventory.routing=original;healthData=prior;routingDraft=null;routeTab='health'}
 })()`);
 // The browser exercises this button when present. Avoid a second request
 // within the service's five-second cooldown on fast CI runners.
 if(process.env.NODAL_CHROME!=='1'){
  await run("routeAction('route:check')");
  assert.match(run("healthReadings()"),/IPv4.*TCP 12 ms.*TLS 8 ms.*IPv6.*25 ms/s);
  assert.equal(run("healthData.dns.length"),1);
  assert(run("healthData.outbounds.every(o=>o.alive===null)"));
  const report=await run("request('report')");
  assert.equal(report.paths.length,2);
  assert(!JSON.stringify(report).includes('1.1.1.1'));
 }
 assert.doesNotMatch(run("healthReadings()"),/undefined|NaN|<script>/);
 await run("manage({action:'pause',confirmed:true,revision:inventory.revision})");
 assert(run('processesView()').includes('Start Xray'));
 assert(!run('overview()').includes('edit:quick::'));
 assert(run('overview()').includes('edit:resume::'));
 await run("manage({action:'resume',confirmed:true,revision:inventory.revision})");
 assert(run('processesView()').includes('Stop Xray'));
 nodes['#record']=element();
 const deadline=run('deadline');
 assert.equal(run('panelPreferences().sessionMinutes'),15);
 run("act('edit:session')");
 assert(nodes['#layer'].innerHTML.includes('min="5" max="60"'));
 run("act('edit:feeds')");
 assert(nodes['#layer'].innerHTML.includes('invalidates existing subscription URLs'));
 assert(nodes['#layer'].innerHTML.includes('min="1" max="168"'));
 assert(nodes['#layer'].innerHTML.includes('name="subEncode" checked'));
 run("act('close')");
 for(const path of ['api','API','two/parts','']){
  assert.throws(()=>run("preferencePayload('feeds',new URLSearchParams('subPath="+path+"'),panelPreferences())"));
 }
 await run("manage({...preferencePayload('feeds',new URLSearchParams('subTitle=%3Cfeed%3E&subPath=new-feed&subUpdateHours=6'),panelPreferences()),revision:inventory.revision,confirmed:true})");
 assert.equal(run('inventory.prefs.subEncode'),false);
 assert.equal(run('inventory.prefs.subUpdateHours'),6);
 assert.equal(run('inventory.prefs.subPath'),'new-feed');
 assert(run('settingsView()').includes('&lt;feed&gt;'));
 assert(!run('settingsView()').includes('<feed>'));
 await run("manage({...preferencePayload('session',new URLSearchParams('sessionMinutes=30'),panelPreferences()),revision:inventory.revision,confirmed:true})");
 assert.equal(run('inventory.prefs.sessionMinutes'),30);
 assert.equal(run('deadline'),deadline);
 assert.equal(run('inventory.prefs.subEncode'),false);
 assert.equal(run("preferencePayload('core',new URLSearchParams('level=info'),panelPreferences()).subPath"),'new-feed');
 assert.equal(run("preferencePayload('prefs',new URLSearchParams('pageSize=10'),panelPreferences()).subEncode"),false);
 assert.equal(run("preferencePayload('feeds',new URLSearchParams('subEncode=on'),panelPreferences()).subEncode"),true);
 run("act('theme-dark');act('theme-light');act('theme-oled')");
 assert.equal(document.documentElement.dataset.theme,'oled');
 run("act('cpu')");
 assert(nodes['#layer'].innerHTML.includes('CPU history'));
 await run("act('activity')");
 assert(!nodes['#layer'].open);
 assert(nodes['#screen'].innerHTML.includes('id="downloadEvents"'));
 assert(nodes['#screen'].innerHTML.includes('new client'));
 assert.match(run("changeHistory()"),/Configuration changes.*Roll back/s);
 assert.doesNotMatch(run("changeHistory()"),/<img>|<script>|vless:\/\//);
 const target=run("changeLog.changes[0].revision");
 assert.equal(run("changeLog.changes[0].action"),'prefs');
 run("act('rollback:"+target+"')");
 assert.match(nodes['#layer'].innerHTML,/before revision.*name="confirmed" required/s);
 run("act('close')");
 await run("manage({action:'rollback',target:"+target+",revision:changeLog.revision,confirmed:true})");
 assert.equal(run("changeLog.changes[0].action"),'rollback');
 assert.equal(run("inventory.prefs.sessionMinutes"),15);
 assert(!nodes['#screen'].innerHTML.includes('vless://'));
 run("activityResult='failed'");
 assert(run("selectedActivity().some(e=>e.action==='unlock'&&!e.ok)"));
 assert(run("selectedActivity().every(e=>!e.ok)"));
 run("activityResult='ok';activityLimit=10");
 assert.equal(run("selectedActivity().length"),10);
 assert(run("selectedActivity().every(e=>e.ok)"));
 run("stageRoutes(routes(),inventory.revision);catalogState.text='private client name'");
 const pendingActivity=run('loadActivity()');
 run("act('lock')");
 await pendingActivity;
 assert(nodes['#consoleApp'].hidden);
 assert.equal(nodes['#screen'].innerHTML,'');
 assert.equal(run('token'),'');
 assert.equal(run('host'),null);
 assert.equal(run('routingDraft'),null);
 assert.equal(run('routeStatus'),null);
 assert.equal(run('healthData'),null);
 assert.equal(run('changeLog'),null);
 assert.equal(run('routeTab'),'overview');
 assert.equal(run('catalogState.text'),'');
 assert.equal(run('activity'),null);
 assert.equal(run('JSON.stringify(statusInfo)'),'{}');
 assert.equal(nodes['#layer'].innerHTML,'');
 assert(requests.includes('/api/lock'));
 console.log('PASS: authenticated client, server metrics, seven navigation destinations, TLS setup, quick profiles, transport fields, clients, exports, QR, health, sticky routing, redaction, activity, rollback, client history, lifecycle, escaping, themes and lock');
}
test().catch(e=>{console.error(e);process.exit(1)});
