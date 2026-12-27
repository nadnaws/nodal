// Run against an ephemeral local fixture service only, using a small DOM double.
const vm=require('node:vm'),assert=require('node:assert/strict');
const base=process.argv[2], key=process.argv[3];
const nodes={};
function element(){
 return {value:'',style:{setProperty(){}},classList:{add(){},remove(){},toggle(){}},dataset:{},setAttribute(){},focus(){},select(){},contains(){return false},querySelectorAll(){return[]},showModal(){this.open=true},close(){this.open=false}};
}
const document={documentElement:element(),body:element(),querySelector:s=>nodes[s]||null,querySelectorAll:()=>[],addEventListener(){}};
const window={matchMedia:()=>({matches:true}),scrollTo(){},addEventListener(){}};
let requests=[];
async function request(path,options){
 requests.push(path);
 return fetch(base+path,options);
}
const ctx=vm.createContext({document,window,localStorage:{getItem(){},setItem(){}},console,fetch:request,URLSearchParams,AbortController,setTimeout,clearTimeout,setInterval,clearInterval});
const run=s=>vm.runInContext(s,ctx);
async function test(){
 const html=await (await fetch(base+'/')).text();
 for(const [,id] of html.matchAll(/ id="([^"]+)"/g))nodes['#'+id]=element();
 const script=await (await fetch(base+'/app.js')).text();
 run(script);
 assert(nodes['#consoleApp'].hidden);
 assert.equal(requests.length,0);
 const submit=async value=>{nodes['#authSecret'].value=value;await nodes['#authForm'].onsubmit({preventDefault(){}})};
 await submit('293000');
 assert.equal(nodes['#authError'].textContent,'Incorrect PIN. Try again.');
 assert(nodes['#consoleApp'].hidden);
 await submit(key);
 assert(!nodes['#consoleApp'].hidden);
 await run('refresh(true)');
 assert(run('overview()').includes('Network activity'));
 assert(run('overview()').includes('2 logical CPUs'));
 assert(run('overview()').includes('Xray process'));
 assert(run('overview()').includes('class="line download-line"'));
 assert(!run('overview()').includes('NaN'));
 assert(!run('inboundView()').includes('<script>'));
 assert(run('inboundView()').includes('&lt;script&gt;'));
 assert(run('processesView()').includes('Running'));
 assert(run('settingsView()').includes('Lock now'));
 assert(run('inboundView()').includes('New inbound'));
 assert(run('settingsView()').includes('HTTPS panel'));
 assert(run('processesView()').includes('Routing and DNS'));
 assert(run('overview()').includes('5 hours'));
 assert(run('inboundFields({})').includes('Hysteria 2'));
 assert(run('inboundFields({})').includes('XHTTP'));
 assert.deepEqual(Array.from(run("Object.keys(networksFor('mixed'))")),['tcp']);
 assert.deepEqual(Array.from(run("Object.keys(networksFor('hysteria'))")),['hysteria']);
 assert.equal(run("recordPayload(new URLSearchParams('protocol=hysteria&network=hysteria&udpIdleTimeout=120'),null,null,false).tlsMin"),'1.3');
 assert.equal(run("sniffPayload(new URLSearchParams('sniff=on&sniffProtocols=quic&sniffExcludedIps=192.0.2.0/24')).sniffExcludedIps[0]"),'192.0.2.0/24');
 assert.throws(()=>run("sniffPayload(new URLSearchParams('sniff=on'))"));
 assert.equal(run("accessPayload(new URLSearchParams('validity=days&startDays=5&expiry=invalid'),true).expiry"),0);
 assert.equal(run("accessPayload(new URLSearchParams('validity=days&startDays=5&expiry=invalid'),true).startDays"),5);
 run("act('host')");
 assert(nodes['#layer'].innerHTML.includes('TCP sockets'));
 run("act('guide:panel')");
 assert(nodes['#layer'].innerHTML.includes('sudo nodal panel DOMAIN'));
 run("act('close')");
 const rid=run('inventory.items[0].id');
 run("act('edit:row:"+rid+"')");
 assert(nodes['#layer'].innerHTML.includes('Add client'));
 run("act('close')");
 await run("manage({action:'new-client',id:inventory.items[0].id,revision:inventory.revision,name:'<img>',enabled:true,limit:0,expiry:0,confirmed:true})");
 assert(nodes['#layer'].innerHTML.includes('&lt;img&gt;'));
 assert(!run('JSON.stringify(inventory)').includes('secret'));
 const uid=run('inventory.items[0].clients[0].id');
 run("act('edit:details:"+rid+":"+uid+"')");
 assert(nodes['#layer'].innerHTML.includes('Subscription QR'));
 run("act('close')");
 nodes['#copyLink']=element();
 await run("editAction('edit:profile:"+rid+":"+uid+"')");
 assert(nodes['#layer'].innerHTML.includes('vless://'));
 assert(nodes['#layer'].innerHTML.includes('Scan to import'));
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
 assert(run('processesView()').includes('Unapplied changes'));
 assert.throws(()=>run("parseHosts('malformed')"));
 assert.throws(()=>run("validateRouteShape({})"));
 await run("manage({action:'routing',routing:routes(),revision:routingDraft.revision,confirmed:true})");
 assert.equal(run('routingDraft'),null);
 assert.equal(run('inventory.routing.hosts["example.org"]'),'192.0.2.1');
 assert.equal(run('inventory.routing.rules[0].balancerTag'),'pool');
 await run("manage({action:'pause',confirmed:true,revision:inventory.revision})");
 assert(run('processesView()').includes('Start Xray'));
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
 run("stageRoutes(routes(),inventory.revision)");
 run("act('lock')");
 assert(nodes['#consoleApp'].hidden);
 assert.equal(nodes['#screen'].innerHTML,'');
 assert.equal(run('token'),'');
 assert.equal(run('host'),null);
 assert.equal(run('routingDraft'),null);
 assert.equal(run('JSON.stringify(statusInfo)'),'{}');
 assert.equal(nodes['#layer'].innerHTML,'');
 assert(requests.includes('/api/lock'));
 console.log('PASS: authenticated client, server metrics, 4 pages, exports, QR, routes, redaction, activity, lifecycle, escaping, themes and lock');
}
test().catch(e=>{console.error(e);process.exit(1)});
