'use strict';
const $=(sel,base=document)=>base.querySelector(sel), $$=(sel,base=document)=>Array.from(base.querySelectorAll(sel));
const iconPaths={"nodal":"<path d=\"M4 18V8m0 5c0-6 10-6 10 0v5M17 18h4\"/>","overview":"<rect x=\"3\" y=\"3\" width=\"7\" height=\"8\" rx=\"1.5\"/><rect x=\"14\" y=\"3\" width=\"7\" height=\"5\" rx=\"1.5\"/><rect x=\"3\" y=\"15\" width=\"7\" height=\"6\" rx=\"1.5\"/><rect x=\"14\" y=\"12\" width=\"7\" height=\"9\" rx=\"1.5\"/>","inbounds":"<path d=\"M4 12h10m-4-4 4 4-4 4\"/><rect x=\"15\" y=\"4\" width=\"6\" height=\"16\" rx=\"2\"/>","settings":"<circle cx=\"12\" cy=\"12\" r=\"3\"/><path d=\"m12 2 1.2 3.1 3 .8 2.5-2 2 3.5-2.6 2 .2 3.2 2.6 2-2 3.5-3.1-1.2-2.5 1.8L12 22l-2-2.6-3-.9-2.6 1.3-2-3.5 2.4-2 .1-3.2-2.5-2 2-3.5 2.7 1.2 2.4-1.7L12 2Z\"/>","xray":"<path d=\"M5 6h14M5 12h14M5 18h14\"/><circle cx=\"9\" cy=\"6\" r=\"2\" fill=\"var(--sidebar)\"/><circle cx=\"15\" cy=\"12\" r=\"2\" fill=\"var(--sidebar)\"/><circle cx=\"9\" cy=\"18\" r=\"2\" fill=\"var(--sidebar)\"/>","logs":"<rect x=\"5\" y=\"3\" width=\"14\" height=\"18\" rx=\"2\"/><path d=\"M9 8h6m-6 4h6m-6 4h4\"/>","backup":"<path d=\"M5 7h14v12H5zM4 7V4h16v3M10 11h4\"/><path d=\"M12 11v4m-2-2 2 2 2-2\"/>","version":"<path d=\"M4 12a8 8 0 1 1 2.8 6.1M4 12V6m0 6h6\"/>","server":"<rect x=\"4\" y=\"4\" width=\"16\" height=\"7\" rx=\"2\"/><rect x=\"4\" y=\"13\" width=\"16\" height=\"7\" rx=\"2\"/><path d=\"M8 7.5h.1m-.1 9h.1m4-9h4m-4 9h4\"/>","sun":"<circle cx=\"12\" cy=\"12\" r=\"4\"/><path d=\"M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M19 5l-1.5 1.5m-11 11L5 19\"/>","moon":"<path d=\"M21 13.7A8.8 8.8 0 0 1 10.3 3 9 9 0 1 0 21 13.7Z\"/>","cpu":"<rect x=\"6\" y=\"6\" width=\"12\" height=\"12\" rx=\"2\"/><path d=\"M9 2v4m6-4v4M9 18v4m6-4v4M2 9h4m-4 6h4m12-6h4m-4 6h4\"/>","memory":"<rect x=\"3\" y=\"7\" width=\"18\" height=\"10\" rx=\"2\"/><path d=\"M7 10v4m5-4v4m5-4v4M7 17v3m5-3v3m5-3v3\"/>","disk":"<rect x=\"4\" y=\"4\" width=\"16\" height=\"16\" rx=\"3\"/><circle cx=\"12\" cy=\"12\" r=\"4\"/><path d=\"m12 12 4-4\"/>","swap":"<path d=\"M5 8h14l-3-3m3 3-3 3M19 16H5l3 3m-3-3 3-3\"/>","config":"<path d=\"m9 5-5 7 5 7m6-14 5 7-5 7M14 4l-4 16\"/>","history":"<path d=\"M4 12a8 8 0 1 1 2.8 6.1M4 12V6m0 6h6M12 8v5l3 2\"/>","refresh":"<path d=\"M20 11a8 8 0 1 0-2.1 6M20 11V5m0 6h-6\"/>","plus":"<path d=\"M12 5v14M5 12h14\"/>","menu":"<path d=\"M4 6h16M4 12h16M4 18h16\"/>","more":"<circle cx=\"5\" cy=\"12\" r=\"1\"/><circle cx=\"12\" cy=\"12\" r=\"1\"/><circle cx=\"19\" cy=\"12\" r=\"1\"/>","chevron":"<path d=\"m9 18 6-6-6-6\"/>"};
Object.assign(iconPaths,{lock:iconPaths.lock||'<rect x="5" y="10" width="14" height="11" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',save:'<path d="M5 4h12l3 3v13H4V4z"/><path d="M8 4v6h8V4M8 20v-6h8v6"/>',stop:'<rect x="6" y="6" width="12" height="12" rx="2"/>',up:'<path d="m6 11 6-6 6 6M12 5v15"/>'});
iconPaths.down='<path d="m6 13 6 6 6-6M12 19V5"/>';
iconPaths.oled='<circle cx="12" cy="12" r="8"/><path d="M12 4v16a8 8 0 0 0 0-16Z" fill="currentColor"/>';
const icon=(name)=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(iconPaths[name]||'')+'</svg>';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const btn=(label,action,cls='')=>`<button type="button" class="btn ${cls}" data-action="${esc(action)}">${label}</button>`;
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
 const rows=points.filter(p=>p[0]>=latest-parseInt(kind==='cpu'?cpuRange:range,10)*60);
 const first=rows.map(p=>kind==='cpu'?p[3]:p[1]),second=kind==='cpu'?null:rows.map(p=>p[2]);
 return {first,second,scale:kind==='cpu'?100:Math.max(4,Math.ceil(Math.max(...first,...second)/4)*4),
  unit:kind==='cpu'?'%':'KiB/s',duration:(latest-rows[0][0])/60};
}
function graph(kind='network'){
 if(!host||host.history.length<2||chartData(kind).first.length<2)return '<div class="chart-wait">Collecting the first two readings…</div>';
 return chart(kind);
}
const windows={'2m':'2 min','5m':'5 min','15m':'15 min','30m':'30 min','60m':'1 hour','120m':'2 hours','180m':'3 hours','300m':'5 hours'};
let cpuRange='5m';
function chartRange(kind='network'){
 return `<select class="history-picker" id="${kind}Range" aria-label="${kind==='cpu'?'CPU':'Network'} history window">${options(kind==='cpu'?cpuRange:range,windows)}</select>`;
}
function cpuDetails(){
 dialog('CPU history',`<div class="native-detail">${chartRange('cpu')}<div id="cpuPlot">${graph('cpu')}</div>${hint('History starts with the first measurements after Nodal starts.')}</div>`,true);
 initCharts(layer);
}
function shortcutStrip(){
 return `<nav class="tool-strip" aria-label="Server tools">${[['Host details','host','server'],['Activity log','events','logs'],['View config','config','config'],['Server commands','guide','menu']]
  .map(([title,action,glyph])=>`<button type="button" class="tool-item" data-action="${action}"><span class="tool-icon">${icon(glyph)}</span>${title}${icon('chevron')}</button>`).join('')}</nav>`;
}
function meter(label,key){
 const [used,total]=host[key],pct=total?Math.round(used*1000/total)/10:0;
 return vital(label,key,total?bytes(used):'Off',bytes(total)+' total',pct,total?pct+'% used':'');
}

let saving=false,statusInfo={},sheetCounter=0,routingDraft=null;
let autoInbounds=0,lastPoll=0;
const GiB=1073741824;
const pageSize=()=>inventory.prefs?.pageSize||25;
const field=(key,title,value='',type='text',extra='')=>`<label>${esc(title)}<input name="${esc(key)}" type="${type}" value="${esc(value)}" ${extra}></label>`;
const check=(key,title,value=false,extra='')=>`<label class="native-check"><input type="checkbox" name="${esc(key)}" ${value?'checked':''} ${extra}>${esc(title)}</label>`;
const options=(selected,entries)=>Object.entries(entries).map(([k,t])=>`<option value="${esc(k)}" ${String(selected)===k?'selected':''}>${esc(t)}</option>`).join('');
const pick=(key,title,value,entries)=>`<label>${esc(title)}<select name="${esc(key)}">${options(value,entries)}</select></label>`;
const area=(key,title,value='',extra='')=>`<label>${esc(title)}<textarea spellcheck="false" autocapitalize="off" name="${esc(key)}" ${extra}>${esc(value)}</textarea></label>`;
const pair=(first,second)=>`<div class="native-pair">${first}${second}</div>`;
const hint=text=>`<p class="hint">${esc(text)}</p>`;
const codeFor=(action,row,user)=>['edit',action,row?.id,user?.id].join(':');
const actionBtn=(title,key,row,user,cls='')=>btn(title,codeFor(key,row,user),cls);
const usage=r=>bytes(r.up+r.down)+' / '+(r.limit?bytes(r.limit):'Unlimited');
const lifetime=r=>(r.totalUp??r.up)+(r.totalDown??r.down);
const dateTime=ms=>ms?new Date(ms).toLocaleString():'—';
const whenEnds=r=>r.expiry?new Date(r.expiry).toLocaleDateString():r.startDays?`${r.startDays}d from first use`:'Never';
const isOnline=r=>inventory.running&&r.online&&r.status==='Active';
const pretty=o=>JSON.stringify(o,null,2);
const protocols={vless:'VLESS',vmess:'VMess',trojan:'Trojan',shadowsocks:'Shadowsocks',http:'HTTP',mixed:'Mixed',hysteria:'Hysteria 2'};
const transports={tcp:'TCP',ws:'WebSocket',grpc:'gRPC',httpupgrade:'HTTPUpgrade',xhttp:'XHTTP',kcp:'mKCP'};
const describe=r=>`${protocols[r.protocol]??r.protocol} · ${r.network==='hysteria'?'UDP':transports[r.network]??r.network}`;
const intervalOptions={never:'Never',hourly:'Hourly',daily:'Daily',weekly:'Weekly',monthly:'Monthly'};
function depleted(c){
 return Boolean((c.expiry&&c.expiry<=Date.now())||(c.limit&&c.up+c.down>=c.limit));
}
function statusText(r){
 if(r.status!=='Active')return r.status;
 if(!inventory.running)return inventory.paused?'Paused':'Stopped';
 const p=inventory.prefs;
 if(r.expiry&&p.expireDiff&&r.expiry-Date.now()<86400000*p.expireDiff)return 'Expiring soon';
 if(r.limit&&p.trafficDiff&&r.limit-r.up-r.down<GiB*p.trafficDiff)return 'Low quota';
 return 'Active';
}
function statusBadge(r){
 const state=statusText(r),style=state==='Active'?'ok':state==='Low quota'||state==='Expiring soon'?'warn':'';
 return `<span class="state-label ${style}">${esc(state)}</span>`;
}
function closeSheet(){
 sheetCounter++;
 if(layer.open)layer.close();
 layer.innerHTML='';
}
function dialog(title,body,wide=false){
 sheetCounter++;
 layer.classList.toggle('wide',wide);
 layer.innerHTML=`<div class="card-head"><h2 id="dialog-title">${esc(title)}</h2><button type="button" class="btn icon-btn" data-action="close" aria-label="Close">×</button></div>${body}`;
 layer.setAttribute('aria-labelledby','dialog-title');
 if(!layer.open)layer.showModal();
 layer.scrollTop=0;
}
function formError(form,message){
 const alert=$('#editError',form);
 alert.hidden=false;
 alert.textContent=message;
 form.querySelector('button[type=submit]').disabled=false;
}
function editForm(title,body,submit,onSubmit,warning='',wide=false){
 dialog(title,`<form id="record" class="native-form" autocomplete="off">${body}
 ${warning?`<label class="native-check confirm"><input type="checkbox" name="confirmed" required>${esc(warning)}</label>`:''}
 <p id="editError" role="alert" hidden></p><button class="btn primary" type="submit">${esc(submit)}</button></form>`,wide);
 const form=$('#record');
 form.onsubmit=async e=>{
  e.preventDefault();
  if(saving||!token)return;
  try{await onSubmit(new FormData(form),form)}
  catch(err){if(form.isConnected)formError(form,err.message||'Check these values and try again.')}
 };
 return form;
}
function editor(title,body,submit,build,warning='Apply changes. Active connections may be interrupted.',revision=inventory.revision){
 return editForm(title,body,submit,(data,form)=>manage({...build(data),confirmed:true,revision},form),warning);
}
function localDate(ms){
 if(!ms)return '';
 const date=new Date(ms);
 return new Date(ms-date.getTimezoneOffset()*60000).toISOString().slice(0,19);
}
function jsonObject(text){
 let value;
 try{value=JSON.parse(text)}catch{throw new Error('Enter valid JSON. Check commas and quotation marks.')}
 if(!value||typeof value!=='object'||Array.isArray(value))throw new Error('Enter a JSON object.');
 return value;
}
function download(name,value){
 const link=document.createElement('a');
 const url=URL.createObjectURL(new Blob([value],{type:name.endsWith('.json')?'application/json':'text/plain'}));
 link.download=name;link.href=url;
 document.body.appendChild(link);link.click();link.remove();
 setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function copyAndDownload(name,buttonText='Copy'){
 return `<div class="actions"><button type="button" id="copyLink" class="btn primary">${buttonText}</button>
 <button type="button" class="btn" id="downloadFile" data-filename="${name}">Download</button>${btn('Done','close')}</div>`;
}
function wireCopy(){
 const copy=$('#copyLink'),save=$('#downloadFile');
 if(copy)copy.onclick=async()=>{
  const input=$('#shareValue');
  try{await navigator.clipboard.writeText(input.value);copy.textContent='Copied'}
  catch{input?.select();copy.textContent='Select and copy'}
 };
 if(save)save.onclick=()=>download(save.dataset.filename,$('#shareValue').value);
}
function textSheet(title,text,description,name){
 dialog(title,`<div class="native-detail share-sheet">${hint(description)}
 <textarea class="code-view" id="shareValue" aria-label="${esc(title)}" readonly spellcheck="false">${esc(text)}</textarea>${copyAndDownload(name)}</div>`,true);
 wireCopy();
}
function shareActions(r,c,current=''){
 const choices=[['profile','Profile QR'],['subscription','Subscription QR'],
  ['profile-json','Xray JSON'],['subscription-json','JSON subscription'],
  ['profile-clash','Mihomo YAML'],['subscription-clash','Mihomo subscription']];
 return choices.filter(([key])=>key!==current&&(!key.startsWith('subscription')||inventory.subscriptions)&&
  (!key.endsWith('clash')||r.clash))
  .map(([key,title])=>actionBtn(title,key,r,c,key==='profile'?'primary':'')).join('');
}
function showShare(data,subscription,format,r,c){
 const json=!subscription&&format==='xray',yaml=!subscription&&format==='clash';
 const current=(subscription?'subscription':'profile')+(format==='xray'?'-json':format==='clash'?'-clash':'');
 let qr='';
 if(data.qr?.length){
  const side=data.qr.length+8;
  const path=data.qr.map((line,y)=>Array.from(line,(v,x)=>v==='1'?`M${x+4} ${y+4}h1v1h-1z`:'').join('')).join('');
  qr=`<svg role="img" aria-label="Scan to import" viewBox="0 0 ${side} ${side}" shape-rendering="crispEdges"><path fill="#000" d="${path}"/></svg>`;
 }
 const local=(subscription?inventory.listen:r.listen||inventory.listen)?.startsWith('127.');
 const title=subscription?(format==='xray'?'JSON subscription':format==='clash'?'Mihomo subscription':'Subscription'):
  json?'Xray client JSON':yaml?'Mihomo YAML':'Client profile';
 dialog(title,`<div class="native-detail share-sheet">
 ${hint(`${c.name} · ${r.name} · ${describe(r)} · Port ${subscription?inventory.subscriptionPort:r.port}`)}
 ${qr||hint('This configuration is too long for a QR code. Copy it or download the file.')}
 <p>Keep this private. Anyone with this profile can use the client.</p>
 <textarea id="shareValue" aria-label="Private profile" spellcheck="false" readonly>${esc(data.link)}</textarea>
 ${yaml?copyAndDownload('nodal-client.yaml','Copy YAML'):json?copyAndDownload('nodal-client.json','Copy JSON'):copyAndDownload('nodal-link.txt','Copy link')}
 ${local?clientTLSNotice('Local access only. Other devices cannot reach this port.',true):''}
 <div class="actions share-formats">${shareActions(r,c,current)}${actionBtn('Client details','details',r,c)}</div></div>`);
 wireCopy();
}
async function presentShare(payload,created=false){
 const r=inventory.items.find(row=>row.id===payload.id),c=r?.clients.find(user=>user.id===payload.client);
 if(!c)return dialog('Profile unavailable',hint('Refresh Inbounds and check the client before sharing.')+btn('Refresh','refresh'));
 dialog(created?'Profile created':'Client profile','<p role="status">Preparing your profile…</p>');
 const session=token,sheet=sheetCounter;
 try{
  const data=await request('manage',payload);
  if(session!==token||sheet!==sheetCounter)return;
  showShare(data,payload.subscription,payload.format,r,c);
 }catch(e){
  if(session!==token)return;
  if(e.status===401)return lockConsole();
  if(sheet!==sheetCounter)return;
  dialog(created?'Profile saved':'Profile unavailable',`<div class="native-detail">
   ${hint(e.message||'Could not load the profile. Refresh Inbounds and reopen it from the client.')}
   <div class="actions">${actionBtn('Client details','details',r,c)}${btn('Refresh','refresh')}</div></div>`);
 }
}

function sniffFields(t){
 return `<details class="fold"><summary>Traffic inspection</summary><div>
 ${check('sniff','Inspect traffic for routing',t.sniff)}
 ${tagChecks('sniffProtocols',[['http','HTTP'],['tls','TLS'],['quic','QUIC']],t.sniffProtocols||['http','tls'])}
 ${check('sniffMetadata','Metadata only',t.sniffMetadata)}
 ${check('sniffRouteOnly','Use detected destinations for routing only',t.sniffRouteOnly??true)}
 ${area('sniffExcludedDomains','Exclude domains',(t.sniffExcludedDomains||[]).join('\n'),'rows="2" placeholder="example.org"')}
 ${area('sniffExcludedIps','Exclude IPs or networks',(t.sniffExcludedIps||[]).join('\n'),'rows="2" placeholder="192.0.2.0/24"')}
 ${hint('Enter up to 64 exclusions in each list, separated by commas or new lines.')}</div></details>`;
}
function sniffPayload(data){
 const sniff=data.has('sniff'),protocols=data.getAll('sniffProtocols');
 if(sniff&&!protocols.length)throw new Error('Select at least one protocol for traffic inspection.');
 return {sniff,sniffProtocols:protocols.length?protocols:['http','tls'],sniffMetadata:data.has('sniffMetadata'),
  sniffRouteOnly:data.has('sniffRouteOnly'),sniffExcludedDomains:splitList(data.get('sniffExcludedDomains')),
  sniffExcludedIps:splitList(data.get('sniffExcludedIps'))};
}
function needsClientTLS(){
 return inventory.state==='ready'&&!inventory.domain;
}
function wouldListen(record){
 return record?.enabled&&!depleted(record);
}
function clientTLSNotice(message,inline=false){
 return `<div class="notice client-tls"><span>${esc(message)}${needsClientTLS()?' Run <code>sudo nodal setup</code> on the server.':''}</span>
 <button type="button" class="btn small" data-action="guide:clients" ${inline?'aria-expanded="false" aria-controls="clientTLSHelp"':''}>${needsClientTLS()?'Set up client TLS':'Remote access'}</button>
 ${inline?'<div id="clientTLSHelp" hidden></div>':''}</div>`;
}
function accessFields(t,asClient,row){
 const blocked=needsClientTLS()&&(asClient?(!row||wouldListen(row)):t.clients?.some(wouldListen));
 const warning=blocked?(asClient?'Save disabled clients now. Set up client TLS before enabling them.':
  'This inbound has enabled clients. Set up client TLS before enabling the inbound.'):'';
 return (asClient?field('comment','Comment',t.comment,'text','maxlength="256"'):'')+
  pair(field('limit','Quota in GiB · 0 for unlimited',(t.limit||0)/GiB,'number','min="0" step="any" required'),
   pick('resetInterval','Reset counters · UTC',t.resetInterval||'never',intervalOptions))+
  (asClient?pick('validity','Access period',t.startDays?'days':'fixed',{fixed:'Fixed expiry or unlimited',days:'Days from first use'}):'')+
  `<div id="fixedExpiry">${field('expiry','Expires at · local time, optional',localDate(t.expiry),'datetime-local','step="1"')}</div>`+
  (asClient?`<div id="relativeExpiry">${field('startDays','Days from first use',t.startDays||30,'number','min="1" max="36500" required')}
    ${hint(t.firstUsed?'First used '+dateTime(t.firstUsed)+'. The countdown keeps its original start.':'The first recorded traffic starts the countdown.')}</div>`:'')+
  (blocked?clientTLSNotice(warning,true):'')+
  check('enabled','Enabled',blocked?false:(t.enabled??true),blocked?'disabled':'');
}
function wireValidity(form){
 const validity=form.elements.validity;
 if(!validity)return;
 const update=()=>{
  const relative=validity.value==='days';
  $('#relativeExpiry').hidden=form.elements.startDays.disabled=!relative;
  $('#fixedExpiry').hidden=form.elements.expiry.disabled=relative;
 };
 validity.onchange=update;
 update();
}
function accessPayload(data,asClient,row){
 const relative=asClient&&data.get('validity')==='days';
 const result={enabled:data.has('enabled'),limit:Math.round(Number(data.get('limit'))*GiB),
  expiry:relative||!data.get('expiry')?0:new Date(data.get('expiry')).getTime(),resetInterval:data.get('resetInterval')};
 if(asClient)Object.assign(result,{comment:data.get('comment')||'',startDays:relative?Number(data.get('startDays')):0});
 if(needsClientTLS()&&result.enabled&&(asClient?(!row||wouldListen(row)):row?.clients?.some(wouldListen))){
  throw new Error('Set up client TLS first, or save with Enabled off.');
 }
 return result;
}
function networksFor(protocol){
 if(protocol==='hysteria')return {hysteria:'Hysteria · UDP'};
 if(['http','mixed'].includes(protocol))return {tcp:'TCP'};
 return transports;
}
function nextFreePort(start=8443){
 const reserved=new Set([8765,18765,inventory.subscriptionPort,Number(statusInfo.panel?.match(/:(\d+)(?:\/|$)/)?.[1]),...inventory.items.map(i=>i.port)]);
 let port=start;
 while(reserved.has(port)||port>65535)port=port>=65535?1024:port+1;
 return port;
}
const hostNetworks=['ws','httpupgrade','xhttp'];
const tcpAlpn={'':'Automatic','http/1.1':'HTTP/1.1',h2:'h2','h2,http/1.1':'h2, HTTP/1.1'};
function connectionMode(protocol,network){
 const shared=['http','mixed'].includes(protocol),hysteria=protocol==='hysteria';
 return {shared,hysteria,host:hostNetworks.includes(network),grpc:network==='grpc',
  vision:protocol==='vless'&&network==='tcp',fingerprint:!shared&&!hysteria&&network!=='kcp',
  fixedAlpn:hysteria?'h3':['grpc','xhttp'].includes(network)?'h2':network==='tcp'&&!shared?'':'http/1.1'};
}
function inboundFields(t,quick=false){
 const dns='maxlength="253" autocomplete="off" autocapitalize="none" spellcheck="false"';
 const domain=esc(inventory.domain||'example.org');
 const endpoint=(key,title)=>field(key,title,t[key],'text',dns+' placeholder="'+domain+'"');
 return pair(pick('protocol','Protocol',t.protocol||'vless',protocols),pick('network','Transport',t.network||'tcp',networksFor(t.protocol)))+
  pair(field('port','Port',t.port||nextFreePort(),'number','min="1024" max="65535" '+(quick?'placeholder="Automatic"':'required')),
   pick('tlsMin','Minimum TLS',t.tlsMin||'1.2',{'1.2':'TLS 1.2','1.3':'TLS 1.3'}))+
  `<div id="networkOptions">
  ${check('vision','XTLS Vision',t.vision??quick)}
  <div class="native-pair" id="pathOptions">
   ${field('path','Path',t.path,'text','required autocapitalize="none" spellcheck="false"')}
   ${endpoint('host','Host')}${endpoint('authority','gRPC authority')}
  </div>
  ${check('multiMode','gRPC multi mode',t.multiMode)}
  ${pick('method','Encryption',t.method||'aes-256-gcm',{'aes-256-gcm':'AES-256-GCM','aes-128-gcm':'AES-128-GCM','chacha20-ietf-poly1305':'ChaCha20-IETF-Poly1305'})}
  ${field('udpIdleTimeout','UDP idle timeout in seconds',t.udpIdleTimeout||60,'number','min="2" max="600" required')}
  <p id="networkHint" class="hint"></p></div>
  <details class="fold" id="connectionOptions"><summary>Address, SNI and TLS</summary><div>
  ${pair(endpoint('address','Server address'),endpoint('sni','TLS server name (SNI)'))}
  <p class="hint" id="endpointHint"></p>
  ${pair(pick('alpn','ALPN',t.alpn||'',tcpAlpn),
    pick('fingerprint','TLS fingerprint',t.fingerprint||'',{'':'Client default',chrome:'Chrome',firefox:'Firefox',safari:'Safari',ios:'iOS',edge:'Edge'}))}
  ${check('rejectUnknownSni','Reject unknown SNI',t.rejectUnknownSni)}
  ${field('listen','Listen on IPv4',t.listen,'text',dns+' placeholder="'+esc(inventory.listen)+'"')}
  ${hint(inventory.listen==='127.0.0.1'?'Only loopback addresses are available in local mode.':'Leave blank to follow the server’s listener policy.')}
  </div></details>`+(quick?'':sniffFields(t));
}
function wireTransport(form,t){
 const f=form.elements,{protocol,network,tlsMin,alpn}=f;
 protocol.disabled=Boolean(t.clients?.length);
 f.sni.disabled=needsClientTLS();
 if(f.sni.disabled)f.sni.placeholder='Set up TLS first';
 // Keep every typed value in this form. Disabled fields stay out of FormData.
 let lastNetwork='',tcpChoice=t.alpn||'',tlsChoice=t.tlsMin||'1.2';
 const paths={[t.network]:t.path};
 const show=(input,on)=>{input.disabled=input.parentElement.hidden=!on};
 const placeholders=()=>{f.host.placeholder=f.authority.placeholder=f.sni.value.trim()||inventory.domain||'example.org'};
 f.sni.oninput=placeholders;
 const update=()=>{
  const net=network.value,proto=protocol.value,mode=connectionMode(proto,net);
  const hasPath=mode.host||mode.grpc,ss=proto==='shadowsocks';
  show(f.vision,mode.vision);show(f.path,hasPath);show(f.host,mode.host);show(f.authority,mode.grpc);
  show(f.multiMode,mode.grpc);
  show(f.method,ss);show(f.udpIdleTimeout,mode.hysteria);
  show(f.address,!mode.shared);show(f.fingerprint,mode.fingerprint);
  $('#pathOptions').hidden=!hasPath;
  if(lastNetwork)paths[lastNetwork]=f.path.value;
  lastNetwork=net;
  if(hasPath){
   f.path.parentElement.firstChild.textContent=mode.grpc?'gRPC service name':transports[net]+' path';
   f.path.maxLength=mode.grpc?64:96;
   f.path.value=paths[net]??(mode.grpc?'connect':'/connect');
  }
  placeholders();
  $('#endpointHint').textContent=(mode.shared?'The server address follows SNI. ':'Enter a DNS name or IP for the server address. ')+
   (f.sni.disabled?'You can set SNI after configuring client TLS.':'SNI must match the client certificate. Leave fields blank to use the client TLS domain.');
  const notes=[];
  if(hasPath)notes.push((mode.grpc?'Authority':'Host')+' defaults to SNI. Enter a hostname without a port.');
  if(mode.grpc)notes.push('Custom authority and multi mode require an Xray client.');
  if(ss)notes.push('Use Xray JSON if your client ignores TLS or transport settings in profile links.');
  if(proto==='mixed')notes.push('Accepts SOCKS5 and HTTP with authentication over TLS.');
  if(net==='kcp'||mode.hysteria)notes.push('Allow the selected UDP port for remote connections.');
  $('#networkHint').textContent=notes.join(' ');
  $('#networkHint').hidden=!notes.length;
  $('#networkOptions').hidden=!mode.vision&&!hasPath&&!ss&&!notes.length;
  if(!tlsMin.disabled)tlsChoice=tlsMin.value;
  tlsMin.disabled=mode.hysteria;
  tlsMin.value=mode.hysteria?'1.3':tlsChoice;
  if(!alpn.disabled)tcpChoice=alpn.value;
  alpn.disabled=Boolean(mode.fixedAlpn);
  alpn.innerHTML=mode.fixedAlpn?options(mode.fixedAlpn,{[mode.fixedAlpn]:mode.fixedAlpn+' · required'}):options(tcpChoice,tcpAlpn);
 };
 protocol.onchange=()=>{
  network.innerHTML=options(network.value,networksFor(protocol.value));
  update();
 };
 network.onchange=update;
 update();
}
function transportPayload(data,row){
 const protocol=data.get('protocol')||row?.protocol,network=data.get('network');
 const mode=connectionMode(protocol,network);
 const value=key=>data.get(key)?.trim()||'';
 const result={protocol,network,port:Number(data.get('port')),path:mode.host||mode.grpc?value('path'):'',
  vision:mode.vision&&data.has('vision'),listen:value('listen'),rejectUnknownSni:data.has('rejectUnknownSni'),
  tlsMin:mode.hysteria?'1.3':data.get('tlsMin'),address:mode.shared?'':value('address'),sni:value('sni'),
  host:mode.host?value('host'):'',authority:mode.grpc?value('authority'):'',multiMode:mode.grpc&&data.has('multiMode'),
  alpn:mode.fixedAlpn?'':value('alpn'),fingerprint:mode.fingerprint?value('fingerprint'):''};
 if(protocol==='shadowsocks')result.method=data.get('method');
 if(mode.hysteria)result.udpIdleTimeout=Number(data.get('udpIdleTimeout'));
 return result;
}
function recordPayload(data,row,user,asClient){
 const existing=asClient?user:row;
 const result={...accessPayload(data,asClient,row),action:(existing?'':'new-')+(asClient?'client':'inbound'),id:row?.id,client:user?.id,name:data.get('name')};
 if(!asClient)Object.assign(result,transportPayload(data,row),sniffPayload(data));
 return result;
}
function quickPayload(data){
 return {action:'quick-create',name:data.get('name').trim(),clientName:data.get('clientName').trim(),...transportPayload(data)};
}
function quickForm(){
 if(needsClientTLS())return guide('clients');
 if(inventory.paused)return lifecycleAction('resume');
 const used=new Set(inventory.items.map(r=>r.name.toLowerCase()));
 let number=1;
 while(used.has('inbound '+number))number++;
 const fields=pair(field('name','Inbound name','Inbound '+number,'text','required maxlength="64"'),
  field('clientName','Client name','Client 1','text','required maxlength="64"'))+
  inboundFields({},true)+
  hint('Creates one enabled inbound and one client with no quota or expiry. You can edit limits later.')+
  (inventory.listen==='127.0.0.1'?clientTLSNotice('Only this server can reach the listener in local mode.',true):
   hint('Allow the selected port through your firewall for remote connections.'));
 const form=editor('Quick create',fields,'Create and show QR',quickPayload,'');
 form.classList.add('quick-create');
 wireTransport(form,{});
}
function recordForm(row,user,asClient){
 const t=(asClient?user:row)||{},type=asClient?'client':'inbound';
 const disabled=asClient&&needsClientTLS()&&wouldListen(row);
 const tlsHelp=needsClientTLS()&&!asClient&&!t.clients?.some(wouldListen)?
  clientTLSNotice('You can save this inbound now. Clients need TLS to connect.',true):'';
 const fields=field('name',asClient?'Client name':'Inbound name',t.name,'text','required maxlength="64"')+
  (asClient?'':inboundFields(t))+tlsHelp+accessFields(t,asClient,row);
 const form=editor((t.id?'Edit ':'New ')+type,fields,t.id?'Save changes':disabled?'Create disabled client':'Create '+type,
   data=>recordPayload(data,row,user,asClient),
   disabled?'Save this client with access disabled.':asClient&&!t.id?'Create credentials and apply this client to the inbound.':'Apply changes. Active connections may be interrupted.');
 if(asClient)wireValidity(form);else wireTransport(form,t);
}
function bulkForm(row){
 const remaining=500-row.clients.length;
 const disabled=needsClientTLS()&&wouldListen(row);
 const fields=pair(field('count','Number of clients',Math.min(5,remaining),'number',`min="1" max="${remaining}" required`),
  pick('naming','Naming method','number',{random:'Random','prefix-random':'Prefix + random','prefix-random-number':'Prefix + random + number','prefix-random-number-postfix':'Prefix + random + number + suffix',number:'Prefix + number + suffix'}))+
  `<div class="naming-fields">${field('prefix','Prefix','client-','text','maxlength="32"')}${field('start','First number',1,'number','min="0" max="999999" required')}${field('postfix','Suffix','','text','maxlength="32"')}</div>
  <p id="nameExample" class="hint"></p>`+accessFields({},true,row);
 const form=editor('Add clients to '+row.name,fields,disabled?'Create disabled clients':'Create clients',data=>({
  action:'bulk-clients',id:row.id,count:Number(data.get('count')),naming:data.get('naming'),
  prefix:data.get('prefix')||'',postfix:data.get('postfix')||'',start:Number(data.get('start')||1),...accessPayload(data,true,row)
 }),disabled?'Save these clients with access disabled.':'Create separate credentials and apply these clients together.');
 wireValidity(form);
 const {naming,start,prefix,postfix}=form.elements;
 function preview(){
  const method=naming.value;
  for(const [input,shown] of [[start,method.includes('number')],[prefix,method!=='random'],[postfix,method==='number'||method.endsWith('postfix')]]){
   input.disabled=input.parentElement.hidden=!shown;
  }
  const parts=[!prefix.disabled&&prefix.value,method.includes('random')&&'a1b2c3d4',!start.disabled&&start.value,!postfix.disabled&&postfix.value];
  $('#nameExample').textContent='Example name · '+parts.filter(Boolean).join('');
 }
 for(const control of [naming,start,prefix,postfix])control.oninput=preview;
 preview();
}
function copyForm(row){
 const sources=inventory.items.filter(r=>r.id!==row.id&&r.clients.length);
 if(!sources.length)return dialog('Copy clients',hint('First add clients to another inbound.'));
 const fields=pick('source','Copy from',sources[0].id,Object.fromEntries(sources.map(s=>[s.id,s.name])))+
  '<div class="actions"><button type="button" class="btn small" id="selectAll">Select all</button><span class="muted" id="selection" role="status"></span></div>'+
  '<div id="clientSelection" class="checklist"></div>';
 const form=editor('Copy clients to '+row.name,fields,'Copy selected',data=>{
  const clients=data.getAll('clients');
  if(!clients.length)throw new Error('Choose at least one client.');
  return {action:'copy-clients',id:row.id,source:data.get('source'),clients};
 },'Copy access settings with fresh credentials and empty counters. Duplicate names cancel the whole copy.');
 const source=form.elements.source,selection=$('#clientSelection'),all=$('#selectAll');
 function summarize(){
  const count=$$('input:checked',selection).length;
  $('#selection').textContent=`${count} selected · ${500-row.clients.length} slots left`;
  all.textContent=count===$$('input',selection).length?'Clear all':'Select all';
 }
 function update(){
  selection.innerHTML=sources.find(s=>s.id===source.value).clients.map(c=>check('clients',c.name,false,`value="${esc(c.id)}"`)).join('');
  summarize();
 }
 source.onchange=update;selection.onchange=summarize;
 all.onclick=()=>{for(const c of $$('input',selection))c.checked=all.textContent==='Select all';summarize()};
 update();
}
function cloneForm(row){
 editor('Clone '+row.name,field('name','New inbound name',row.name.slice(0,59)+' copy','text','maxlength="64" required')+
  field('port','New port',nextFreePort(row.port+1),'number','min="1024" max="65535" required')+check('withClients','Copy clients with new credentials'),
  'Clone inbound',data=>({action:'clone-inbound',id:row.id,name:data.get('name'),port:Number(data.get('port')),withClients:data.has('withClients')}),
  'Apply the copied access settings on a separate port with empty counters.');
}
function importForm(){
 const form=editor('Import inbound',hint('Paste a Nodal inbound export or choose its JSON file. Review the name, port and enabled clients before importing.')+
  '<input type="file" name="file" aria-label="Choose inbound export" accept=".json,application/json">'+area('inbound','Inbound JSON','','rows="10" class="code-view" required'),
  'Import inbound',data=>({action:'import-inbound',inbound:jsonObject(data.get('inbound'))}),
  'Apply the imported settings. Enabled clients get fresh credentials and start with empty counters.');
 const file=form.elements.file;
 file.onchange=async()=>{
  const f=file.files[0];if(!f)return;
  try{
   if(f.size>2*1024*1024)throw new Error('Choose a JSON file under 2 MiB.');
   const text=await f.text();
   if(form.isConnected){form.elements.inbound.value=text;$('#editError',form).hidden=true}
  }catch(e){if(form.isConnected)formError(form,e.message||'Could not read the file.')}
 };
}
function panelPreferences(){
 return {sessionMinutes:15,subTitle:'Nodal',subPath:'s',subUpdateHours:12,subEncode:true,...inventory.prefs};
}
function preferencePayload(section,data,p){
 const result={...p,action:'prefs'};
 for(const key of Object.keys(p)){
  if(data.has(key))result[key]=typeof p[key]==='number'?Number(data.get(key)):data.get(key);
 }
 if(section==='feeds'){
  result.subTitle=result.subTitle.trim();
  if(!result.subTitle)throw new Error('Enter a subscription title.');
  if(!/^[a-zA-Z0-9_-]{1,32}$/.test(result.subPath)||result.subPath.toLowerCase()==='api'){
   throw new Error('Enter 1–32 letters, numbers, underscores or dashes. The path api is reserved.');
  }
  result.subEncode=data.has('subEncode');
 }
 return result;
}
function preferences(section){
 const p=panelPreferences();
 let title,fields,warning='Save these settings for this console.';
 if(section==='core'){
  title='Xray settings';warning='Apply and restart Xray if needed.';
  fields=pick('level','Log level',p.level,{warning:'Warning',error:'Error',info:'Info',debug:'Debug',none:'None'})+
   pick('strategy','Routing domain strategy',p.strategy,{AsIs:'AsIs',IPIfNonMatch:'IPIfNonMatch',IPOnDemand:'IPOnDemand'});
 }else if(section==='session'){
  title='Session length';warning='Apply this duration to future PIN sign-ins.';
  fields=field('sessionMinutes','Minutes until automatic lock',p.sessionMinutes,'number','min="5" max="60" required')+
   hint('Choose 5 to 60 minutes. Open sessions keep their current lock times.');
 }else if(section==='feeds'){
  title='Subscription settings';
  fields=field('subTitle','Profile title',p.subTitle,'text','maxlength="64" required')+
   field('subUpdateHours','Update interval in hours',p.subUpdateHours,'number','min="1" max="168" required')+
   field('subPath','URL path segment',p.subPath,'text','required maxlength="32" spellcheck="false" autocapitalize="off"')+
   hint('Use 1 to 32 letters, numbers, dashes or underscores. Omit slashes. The path api is reserved.')+
   check('subEncode','Base64-encode profile URL feeds',p.subEncode)+
   hint('When off, the default feed returns a plain-text URL. Xray JSON and Mihomo YAML keep their own formats.');
  warning='Save these settings. Changing the path immediately invalidates existing subscription URLs. Share replacement links with clients.';
 }else{
  title='Display preferences';
  fields=field('pageSize','Inbounds per page',p.pageSize,'number','min="5" max="100" required')+
   field('expireDiff','Expiration warning in days',p.expireDiff,'number','min="0" max="365" required')+
   field('trafficDiff','Low traffic warning in GiB',p.trafficDiff,'number','min="0" max="100000" required');
 }
 return editor(title,fields,'Save changes',data=>preferencePayload(section,data,p),warning);
}

function stamp(t){
 return `<details class="fold"><summary>Activity and history</summary><div class="stat-list">
 ${stat('Upload',bytes(t.up))}${stat('Download',bytes(t.down))}${stat('All-time usage',bytes(lifetime(t)))}
 ${stat('Last traffic',dateTime(t.lastOnline))}${stat('First use',dateTime(t.firstUsed))}
 ${stat('Next counter reset',t.nextReset?dateTime(t.nextReset):'Never')}
 ${stat('Created',dateTime(t.createdAt))}${stat('Updated',dateTime(t.updatedAt))}${stat('Record ID',esc(t.id))}</div></details>`;
}
function clientRows(r,q=''){
 const term=q.toLowerCase().trim();
 const rows=r.clients.filter(c=>[c.name,c.comment].join(' ').toLowerCase().includes(term));
 return rows.map(c=>`<button type="button" class="row-btn" data-action="${esc(codeFor('details',r,c))}">
 <span>${esc(c.name)}<small>${esc(statusText(c))} · ${usage(c)} · ${esc(whenEnds(c))}</small></span>
 ${isOnline(c)?'<span class="online">Online</span>':''}${icon('chevron')}</button>`).join('')||
 hint(r.clients.length?'No matching clients.':'Add a client to start listening on this port.');
}
function inboundDetails(r){
 const available=r.clients.length<500;
 dialog(r.name,`<div class="native-detail">
 ${hint(`${describe(r)} · TLS · Port ${r.port}`)}
 <div class="actions">${actionBtn('Edit inbound','inbound',r)}${actionBtn('More actions','tools',r)}</div>
 <div class="stat-list">${stat('State',statusBadge(r))}${stat('Traffic',usage(r))}${stat('Expires',r.expiry?dateTime(r.expiry):'Never')}</div>
 ${stamp(r)}
 <div class="section-title"><h3>Clients · ${r.clients.length}</h3>${available?actionBtn('Add client','add',r,null,'primary'):''}</div>
 ${available?`<div class="actions">${actionBtn('Add in bulk','bulk',r)}${actionBtn('Copy from another','copy',r)}</div>`:''}
 ${r.clients.length?'<input id="clientSearch" type="search" placeholder="Find by client name or comment" aria-label="Search clients">':''}
 <div id="clientRows">${clientRows(r)}</div></div>`,true);
 const search=$('#clientSearch');
 if(search)search.oninput=()=>{$('#clientRows').innerHTML=clientRows(r,search.value)};
}
function clientDetails(r,c){
 const active=c.status==='Active'&&inventory.running;
 dialog(c.name,`<div class="native-detail">
 <div class="actions">${actionBtn('Back to inbound','row',r,null,'small')}${actionBtn('Edit client','client',r,c,'small')}</div>
 ${c.comment?hint(c.comment):''}
 <div class="stat-list">${stat('Inbound',esc(r.name))}${stat('Profile',esc(describe(r)))}${stat('State',statusBadge(c))}
 ${stat('Traffic',usage(c))}${stat('Expires',c.expiry?dateTime(c.expiry):esc(whenEnds(c)))}
 ${stat('Traffic in the last minute',isOnline(c)?'Online':'No activity')}</div>${stamp(c)}
 ${active?`<h3>Share access</h3><div class="actions">${shareActions(r,c)}</div>`:
 hint('Sharing is available while the client, inbound and Xray are active.')}
 <div class="actions">${actionBtn('Reset traffic','reset-clients',r,c)}${actionBtn('Rotate keys','rotate',r,c)}
 ${actionBtn('Delete','delete-client',r,c,'danger')}</div></div>`);
}
function inboundTools(r){
 const hasClients=(r?[r]:inventory.items).some(item=>item.clients.length);
 dialog(r?r.name:'Inbound actions',`<div class="native-detail">
 ${r?`<div class="actions">${actionBtn('Back to inbound','row',r,null,'small')}</div>`:hint('Actions here apply to all inbounds, including those hidden by filters.')}
 <h3>Configuration</h3>
 <div class="actions">${r?actionBtn('Clone','clone',r)+actionBtn('Export inbound','export-inbound',r):actionBtn('Import inbound','import')}</div>
 ${hasClients?`<h3>Share enabled clients</h3>
 <div class="actions">${actionBtn('Export profiles','links',r)}
 ${inventory.subscriptions?actionBtn('Export subscriptions','subscriptions',r):''}</div>`:''}
 ${r||inventory.items.length?`<h3>Usage and access</h3>
 <div class="actions">${actionBtn('Reset inbound traffic','reset-inbounds',r)}
 ${hasClients?actionBtn('Reset client traffic','reset-clients',r)+actionBtn('Delete depleted clients','delete-depleted',r,null,'danger'):''}
 ${r&&!hasClients?actionBtn('Delete inbound','delete-inbound',r,null,'danger'):''}</div>`:''}</div>`);
}
function lifecycleAction(action,r,c){
 const scope=c?c.name:r?r.name:'All inbounds';
 const actions={
  'delete-inbound':['Delete inbound','Permanently delete this empty inbound.'],
  'delete-client':['Delete client','Revoke access and remove client history.'],
  rotate:['Rotate keys','Replace profile credentials and revoke the current subscription URL.'],
  restart:['Restart Xray','Disconnect active clients and restart the engine.'],
  pause:['Stop Xray','Disconnect all clients and keep Xray stopped until it is resumed.'],
  resume:['Start Xray','Start Xray and enable all eligible clients.'],
  'reset-inbounds':['Reset inbound traffic','Clear inbound counters, leaving client counters and lifetime totals intact. This can restore access.'],
  'reset-clients':['Reset client traffic','Clear the selected client counters, leaving inbound counters and lifetime totals intact. This can restore access.'],
  'delete-depleted':['Delete depleted clients','Permanently delete expired clients and those at their own quota. Disabled clients meeting these conditions are included.'],
  'export-inbound':['Export inbound','Reveal configuration and client metadata. The export omits keys and counters.']
 };
 const info=actions[action];
 if(!info)return;
 const count=action==='delete-depleted'?(r?[r]:inventory.items).reduce((n,row)=>n+row.clients.filter(depleted).length,0):null;
 const message=['pause','resume','restart'].includes(action)?'Xray-core':scope;
 editor(info[0],hint(message)+(count===null?'':hint(`${count} depleted at the last refresh. Nodal checks again on deletion.`)),info[0],
  ()=>({action,id:r?.id,client:c?.id}),info[1]);
}
function editAction(a){
 if(saving||inventory.state!=='ready')return;
 const [,action,id,client]=a.split(':');
 const r=inventory.items.find(x=>x.id===id),c=r?.clients.find(x=>x.id===client);
 if((id&&!r)||(client&&!c))return refresh(true);
 if(['prefs','core','session','feeds'].includes(action))return preferences(action);
 if(action==='quick')return quickForm();
 if(action==='new'||action==='inbound')return recordForm(r,null,false);
 if(action==='add'||action==='client')return recordForm(r,c,true);
 if(action==='row')return inboundDetails(r);
 if(action==='details')return clientDetails(r,c);
 if(action==='tools')return inboundTools(r);
 if(action==='bulk')return bulkForm(r);
 if(action==='copy')return copyForm(r);
 if(action==='clone')return cloneForm(r);
 if(action==='import')return importForm();
 if(['profile','subscription','profile-json','subscription-json','profile-clash','subscription-clash'].includes(action)){
  return manage({action:'share',id,client,revision:inventory.revision,subscription:action.startsWith('subscription'),format:action.endsWith('-clash')?'clash':action.endsWith('-json')?'xray':'uri'});
 }
 if(action==='links'||action==='subscriptions'){
  const subscription=action==='subscriptions',clash=r?r.clash:inventory.items.some(row=>row.clash);
  return editor(subscription?'Export subscription links':'Export client profiles',
   hint(r?r.name:'All inbounds')+pick('format','Client format','uri',{uri:'Profile URL',xray:'Xray JSON',...(clash?{clash:'Mihomo · compatible clients only'}:{})}),'Reveal export',
   data=>({action:'export-links',id:r?.id,subscription,format:data.get('format')}),'Reveal private access for all eligible clients in this selection.');
 }
 return lifecycleAction(action,r,c);
}
async function manage(payload,form){
 if(!token||saving)return;
 if(payload.action==='share')return presentShare(payload);
 const key=token,sheet=sheetCounter;
 saving=true;sequence++;
 if(form)form.querySelector('button[type=submit]').disabled=true;
 try{
  const result=await request('manage',payload);
  if(token!==key)return;
  const {action}=payload;
  if(['export-links','export-inbound'].includes(action)){
   if(sheet!==sheetCounter)return;
   if(action==='export-inbound')return textSheet('Inbound export',pretty(result.inbound),'Contains client metadata. Store this file privately.','nodal-inbound.json');
   const json=!payload.subscription&&payload.format==='xray',yaml=!payload.subscription&&payload.format==='clash';
   return textSheet(payload.subscription?'Subscription links':'Client profiles',
    json?pretty(result.links.map(link=>JSON.parse(link))):result.links.join(yaml?'\n---\n':'\n'),
    `${result.links.length} profiles. Anyone with these credentials can use the associated clients.`,yaml?'nodal-clients.yaml':json?'nodal-clients.json':'nodal-links.txt');
  }
  if(action==='routing')routingDraft=null;
  const showProfile=action==='quick-create'&&sheet===sheetCounter;
  if(form?.isConnected)closeSheet();
  const afterSave=sheetCounter;
  await refresh(true,true);
  if(token!==key||layer.open||afterSave!==sheetCounter)return;
  if(showProfile){
   if(error)return dialog('Profile saved',hint('Refresh Inbounds to open the new profile.')+btn('Refresh','refresh'));
   return presentShare({action:'share',id:result.id,client:result.client,revision:result.revision,subscription:false,format:'uri'},true);
  }
  if(error)return;
  if(['new-client','client','bulk-clients','copy-clients','rotate','delete-client','reset-clients','reset-inbounds','delete-depleted'].includes(action)&&payload.id){
   const row=inventory.items.find(r=>r.id===payload.id);
   if(row)inboundDetails(row);
  }else if(['new-inbound','clone-inbound','import-inbound'].includes(action)){
   const row=inventory.items.find(r=>r.port===(payload.port??payload.inbound?.port));
   if(row)inboundDetails(row);
  }else announce('Saved changes');
 }catch(e){
  if(token!==key)return;
  if(e.status===401)return lockConsole();
  const msg=e.message||'Request interrupted. Refresh before trying again.';
  if(form?.isConnected)formError(form,msg);
  else{error=msg;render()}
 }finally{if(token===key)saving=false}
}

function quickButton(){
 return actionBtn(icon('plus')+' Quick create','quick',null,null,'primary');
}
function profileStart(){
 if(inventory.state!=='ready'||needsClientTLS())return '';
 const rows=inventory.items.filter(r=>r.clients.length);
 const card=(title,description,buttons)=>`<section class="card profile-start">
 <div><h2>${esc(title)}</h2>${hint(description)}</div><div class="actions">${buttons}</div></section>`;
 if(inventory.paused)return card('Xray is paused','Start Xray to create or share an active profile.',
  actionBtn('Start Xray','resume',null,null,'primary'));
 if(!rows.length)return card('Create your first profile','Set up a VLESS inbound and its first client together, then scan the QR code or copy the link.',
  quickButton());
 const r=rows[0],c=r.clients[0];
 if(rows.length!==1||r.clients.length!==1)return '';
 const summary=`${r.name} · ${describe(r)} · Port ${r.port}`;
 if(c.status==='Active'&&inventory.running)return card(c.name,summary,
  actionBtn('Profile QR','profile',r,c,'primary')+actionBtn('Client details','details',r,c));
 return card(c.name,summary+' · '+statusText(c),actionBtn('Client details','details',r,c));
}
function quickShortcut(){
 return inventory.state==='ready'&&inventory.domain&&!inventory.paused&&inventory.items.some(r=>r.clients.length)?quickButton():'';
}
function stateMessage(){return '<div class="card live-card">Waiting for Nodal…</div>'}
function table(rows){
 if(!rows.length)return '<div class="card live-card"><h3>'+(inventory.items.length?'No matching inbounds':'No inbounds yet')+'</h3>'+
  (inventory.items.length?hint('Try another client name, port or protocol.'):actionBtn('Create inbound','new',null,null,'primary'))+'</div>';
 const headings=['Inbound','State','Transport','Port','Traffic','All time','Expires'];
 return `<div class="card live-card data-table"><table><thead><tr>${headings.map(x=>`<th scope="col">${x}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>{
  const clients=r.clients.length,online=r.clients.filter(isOnline).length;
  const only=clients===1&&inventory.running&&r.clients[0].status==='Active'&&inventory.items.length>1;
  const details=[statusBadge(r),esc(describe(r)),r.port,usage(r),bytes(lifetime(r)),esc(whenEnds(r))];
  return `<tr><td>${actionBtn(esc(r.name)+' '+icon('chevron'),'row',r,null,'ghost small')}
   <small>${clients} client${clients===1?'':'s'}${online?` · ${online} online`:''}</small>
   ${only?actionBtn('Profile QR','profile',r,r.clients[0],'small ghost profile-shortcut'):''}</td>
   ${details.map((s,i)=>`<td data-label="${headings[i+1]}">${s}</td>`).join('')}</tr>`;
 }).join('')}</tbody></table></div>`;
}
function matchInbound(r,term){
 if(![r.name,r.port,describe(r),r.network,r.protocol,r.address,r.sni,r.host,r.authority].join(' ').toLowerCase().includes(term)&&
    !r.clients.some(c=>[c.name,c.comment].join(' ').toLowerCase().includes(term)))return false;
 switch(filter){
  case 'enabled':return r.enabled;
  case 'disabled':return !r.enabled;
  case 'expired':return depleted(r)||r.clients.some(depleted);
  case 'low':return [r,...r.clients].some(item=>['Expiring soon','Low quota'].includes(statusText(item)));
  case 'online':return r.clients.some(isOnline);
  default:return true;
 }
}
function list(){
 if(inventory.state!=='ready')return stateMessage();
 const term=query.toLowerCase().trim(),rows=inventory.items.filter(r=>matchInbound(r,term));
 offset=Math.max(0,Math.min(offset,Math.floor((rows.length-1)/pageSize())*pageSize()));
 return table(rows.slice(offset,offset+pageSize()))+(rows.length>pageSize()?
  `<div class="pager"><button type="button" class="btn small" data-action="prev" ${offset?'':'disabled'}>Previous</button>
  <span class="muted">${offset+1}–${Math.min(rows.length,offset+pageSize())} of ${rows.length}</span>
  <button type="button" class="btn small" data-action="next" ${offset+pageSize()<rows.length?'':'disabled'}>Next</button></div>`:'');
}
function inboundSummary(){
 let up=0,down=0,all=0,clients=0,online=0;
 for(const r of inventory.items){
  up+=r.up;down+=r.down;all+=lifetime(r);clients+=r.clients.length;online+=r.clients.filter(isOnline).length;
 }
 const metric=(name,value,small)=>`<div><span>${name}</span><strong>${value}</strong><small>${small}</small></div>`;
 return `<div class="card fleet-summary">${metric('Inbounds',inventory.items.length,`${inventory.items.filter(r=>r.enabled).length} enabled`)}
 ${metric('Clients',clients,`${online} online · 60s`)}${metric('Traffic',bytes(up+down),`↑ ${bytes(up)} · ↓ ${bytes(down)}`)}
 ${metric('All time',bytes(all),'Includes past resets')}</div>`;
}
function inboundView(){
 const ready=inventory.state==='ready';
 const head=pageHead('Inbounds',ready?'Updated '+when(inventory.timestamp):'Loading',btn(icon('refresh')+' Refresh','refresh')+
  (ready?actionBtn('Actions','tools')+actionBtn(icon('plus')+' New inbound','new')+quickShortcut():''));
 if(!ready)return head+stateMessage();
 return head+profileStart()+inboundSummary()+`<div class="live-tools">
 <input type="search" id="find" placeholder="Find an inbound, client, host or port" aria-label="Search inbounds" value="${esc(query)}">
 <select id="state" aria-label="State">${options(filter,{all:'All states',enabled:'Enabled',disabled:'Disabled',expired:'Expired or depleted',low:'Expiring or low quota',online:'Online clients'})}</select>
 <select id="refreshInterval" aria-label="Auto-refresh inbounds">${options(autoInbounds,{0:'Manual refresh',5:'Every 5s',15:'Every 15s',30:'Every 30s',60:'Every minute'})}</select></div>
 <div id="rows">${list()}</div>`;
}

// Routing drafts stay in the unlocked tab. Capture the revision together with the
// first edit so a concurrent change is never overwritten by a later refresh.
const routeDefaults=()=>({dns:[],hosts:{},outbounds:[],rules:[],balancers:[]});
const routes=()=>({...routeDefaults(),...(routingDraft?.value||inventory.routing)});
const routeLabel={outbounds:'Outbound',rules:'Rule',balancers:'Balancer'};
const outboundProtocols={freedom:'Direct',blackhole:'Block',socks:'SOCKS5',http:'HTTP'};
const strategies={AsIs:'As is',UseIP:'Any IP',UseIPv4:'IPv4',UseIPv6:'IPv6'};
const balanceMethods={random:'Random',roundRobin:'Round robin'};
const splitList=v=>(v||'').split(/[\n,]+/).map(x=>x.trim()).filter(Boolean);
function routeSummary(item,key){
 if(key==='outbounds')return item.address?`${outboundProtocols[item.protocol]} · ${item.address} · ${item.port}`:item.protocol==='blackhole'?'Block':`Direct · ${strategies[item.strategy||'UseIP']}`;
 if(key==='balancers')return `${balanceMethods[item.strategy||'random']} · ${item.selector.join(', ')}`;
 const inbounds=(item.inboundTag||[]).map(tag=>inventory.items.find(r=>r.id===tag)?.name||tag);
 return [inbounds.join(', '),(item.domain||[]).join(', '),(item.ip||[]).join(', '),item.port,item.network,(item.protocol||[]).join(', ')].filter(Boolean).join(' · ')||'All traffic';
}
function routingCard(key,label,description){
 const items=routes()[key];
 const row=(item,i)=>{
  const name=key==='rules'?`${i+1} → ${item.outboundTag||item.balancerTag}`:item.tag;
  return `<li><button class="route-item" data-action="route:${key}:${i}"><strong>${esc(name)}</strong><small>${esc(routeSummary(item,key))}</small></button>
   <div class="actions">${key==='rules'?['up','down'].map((direction,j)=>`<button class="btn small icon-btn" aria-label="Move rule ${i+1} ${direction}" data-action="route:${direction}:${i}" ${i===(j?items.length-1:0)?'disabled':''}>${icon(direction)}</button>`).join(''):''}
   <button class="btn small ghost danger" data-action="route:remove:${key}:${i}" aria-label="Remove ${esc(name)}">Remove</button></div></li>`;
 };
 return `<section class="card live-card"><div class="card-head"><h3>${label}</h3>${btn(icon('plus')+' Add','route:'+key,'small')}</div>
 ${hint(description)}${items.length?`<ol class="route-list">${items.map(row).join('')}</ol>`:''}</section>`;
}
function routingView(){
 const {dns,hosts}=routes();
 const stale=routingDraft&&routingDraft.revision!==inventory.revision;
 return `<div class="section-title"><h2>Routing and DNS</h2>${btn(icon('config')+' Edit JSON','route:raw','small')}</div>
 ${routingDraft?`<section class="card live-card draft-bar"><div><h3>${stale?'Configuration changed':'Unapplied changes'}</h3>
 ${hint(stale?'Copy your draft from Edit JSON, discard it and review it against the current configuration.':'This draft stays in this tab until you apply it or lock Nodal.')}</div>
 <div class="actions">${btn('Discard','route:discard')}${stale?'':btn('Review changes','route:apply','primary')}</div></section>`:''}
 <div class="panel-grid">
 ${routingCard('outbounds','Outbounds','The built-in internet and deny routes are always available.')}
 ${routingCard('balancers','Balancers','Distribute traffic across selected outbound tags.')}
 <section class="card live-card"><div class="card-head"><h3>DNS</h3>${btn('Edit DNS','route:dns','small')}</div>
 ${stat('Resolvers',dns.length?esc(dns.join(', ')):'System default')}${stat('Host overrides',Object.keys(hosts).length)}</section>
 ${routingCard('rules','Routing rules','Rules run in order after the built-in private network block.')}</div>`;
}
function validateRouteShape(value){
 if(!Array.isArray(value.dns)||!value.dns.every(x=>typeof x==='string')||!value.hosts||
   typeof value.hosts!=='object'||Array.isArray(value.hosts)||Object.values(value.hosts).some(x=>typeof x!=='string'))
  throw new Error('DNS must be a list of addresses. Hosts must map domain names to addresses.');
 for(const key of Object.keys(routeLabel)){
  if(!Array.isArray(value[key])||!value[key].every(x=>x&&typeof x==='object'&&!Array.isArray(x)))throw new Error(`${key} must be an array of objects.`);
 }
 if(!value.outbounds.every(o=>typeof o.protocol==='string'&&Object.hasOwn(outboundProtocols,o.protocol)&&typeof o.tag==='string'
  &&(!('strategy' in o)||typeof o.strategy==='string')&&(!('address' in o)||typeof o.address==='string')&&(!('port' in o)||Number.isInteger(o.port))))throw new Error('Check outbound protocols and tags.');
 if(!value.balancers.every(b=>Array.isArray(b.selector)&&b.selector.every(s=>typeof s==='string')&&typeof b.tag==='string'&&(!('strategy' in b)||typeof b.strategy==='string')))throw new Error('Check balancer selectors and tags.');
 for(const r of value.rules){
  for(const key of ['outboundTag','balancerTag','port','network'])if(key in r&&typeof r[key]!=='string')throw new Error(`Use a string for ${key}.`);
  for(const key of ['domain','ip','inboundTag','protocol'])if(key in r&&(!Array.isArray(r[key])||!r[key].every(s=>typeof s==='string')))throw new Error(`Use an array of strings for ${key}.`);
 }
}
function stageRoutes(value,revision){
 validateRouteShape(value);
 routingDraft={value,revision};
 closeSheet();page='xray';render();
 announce('Draft updated. Review to apply.');
}
function parseHosts(text){
 const hosts=Object.create(null);
 for(const line of text.split('\n').filter(s=>s.trim())){
  const parts=line.trim().split(/\s+/);
  if(parts.length!==2)throw new Error('Enter one domain and its IP address per line, separated by a space.');
  if(Object.hasOwn(hosts,parts[0]))throw new Error('A domain appears twice. Keep one address for each host.');
  hosts[parts[0]]=parts[1];
 }
 return hosts;
}
function outboundFields(item={}){
 return field('tag','Unique tag',item.tag,'text','required')+pick('protocol','Protocol',item.protocol||'freedom',outboundProtocols)+
 `<div id="strategyBox">${pick('strategy','Address strategy',item.strategy||'UseIP',strategies)}</div>
 <div id="proxyBox">${pair(field('address','Public IP address',item.address,'text','required'),field('port','Port',item.port,'number','min="1" max="65535" required'))}
 ${hint('Use a proxy that accepts connections from this host without a username or password.')}</div>`;
}
function setOutboundMode(form){
 const {protocol,address,port,strategy}=form.elements;
 function update(){
  $('#proxyBox').hidden=address.disabled=port.disabled=!['socks','http'].includes(protocol.value);
  $('#strategyBox').hidden=strategy.disabled=protocol.value!=='freedom';
 }
 protocol.onchange=update;
 update();
}
function tagChecks(name,choices,selected=[]){
 return `<div class="checklist">${choices.map(([value,label])=>check(name,label,selected.includes(value),`value="${esc(value)}"`)).join('')}</div>`;
}
function outboundOptions(data){
 return ['internet','deny',...data.outbounds.map(o=>o.tag)];
}
function routeFields(key,t,data){
 const tags=outboundOptions(data);
 if(key==='outbounds')return outboundFields(t);
 if(key==='balancers')return field('tag','Unique tag',t.tag,'text','required')+pick('strategy','Strategy',t.strategy||'random',balanceMethods)+
  '<div><h3>Outbound selectors</h3>'+tagChecks('selector',tags.map(tag=>[tag,tag]),t.selector)+'</div>';
 const targets=Object.fromEntries([...tags.map(tag=>['outboundTag:'+tag,`Outbound · ${tag}`]),...data.balancers.map(b=>['balancerTag:'+b.tag,`Balancer · ${b.tag}`])]);
 const target=t.balancerTag?'balancerTag:'+t.balancerTag:'outboundTag:'+(t.outboundTag||'internet');
 const choices=inventory.items.map(r=>[r.id,r.name]);
 return pick('target','Send matching traffic to',target,targets)+
  hint('Use commas or new lines between destinations. With local Geo data, use geosite:NAME for domains and geoip:CODE for addresses.')+
  area('domain','Destination domains',(t.domain||[]).join('\n'),'rows="2" placeholder="domain:example.org"')+
  area('ip','Destination IPs or networks',(t.ip||[]).join('\n'),'rows="2" placeholder="192.0.2.0/24"')+
  pair(field('port','Destination ports',t.port,'text','placeholder="80,443"'),pick('network','Network',t.network||'',{'':'Any',tcp:'TCP',udp:'UDP','tcp,udp':'TCP and UDP'}))+
  '<div><h3>Protocols</h3>'+tagChecks('protocol',[['http','HTTP'],['tls','TLS'],['quic','QUIC'],['bittorrent','BitTorrent']],t.protocol)+'</div>'+
  (choices.length?'<div><h3>Limit to inbounds</h3>'+tagChecks('inboundTag',choices,t.inboundTag)+'</div>':'');
}
function routeRecord(key,d){
 if(key==='rules'){
  const target=d.get('target'),split=target.indexOf(':');
  const rule={[target.slice(0,split)]:target.slice(split+1)};
  for(const key of ['domain','ip','protocol','inboundTag']){
   const values=key==='domain'||key==='ip'?splitList(d.get(key)):d.getAll(key);
   if(values.length)rule[key]=values;
  }
  for(const key of ['network','port'])if(d.get(key)?.trim())rule[key]=d.get(key).trim();
  if(Object.keys(rule).length===1)throw new Error('Specify at least one condition for the rule.');
  return rule;
 }
 const tag=d.get('tag').trim();
 if(!/^[a-zA-Z0-9_-]{1,48}$/.test(tag))throw new Error('Use up to 48 letters, digits, dashes or underscores for the tag.');
 if(key==='balancers'){
  const selector=d.getAll('selector');
  if(!selector.length)throw new Error('Select an outbound for this balancer.');
  return {tag,selector,strategy:d.get('strategy')};
 }
 const protocol=d.get('protocol');
 if(protocol==='freedom')return {tag,protocol,strategy:d.get('strategy')};
 if(protocol==='blackhole')return {tag,protocol};
 return {tag,protocol,address:d.get('address').trim(),port:Number(d.get('port'))};
}
function routeAction(code){
 if(saving||inventory.state!=='ready')return;
 const [,key,index,pos]=code.split(':'),i=Number(index);
 const data=JSON.parse(JSON.stringify(routes())),revision=routingDraft?.revision??inventory.revision;
 const stage=()=>stageRoutes(data,revision);
 if(key==='raw'){
  const info='Edit the Nodal routing settings. The generated Xray configuration is available separately.';
  return editForm('Routing JSON',hint(info)+area('routing','Routing settings',pretty(data),'class="code-view" rows="15" required'),
   'Save draft',d=>stageRoutes(jsonObject(d.get('routing')),revision),'',true);
 }
 if(key==='apply'&&routingDraft){
  const summary=`${data.outbounds.length} custom outbounds · ${data.balancers.length} balancers · ${data.rules.length} rules · ${data.dns.length} resolvers`;
  return editor('Review routing',hint(summary)+area('preview','Proposed settings',pretty(data),'readonly class="code-view" rows="12"'),
   'Apply routing',()=>({action:'routing',routing:data}),'Replace routing and DNS settings. Applying changes may disconnect clients.',revision);
 }
 if(key==='discard')return editForm('Discard routing draft?',hint('This removes the unsaved changes in this tab.'),'Discard draft',()=>{
  routingDraft=null;closeSheet();render();
 });
 if(key==='dns'){
  const hosts=Object.entries(data.hosts).map(([host,addr])=>`${host} ${addr}`).join('\n');
  return editForm('DNS',area('dns','Resolver IP addresses',data.dns.join('\n'),'rows="4" placeholder="1.1.1.1"')+
   hint('Use up to 16 public addresses, one per line. An empty list uses system DNS.')+area('hosts','Host overrides',hosts,'rows="5" placeholder="example.org 192.0.2.1"')+
   hint('Enter one domain and IP address per line, separated by a space.'),'Save draft',d=>{
   data.dns=splitList(d.get('dns'));data.hosts=parseHosts(d.get('hosts'));stage();
  });
 }
 if(key==='remove'&&Object.hasOwn(routeLabel,index)){
  const record=data[index][Number(pos)];
  if(!record)return;
  if((index==='outbounds'&&data.balancers.some(b=>b.selector.includes(record.tag)))||
    (index!=='rules'&&data.rules.some(r=>(r.outboundTag||r.balancerTag)===record.tag))){
   return dialog('Tag in use',hint('Remove this tag from routing rules and balancers before deleting it.'));
  }
  data[index].splice(Number(pos),1);return stage();
 }
 if(['up','down'].includes(key)){
  const next=i+(key==='up'?-1:1);
  if(next<0||next>=data.rules.length)return;
  [data.rules[i],data.rules[next]]=[data.rules[next],data.rules[i]];return stage();
 }
 if(!Object.hasOwn(routeLabel,key))return;
 const existing=data[key][i],name=routeLabel[key].toLowerCase();
 const form=editForm((existing?'Edit ':'New ')+name,routeFields(key,existing||{},data),'Save draft',d=>{
  const t=routeRecord(key,d);
  if(key!=='rules'&&existing?.tag!==t.tag){
   if(['internet','deny','metrics',...data.outbounds.map(o=>o.tag),...data.balancers.map(b=>b.tag)].includes(t.tag)){
    throw new Error('Choose a unique outbound or balancer tag.');
   }
   if(existing){
    const field=key==='outbounds'?'outboundTag':'balancerTag';
    for(const rule of data.rules)if(rule[field]===existing.tag)rule[field]=t.tag;
    if(key==='outbounds')for(const pool of data.balancers)pool.selector=pool.selector.map(s=>s===existing.tag?t.tag:s);
   }
  }
  if(existing)data[key][i]=t;else data[key].push(t);stage();
 });
 if(key==='outbounds')setOutboundMode(form);
}

function overview(){
 const title=pageHead('Overview',host?'Local host · Updated '+when(host.sampled):'Local host',btn(icon('refresh')+' Refresh','refresh')+quickShortcut())+profileStart();
 if(!host)return title+'<div class="card live-card">Host readings are unavailable. Check the Linux monitoring service.</div>';
 const x=inventory.running?(host.services.xray||{}):null;
 return title+`<div class="overview-bento">
  <article class="card node-banner"><div class="node-profile">${nodePicture()}<div class="node-state"><h3>Xray process</h3>
  <span class="healthy ${x?'':'missing'}"><i></i>${processState()}</span></div></div>
  <div class="node-specs">${stat('Host uptime',duration(host.uptime))}${stat('Xray uptime',duration(x?.uptime))}${stat('Xray memory',bytes(x?.rss))}${stat('Nodal memory',bytes(host.services.nodal?.rss))}</div>
  <button class="btn node-menu" data-page="xray" aria-label="Process details">${icon('chevron')}</button></article>
  <article class="card traffic-card"><div class="card-head traffic-header"><h3>Network activity</h3>${chartRange()}</div>
   ${graph()}<div class="summary-row"><span>Interface counters</span><strong>${bytes(host.traffic)}</strong></div></article>
  <article class="card resource-card"><div class="card-head"><h3>System resources</h3>${btn('CPU history','cpu','small ghost')}</div>
   <div class="resource-stack">${vital('CPU usage','cpu',host.cpu==null?'—':host.cpu+'%',host.cores+' logical CPUs',host.cpu||0,'Host load')}${meter('Memory','memory')}${meter('Disk usage','disk')}${meter('Swap','swap')}</div></article>
  ${shortcutStrip()}
  <section class="inbound-activity"><div class="section-title"><h2>Inbound activity</h2><button class="btn ghost small" data-page="inbounds">See all ${icon('chevron')}</button></div>
  ${inventory.state==='ready'?table(inventory.items.slice(0,3)):stateMessage()}</section></div>`;
}

function processState(){return inventory.running?'Running':inventory.paused?'Paused':'Stopped'}
function processesView(){
 const x=inventory.running?host?.services.xray:null;
 const head=pageHead('Xray','Engine and network settings',btn(icon('refresh')+' Refresh','refresh')+btn(icon('config')+' View config','config','primary'));
 if(inventory.state!=='ready')return head+stateMessage();
 return head+`<div class="panel-grid">
 <section class="card live-card"><div class="card-head"><h3>Xray-core</h3><span class="state-label ${inventory.running?'ok':''}">${processState()}</span></div>
 ${stat('Version',esc(statusInfo.xrayVersion||'Unavailable'))}${stat('Uptime',duration(x?.uptime))}${stat('Memory',bytes(x?.rss))}
 <div class="actions">${inventory.paused?actionBtn('Start Xray','resume',null,null,'primary'):
 actionBtn('Restart Xray','restart')+actionBtn('Stop Xray','pause',null,null,'danger')}</div></section>
 <section class="card live-card"><h3>General</h3>${stat('Log level',esc(inventory.prefs.level))}
 ${stat('Domain strategy',esc(inventory.prefs.strategy))}${stat('Configuration revision',inventory.revision)}
 <div class="actions">${actionBtn('Configure','core')}${btn('Activity log','events')}${btn('Geo data','guide:geo')}</div></section>
 </div>${routingView()}`;
}
function expiryText(role){
 const seconds=statusInfo.certificates?.[role];
 if(!seconds)return 'Unavailable';
 const days=Math.ceil((seconds*1000-Date.now())/86400000);
 return `<span class="${days<15?'warn':''}">${new Date(seconds*1000).toLocaleDateString()} · ${days<=0?'Expired':days+'d left'}</span>`;
}
function settingsView(){
 const head=pageHead('Settings','Nodal'+(statusInfo.version?' · '+esc(statusInfo.version):''),btn(icon('refresh')+' Refresh','refresh')+btn(icon('server')+' Server commands','guide','primary'));
 if(inventory.state!=='ready')return head+stateMessage();
 const panel=statusInfo.panel,publicAccess=inventory.listen==='0.0.0.0',p=panelPreferences();
 return head+`<div class="panel-grid">
 <section class="card live-card"><h3>Console access</h3>
 ${stat('This session',statusInfo.secure?'HTTPS':'Local HTTP')}
 ${stat('HTTPS panel',esc(panel||'Off'))}
 ${panel?stat('Certificate expires',expiryText('panel')):''}
 ${stat('Recovery address','127.0.0.1:8765')}
 <div class="actions">${btn(panel?'Manage HTTPS':'Set up HTTPS','guide:panel')}</div></section>
 <section class="card live-card"><h3>Client access</h3>
 ${stat('TLS domain',esc(inventory.domain||'Setup required'))}
 ${inventory.domain?stat('Certificate expires',expiryText('clients')):''}
 ${stat('Listener policy',publicAccess?'Public':'Loopback only')}
 ${stat('HTTPS subscriptions',inventory.subscriptions?'Port '+inventory.subscriptionPort:'Off')}
 <div class="actions">${btn('TLS and listener ports','guide:clients')}</div></section>
 <section class="card live-card"><h3>Subscriptions</h3>
 ${stat('Profile title',esc(p.subTitle))}
 ${stat('URL path','/'+esc(p.subPath)+'/')}
 ${stat('Update interval',p.subUpdateHours+(p.subUpdateHours===1?' hour':' hours'))}
 ${stat('Profile URL format',p.subEncode?'Base64':'Plain text')}
 <div class="actions">${actionBtn('Subscription settings','feeds')}</div></section>
 <section class="card live-card"><h3>Session</h3>
 ${stat('Authentication','6-digit PIN')}
 ${stat('This session locks at',deadline?when(deadline/1000):'—')}
 ${stat('Future sessions',p.sessionMinutes+' minutes')}
 ${hint('Reloading also locks the console. Locking clears private links and unsaved routing changes.')}
 <div class="actions">${btn(icon('lock')+' Lock now','lock')}${actionBtn('Session length','session')}${btn('Reset PIN','guide:security')}</div></section>
 <section class="card live-card"><h3>Appearance</h3><div class="actions">${['light','dark','oled'].map(x=>btn(x==='oled'?'OLED':x[0].toUpperCase()+x.slice(1),'theme-'+x,x===document.documentElement.dataset.theme?'primary':'')).join('')}</div>
 ${stat('Inbounds per page',pageSize())}${stat('Expiration warning',inventory.prefs.expireDiff?inventory.prefs.expireDiff+' days':'Off')}
 ${stat('Low traffic warning',inventory.prefs.trafficDiff?inventory.prefs.trafficDiff+' GiB':'Off')}
 <div class="actions">${actionBtn('Display preferences','prefs')}</div></section>
 <section class="card live-card"><h3>Maintenance</h3>
 ${hint('Review panel activity here. Manage backups, certificate renewal and the service journal on the server.')}
 <div class="actions">${btn('Activity log','events')}${btn('Service journal','guide:service')}</div>
 <div class="actions">${btn('Backup and restore','guide:backup')}${btn('Certificates','guide:certs')}</div></section>
 </div>`;
}
function hostDetails(){
 if(!host)return dialog('Host details',hint('Host readings are unavailable.'));
 const info=[['Kernel',esc(host.kernel||'—')],['Logical CPUs',host.cores],['Load · 1, 5, 15 min',host.load?.map(v=>v.toFixed(2)).join(' / ')||'—'],
  ['TCP sockets',host.tcp??'—'],['UDP sockets',host.udp??'—'],['Received',bytes(host.received)],['Sent',bytes(host.sent)],
  ['Nodal uptime',duration(host.services.nodal?.uptime)],['Nodal threads',host.threads??'—'],['Nodal memory',bytes(host.services.nodal?.rss)]];
 dialog('Host details',`<div class="native-detail"><div class="stat-list">${info.map(s=>stat(...s)).join('')}</div>
 ${hint('Interface counters exclude loopback. Virtual interfaces can count the same traffic more than once.')}
 <div class="actions">${btn('CPU history','cpu')}${btn('Activity log','events')}</div></div>`);
}
function clientTLSGuide(){
 const panel=statusInfo.panel,missing=needsClientTLS();
 return `<div class="client-instructions">
 ${missing?`<strong>Run this on the server over SSH</strong>
 <code class="command-line">sudo nodal setup</code>
 ${hint(panel?'Choose y to reuse the HTTPS panel’s hostname and certificate for clients, including renewals. Choose advanced to use a separate certificate.':
  'Choose Let’s Encrypt for a domain, Cloudflare DNS or an existing certificate. The panel and clients can share one certificate. Choose Advanced Setup for separate domains.')}
 ${hint('The standard Let’s Encrypt option needs DNS pointing to the server and public TCP port 80 for issuance and renewal.')}
 ${hint('Choose public access for remote devices or local access for this server only. The panel has separate IP settings and always requires a PIN.')}
 ${hint('On an empty server, setup can create the first VLESS client. After setup, unlock the console again. Open Profile QR, choose Quick create or enable a saved client in Inbounds.')}`:
 `${hint('Client TLS is configured for '+inventory.domain+'. The HTTPS panel keeps its own access rules.')}
 <strong>Allow remote clients</strong>
 <code class="command-line">sudo nodal visibility public</code>
 ${hint('This exposes listeners using the default address and any enabled subscriptions. Allow only the intended ports through the firewall. A listener set to loopback stays local.')}`}
 <details class="fold"><summary>Other server commands</summary><div>
 ${panel&&missing?`<code class="command-line">sudo nodal clients-from-panel</code>
 ${hint('Reuse the panel certificate with local access and subscriptions off.')}`:''}
 ${hint('Replace DOMAIN, FULLCHAIN and KEY to import a separate certificate. These commands may restart Nodal and lock the console.')}
 <code class="command-line">sudo nodal clients DOMAIN FULLCHAIN KEY 0 local</code>
 ${hint('Choose an unused HTTPS port for subscriptions, or 0 to turn them off.')}
 <code class="command-line">sudo nodal subscriptions 9443</code></div></details></div>`;
}
function guide(which){
 if(which==='clients')return dialog('Client TLS and subscriptions',clientTLSGuide(),true);
 const sections=[
 ['panel','HTTPS panel','Replace DOMAIN, FULLCHAIN and KEY with the host name and certificate paths. Use any for access from all IPv4 addresses or replace ADMIN_IP with your trusted address. With any, everyone who can reach the port can try the PIN. Check the host and provider firewall rules. SLUG must be 8–48 letters, digits, hyphens or underscores. Use / to reset the panel path. The private recovery address stays unchanged.',[
   'sudo nodal setup','sudo nodal panel DOMAIN FULLCHAIN KEY --allow ADMIN_IP --port 54321',
   'sudo nodal allow any','sudo nodal allow ADMIN_IP','sudo nodal port 54321','sudo nodal base-path SLUG','sudo nodal base-path /','sudo nodal panel-off']],
 ['clients','Client TLS and subscriptions'],
 ['certs','Certificate management','The Certbot commands below require a reachable port 80 and DNS pointing to this host. Requesting a certificate means accepting the certificate authority’s terms.',[
   'sudo nodal certbot panel DOMAIN --allow ADMIN_IP --port 54321 --email EMAIL',
   'sudo nodal certbot clients DOMAIN --sub-port 9443 --visibility local --email EMAIL',
   'sudo nodal certs','sudo nodal renew']],
 ['security','PIN and recovery','Reset the PIN at the hidden prompt on the host. For recovery, run the SSH command on your computer and open http://127.0.0.1:8765.',[
   'sudo nodal reset-pin','ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 USER@HOST']],
 ['backup','Backup and restore','Keep backups private. A restore replaces the PIN, credentials, settings and data. Use the server menu to review the restore before confirming.',[
   'sudo nodal backup','sudo nodal backups','sudo nodal']],
 ['geo','GeoIP and GeoSite','For geographic routing rules, install local datasets with the server menu. Verify the expected SHA-256 digest with the publisher before importing.',[
   'sudo nodal geo status','sudo nodal geo install --help']],
 ['service','Service and logs','Check the service and the system journal on the host. Logs can contain sensitive information.',[
   'sudo nodal status','sudo nodal doctor','sudo nodal logs -n 100','sudo nodal restart-xray','sudo nodal update --help']]
 ];
 dialog('Server commands',`<div class="native-detail">${hint('Run sudo nodal on the server for the interactive menu. Replace uppercase placeholders before using any command. Network changes may restart Nodal.')}
 ${sections.map(([id,title,note,commands])=>`<details class="fold" ${id===which?'open':''}><summary>${title}</summary>
 ${id==='clients'?clientTLSGuide():'<div>'+hint(note)+commands.map(cmd=>`<code class="command-line">${esc(cmd)}</code>`).join('')+'</div>'}</details>`).join('')}</div>`,true);
}
function eventRows(events){
 return events.map(e=>`<li><span>${esc(e.action.replaceAll('-',' '))}<small>${dateTime(e.time*1000)}</small></span>
 <strong class="${e.ok?'ok':'warn'}">${e.ok?'Success':'Failed'}</strong></li>`).join('')||'<li>No matching activity.</li>';
}
function eventsView(events){
 dialog('Activity log',`<div class="native-detail">
 ${hint('Recent console actions since Nodal started. Use Server commands for the full service journal.')}
 <div class="event-filters"><select id="eventLimit" aria-label="Maximum entries">${options(20,{10:'10 entries',20:'20 entries',50:'50 entries',100:'100 entries',500:'500 entries'})}</select>
 <select id="eventFilter" aria-label="Action result">${options('all',{all:'All results',ok:'Success',failed:'Failed'})}</select></div>
 <ul id="events" class="event-list">${eventRows(events.slice(0,20))}</ul>
 <div class="actions">${btn(icon('refresh')+' Refresh','events')}<button class="btn" id="downloadEvents">Download</button>${btn('Service journal','guide:service','ghost')}</div></div>`,true);
 const filter=$('#eventFilter'),limit=$('#eventLimit'),save=$('#downloadEvents');
 const selected=()=>events.filter(e=>filter.value==='all'||e.ok===(filter.value==='ok')).slice(0,Number(limit.value));
 if(filter&&limit&&save){
  filter.onchange=limit.onchange=()=>{$('#events').innerHTML=eventRows(selected())};
  save.onclick=()=>download('nodal-events.json',pretty(selected()));
 }
}
function configView(config){
 const info='Generated from saved settings. Credentials are redacted. This file is for inspection and does not include unapplied drafts.';
 dialog('Generated configuration',`<div class="native-detail share-sheet">${hint(info)}
 <select id="configSection" aria-label="Configuration section">${options('all',{all:'All settings',inbounds:'Inbounds',outbounds:'Outbounds',routing:'Routing',...(config.dns?{dns:'DNS'}:{})})}</select>
 <textarea class="code-view" id="shareValue" aria-label="Generated Xray configuration" spellcheck="false" readonly>${esc(pretty(config))}</textarea>
 ${copyAndDownload('nodal-config-redacted.json')}</div>`,true);
 const section=$('#configSection');
 if(section)section.onchange=()=>{
  $('#shareValue').value=pretty(section.value==='all'?config:config[section.value]);
  $('#copyLink').textContent='Copy';
 };
 wireCopy();
}
async function inspect(path){
 const session=token;
 dialog(path==='events'?'Activity log':'Generated configuration','<p role="status">Loading…</p>');
 const sheet=sheetCounter;
 try{
  const data=await request(path);
  if(token!==session||sheet!==sheetCounter)return;
  if(path==='events')eventsView(data.events);else configView(data);
 }catch(e){
  if(token!==session)return;
  if(e.status===401)return lockConsole();
  if(sheet!==sheetCounter)return;
  dialog('Could not load details',hint(e.message||'Check the server connection and retry.')+btn('Retry',path));
 }
}
function announce(message){
 const region=$('#feedback');
 if(!region)return;
 region.textContent=message;region.hidden=false;
 clearTimeout(announce.timeout);
 announce.timeout=setTimeout(()=>{region.hidden=true;region.textContent=''},3200);
}

function render(){
 if(consoleLocked)return;
 const message=error||inventory.warning;
 const access=needsClientTLS()?clientTLSNotice(statusInfo.panel?
  'Reuse the panel certificate to enable clients.':
  'Set up a certificate to enable clients.'):
  inventory.listen==='127.0.0.1'&&page==='inbounds'?clientTLSNotice('Client listeners are local only. Allow remote access on the server to connect from other devices.'):'';
 screenEl.innerHTML=(message?'<div class="notice" role="status">'+esc(message)+'</div>':'')+access+({overview,inbounds:inboundView,xray:processesView,settings:settingsView})[page]();
 $$('#nav button').forEach(b=>{b.classList.toggle('active',b.dataset.page===page);if(b.dataset.page===page)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});
 initCharts(screenEl);
}
async function request(path,body,key=token){
 const headers={};
 if(key)headers.Authorization='Bearer '+key;
 if(body)headers['Content-Type']='application/json';
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),20000);
 try{
  const response=await fetch('api/'+path,{method:body?'POST':'GET',headers,body:body?JSON.stringify(body):undefined,cache:'no-store',signal:controller.signal});
  if(!response.ok){const info=await response.json().catch(()=>({}));throw Object.assign(new Error(info.message||''),{status:response.status})}
  return await response.json();
 }finally{clearTimeout(timeout)}
}
async function refresh(manual=false,includeInbounds=true){
 const id=++sequence;
 try{
  const [status,data]=await Promise.all([request('status'),includeInbounds?request('inbounds'):null]);
  if(id!==sequence||consoleLocked)return;
  host=status.host;statusInfo=status;
  if(data)inventory=data;
  lastPoll=Date.now();error='';
 }catch(e){
  if(id!==sequence||consoleLocked)return;
  if(e.status===401){lockConsole();return}
  error='Connection interrupted. Readings may be out of date.';
 }
 if(manual||(!layer.open&&page!=='settings'&&!screenEl.contains(document.activeElement)&&!$('.line-chart-plot:hover')))render();
}
function lockConsole(){
 const old=token;sequence++;token='';deadline=0;clearInterval(timer);clearTimeout(expiry);
 closeSheet();screenEl.innerHTML='';
 statusInfo={};routingDraft=null;autoInbounds=0;lastPoll=0;
 const feedback=$('#feedback');if(feedback){feedback.hidden=true;feedback.textContent='';clearTimeout(announce.timeout)}
 host=null;inventory={state:'off'};page='overview';error='';saving=false;query='';filter='all';offset=0;
 consoleLocked=true;finishUnlockSweep(false);resetPIN(true);window.scrollTo(0,0);
 if(old)request('lock',{},old).catch(()=>{});
}
function startSession(session){
 token=session.token;deadline=Date.now()+session.seconds*1000;
 finishOpening();const origin=unlockOrigin();consoleLocked=false;resetPIN();window.scrollTo(0,0);
 expiry=setTimeout(lockConsole,session.seconds*1000);

 timer=setInterval(()=>{
  if(Date.now()>=deadline)return lockConsole();
  if(document.hidden||busy||saving||layer.open||unlockSweepActive)return;
  if(['overview','xray'].includes(page)||(page==='inbounds'&&autoInbounds&&Date.now()-lastPoll>=autoInbounds*1000-500))refresh(false,true);
 },5000);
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
const choices=[['Host details','host','server'],['Activity log','events','logs'],['Generated configuration','config','config'],
 ['Server commands','guide','menu'],['Backup and restore','guide:backup','backup'],['Set up panel HTTPS','guide:panel','lock'],['Set up client TLS','guide:clients','lock'],['Import inbound','edit:import','plus'],
 ['Subscription settings','edit:feeds','settings'],['Session length','edit:session','lock'],
 ['Quick create','edit:quick','plus'],['New inbound','edit:new','plus'],['Overview','overview','overview'],['Inbounds','inbounds','inbounds'],['Xray','xray','xray'],['Settings','settings','settings'],['CPU history','cpu','history'],['Refresh','refresh','refresh'],['Appearance','theme','sun'],['Lock console','lock','lock']];
function commands(q=''){
 return choices.filter(([label])=>label.toLowerCase().includes(q.toLowerCase())).map(([label,key,glyph])=>'<button class="row-btn" data-action="'+key+'">'+icon(glyph)+label+'</button>').join('')||'<p>No matches</p>';
}
function act(a){
 if(a==='guide:clients'&&!consoleLocked&&layer.open&&$('#clientTLSHelp')){
  const help=$('#clientTLSHelp');
  help.hidden=!help.hidden;
  help.innerHTML=help.hidden?'':clientTLSGuide();
  $('#layer [aria-controls="clientTLSHelp"]').setAttribute('aria-expanded',String(!help.hidden));
  if(!help.hidden)help.scrollIntoView({block:'nearest'});
  return;
 }
 if(layer.open)closeSheet();
 if(a==='close')return;
 if(a==='theme')return dialog('Appearance','<div class="actions">'+btn('Light','theme-light')+btn('Dark','theme-dark')+btn('OLED','theme-oled')+'</div>');
 if(a.startsWith('theme-')){setTheme(a.slice(6));render();return}
 if(consoleLocked||unlockSweepActive)return;
 if(a.startsWith('edit:'))return editAction(a);
 if(a.startsWith('route:'))return routeAction(a);
 if(a==='host')return hostDetails();
 if(a==='events'||a==='config')return inspect(a);
 if(a==='guide'||a.startsWith('guide:'))return guide(a.split(':')[1]);
 if(Object.hasOwn(names,a)){
  page=a;render();window.scrollTo(0,0);
  refresh(a==='settings',true);
  return
 }
 if(a==='lock')return lockConsole();
 if(a==='refresh')return refresh(true);
 if(a==='command'||a==='operations'){
  dialog(a==='command'?'Search':'Operations',(a==='command'?'<input type="search" id="commands" placeholder="Search commands" aria-label="Commands">':'')+'<div id="search-results">'+commands()+'</div>');
  $('#commands')?.focus();return
 }
 if(a==='cpu')return cpuDetails();
 if(a==='next'||a==='prev'){offset+=a==='next'?pageSize():-pageSize();$('#rows').innerHTML=list()}
}
document.addEventListener('change',e=>{
 if(e.target.id==='cpuRange'){cpuRange=e.target.value;$('#cpuPlot').innerHTML=graph('cpu');initCharts(layer)}
 if(e.target.id==='networkRange'){range=e.target.value;render()}
 if(e.target.id==='refreshInterval'){autoInbounds=Number(e.target.value);if(autoInbounds)refresh(true)}
});
document.addEventListener('input',e=>{
 if(e.target.id==='commands')$('#search-results').innerHTML=commands(e.target.value);
 if(e.target.id==='find'||e.target.id==='state'){
  query=$('#find').value;filter=$('#state').value;offset=0;$('#rows').innerHTML=list();
 }
});
document.addEventListener('click',e=>{
 const b=e.target.closest('button');
 if(!b)return;
 const a=b.dataset.page||b.dataset.action;
 if(a)act(a);
});
document.addEventListener('keydown',e=>{
 if(e.key==='k'&&(e.ctrlKey||e.metaKey)&&!consoleLocked&&!layer.open){e.preventDefault();act('command')}
 if(e.key==='Enter'&&e.target.id==='commands')$('#search-results button')?.click()
});
window.addEventListener('pagehide',()=>{if(!consoleLocked)lockConsole()});
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!consoleLocked&&Date.now()>=deadline)lockConsole()});
layer.oncancel=()=>{sheetCounter++;layer.innerHTML=''};
restoreAppearance();initAuth();initOpening();
