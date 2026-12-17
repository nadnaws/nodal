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
const ctx=vm.createContext({document,window,localStorage:{getItem(){},setItem(){}},console,fetch:request,AbortController,setTimeout,clearTimeout,setInterval,clearInterval});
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
 run("act('theme-dark');act('theme-light');act('theme-oled')");
 assert.equal(document.documentElement.dataset.theme,'oled');
 run("act('cpu')");
 assert(nodes['#layer'].innerHTML.includes('CPU history'));
 run("act('lock')");
 assert(nodes['#consoleApp'].hidden);
 assert.equal(nodes['#screen'].innerHTML,'');
 assert.equal(run('token'),'');
 assert.equal(run('host'),null);
 assert(requests.includes('/api/lock'));
 console.log('PASS: client with local HTTP server, real session, 4 pages, client creation, QR, charts, escaping, themes, lock');
}
test().catch(e=>{console.error(e);process.exit(1)});
