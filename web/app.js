'use strict';
const $=(sel,base=document)=>base.querySelector(sel), $$=(sel,base=document)=>Array.from(base.querySelectorAll(sel));
const iconPaths={"nodal":"<path d=\"M4 18V8m0 5c0-6 10-6 10 0v5M17 18h4\"/>","overview":"<rect x=\"3\" y=\"3\" width=\"7\" height=\"8\" rx=\"1.5\"/><rect x=\"14\" y=\"3\" width=\"7\" height=\"5\" rx=\"1.5\"/><rect x=\"3\" y=\"15\" width=\"7\" height=\"6\" rx=\"1.5\"/><rect x=\"14\" y=\"12\" width=\"7\" height=\"9\" rx=\"1.5\"/>","inbounds":"<path d=\"M4 12h10m-4-4 4 4-4 4\"/><rect x=\"15\" y=\"4\" width=\"6\" height=\"16\" rx=\"2\"/>","settings":"<circle cx=\"12\" cy=\"12\" r=\"3\"/><path d=\"m12 2 1.2 3.1 3 .8 2.5-2 2 3.5-2.6 2 .2 3.2 2.6 2-2 3.5-3.1-1.2-2.5 1.8L12 22l-2-2.6-3-.9-2.6 1.3-2-3.5 2.4-2 .1-3.2-2.5-2 2-3.5 2.7 1.2 2.4-1.7L12 2Z\"/>","xray":"<path d=\"M5 6h14M5 12h14M5 18h14\"/><circle cx=\"9\" cy=\"6\" r=\"2\" fill=\"var(--sidebar)\"/><circle cx=\"15\" cy=\"12\" r=\"2\" fill=\"var(--sidebar)\"/><circle cx=\"9\" cy=\"18\" r=\"2\" fill=\"var(--sidebar)\"/>","logs":"<rect x=\"5\" y=\"3\" width=\"14\" height=\"18\" rx=\"2\"/><path d=\"M9 8h6m-6 4h6m-6 4h4\"/>","backup":"<path d=\"M5 7h14v12H5zM4 7V4h16v3M10 11h4\"/><path d=\"M12 11v4m-2-2 2 2 2-2\"/>","version":"<path d=\"M4 12a8 8 0 1 1 2.8 6.1M4 12V6m0 6h6\"/>","server":"<rect x=\"4\" y=\"4\" width=\"16\" height=\"7\" rx=\"2\"/><rect x=\"4\" y=\"13\" width=\"16\" height=\"7\" rx=\"2\"/><path d=\"M8 7.5h.1m-.1 9h.1m4-9h4m-4 9h4\"/>","sun":"<circle cx=\"12\" cy=\"12\" r=\"4\"/><path d=\"M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M19 5l-1.5 1.5m-11 11L5 19\"/>","moon":"<path d=\"M21 13.7A8.8 8.8 0 0 1 10.3 3 9 9 0 1 0 21 13.7Z\"/>","cpu":"<rect x=\"6\" y=\"6\" width=\"12\" height=\"12\" rx=\"2\"/><path d=\"M9 2v4m6-4v4M9 18v4m6-4v4M2 9h4m-4 6h4m12-6h4m-4 6h4\"/>","memory":"<rect x=\"3\" y=\"7\" width=\"18\" height=\"10\" rx=\"2\"/><path d=\"M7 10v4m5-4v4m5-4v4M7 17v3m5-3v3m5-3v3\"/>","disk":"<rect x=\"4\" y=\"4\" width=\"16\" height=\"16\" rx=\"3\"/><circle cx=\"12\" cy=\"12\" r=\"4\"/><path d=\"m12 12 4-4\"/>","swap":"<path d=\"M5 8h14l-3-3m3 3-3 3M19 16H5l3 3m-3-3 3-3\"/>","config":"<path d=\"m9 5-5 7 5 7m6-14 5 7-5 7M14 4l-4 16\"/>","history":"<path d=\"M4 12a8 8 0 1 1 2.8 6.1M4 12V6m0 6h6M12 8v5l3 2\"/>","refresh":"<path d=\"M20 11a8 8 0 1 0-2.1 6M20 11V5m0 6h-6\"/>","plus":"<path d=\"M12 5v14M5 12h14\"/>","menu":"<path d=\"M4 6h16M4 12h16M4 18h16\"/>","more":"<circle cx=\"5\" cy=\"12\" r=\"1\"/><circle cx=\"12\" cy=\"12\" r=\"1\"/><circle cx=\"19\" cy=\"12\" r=\"1\"/>","chevron":"<path d=\"m9 18 6-6-6-6\"/>"};
Object.assign(iconPaths,{lock:iconPaths.lock||'<rect x="5" y="10" width="14" height="11" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',save:'<path d="M5 4h12l3 3v13H4V4z"/><path d="M8 4v6h8V4M8 20v-6h8v6"/>',stop:'<rect x="6" y="6" width="12" height="12" rx="2"/>',up:'<path d="m6 11 6-6 6 6M12 5v15"/>'});
const icon=(name)=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(iconPaths[name]||'')+'</svg>';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const btn=(label,action,cls='')=>`<button class="btn ${cls}" data-action="${action}">${label}</button>`;
function pageHead(title,description,action=''){return `<div class="page-head"><div><h1>${title}</h1><p>${description}</p></div><div class="actions">${action}</div></div>`}
function stat(label,val){return `<div class="stat-row"><span>${label}</span><strong>${val}</strong></div>`}

function chartTime(i,n,duration){const seconds=Math.round(duration*60*(n-1-i)/(n-1));if(!seconds)return 'Latest';if(seconds<60)return seconds+'s ago';const min=Math.round(seconds/60);if(min>=1440)return `${Math.floor(min/1440)}d ${Math.floor(min%1440/60)}h ago`;if(min>=60)return `${Math.floor(min/60)}h ${min%60}m ago`;return `${min}m ago`}
function chart(kind='network'){const d=chartData(kind),n=d.first.length,index=n-1,x=i=>i/(n-1)*600,y=v=>180-v/d.scale*180,curve=arr=>arr.reduce((path,v,i)=>{if(i===0)return `M0,${y(v).toFixed(2)}`;const mid=((x(i-1)+x(i))/2).toFixed(2);return path+` C${mid},${y(arr[i-1]).toFixed(2)} ${mid},${y(v).toFixed(2)} ${x(i).toFixed(2)},${y(v).toFixed(2)}`},''),area=arr=>`${curve(arr)} L600,180 L0,180 Z`;let guide=100,firstY=100-d.first[index]/d.scale*100,secondY=d.second?100-d.second[index]/d.scale*100:0;const series=(name,val,color,cls)=>`<div class="traffic-number" style="--series-color:var(${color})"><small><i></i>${name}</small><strong><b class="${cls}" style="font-weight:inherit">${val.toFixed(1)}</b> <span>${d.unit}</span></strong></div>`;return `<figure class="traffic-figure" data-chart="${kind}" data-index="${index}"><div class="traffic-readout">${series(kind==='cpu'?'CPU load':'Download',d.first[index],'--accent','readout-first')}${d.second?series('Upload',d.second[index],'--accent2','readout-second'):''}<span class="traffic-time">Latest</span></div><div class="line-chart"><div class="line-chart-labels">${[d.scale,d.scale*.75,d.scale*.5,d.scale*.25,0].map(v=>`<span>${v}${kind==='cpu'?'%':''}</span>`).join('')}</div><div class="line-chart-plot" tabindex="0" role="group" aria-label="${kind==='cpu'?'CPU history':'Network traffic history'}; use left and right arrows to inspect readings"><svg viewBox="0 0 600 180" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="${kind}-download" x1="0" y1="0" x2="0" y2="1"><stop stop-color="var(--accent)" stop-opacity=".36"/><stop offset="1" stop-color="var(--accent)" stop-opacity=".015"/></linearGradient><linearGradient id="${kind}-upload" x1="0" y1="0" x2="0" y2="1"><stop stop-color="var(--accent2)" stop-opacity=".21"/><stop offset="1" stop-color="var(--accent2)" stop-opacity=".01"/></linearGradient></defs><path d="${area(d.first)}" fill="url(#${kind}-download)"/>${d.second?`<path d="${area(d.second)}" fill="url(#${kind}-upload)"/><path class="line upload-line" d="${curve(d.second)}"/>`:''}<path class="line download-line" d="${curve(d.first)}"/></svg><i class="chart-guide" style="left:${guide}%"></i><i class="chart-point first-point" style="--series-color:var(--accent);left:${guide}%;top:${firstY}%"></i>${d.second?`<i class="chart-point second-point" style="--series-color:var(--accent2);left:${guide}%;top:${secondY}%"></i>`:''}</div></div><div class="line-chart-times">${[0,1,2,3,4].map(i=>chartTime(i,5,d.duration).replace(' ago','')).map(x=>`<span>${x}</span>`).join('')}</div></figure>`}
function initCharts(base=document){$$('[data-chart]',base).forEach(figure=>{const d=chartData(figure.dataset.chart),n=d.first.length,plot=$('.line-chart-plot',figure);const show=i=>{i=Math.max(0,Math.min(n-1,i));figure.dataset.index=i;const x=i/(n-1)*100;$('.readout-first',figure).textContent=d.first[i].toFixed(1);$('.traffic-time',figure).textContent=chartTime(i,n,d.duration)+'';$('.chart-guide',figure).style.left=x+'%';const first=$('.first-point',figure);first.style.left=x+'%';first.style.top=100-d.first[i]/d.scale*100+'%';if(d.second){$('.readout-second',figure).textContent=d.second[i].toFixed(1);const second=$('.second-point',figure);second.style.left=x+'%';second.style.top=100-d.second[i]/d.scale*100+'%'}plot.setAttribute('aria-label',`${chartTime(i,n,d.duration)}: ${d.first[i]} ${d.unit}${d.second?', upload '+d.second[i]+' '+d.unit:''}. Use left and right arrows to inspect readings.`)};const move=e=>{const r=plot.getBoundingClientRect();if(r.width)show(Math.round((e.clientX-r.left)/r.width*(n-1)))};plot.onpointermove=move;plot.onpointerdown=move;plot.onpointerleave=()=>show(n-1);plot.onkeydown=e=>{if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){e.preventDefault();show(e.key==='Home'?0:e.key==='End'?n-1:Number(figure.dataset.index)+(e.key==='ArrowLeft'?-1:1))}}})}

function vital(name,glyph,value,detail,pct,caption){
 return `<div class="vital"><span class="vital-icon">${icon(glyph)}</span><div class="vital-text">
  <div class="vital-label"><span>${name}</span><strong>${value}</strong></div>
  <div class="vital-track" role="meter" aria-label="${name}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}" aria-valuetext="${pct}% utilization"><i style="--used:${pct}%"></i></div>
  <div class="vital-detail"><span>${detail}</span><span>${caption}</span></div></div></div>`
}

function nodePicture(){return `<svg class="node-picture" aria-hidden="true" viewBox="0 0 160 126" fill="none">
 <defs>
  <linearGradient id="metal" x1=".06" y1="0" x2=".85" y2="1"><stop stop-color="#fff"/><stop offset=".37" stop-color="#dfe1e7"/><stop offset=".86" stop-color="#b5bac3"/><stop offset="1" stop-color="#cdd1d8"/></linearGradient>
  <linearGradient id="edge"><stop stop-color="#7c818a"/><stop offset=".025" stop-color="#dce0e6"/><stop offset=".08" stop-color="#9399a4"/><stop offset=".31" stop-color="#afb4bc"/><stop offset=".57" stop-color="#d8dbe2"/><stop offset=".625" stop-color="#f2f4f9"/><stop offset=".67" stop-color="#9ba1aa"/><stop offset=".76" stop-color="#606874"/><stop offset=".97" stop-color="#9196a0"/><stop offset="1" stop-color="#575d65"/></linearGradient>
  <radialGradient id="shade"><stop stop-opacity=".68"/><stop offset="1" stop-opacity="0"/></radialGradient>
  <g id="rack">
   <path d="M9 29v16q0 6 10 8l68 14q11 2 19-2l40-19q6-3 6-8V22Z" fill="url(#edge)"/>
   <path d="M14 24 55 5q6-3 15-2l73 13q16 3 4 10l-42 20q-7 4-19 2L17 34Q2 31 14 24Z" fill="url(#metal)" stroke="#fafaff" stroke-opacity=".75" stroke-width="1.1"/>
   <path d="M22 43l13 2.6m5 1 6 1.2" stroke="#2b3039" stroke-width="3.5" stroke-linecap="round"/>
   <circle cx="85" cy="56" r="2.2" fill="#41464d"/><circle cx="85" cy="56" r="1.45" fill="#79ffb9"/>
   <path d="m112 53 31-15" stroke="#2d333d" stroke-width="6" stroke-dasharray="1.5 2.7"/>
  </g>
 </defs>
 <ellipse cx="79" cy="101" rx="79" ry="24" fill="url(#shade)"/>
 <use href="#rack" y="47"/><use href="#rack" y="24"/><use href="#rack" y="1"/>
 <path d="m64 26 12-6m-9 4.4c15-7 27-2 18 2l-8 4m7 1 7 1.4" stroke="#646974" stroke-width="3.8" stroke-linecap="round"/>
</svg>`}
iconPaths.eye='<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12Z"/><circle cx="12" cy="12" r="2.8"/>';
iconPaths.eyeoff='<path d="M3 3l18 18M10 6.2A13 13 0 0 1 12 6c6.5 0 10 6 10 6a15 15 0 0 1-2.4 2.9M16.7 17A11 11 0 0 1 12 18c-6.5 0-10-6-10-6a15 15 0 0 1 3.1-3.6"/>';
function setTheme(theme,remember=true){if(theme==='ultra')theme='dark';if(!['light','dark','oled'].includes(theme)||!document.documentElement)return false;document.documentElement.dataset.theme=theme;$$('[data-action="theme"]').forEach(control=>control.innerHTML=icon(theme==='light'?'sun':theme==='oled'?'oled':'moon'));if(remember){try{localStorage.setItem('nodal.monitor.theme',theme)}catch{}}return true}
function restoreAppearance(){try{setTheme(localStorage.getItem('nodal.monitor.theme')||'dark',false)}catch{}}

let consoleLocked=true,secretRevealed=false;
function resetAuthError(){
 const error=$('#authError');if(error)error.textContent='';
 $('#authSecret')?.setAttribute('aria-invalid','false')
}
function setSecretReveal(show){secretRevealed=show;const input=$('#authSecret'),button=$('#authReveal');if(!input||!button)return;input.type=show?'text':'password';button.setAttribute('aria-pressed',String(show));button.setAttribute('aria-label',show?'Hide PIN':'Show PIN');button.innerHTML=icon(show?'eyeoff':'eye')}
function resetPIN(focus=false){
 const input=$('#authSecret');if(!input)return;
 input.value='';setSecretReveal(false);resetAuthError();
 if(focus)input.focus()
}
function applyGate(){const gate=$('#authGate'),app=$('#consoleApp');if(gate)gate.hidden=!consoleLocked;if(app)app.hidden=consoleLocked;return consoleLocked}
function reducedMotion(){return Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches)}
function finishOpening(){const intro=$('#openingIntro');if(intro)intro.hidden=true}
function initOpening(){const intro=$('#openingIntro');if(!intro)return;if(reducedMotion()){finishOpening();return}setTimeout(finishOpening,1170)}
const pinchTime=880, waveTime=1480;
let unlockSweepRun=0,unlockSweepActive=false,stopCosmos=null;
function unlockOrigin(){
 const r=$('#authSubmit')?.getBoundingClientRect?.();
 return r?{x:r.left+r.width/2,y:r.top+r.height/2,box:$('.auth-workspace')?.getBoundingClientRect?.()}:null
}
// Red/green encode the sampling offset. Strongest near the button, neutral at the edges.
function makePinchLens(box,cx,cy){
 const field=$('#pinchField'),bend=$('#pinchBend'),workspace=$('.auth-workspace');
 if(!box||!field||!bend||!workspace||!document.createElement)return;
 const map=document.createElement('canvas'),mw=map.width=144,mh=map.height=192;
 const ctx=map.getContext('2d');if(!ctx)return;
 const pixels=ctx.createImageData(mw,mh),data=pixels.data;
 const width=box.width+144,height=box.height+144,radius=Math.min(184,box.width*.46);
 for(let j=0,k=0;j<mh;j++)for(let i=0;i<mw;i++,k+=4){
   const dx=((i+.5)*width/mw-72-cx)/radius,dy=((j+.5)*height/mh-72-cy)/radius;
   const power=286*Math.exp(-1.2*(dx*dx+dy*dy));
   data[k]=127.5+dx*power;data[k+1]=127.5+dy*power;data[k+3]=255;
 }
 ctx.putImageData(pixels,0,0);
 field.setAttribute('width',width);field.setAttribute('height',height);
 field.setAttribute('href',map.toDataURL());
 workspace.style.filter='url(#pinchLens)';
 return strength=>{
   if(strength===null){workspace.style.filter='';bend.setAttribute('scale','0');return}
   bend.setAttribute('scale',strength.toFixed(2))
 }
}
function startCosmos(run,w,h,x,y,reach,box){
 const canvas=$('#unlockStars'),ctx=canvas?.getContext?.('2d');
 if(!ctx||!window.requestAnimationFrame)return;
 const light=document.documentElement.dataset.theme==='light';
 const palette=light?['#34399f','#4b5bd1','#175eac','#7855c5']:['#fff','#f3faff','#a5ddff','#c5adff'];
 const ratio=Math.min(window.devicePixelRatio||1,2,Math.sqrt(4200000/(w*h)));
 canvas.width=Math.ceil(w*ratio);canvas.height=Math.ceil(h*ratio);
 ctx.setTransform(ratio,0,0,ratio,x*ratio,y*ratio);
 const count=Math.round(Math.min(410,Math.max(165,Math.sqrt(w*h)*.30))),rand=Math.random;
 const stars=Array.from({length:count},(_,i)=>{
   const depth=rand(),ring=i%5===0;
   return {a:i*2.39996323+rand()*.035,depth,ring,delay:ring?0:rand()*155,
     start:38+rand()*Math.min(210,w*.42),travel:reach*(.19+depth*.90)*(.8+rand()*.36),
     size:.25+depth*.26+rand()*.18,turn:.12+rand()*.32,
     color:palette[ring?0:Math.floor(rand()*4)],phase:rand()*6.28}
 });
 let lens=null,frame;
 try{if(box)lens=makePinchLens(box,x-box.left,y-box.top)}catch{/* The CSS squeeze works independently. */}
 const clock=$('#consoleApp').getAnimations?.().find(a=>a.animationName==='unlock-scene-reveal');
 const start=window.performance.now();
 const clamp=v=>Math.max(0,Math.min(1,v));
 function paint(now){
   if(run!==unlockSweepRun)return;
   const time=Math.max(0,clock?.currentTime??(now-start)),elapsed=time-pinchTime;
   const u=clamp(time/pinchTime),pull=u*u*(3-2*u),progress=clamp(elapsed/waveTime);
   if(lens){
     if(elapsed>=400){lens(null);lens=null}
     else lens(elapsed<=0?136*pull:136*Math.exp(-elapsed/76)*Math.cos(elapsed/42))
   }
   ctx.clearRect(-x,-y,w+1,h+1);
   const pulse=pull**2*(1-clamp(elapsed/480))**2;
   if(pulse>0){
     const radius=64+122*pull+Math.max(elapsed,0)*.84;
     const glow=ctx.createRadialGradient(0,0,0,0,0,radius);
     glow.addColorStop(0,light?'#6885fc':'#ecfbff');glow.addColorStop(.21,'#75d4ffc0');
     glow.addColorStop(.54,'#826aff58');glow.addColorStop(1,'#765aff00');
     ctx.globalAlpha=pulse;ctx.fillStyle=glow;ctx.fillRect(-radius,-radius,2*radius,2*radius);
   }
   // Accelerate out of the ring without a velocity jump, then coast to a stop.
   const fade=clamp((1-progress)/.43),visibility=fade*fade*(3-2*fade)*clamp(u*2.8);
   for(const s of stars){
     const p=clamp((elapsed-s.delay)/(waveTime-s.delay));
     const ramp=p*p*1.046/(p+.046),flight=1-(1-ramp)**2.1;
     const dist=(1-pull)*s.start+pull*(s.ring?19:8+s.depth*17)+flight*s.travel;
     const angle=s.a-.48*(1-pull)+s.turn*flight;
     const px=Math.cos(angle)*dist,py=Math.sin(angle)*dist;
     if(px < -x-2||py < -y-2||px>w-x+2||py>h-y+2)continue;
     const alpha=s.ring ? .99 : .34+.64*clamp(p*8);
     ctx.globalAlpha=alpha*visibility*(.93+.07*Math.cos(s.phase+time*.005));
     ctx.fillStyle=s.color;
     const r=s.size*(.85+.15*flight);
     ctx.beginPath();ctx.arc(px,py,r,0,Math.PI*2);ctx.fill()
   }
   if(progress<1)frame=window.requestAnimationFrame(paint);
 }
 frame=window.requestAnimationFrame(paint);
 return ()=>{window.cancelAnimationFrame(frame);lens?.(null);canvas.width=canvas.height=0}
}
function finishUnlockSweep(focus=true){
 unlockSweepRun++;unlockSweepActive=false;stopCosmos?.();stopCosmos=null;
 const body=document.body,gate=$('#authGate'),app=$('#consoleApp'),wave=$('#unlockSweep');
 body?.classList?.remove('unlock-revealing');
 if(wave){wave.hidden=true;wave.classList.remove('playing')}
 if(gate)gate.inert=false;if(app)app.inert=false;
 applyGate();if(focus&&!consoleLocked)$('#nav [aria-current="page"]')?.focus()
}
function startUnlockSweep(origin){
 const body=document.body,gate=$('#authGate'),app=$('#consoleApp'),wave=$('#unlockSweep');
 if(!body?.style||!gate||!app||!wave||reducedMotion()||!origin)return false;
 const w=window.innerWidth||innerWidth,h=window.innerHeight||innerHeight;if(!w||!h)return false;
 const x=Math.max(0,Math.min(w,origin.x)),y=Math.max(0,Math.min(h,origin.y)),box=origin.box;
 const reach=Math.hypot(Math.max(x,w-x),Math.max(y,h-y)),end=Math.ceil(reach+300);if(!Number.isFinite(end))return false;
 const run=++unlockSweepRun;unlockSweepActive=true;
 const px=(key,value)=>body.style.setProperty('--'+key,value+'px');
 px('unlock-x',x);px('unlock-y',y);px('unlock-end',end);
 body.style.setProperty('--pinch-time',pinchTime+'ms');body.style.setProperty('--wave-time',waveTime+'ms');
 if(box){
   px('gate-left',box.left);px('gate-top',box.top);px('gate-width',box.width);
   px('pinch-x',x-box.left);px('pinch-y',y-box.top)
 }
 gate.hidden=false;gate.inert=true;app.hidden=false;app.inert=true;wave.hidden=false;
 window.scrollTo(0,0);
 const frame=$('.workspace-frame')?.getBoundingClientRect?.(),base=app.getBoundingClientRect?.();
 px('frame-x',x-(frame?.left||0));px('frame-y',y-(frame?.top||0)+(base?.top||0));
 body.classList.add('unlock-revealing');wave.classList.add('playing');
 setTimeout(()=>{if(run===unlockSweepRun)finishUnlockSweep()},pinchTime+waveTime+70);
 stopCosmos=startCosmos(run,w,h,x,y,reach,box);return true
}

const toolbar=$('#consoleApp .shell-header');
function syncToolbar(){toolbar?.classList.toggle('is-scrolled',window.scrollY>8)}
window.addEventListener?.('scroll',syncToolbar,{passive:true});
syncToolbar();

// Session and measurements are kept in memory only.
let token='',page='overview',range='5m',host=null,inventory={state:'off'};
let timer,expiry,sequence=0,busy=false,offset=0,query='',filter='all',error='',deadline=0;
const layer=$('#layer'),screenEl=$('#screen');
const names={overview:'Overview',inbounds:'Inbounds',xray:'Xray',settings:'Settings'};
function bytes(n){
 if(n==null)return '—';
 const i=Math.min(5,Math.floor(Math.log(Math.max(n,1))/Math.log(1024)));
 return (n/1024**i).toLocaleString(undefined,{maximumFractionDigits:i>2?2:1})+' '+['B','KiB','MiB','GiB','TiB','PiB'][i];
}
const duration=s=>s==null?'—':s>=86400?Math.floor(s/86400)+'d '+Math.floor(s%86400/3600)+'h':s>=3600?Math.floor(s/3600)+'h '+Math.floor(s%3600/60)+'m':s>=60?Math.floor(s/60)+'m':s+'s';
const when=t=>new Date(t*1000).toLocaleTimeString();
function chartData(kind){
 const points=host.history,latest=points.at(-1)[0];
 const rows=points.filter(p=>p[0]>=latest-parseInt(range,10)*60);
 const first=rows.map(p=>kind==='cpu'?p[3]:p[1]),second=kind==='cpu'?null:rows.map(p=>p[2]);
 return {first,second,scale:kind==='cpu'?100:Math.max(4,Math.ceil(Math.max(...first,...second)/4)*4),
  unit:kind==='cpu'?'%':'KiB/s',duration:(latest-rows[0][0])/60};
}
function graph(kind='network'){
 if(!host||host.history.length<2||chartData(kind).first.length<2)return '<div class="chart-wait">Collecting the first two readings…</div>';
 return chart(kind);
}
function chartRange(){
 return '<div class="traffic-range" aria-label="History window" role="group">'+['5m','15m','60m'].map(x=>
  '<button data-range="'+x+'" aria-pressed="'+(x===range)+'" class="'+(range===x?'active':'')+'">'+x+'</button>').join('')+'</div>';
}
function meter(label,key){
 const [used,total]=host[key],pct=total?Math.round(used*1000/total)/10:0;
 return vital(label,key,total?bytes(used):'Off',bytes(total)+' total',pct,total?pct+'% used':'');
}
let saving=false;
const pageSize=()=>inventory.prefs?.pageSize||25;
const field=(key,title,value='',type='text',extra='')=>`<label>${title}<input name="${key}" type="${type}" value="${esc(value)}" ${extra}></label>`;
const check=(key,title,value=false)=>`<label class="native-check"><input type="checkbox" name="${key}" ${value?'checked':''}>${title}</label>`;
const pick=(key,title,value,options)=>`<label>${title}<select name="${key}">${Object.entries(options).map(([k,t])=>`<option value="${k}" ${value===k?'selected':''}>${t}</option>`).join('')}</select></label>`;
const codeFor=(action,row,user)=>['edit',action,row?.id,user?.id].join(':');
const actionBtn=(title,key,row,user,cls='')=>btn(title,codeFor(key,row,user),cls);
const usage=r=>bytes(r.up+r.down)+' / '+(r.limit?bytes(r.limit):'Unlimited');
const whenEnds=r=>r.expiry?new Date(r.expiry).toLocaleDateString():'Never';
function statusText(r){
 if(r.status!=='Active')return esc(r.status);
 if(!inventory.running)return 'Paused';
 const p=inventory.prefs;
 if(r.expiry&&p.expireDiff&&r.expiry-Date.now()<86400000*p.expireDiff)return 'Expiring soon';
 if(r.limit&&p.trafficDiff&&r.limit-r.up-r.down<1073741824*p.trafficDiff)return 'Low quota';
 return 'Active';
}
function closeSheet(){
 if(layer.open)layer.close();
 layer.innerHTML='';
}
function editor(title,body,submit,build,warning='Changes can reconnect active clients.'){
 const revision=inventory.revision;
 dialog(esc(title),`<form id="record" class="native-form" autocomplete="off">${body}
 <label class="native-check confirm"><input type="checkbox" name="confirmed" required>${esc(warning)}</label>
 <p id="editError" role="alert" hidden></p><button class="btn primary" type="submit">${submit}</button></form>`);
 const form=$('#record');
 form.onsubmit=async e=>{
  e.preventDefault();
  if(saving||!token)return;
  const payload=build(new FormData(form));
  await manage({...payload,confirmed:true,revision},form);
 };
 return form;
}
function localDate(ms){
 if(!ms)return '';
 const date=new Date(ms);
 return new Date(ms-date.getTimezoneOffset()*60000).toISOString().slice(0,16);
}
function recordForm(row,user,asClient){
 const target=(asClient?user:row)||{};
 const existing=!!target.id;
 const type=asClient?'client':'inbound';
 const action=(existing?'':'new-')+type;
 const fields=field('name',asClient?'Client name':'Inbound name',target.name,'text','required maxlength="64"')+
 (asClient?'':`<div class="native-pair">${pick('protocol','Protocol',target.protocol||'vless',{vless:'VLESS',vmess:'VMess',trojan:'Trojan'})}
 ${field('port','Port',target.port||8443,'number','min="1024" max="65535" required')}</div>
 <div class="native-pair">${pick('network','Transport',target.network||'tcp',{tcp:'TCP',ws:'WebSocket',grpc:'gRPC'})}
 <label>Security<input disabled value="TLS"></label></div>
 <div id="networkOptions"></div>${check('sniff','Inspect HTTP and TLS for routing',target.sniff)}`)+
 field('limit','Traffic limit in GiB · 0 for unlimited',(target.limit||0)/1073741824,'number','min="0" step="any" required')+
 field('expiry','Expires at · local time, optional',localDate(target.expiry),'datetime-local')+
 '<div class="native-pair">'+check('enabled','Enabled',target.enabled??true)+(existing?check('reset','Reset counters'):'')+'</div>';
 const form=editor((existing?'Edit ':'New ')+type,fields,existing?'Save changes':'Create '+type,data=>{
  const result={action,id:row?.id,client:user?.id,name:data.get('name'),enabled:data.has('enabled'),reset:data.has('reset'),
   limit:Math.round(Number(data.get('limit'))*1073741824),expiry:data.get('expiry')?new Date(data.get('expiry')).getTime():0};
  if(!asClient)Object.assign(result,{protocol:data.get('protocol')||row?.protocol,network:data.get('network'),
   port:Number(data.get('port')),path:data.get('path')||'',sniff:data.has('sniff'),vision:data.has('vision')});
  return result;
 },asClient&&!existing?'Create credentials and apply this client to the inbound.':'Apply changes. Active connections may be interrupted.');
 if(asClient)return;
 const network=form.elements.network,protocol=form.elements.protocol;
 protocol.disabled=!!row?.clients.length;
 function options(){
  const net=network.value;
  $('#networkOptions').innerHTML=net==='tcp'?(protocol.value==='vless'?check('vision','XTLS Vision',target.vision):''):
    field('path',net==='ws'?'WebSocket path':'gRPC service',net===target.network?target.path:(net==='ws'?'/connect':'connect'),'text','required');
 }
 network.onchange=protocol.onchange=options;
 options();
}
function preferences(xray){
 const p=inventory.prefs;
 const fields=xray?pick('level','Log level',p.level,{warning:'Warning',error:'Error',info:'Info',debug:'Debug',none:'None'})+
 pick('strategy','Routing domain strategy',p.strategy,{AsIs:'AsIs',IPIfNonMatch:'IPIfNonMatch',IPOnDemand:'IPOnDemand'}):
 field('pageSize','Inbounds per page',p.pageSize,'number','min="5" max="100" required')+
 field('expireDiff','Expiration warning in days',p.expireDiff,'number','min="0" max="365" required')+
 field('trafficDiff','Low traffic warning in GiB',p.trafficDiff,'number','min="0" max="100000" required');
 editor(xray?'Xray settings':'Display preferences',fields,'Save changes',data=>{
  const obj={...p,action:'prefs'};
  for(const key of Object.keys(p))if(data.has(key))obj[key]=typeof p[key]==='number'?Number(data.get(key)):data.get(key);
  return obj;
 },xray?'Apply and restart Xray if needed.':'Save these settings for this console.');
}
function inboundDetails(r){
 dialog(esc(r.name),`<div class="native-detail">
 <p>${r.protocol.toUpperCase()} · ${r.network.toUpperCase()} · TLS · ${r.port}</p>
 <div class="actions">${actionBtn('Add client','add',r,null,'primary')}${actionBtn('Edit inbound','inbound',r)}
 ${r.clients.length?'':actionBtn('Delete','delete-inbound',r,null,'danger')}</div>
 <h3>Clients · ${r.clients.length}</h3>
 ${r.clients.map(c=>`<button class="row-btn" data-action="${codeFor('details',r,c)}"><span>${esc(c.name)}
 <small>${statusText(c)} · ${usage(c)}</small></span>${icon('chevron')}</button>`).join('')||'<p>Add a client to start listening on this port.</p>'}</div>`);
}
function clientDetails(r,c){
 const active=c.status==='Active'&&inventory.running;
 dialog(esc(c.name),`<div class="native-detail">${stat('Inbound',esc(r.name))}${stat('State',statusText(c))}${stat('Traffic',usage(c))}${stat('Expires',whenEnds(c))}
 <div class="actions">${active?actionBtn('Profile QR','profile',r,c,'primary'):''}${active&&inventory.subscriptions?actionBtn('Subscription QR','subscription',r,c):''}
 ${actionBtn('Edit','client',r,c)}${actionBtn('Rotate keys','rotate',r,c)}${actionBtn('Delete','delete-client',r,c,'danger')}</div></div>`);
}
function showShare(data,subscription){
 const side=data.qr.length+8;
 const path=data.qr.map((line,y)=>Array.from(line,(v,x)=>v==='1'?`M${x+4} ${y+4}h1v1h-1z`:'').join('')).join('');
 dialog(subscription?'Subscription':'Client profile',`<div class="native-detail share-sheet">
 <svg role="img" aria-label="Scan to import" viewBox="0 0 ${side} ${side}" shape-rendering="crispEdges"><path fill="#000" d="${path}"/></svg>
 <p>Keep this private. Anyone with the link can use this client.</p>
 <textarea id="shareValue" aria-label="Private link" readonly>${esc(data.link)}</textarea>
 <div class="actions"><button id="copyLink" class="btn primary">Copy link</button>${btn('Done','close')}</div></div>`);
 const copy=$('#copyLink');
 copy.onclick=async()=>{
  try{await navigator.clipboard.writeText(data.link);copy.textContent='Copied'}
  catch{const input=$('#shareValue');if(input)input.select();copy.textContent='Select and copy'}
 };
}
async function manage(payload,form){
 if(!token||saving)return;
 const key=token;saving=true;sequence++;
 if(form)form.querySelector('button[type=submit]').disabled=true;
 try{
  const result=await request('manage',payload);
  if(token!==key)return;
  if(payload.action==='share'){if(!layer.open)showShare(result,payload.subscription);return}
  if(form?.isConnected)closeSheet();
  await refresh(true,true);
  if(token!==key||layer.open||error)return;
  if(['new-client','client','rotate','delete-client'].includes(payload.action)){
   const row=inventory.items.find(r=>r.id===payload.id);
   if(row)inboundDetails(row);
  }else if(payload.action==='new-inbound'){
   const row=inventory.items.find(r=>r.port===payload.port);
   if(row)inboundDetails(row);
  }
 }catch(e){
  if(token!==key)return;
  if(e.status===401)return lockConsole();
  const msg=e.message||'Request interrupted. Refresh before trying again.';
  if(form?.isConnected){
   const warning=$('#editError');warning.hidden=false;warning.textContent=msg;
   form.querySelector('button[type=submit]').disabled=false;
  }else{error=msg;render()}
 }finally{if(token===key)saving=false}
}
function editAction(a){
 if(saving||inventory.state!=='ready')return;
 const [,action,id,client]=a.split(':');
 const r=inventory.items.find(x=>x.id===id),c=r?.clients.find(x=>x.id===client);
 if((id&&!r)||(client&&!c))return refresh(true);
 if(action==='prefs'||action==='core')return preferences(action==='core');
 if(action==='new'||action==='inbound')return recordForm(r,null,false);
 if(action==='add'||action==='client')return recordForm(r,c,true);
 if(action==='row')return inboundDetails(r);
 if(action==='details')return clientDetails(r,c);
 if(action==='profile'||action==='subscription')return manage({action:'share',id,client,revision:inventory.revision,subscription:action==='subscription'});
 const info={'delete-inbound':['Delete inbound','Permanently delete this empty inbound.'],'delete-client':['Delete client','Revoke access and remove client history.'],rotate:['Rotate keys','Replace the profile credentials and revoke the existing subscription URL.'],restart:['Restart Xray','Interrupt active connections and restart the engine.']}[action];
 if(info)editor(info[0],'<p>'+esc(c?.name||r?.name||'Xray-core')+'</p>',info[0],()=>({action,id,client}),info[1]);
}
function stateMessage(){return '<div class="card live-card">Waiting for Nodal…</div>'}
function table(rows){
 if(!rows.length)return '<div class="card live-card"><h3>'+(inventory.items.length?'No matching inbounds':'No inbounds yet')+'</h3>'+
  (inventory.items.length?'<p>Try a different name, port or protocol.</p>':actionBtn('Create inbound','new',null,null,'primary'))+'</div>';
 return '<div class="card live-card data-table"><table><thead><tr>'+['Name','State','Transport','Port','Upload','Download','Limit','Expires'].map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+
 rows.map(r=>`<tr><td>${actionBtn(esc(r.name)+' '+icon('chevron'),'row',r,null,'ghost small')}<small>${r.clients.length} client${r.clients.length===1?'':'s'}</small></td>
 ${[statusText(r),r.protocol.toUpperCase()+' · '+r.network.toUpperCase(),r.port,bytes(r.up),bytes(r.down),r.limit?bytes(r.limit):'Unlimited',whenEnds(r)].map(s=>'<td>'+esc(s)+'</td>').join('')}</tr>`).join('')+'</tbody></table></div>';
}
function list(){
 if(inventory.state!=='ready')return stateMessage();
 const rows=inventory.items.filter(r=>(filter==='all'||r.enabled===(filter==='enabled'))&&[r.name,r.port,r.protocol].join(' ').toLowerCase().includes(query.toLowerCase().trim()));
 offset=Math.max(0,Math.min(offset,Math.floor((rows.length-1)/pageSize())*pageSize()));
 return table(rows.slice(offset,offset+pageSize()))+'<div class="pager"><button class="btn small" data-action="prev" '+(offset?'':'disabled')+'>Previous</button><span class="muted">'+(rows.length?offset+1:0)+'–'+Math.min(rows.length,offset+pageSize())+' of '+rows.length+'</span><button class="btn small" data-action="next" '+(offset+pageSize()<rows.length?'':'disabled')+'>Next</button></div>';
}
function inboundView(){
 return pageHead('Inbounds',inventory.state==='ready'?'Updated '+when(inventory.timestamp):'Loading',btn(icon('refresh')+' Refresh','refresh')+(inventory.items?.length?actionBtn(icon('plus')+' New inbound','new',null,null,'primary'):''))+
 (inventory.state==='ready'?'<div class="live-tools"><input type="search" id="find" placeholder="Find by name, protocol or port" aria-label="Search inbounds" value="'+esc(query)+'"><select id="state" aria-label="State">'+['all','enabled','disabled'].map(f=>'<option value="'+f+'" '+(filter===f?'selected':'')+'>'+f[0].toUpperCase()+f.slice(1)+'</option>').join('')+'</select></div>':'')+
 '<div id="rows">'+list()+'</div>';
}
function overview(){
 const title=pageHead('Overview',host?'Local host · Updated '+when(host.sampled):'Local host',btn(icon('refresh')+' Refresh','refresh'));
 if(!host)return title+'<div class="card live-card">Host readings are unavailable. Check the Linux monitoring service.</div>';
 const x=inventory.running?(host.services.xray||{}):null;
 return title+`<div class="overview-bento">
  <article class="card node-banner"><div class="node-profile">${nodePicture()}<div class="node-state"><h3>Xray process</h3>
  <span class="healthy ${x?'':'missing'}"><i></i>${x?'Running':'Stopped'}</span></div></div>
  <div class="node-specs">${stat('Host uptime',duration(host.uptime))}${stat('Xray uptime',duration(x?.uptime))}${stat('Xray memory',bytes(x?.rss))}${stat('Nodal memory',bytes(host.services.nodal?.rss))}</div>
  <button class="btn node-menu" data-page="xray" aria-label="Process details">${icon('chevron')}</button></article>
  <article class="card traffic-card"><div class="card-head traffic-header"><h3>Network activity</h3>${chartRange()}</div>
   ${graph()}<div class="summary-row"><span>Interface counters</span><strong>${bytes(host.traffic)}</strong></div></article>
  <article class="card resource-card"><div class="card-head"><h3>System resources</h3>${btn('CPU history','cpu','small ghost')}</div>
   <div class="resource-stack">${vital('CPU usage','cpu',host.cpu==null?'—':host.cpu+'%',host.cores+' logical CPUs',host.cpu||0,'Host load')}${meter('Memory','memory')}${meter('Disk usage','disk')}${meter('Swap','swap')}</div></article>
  <section class="inbound-activity"><div class="section-title"><h2>Inbound activity</h2><button class="btn ghost small" data-page="inbounds">See all ${icon('chevron')}</button></div>
  ${inventory.state==='ready'?table(inventory.items.slice(0,3)):stateMessage()}</section></div>`;
}
function processesView(){
 const x=host?.services.xray;
 return pageHead('Xray','Managed by Nodal',btn(icon('refresh')+' Refresh','refresh'))+
 '<div class="card live-card"><h3>Xray-core</h3>'+stat('Engine',inventory.running?'Running':'Stopped')+
 stat('Uptime',duration(x?.uptime))+stat('Memory',bytes(x?.rss))+stat('Log level',esc(inventory.prefs?.level))+
 stat('Domain strategy',esc(inventory.prefs?.strategy))+'<div class="actions">'+actionBtn('Configure','core',null,null,'primary')+actionBtn('Restart Xray','restart')+'</div></div>';
}
function settingsView(){
 return pageHead('Settings','Nodal · 0.3.1')+'<div class="card live-card"><h3>Appearance</h3><div class="actions">'+['light','dark','oled'].map(x=>btn(x==='oled'?'OLED':x[0].toUpperCase()+x.slice(1),'theme-'+x,x===document.documentElement.dataset.theme?'primary':'')).join('')+'</div></div>'+
 '<div class="card live-card"><h3>Session</h3><p>Locks after 15 minutes. Reloading also locks the console.</p>'+btn('Lock now','lock')+'</div>'+
 '<div class="card live-card"><h3>Server</h3>'+stat('Domain',esc(inventory.domain||'TLS setup required'))+
 stat('Inbound access',inventory.listen==='0.0.0.0'?'Public listener':'Loopback only')+
 stat('HTTPS subscriptions',inventory.subscriptions?'Enabled':'Off')+'<div class="actions">'+actionBtn('Display preferences','prefs')+'</div></div>';
}
function render(){
 if(consoleLocked)return;
 const message=error||inventory.warning||(!inventory.domain&&inventory.state==='ready'?'Set up TLS on the server before enabling clients.':inventory.listen==='127.0.0.1'&&page==='inbounds'?'Local access only. Enable public listeners on the host to connect remotely.':'');
 screenEl.innerHTML=(message?'<div class="notice" role="status">'+esc(message)+'</div>':'')+({overview,inbounds:inboundView,xray:processesView,settings:settingsView})[page]();
 $$('#nav button').forEach(b=>{b.classList.toggle('active',b.dataset.page===page);if(b.dataset.page===page)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});
 initCharts(screenEl);
}
async function request(path,body,key=token){
 const headers={};
 if(key)headers.Authorization='Bearer '+key;
 if(body)headers['Content-Type']='application/json';
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),20000);
 try{
  const response=await fetch('/api/'+path,{method:body?'POST':'GET',headers,body:body?JSON.stringify(body):undefined,cache:'no-store',signal:controller.signal});
  if(!response.ok){const info=await response.json().catch(()=>({}));throw Object.assign(new Error(info.message||''),{status:response.status})}
  return await response.json();
 }finally{clearTimeout(timeout)}
}
async function refresh(manual=false,includeInbounds=true){
 const id=++sequence;
 try{
  const [status,data]=await Promise.all([request('status'),includeInbounds?request('inbounds'):null]);
  if(id!==sequence||consoleLocked)return;
  host=status.host;if(data)inventory=data;error='';
 }catch(e){
  if(id!==sequence||consoleLocked)return;
  if(e.status===401){lockConsole();return}
  error='Connection interrupted. Readings may be out of date.';
 }
 if(manual||(!layer.open&&page!=='settings'&&!screenEl.contains(document.activeElement)&&!$('.line-chart-plot:hover')))render();
}
function lockConsole(){
 const old=token;sequence++;token='';deadline=0;clearInterval(timer);clearTimeout(expiry);
 if(layer.open)layer.close();layer.innerHTML='';screenEl.innerHTML='';
 host=null;inventory={state:'off'};page='overview';error='';saving=false;query='';filter='all';offset=0;
 consoleLocked=true;finishUnlockSweep(false);resetPIN(true);window.scrollTo(0,0);
 if(old)request('lock',{},old).catch(()=>{});
}
function startSession(session){
 token=session.token;deadline=Date.now()+session.seconds*1000;
 finishOpening();const origin=unlockOrigin();consoleLocked=false;resetPIN();window.scrollTo(0,0);
 expiry=setTimeout(lockConsole,session.seconds*1000);
 
 timer=setInterval(()=>{if(Date.now()>=deadline)return lockConsole();if(!document.hidden&&!busy&&!saving&&!layer.open&&!unlockSweepActive&&['overview','xray'].includes(page))refresh(false,true)},5000);
 screenEl.innerHTML='<p role="status">Reading host counters…</p>';
 if(!startUnlockSweep(origin))applyGate();
 refresh(true);
}
function initAuth(){
 const form=$('#authForm'),input=$('#authSecret'),submit=$('#authSubmit');applyGate();resetPIN();
 $('#authReveal').onclick=()=>setSecretReveal(!secretRevealed);
 input.oninput=()=>{input.value=input.value.replace(/[^0-9]/g,'').slice(0,6);resetAuthError()};
 form.onsubmit=async e=>{
  e.preventDefault();if(busy||!consoleLocked)return;
  busy=true;submit.disabled=true;
  let session;
  try{session=await request('unlock',{pin:input.value},'')}
  catch(e){
   $('#authError').textContent=e.status===429?'Too many attempts. Try again in five minutes.':e.status===401?'Incorrect PIN. Try again.':'Could not reach Nodal.';
   input.setAttribute('aria-invalid','true');input.focus();input.select()
  }finally{busy=false;submit.disabled=false}
  if(session)startSession(session);
 };
}
function dialog(title,body){
 layer.innerHTML='<div class="card-head"><h2 id="dialog-title">'+title+'</h2><button class="btn icon-btn" data-action="close" aria-label="Close">×</button></div>'+body;
 layer.setAttribute('aria-labelledby','dialog-title');layer.showModal();
}
const choices=[['New inbound','edit:new','plus'],['Overview','overview','overview'],['Inbounds','inbounds','inbounds'],['Xray','xray','xray'],['Settings','settings','settings'],['CPU history','cpu','history'],['Refresh','refresh','refresh'],['Appearance','theme','sun'],['Lock console','lock','lock']];
function commands(q=''){
 return choices.filter(([label])=>label.toLowerCase().includes(q.toLowerCase())).map(([label,key,glyph])=>'<button class="row-btn" data-action="'+key+'">'+icon(glyph)+label+'</button>').join('')||'<p>No matches</p>';
}
function act(a){
 if(layer.open)closeSheet();
 if(a==='close')return;
 if(a==='theme')return dialog('Appearance','<div class="actions">'+btn('Light','theme-light')+btn('Dark','theme-dark')+btn('OLED','theme-oled')+'</div>');
 if(a.startsWith('theme-')){setTheme(a.slice(6));render();return}
 if(consoleLocked||unlockSweepActive)return;
 if(a.startsWith('edit:'))return editAction(a);
 if(Object.hasOwn(names,a)){
  page=a;render();window.scrollTo(0,0);
  if(a!=='settings')refresh(false,true);
  return
 }
 if(a==='lock')return lockConsole();
 if(a==='refresh')return refresh(true);
 if(a==='command'||a==='operations'){
  dialog(a==='command'?'Search':'Operations',(a==='command'?'<input type="search" id="commands" placeholder="Search commands" aria-label="Commands">':'')+'<div id="search-results">'+commands()+'</div>');
  $('#commands')?.focus();return
 }
 if(a==='cpu'){dialog('CPU history',graph('cpu')+'<p class="hint">Up to '+range+' of observed host CPU use.</p>');initCharts(layer);return}
 if(a==='next'||a==='prev'){offset+=a==='next'?pageSize():-pageSize();$('#rows').innerHTML=list()}
}
document.addEventListener('input',e=>{
 if(e.target.id==='commands')$('#search-results').innerHTML=commands(e.target.value);
 if(e.target.id==='find'||e.target.id==='state'){
  query=$('#find').value;filter=$('#state').value;offset=0;$('#rows').innerHTML=list();
 }
});
document.addEventListener('click',e=>{
 const b=e.target.closest('button');
 if(!b)return;
 if(b.dataset.range){range=b.dataset.range;render();return}
 const a=b.dataset.page||b.dataset.action;
 if(a)act(a);
});
document.addEventListener('keydown',e=>{
 if(e.key==='k'&&(e.ctrlKey||e.metaKey)&&!consoleLocked&&!layer.open){e.preventDefault();act('command')}
 if(e.key==='Enter'&&e.target.id==='commands')$('#search-results button')?.click()
});
window.addEventListener('pagehide',()=>{if(!consoleLocked)lockConsole()});
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!consoleLocked&&Date.now()>=deadline)lockConsole()});
layer.oncancel=()=>{layer.innerHTML=''};
restoreAppearance();initAuth();initOpening();
