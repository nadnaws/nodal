'use strict';
const $=(sel,base=document)=>base.querySelector(sel), $$=(sel,base=document)=>Array.from(base.querySelectorAll(sel));
const iconPaths={"nodal":"<path d=\"M4 18V8m0 5c0-6 10-6 10 0v5M17 18h4\"/>","overview":"<rect x=\"3\" y=\"3\" width=\"7\" height=\"8\" rx=\"1.5\"/><rect x=\"14\" y=\"3\" width=\"7\" height=\"5\" rx=\"1.5\"/><rect x=\"3\" y=\"15\" width=\"7\" height=\"6\" rx=\"1.5\"/><rect x=\"14\" y=\"12\" width=\"7\" height=\"9\" rx=\"1.5\"/>","inbounds":"<path d=\"M4 12h10m-4-4 4 4-4 4\"/><rect x=\"15\" y=\"4\" width=\"6\" height=\"16\" rx=\"2\"/>","settings":"<circle cx=\"12\" cy=\"12\" r=\"3\"/><path d=\"m12 2 1.2 3.1 3 .8 2.5-2 2 3.5-2.6 2 .2 3.2 2.6 2-2 3.5-3.1-1.2-2.5 1.8L12 22l-2-2.6-3-.9-2.6 1.3-2-3.5 2.4-2 .1-3.2-2.5-2 2-3.5 2.7 1.2 2.4-1.7L12 2Z\"/>","xray":"<path d=\"M5 6h14M5 12h14M5 18h14\"/><circle cx=\"9\" cy=\"6\" r=\"2\" fill=\"var(--sidebar)\"/><circle cx=\"15\" cy=\"12\" r=\"2\" fill=\"var(--sidebar)\"/><circle cx=\"9\" cy=\"18\" r=\"2\" fill=\"var(--sidebar)\"/>","logs":"<rect x=\"5\" y=\"3\" width=\"14\" height=\"18\" rx=\"2\"/><path d=\"M9 8h6m-6 4h6m-6 4h4\"/>","backup":"<path d=\"M5 7h14v12H5zM4 7V4h16v3M10 11h4\"/><path d=\"M12 11v4m-2-2 2 2 2-2\"/>","version":"<path d=\"M4 12a8 8 0 1 1 2.8 6.1M4 12V6m0 6h6\"/>","server":"<rect x=\"4\" y=\"4\" width=\"16\" height=\"7\" rx=\"2\"/><rect x=\"4\" y=\"13\" width=\"16\" height=\"7\" rx=\"2\"/><path d=\"M8 7.5h.1m-.1 9h.1m4-9h4m-4 9h4\"/>","sun":"<circle cx=\"12\" cy=\"12\" r=\"4\"/><path d=\"M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M19 5l-1.5 1.5m-11 11L5 19\"/>","moon":"<path d=\"M21 13.7A8.8 8.8 0 0 1 10.3 3 9 9 0 1 0 21 13.7Z\"/>","cpu":"<rect x=\"6\" y=\"6\" width=\"12\" height=\"12\" rx=\"2\"/><path d=\"M9 2v4m6-4v4M9 18v4m6-4v4M2 9h4m-4 6h4m12-6h4m-4 6h4\"/>","memory":"<rect x=\"3\" y=\"7\" width=\"18\" height=\"10\" rx=\"2\"/><path d=\"M7 10v4m5-4v4m5-4v4M7 17v3m5-3v3m5-3v3\"/>","disk":"<rect x=\"4\" y=\"4\" width=\"16\" height=\"16\" rx=\"3\"/><circle cx=\"12\" cy=\"12\" r=\"4\"/><path d=\"m12 12 4-4\"/>","swap":"<path d=\"M5 8h14l-3-3m3 3-3 3M19 16H5l3 3m-3-3 3-3\"/>","config":"<path d=\"m9 5-5 7 5 7m6-14 5 7-5 7M14 4l-4 16\"/>","history":"<path d=\"M4 12a8 8 0 1 1 2.8 6.1M4 12V6m0 6h6M12 8v5l3 2\"/>","refresh":"<path d=\"M20 11a8 8 0 1 0-2.1 6M20 11V5m0 6h-6\"/>","plus":"<path d=\"M12 5v14M5 12h14\"/>","menu":"<path d=\"M4 6h16M4 12h16M4 18h16\"/>","more":"<circle cx=\"5\" cy=\"12\" r=\"1\"/><circle cx=\"12\" cy=\"12\" r=\"1\"/><circle cx=\"19\" cy=\"12\" r=\"1\"/>","chevron":"<path d=\"m9 18 6-6-6-6\"/>"};
Object.assign(iconPaths,{lock:iconPaths.lock||'<rect x="5" y="10" width="14" height="11" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',save:'<path d="M5 4h12l3 3v13H4V4z"/><path d="M8 4v6h8V4M8 20v-6h8v6"/>',stop:'<rect x="6" y="6" width="12" height="12" rx="2"/>',up:'<path d="m6 11 6-6 6 6M12 5v15"/>'});
iconPaths.down='<path d="m6 13 6 6 6-6M12 19V5"/>';
iconPaths.oled='<circle cx="12" cy="12" r="8"/><path d="M12 4v16a8 8 0 0 0 0-16Z" fill="currentColor"/>';
Object.assign(iconPaths,{
 "Overview": "<rect x=\"3\" y=\"3\" width=\"7\" height=\"7\" rx=\"1.6\"/><rect x=\"14\" y=\"3\" width=\"7\" height=\"7\" rx=\"1.6\"/><rect x=\"3\" y=\"14\" width=\"7\" height=\"7\" rx=\"1.6\"/><rect x=\"14\" y=\"14\" width=\"7\" height=\"7\" rx=\"1.6\"/>",
 "Inbounds": "<path d=\"M4 6.5 7 3h10l3 3.5L22 14v5a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-5z M2 14h6l2 3h4l2-3h6 M12 6v6m-3-3 3 3 3-3\"/>",
 "Clients": "<path d=\"M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M9 11a4 4 0 1 0 0-8 4 4 0 1 0 0 8 M16 3.5a4 4 0 0 1 0 7.5m2 4a4 4 0 0 1 4 4v2\"/>",
 "Xray": "<path d=\"M2 12h5l3.2-9 4.1 18 3.1-9H22\"/>",
 "Activity": "<path d=\"M3 5v5h5 M3.5 10a9 9 0 1 1 .9 7 M12 7v5l3 2\"/>",
 "Settings": "<path d=\"M10 2h4l.8 2.6 2 .95 2.4-1.1 2.2 3.8-1.9 1.9.1 3.2 1.8 2.1-2.1 3.8-2.8-.9-1.8 1.1L14 22h-4l-.8-2.7-2-1-2.5 1-2.1-3.8L4.5 13v-2L2.6 8.5l2.1-3.8 2.6.95 1.9-1.2Z M15.4 12a3.4 3.4 0 1 1-6.8 0 3.4 3.4 0 1 1 6.8 0\"/>",
 "search": "<path d=\"M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 15.6l5.2 5.2\"/>",
 "plus": "<path d=\"M12 4v16M4 12h16\"/>",
 "down": "<path d=\"M12 3v17m-7-7 7 7 7-7\"/>",
 "up": "<path d=\"M12 21V4m-7 7 7-7 7 7\"/>",
 "sort": "<path d=\"M6 17V4M2 8l4-4 4 4m8-1v13m-4-4 4 4 4-4\"/>",
 "expand": "<path d=\"M4 9V4h5M15 4h5v5m0 6v5h-5M9 20H4v-5\"/>",
 "filter": "<path d=\"M3 7h4m4 0h10M3 17h10m4 0h4 M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0\"/>",
 "dense": "<path d=\"M4 5h16M4 10h16M4 15h16M4 20h16\"/>",
 "loose": "<path d=\"M4 4h16M4 12h16M4 20h16\"/>",
 "pause": "<path d=\"M9 6v12M15 6v12\" stroke-width=\"2.7\"/>",
 "play": "<path d=\"m8 5 11 7-11 7z\" fill=\"currentColor\"/>",
 "more": "<g fill=\"currentColor\" stroke=\"none\"><circle cx=\"4\" cy=\"12\" r=\"2\"/><circle cx=\"12\" cy=\"12\" r=\"2\"/><circle cx=\"20\" cy=\"12\" r=\"2\"/></g>",
 "chevron": "<path d=\"m9 6 6 6-6 6\"/>",
 "lock": "<rect x=\"4.5\" y=\"10\" width=\"15\" height=\"11\" rx=\"2.5\"/><path d=\"M8 10V7a4 4 0 1 1 8 0v3M12 14v3\"/>",
 "moon": "<path d=\"M21 14a9 9 0 1 1-11-11 9 9 0 0 0 11 11Z\"/>",
 "sun": "<path d=\"M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5M17.5 17.5 19 19M5 19l1.5-1.5M17.5 6.5 19 5\"/>",
 "copy": "<rect x=\"8\" y=\"8\" width=\"13\" height=\"13\" rx=\"2\"/><path d=\"M16 5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2\"/>",
 "close": "<path d=\"M6 6l12 12M18 6 6 18\"/>",
 "refresh": "<path d=\"M21 3v6h-6M3 21v-6h6 M4 9a8.6 8.6 0 0 1 15-3l2 3M3 15l2 3a8.6 8.6 0 0 0 15-3\"/>",
 "server": "<rect x=\"3\" y=\"3\" width=\"18\" height=\"7\" rx=\"2\"/><rect x=\"3\" y=\"14\" width=\"18\" height=\"7\" rx=\"2\"/><path d=\"M7 6.5h1M7 17.5h1\"/>",
 "edit": "<path d=\"M4 16 16.5 3.5a2 2 0 0 1 3 0l1 1a2 2 0 0 1 0 3L8 20l-5 1zM15 5l4 4\"/>",
 "link": "<path d=\"M10 14a5 5 0 0 0 7 0l3-3a5 5 0 1 0-7-7l-1 1M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1\"/>",
 "download": "<path d=\"M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5\"/>",
 "trash": "<path d=\"M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7\"/>",
 "VLESS": "<path d=\"m2 4 7.5 16h4L6.2 4Zm7.1 0L14 14.6 19.1 4h-4.5l-.6 1.6L13.3 4Z\" stroke=\"none\" fill=\"currentColor\" transform=\"translate(1.2 0)\"/>",
 "VMess": "<path d=\"M3 5l9 15 9-15H3Zm5.4 0L12 11l3.6-6\"/>",
 "Trojan": "<path d=\"M12 2.7c3.5 2.6 6 2.8 8 3.2v5.3c0 5-4.6 8.7-8 10.3-3.5-1.6-8-5.3-8-10.3V5.9c2-.4 4.5-.6 8-3.2Z M9 11.6l2.1 2.2 4.2-4.3\"/>",
 "Shadowsocks": "<path d=\"m2 10 20-7-7 18-4-7-9-4ZM11 14 22 3M11 14l-3 5 1-6\"/>",
 "addUser": "<path d=\"M14 20v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M12 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M19 7v6m-3-3h6\"/>",
 "qr": "<path d=\"M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h3v3h-3ZM21 14v4M14 21h3m4 0h-.1\"/>",
 "launch": "<path d=\"M6 18 18 6M6 6h12v12\"/>",
 "bolt": "<path d=\"M14 2 4 14h7l-1 8 10-12h-7Z\"/>"
});
iconPaths.routing='<path d="M5 17V9a4 4 0 0 1 4-4h10M15 1l4 4-4 4M5 13h10a4 4 0 0 1 4 4v3m-3-3 3 3 3-3"/><circle cx="5" cy="19" r="2"/>';
iconPaths.grip='<path d="M9 6h0m6 0h0m-6 6h0m6 0h0m-6 6h0m6 0h0" stroke-width="3.2"/>';
const icon=(name)=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(iconPaths[name]||'')+'</svg>';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const btn=(label,action,cls='')=>`<button type="button" class="btn ${cls}" data-action="${esc(action)}">${label}</button>`;
function pageHead(title,description,action=''){return `<div class="page-head"><div><h1>${title}</h1><p>${description}</p></div><div class="actions">${action}</div></div>`}
function stat(label,val){return `<div class="stat-row"><span>${label}</span><strong>${val}</strong></div>`}

function chartTime(i,n,duration){const seconds=Math.round(duration*60*(n-1-i)/(n-1));if(!seconds)return 'Latest';if(seconds<60)return seconds+'s ago';const min=Math.round(seconds/60);if(min>=1440)return `${Math.floor(min/1440)}d ${Math.floor(min%1440/60)}h ago`;if(min>=60)return `${Math.floor(min/60)}h ${min%60}m ago`;return `${min}m ago`}
function chart(kind='network'){const d=chartData(kind),n=d.first.length,index=n-1,x=i=>i/(n-1)*600,y=v=>180-v/d.scale*180,curve=arr=>arr.reduce((path,v,i)=>{if(i===0)return `M0,${y(v).toFixed(2)}`;const mid=((x(i-1)+x(i))/2).toFixed(2);return path+` C${mid},${y(arr[i-1]).toFixed(2)} ${mid},${y(v).toFixed(2)} ${x(i).toFixed(2)},${y(v).toFixed(2)}`},''),area=arr=>`${curve(arr)} L600,180 L0,180 Z`;let guide=100,firstY=100-d.first[index]/d.scale*100,secondY=d.second?100-d.second[index]/d.scale*100:0;const series=(name,val,color,cls)=>`<div class="traffic-number" style="--series-color:var(${color})"><small><i></i>${name}</small><strong><b class="${cls}" style="font-weight:inherit">${val.toFixed(1)}</b> <span>${d.unit}</span></strong></div>`;return `<figure class="traffic-figure" data-chart="${kind}" data-index="${index}"><div class="traffic-readout">${series(kind==='cpu'?'CPU load':'Download',d.first[index],'--accent','readout-first')}${d.second?series('Upload',d.second[index],'--accent2','readout-second'):''}<span class="traffic-time">Latest</span></div><div class="line-chart"><div class="line-chart-labels">${[d.scale,d.scale*.75,d.scale*.5,d.scale*.25,0].map(v=>`<span>${v}${kind==='cpu'?'%':''}</span>`).join('')}</div><div class="line-chart-plot" tabindex="0" role="group" aria-label="${kind==='cpu'?'CPU history':'Network traffic history'}; use left and right arrows to inspect readings"><svg viewBox="0 0 600 180" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="${kind}-download" x1="0" y1="0" x2="0" y2="1"><stop stop-color="var(--accent)" stop-opacity=".36"/><stop offset="1" stop-color="var(--accent)" stop-opacity=".015"/></linearGradient><linearGradient id="${kind}-upload" x1="0" y1="0" x2="0" y2="1"><stop stop-color="var(--accent2)" stop-opacity=".21"/><stop offset="1" stop-color="var(--accent2)" stop-opacity=".01"/></linearGradient></defs><path d="${area(d.first)}" fill="url(#${kind}-download)"/>${d.second?`<path d="${area(d.second)}" fill="url(#${kind}-upload)"/><path class="line upload-line" d="${curve(d.second)}"/>`:''}<path class="line download-line" d="${curve(d.first)}"/></svg><i class="chart-guide" style="left:${guide}%"></i><i class="chart-point first-point" style="--series-color:var(--accent);left:${guide}%;top:${firstY}%"></i>${d.second?`<i class="chart-point second-point" style="--series-color:var(--accent2);left:${guide}%;top:${secondY}%"></i>`:''}</div></div><div class="line-chart-times">${[0,1,2,3,4].map(i=>chartTime(i,5,d.duration).replace(' ago','')).map(x=>`<span>${x}</span>`).join('')}</div></figure>`}
function initCharts(base=document){$$('[data-chart]',base).forEach(figure=>{const d=chartData(figure.dataset.chart),n=d.first.length,plot=$('.line-chart-plot',figure);const show=i=>{i=Math.max(0,Math.min(n-1,i));figure.dataset.index=i;const x=i/(n-1)*100;$('.readout-first',figure).textContent=d.first[i].toFixed(1);$('.traffic-time',figure).textContent=chartTime(i,n,d.duration)+'';$('.chart-guide',figure).style.left=x+'%';const first=$('.first-point',figure);first.style.left=x+'%';first.style.top=100-d.first[i]/d.scale*100+'%';if(d.second){$('.readout-second',figure).textContent=d.second[i].toFixed(1);const second=$('.second-point',figure);second.style.left=x+'%';second.style.top=100-d.second[i]/d.scale*100+'%'}plot.setAttribute('aria-label',`${chartTime(i,n,d.duration)}: ${d.first[i]} ${d.unit}${d.second?', upload '+d.second[i]+' '+d.unit:''}. Use left and right arrows to inspect readings.`)};const move=e=>{const r=plot.getBoundingClientRect();if(r.width)show(Math.round((e.clientX-r.left)/r.width*(n-1)))};plot.onpointermove=move;plot.onpointerdown=move;plot.onpointerleave=()=>show(n-1);plot.onkeydown=e=>{if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){e.preventDefault();show(e.key==='Home'?0:e.key==='End'?n-1:Number(figure.dataset.index)+(e.key==='ArrowLeft'?-1:1))}}})}

iconPaths.eye='<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12Z"/><circle cx="12" cy="12" r="2.8"/>';
iconPaths.eyeoff='<path d="M3 3l18 18M10 6.2A13 13 0 0 1 12 6c6.5 0 10 6 10 6a15 15 0 0 1-2.4 2.9M16.7 17A11 11 0 0 1 12 18c-6.5 0-10-6-10-6a15 15 0 0 1 3.1-3.6"/>';
function setTheme(theme,remember=true){if(theme==='ultra')theme='dark';if(!['light','dark','oled'].includes(theme)||!document.documentElement)return false;document.documentElement.dataset.theme=theme;$$('[data-action="theme"]').forEach(control=>control.innerHTML=icon(theme==='light'?'sun':theme==='oled'?'oled':'moon'));if(remember){try{localStorage.setItem('nodal.monitor.theme',theme)}catch{}}return true}
function restoreAppearance(){try{setTheme(localStorage.getItem('nodal.monitor.theme')||'light',false)}catch{}}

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
 const palette=light?['#00776f','#5576dc','#006660','#00988c']:['#fff','#f9e4d7','#ffc1a4','#ff7779'];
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
let timer,expiry,sequence=0,busy=false,error='',deadline=0;
const layer=$('#layer'),screenEl=$('#screen');
const names={overview:'Overview',inbounds:'Inbounds',clients:'Clients',routing:'Routing',activity:'Activity',xray:'Xray',settings:'Settings'};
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
function sheetContent(markup){
 // Keep the live region when replacing or closing a modal that showed a toast.
 const region=$('#feedback');
 if(region&&layer.contains(region))layer.before(region);
 layer.innerHTML=markup;
}
function closeSheet(){
 sheetCounter++;
 if(layer.open)layer.close();
 sheetContent('');
}
function dialog(title,body,wide=false){
 sheetCounter++;
 layer.classList.toggle('wide',wide);
 sheetContent(`<div class="card-head"><h2 id="dialog-title">${esc(title)}</h2><button type="button" class="btn icon-btn" data-action="close" aria-label="Close">×</button></div>${body}`);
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
function profileAdvice(r){
 const advice=r.compatibility;
 if(!advice)return '';
 const labels={recommended:'Recommended',check:'Check app support',limited:'Limited support'};
 return `<div class="profile-advice"><strong class="state-label ${advice.level==='recommended'?'ok':'warn'}">${esc(labels[advice.level])}</strong>
 ${hint(advice.note)}${advice.tips?.length?`<details><summary>Import tips</summary><ul>${advice.tips.map(t=>'<li>'+esc(t)+'</li>').join('')}</ul></details>`:''}</div>`;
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
 ${profileAdvice(r)}
 ${local?clientTLSNotice('Local access only. Other devices cannot reach this port.',true):''}
 <div class="actions share-formats">${shareActions(r,c,current)}${actionBtn('Client details','details',r,c)}</div></div>`);
 wireCopy();
}
async function presentShare(payload,created=false,notice=''){
 const r=inventory.items.find(row=>row.id===payload.id),c=r?.clients.find(user=>user.id===payload.client);
 if(!c)return dialog('Profile unavailable',hint('Refresh Inbounds and check the client before sharing.')+btn('Refresh','refresh'));
 dialog(created?'Profile created':'Client profile','<p role="status">Preparing your profile…</p>');
 const session=token,sheet=sheetCounter;
 try{
  const data=await request('manage',payload);
  if(session!==token||sheet!==sheetCounter)return;
  showShare(data,payload.subscription,payload.format,r,c);
  if(notice)announce(notice);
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
const reservedPorts=[8765,18765];
const inboundPortHelp='Use 1–65535. Nodal reserves 8765 and 18765.';
const inboundPortHint=`<p class="hint" id="inboundPortHint" role="status">${inboundPortHelp}</p>`;
const inboundPortField=(title,value,quick=false)=>field('port',title,value,'number',
 'min="1" max="65535" aria-describedby="inboundPortHint" '+(quick?'placeholder="Automatic"':'required'));
function validInboundPort(port){
 return Number.isInteger(port)&&port>=1&&port<=65535&&!reservedPorts.includes(port);
}
function inboundPort(data,automatic=false){
 const value=data.get('port');
 if(automatic&&value==='')return 0;
 const port=Number(value);
 if(!validInboundPort(port))throw new Error(inboundPortHelp);
 return port;
}
function wireInboundPort(form,network){
 const input=form.elements.port,help=$('#inboundPortHint');
 const update=()=>{
  const port=Number(input.value),net=form.elements.network?.value||network;
  input.setCustomValidity(input.value&&!validInboundPort(port)?inboundPortHelp:'');
  const warn=port===80&&!['kcp','hysteria'].includes(net);
  const message=inboundPortHelp+(warn?' Standalone Certbot needs TCP port 80 free for certificate issuance and renewal.':'');
  if(help.textContent!==message)help.textContent=message;
 };
 input.oninput=update;
 update();
 return update;
}
function nextFreePort(start=8443){
 const reserved=new Set([...reservedPorts,inventory.subscriptionPort,Number(statusInfo.panel?.match(/:(\d+)(?:\/|$)/)?.[1]),...inventory.items.map(i=>i.port)]);
 // Low ports are explicit choices only, including when cloning an inbound.
 let port=start<1024?8443:start;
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
const normalizedSni=value=>value.trim().toLowerCase().replace(/\.$/,'');
function sniNames(){
 return [...new Set([inventory.domain,...(inventory.tlsNames||[])].filter(Boolean).map(normalizedSni))];
}
function sniFeedback(value){
 // These names are suggestions. The server verifies the certificate on save.
 if(needsClientTLS())return ['', 'You can set SNI after configuring client TLS.'];
 const names=sniNames(),name=normalizedSni(value);
 const wildcard=names.find(n=>n.startsWith('*.'));
 const help=wildcard?` For ${wildcard}, replace * with a single DNS label.`:'';
 if(!value.trim())return ['',`Leave SNI blank to use ${inventory.domain}.${help}`];
 if(names.includes(name)&&!name.includes('*'))return ['ok','This name matches the client certificate.'];
 const [label,...rest]=name.split('.');
 const pattern='*.'+rest.join('.');
 if(names.includes(pattern)&&/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label)){
  return ['ok',`This name matches ${pattern} on the client certificate.`];
 }
 if(!inventory.tlsNames?.length)return ['', 'The server will check this name against the certificate when you save.'];
 return ['warn',`No matching certificate name found. Choose a suggested name or leave SNI blank.${help}`];
}
const canResumeTLS=(protocol,network,fingerprint)=>protocol==='vless'&&network==='tcp'&&!fingerprint;
function sessionResumptionField(t){
 const available=canResumeTLS(t.protocol||'vless',t.network||'tcp',t.fingerprint);
 return `<div id="sessionResumptionOptions" ${available?'':'hidden'}>
  ${check('sessionResumption','TLS session resumption',available&&t.sessionResumption===true,
   (available?'':'disabled ')+'aria-describedby="sessionResumptionHint"')}
  <p class="hint" id="sessionResumptionHint">Uses native Go TLS in Xray JSON profiles. Certificate checks stay on. Repeated connections may open faster. Network ping stays the same.</p>
 </div>`;
}
function inboundFields(t,quick=false){
 const dns='maxlength="253" autocomplete="off" autocapitalize="none" spellcheck="false"';
 const domain=esc(inventory.domain||'example.org');
 const endpoint=(key,title,extra='')=>field(key,title,t[key],'text',dns+' placeholder="'+domain+'" '+extra);
 const suggestions=sniNames().filter(name=>!name.includes('*')).map(name=>`<option value="${esc(name)}"></option>`).join('');
 return pair(pick('protocol','Protocol',t.protocol||'vless',protocols),pick('network','Transport',t.network||'tcp',networksFor(t.protocol)))+
  pair(inboundPortField('Port',t.port||nextFreePort(),quick),
   pick('tlsMin','Minimum TLS',t.tlsMin||'1.2',{'1.2':'TLS 1.2','1.3':'TLS 1.3'}))+inboundPortHint+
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
  ${pair(endpoint('address','Server address'),endpoint('sni','TLS server name (SNI)','list="sniNames" aria-describedby="sniHint"'))}
  <datalist id="sniNames">${suggestions}</datalist>
  <p class="hint"><span id="endpointHint"></span> <span id="sniHint" role="status"></span></p>
  ${pair(pick('alpn','ALPN',t.alpn||'',tcpAlpn),
    pick('fingerprint','TLS fingerprint',t.fingerprint||'',{'':'Client default',chrome:'Chrome',firefox:'Firefox',safari:'Safari',ios:'iOS',edge:'Edge'}))}
  ${sessionResumptionField(t)}
  ${check('rejectUnknownSni','Reject unknown SNI',t.rejectUnknownSni)}
  ${field('listen','Listen on IPv4',t.listen,'text',dns+' placeholder="'+esc(inventory.listen)+'"')}
  ${hint(inventory.listen==='127.0.0.1'?'Only loopback addresses are available in local mode.':'Leave blank to follow the server’s listener policy.')}
  </div></details>`+(quick?'':sniffFields(t));
}
function wireTransport(form,t){
 const f=form.elements,{protocol,network,tlsMin,alpn}=f;
 const updatePort=wireInboundPort(form,t.network);
 protocol.disabled=Boolean(t.clients?.length);
 f.sni.disabled=needsClientTLS();
 if(f.sni.disabled)f.sni.placeholder='Set up TLS first';
 // Keep every typed value in this form. Disabled fields stay out of FormData.
 let lastNetwork='',tcpChoice=t.alpn||'',tlsChoice=t.tlsMin||'1.2';
 const paths={[t.network]:t.path};
 const show=(input,on)=>{input.disabled=input.parentElement.hidden=!on};
 const placeholders=()=>{
  f.host.placeholder=f.authority.placeholder=f.sni.value.trim()||inventory.domain||'example.org';
  const hint=$('#sniHint'),[style,message]=sniFeedback(f.sni.value);
  hint.className=style;
  if(hint.textContent!==message)hint.textContent=message;
 };
 f.sni.oninput=placeholders;
 const updateResumption=()=>{
  const available=canResumeTLS(protocol.value,network.value,f.fingerprint.value);
  $('#sessionResumptionOptions').hidden=f.sessionResumption.disabled=!available;
  if(!available)f.sessionResumption.checked=false;
 };
 f.fingerprint.onchange=updateResumption;
 const update=()=>{
  const net=network.value,proto=protocol.value,mode=connectionMode(proto,net);
  updatePort();
  const hasPath=mode.host||mode.grpc,ss=proto==='shadowsocks';
  show(f.vision,mode.vision);show(f.path,hasPath);show(f.host,mode.host);show(f.authority,mode.grpc);
  show(f.multiMode,mode.grpc);
  show(f.method,ss);show(f.udpIdleTimeout,mode.hysteria);
  show(f.address,!mode.shared);show(f.fingerprint,mode.fingerprint);
  updateResumption();
  $('#pathOptions').hidden=!hasPath;
  if(lastNetwork)paths[lastNetwork]=f.path.value;
  lastNetwork=net;
  if(hasPath){
   f.path.parentElement.firstChild.textContent=mode.grpc?'gRPC service name':transports[net]+' path';
   f.path.maxLength=mode.grpc?64:96;
   f.path.value=paths[net]??(mode.grpc?'connect':'/connect');
  }
  placeholders();
  $('#endpointHint').textContent=mode.shared?'The server address follows SNI.':'Enter a DNS name or IP for the server address.';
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
function transportPayload(data,row,quick=false){
 const protocol=data.get('protocol')||row?.protocol,network=data.get('network');
 const mode=connectionMode(protocol,network);
 const value=key=>data.get(key)?.trim()||'';
 const result={protocol,network,port:inboundPort(data,quick),path:mode.host||mode.grpc?value('path'):'',
  vision:mode.vision&&data.has('vision'),listen:value('listen'),rejectUnknownSni:data.has('rejectUnknownSni'),
  tlsMin:mode.hysteria?'1.3':data.get('tlsMin'),address:mode.shared?'':value('address'),sni:value('sni'),
  host:mode.host?value('host'):'',authority:mode.grpc?value('authority'):'',multiMode:mode.grpc&&data.has('multiMode'),
  alpn:mode.fixedAlpn?'':value('alpn'),fingerprint:mode.fingerprint?value('fingerprint'):''};
 result.sessionResumption=canResumeTLS(protocol,network,result.fingerprint)&&data.has('sessionResumption');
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
 return {action:'quick-create',name:data.get('name').trim(),clientName:data.get('clientName').trim(),...transportPayload(data,null,true)};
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
function clonePayload(data,row){
 return {action:'clone-inbound',id:row.id,name:data.get('name'),port:inboundPort(data),withClients:data.has('withClients'),
  sessionResumption:canResumeTLS(row.protocol,row.network,row.fingerprint)&&data.has('sessionResumption')};
}
function cloneForm(row){
 const form=editor('Clone '+row.name,field('name','New inbound name',row.name.slice(0,59)+' copy','text','maxlength="64" required')+
  inboundPortField('New port',nextFreePort(row.port+1))+inboundPortHint+
  (canResumeTLS(row.protocol,row.network,row.fingerprint)?sessionResumptionField(row):'')+check('withClients','Copy clients with new credentials'),
  'Clone inbound',data=>clonePayload(data,row),
  'Apply the copied access settings on a separate port with empty counters.');
 wireInboundPort(form,row.network);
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
function tcpTime(n){
 return !Number.isFinite(n)?'—':n<1?'<1 ms':Math.round(n)+' ms';
}
function tcpSummary(row){
 const sample=inventory.quality?.items?.[row.id];
 if(sample?.status!=='ok'||!Number.isFinite(sample.rttMs))return '';
 return ' · '+esc(tcpTime(sample.rttMs))+' RTT';
}
function tcpMetrics(q){
 return [['Connections',q.connections],['Mean RTT',tcpTime(q.rttMs)],['Retransmits',q.retransmissions],
  ['In recovery',q.congested],['Window',q.cwnd==null?'—':q.cwnd+' seg']];
}
const tcpStates={inactive:'Inactive',idle:'No open connections',unsupported:'UDP transport',unavailable:'No kernel readings'};
function tcpDetail(row){
 const snapshot=inventory.quality,q=snapshot?.items[row.id];
 if(!q)return '';
 return '<h3>TCP quality</h3>'+(q.status==='ok'?
  '<div class="stat-list">'+tcpMetrics(q).map(([name,n])=>stat(name,esc(n??'—'))).join('')+'</div>'+
  hint('Snapshot at '+dateTime(snapshot.sampled)+'. Retransmits are cumulative for open connections. See Network health for live readings.'):
  hint(tcpStates[q.status]));
}
function tcpHealth(snapshot){
 if(!snapshot||!inventory.items?.length)return '';
 const rows=inventory.items.map(row=>[row,snapshot.items[row.id]]).filter(([,q])=>q&&q.status!=='unsupported'&&q.status!=='inactive');
 const active=rows.filter(([,q])=>q.status==='ok');
 const unavailable=rows.some(([,q])=>q.status==='unavailable');
 const details=active.map(([r,q])=>`<li class="tcp-row"><div><strong>${esc(r.name)}</strong>
  <small>TCP ${esc(r.port)}</small></div>${tcpMetrics(q).map(([label,v])=>`<div><strong class="${label==='In recovery'&&v?'warn':''}">${esc(v??'—')}</strong><small>${label}</small></div>`).join('')}</li>`).join('');
 return `<section class="card live-card"><div class="card-head"><h3>Inbound TCP quality</h3>
 <small>${esc(dateTime(snapshot.sampled))}</small></div>
 ${details?'<ul class="tcp-list">'+details+'</ul>'+hint('RTT measures the link to the connecting peer, which can be a relay. Retransmits count retries over the life of open connections. Recovery counts sockets showing loss or congestion. Window is the mean congestion window in segments.'):''}
 ${unavailable?hint('Linux socket readings are unavailable for some inbounds.'):!details?hint(rows.length?'Waiting for a TCP connection. Start traffic through a client to see readings.':'No active TCP inbounds.'):''}</section>`;
}
function canRank(data,advice){
 return data.adaptiveDns&&data.dnsFallback&&inventory.routing?.dnsFallback!==false&&inventory.routing?.adaptiveDns&&advice&&
  JSON.stringify(advice.current)===JSON.stringify(data.dns)&&
  JSON.stringify(advice.current)!==JSON.stringify(advice.order)&&
  JSON.stringify([...advice.order].sort())===JSON.stringify([...data.dns].sort());
}
function dnsRank(advice){
 if(!advice)return '';
 const data=routes(),ready=canRank(data,advice);
 const changed=JSON.stringify(data.dns)!==JSON.stringify(advice.current)||!data.adaptiveDns||data.dnsFallback!==(inventory.routing?.dnsFallback??true);
 return `<section class="card live-card"><div class="card-head"><h3>Adaptive DNS</h3>
 ${ready?btn('Use suggested order','route:rank','small primary'):btn('Edit DNS','route:dns','small')}</div>
 ${hint(changed?'The DNS draft differs from your saved settings. Review it before checking again.':advice.reason)}
 ${ready?'<ol class="dns-rank">'+advice.order.map(s=>'<li>'+esc(s)+'</li>').join('')+'</ol>'+hint('Adds the order to your draft. Review and apply it to change routing.'):''}</section>`;
}
function inboundDetails(r){
 const available=r.clients.length<500;
 dialog(r.name,`<div class="native-detail">
 ${hint(`${describe(r)} · TLS · Port ${r.port}`)}
 <div class="actions">${actionBtn('Edit inbound','inbound',r)}${actionBtn('More actions','tools',r)}</div>
 <div class="stat-list">${stat('State',statusBadge(r))}${stat('Traffic',usage(r))}${stat('Expires',r.expiry?dateTime(r.expiry):'Never')}</div>
 ${stamp(r)}${tcpDetail(r)}
 <div class="section-title"><h3>Clients · ${r.clients.length}</h3>${available?actionBtn('Add client','add',r,null,'primary'):''}</div>
 ${available?`<div class="actions">${actionBtn('Add in bulk','bulk',r)}${actionBtn('Copy from another','copy',r)}</div>`:''}
 ${r.clients.length?'<input id="clientSearch" type="search" placeholder="Find by client name or comment" aria-label="Search clients">':''}
 <div id="clientRows">${clientRows(r)}</div></div>`,true);
 const search=$('#clientSearch');
 if(search)search.oninput=()=>{$('#clientRows').innerHTML=clientRows(r,search.value)};
}
function sessionRows(data){
 const rows=data.sessions.map(s=>`<li><strong>${dateTime(s.start*1000)}</strong>
 <small>${s.active?'Active':'Ended '+dateTime(s.end*1000)}</small>
 <span>↑ ${bytes(s.up)} uploaded · ↓ ${bytes(s.down)} downloaded</span></li>`).join('');
 return rows?`<ol class="traffic-sessions">${rows}</ol>`:hint('No traffic recorded since startup.');
}
async function loadClientHistory(r,c){
 const output=$('#clientHistory'),key=token,sheet=sheetCounter;
 if(!output)return;
 try{
  const data=await request('client-history',{id:r.id,client:c.id});
  if(key!==token||sheet!==sheetCounter)return;
  output.innerHTML=sessionRows(data);
  const label=$('#sessionState');
  if(label)label.textContent=data.active?' · Active':'';
 }catch(e){
  if(key!==token)return;
  if(e.status===401)return lockConsole();
  if(sheet===sheetCounter)output.textContent=e.message||'Reopen client details to retry.';
 }
}
function clientDetails(r,c){
 const active=c.status==='Active'&&inventory.running;
 dialog(c.name,`<div class="native-detail">
 <div class="actions">${actionBtn('Back to inbound','row',r,null,'small')}${actionBtn('Edit client','client',r,c,'small')}</div>
 ${c.comment?hint(c.comment):''}
 <div class="stat-list">${stat('Inbound',esc(r.name))}${stat('Profile',esc(describe(r)))}${stat('State',statusBadge(c))}
 ${stat('Traffic',usage(c))}${stat('Expires',c.expiry?dateTime(c.expiry):esc(whenEnds(c)))}
 ${stat('Traffic in the last minute',isOnline(c)?'Online':'No activity')}</div>${stamp(c)}
 <details class="fold"><summary>Traffic sessions<span id="sessionState"></span></summary><div>
 ${hint('A minute without traffic separates sessions. Nodal keeps these totals in memory until restart. No browsing history is recorded.')}
 <div id="clientHistory" role="status">Loading sessions…</div></div></details>
 ${active?`<h3>Share access</h3><div class="actions">${shareActions(r,c)}</div>${profileAdvice(r)}`:
 hint('Sharing is available while the client, inbound and Xray are active.')}
 <div class="actions">${actionBtn('Reset traffic','reset-clients',r,c)}${actionBtn('Rotate keys','rotate',r,c)}
 ${actionBtn('Delete','delete-client',r,c,'danger')}</div></div>`);
 return loadClientHistory(r,c);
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
 if(action==='delete-client'){
  return editor('Delete client',hint(scope)+
   check('disconnectNow','Restart Xray to end all active connections now'),
   'Delete client',data=>({action,id:r.id,client:c.id,disconnectNow:data.has('disconnectNow')}),
   'This deletes client history and blocks new sign-ins. Existing connections may continue until closed. Removing the last active client restarts Xray.');
 }
 const actions={
  'delete-inbound':['Delete inbound','Permanently delete this empty inbound.'],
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
   hint(r?r.name:'All inbounds')+(r?profileAdvice(r):'<details class="fold"><summary>Profile compatibility by inbound</summary><div>'+
    inventory.items.map(row=>'<strong>'+esc(row.name)+'</strong>'+profileAdvice(row)).join('')+'</div></details>')+pick('format','Client format','uri',{uri:'Profile URL',xray:'Xray JSON',...(clash?{clash:'Mihomo · compatible clients only'}:{})}),'Reveal export',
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
  if(action==='routing'||action==='rollback'){
   if(action==='routing')routingDraft=null;
   clearHealth();routeGeneration++;routeLoading=false;routeStatus=null;routeReadError='';
  }
  const showProfile=action==='quick-create'&&sheet===sheetCounter;
  if(form?.isConnected)closeSheet();
  const afterSave=sheetCounter;
  await refresh(true,true);
  if(action==='rollback'&&token===key&&page==='activity')await loadActivity();
  if(token!==key||layer.open||afterSave!==sheetCounter)return;
  const notice=result.activation==='live'?'Applied without restarting Xray.':
   result.activation==='restart'?'Xray restarted to apply changes.':action==='rollback'?'Previous settings restored.':'';
  if(showProfile){
   if(error)return dialog('Profile saved',hint('Refresh Inbounds to open the new profile.')+btn('Refresh','refresh'));
   return presentShare({action:'share',id:result.id,client:result.client,revision:result.revision,subscription:false,format:'uri'},true,notice);
  }
  if(error)return;
  if(['new-client','client','bulk-clients','copy-clients','rotate','delete-client','reset-clients','reset-inbounds','delete-depleted'].includes(action)&&payload.id){
   const row=inventory.items.find(r=>r.id===payload.id);
   if(row)inboundDetails(row);
  }else if(['new-inbound','clone-inbound','import-inbound'].includes(action)){
   const row=inventory.items.find(r=>r.port===(payload.port??payload.inbound?.port));
   if(row)inboundDetails(row);
  }else if(!notice)announce('Saved changes');
  if(notice)announce(notice);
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
// Keep the first edit's revision so refreshing inventory cannot overwrite another admin's changes.
const routeDefaults=()=>({dns:[],dnsRules:[],dnsCache:true,dnsFallback:true,adaptiveDns:false,ipStrategy:'UseIP',hosts:{},
 outbounds:[],rules:[],balancers:[],probeInterval:60,autoBenchmark:false,split:{domains:[],ip:[]}});
const routes=()=>({...routeDefaults(),...(routingDraft?.value||inventory.routing)});
const routeLabel={outbounds:'Outbound',rules:'Rule',balancers:'Balancer',dnsRules:'DNS rule'};
const routeTabs={overview:'Overview',rules:'Rules',outbounds:'Outbounds',dns:'DNS',health:'Network health',diagnostics:'Diagnostics'};
const outboundProtocols={freedom:'Direct',blackhole:'Block',socks:'SOCKS5',http:'HTTP'};
const ipStrategies={UseIP:'Any IP',UseIPv4v6:'Prefer IPv4',UseIPv6v4:'Prefer IPv6',ForceIPv4:'IPv4 only',ForceIPv6:'IPv6 only',ForceIP:'Require encrypted DNS'};
const strategies={AsIs:'As is',...ipStrategies,UseIPv4:'Try IPv4',UseIPv6:'Try IPv6'};
const balanceMethods={random:'Random',roundRobin:'Round robin',leastPing:'Lowest latency',sticky:'Sticky latency'};
const splitList=v=>(v||'').split(/[\n,]+/).map(x=>x.trim()).filter(Boolean);
const dohServers=['1.1.1.1','8.8.8.8','9.9.9.9'].map(ip=>'https://'+ip+'/dns-query');
const routeClients=()=>inventory.items.flatMap(r=>r.clients.map(c=>[c.id,c.name+' · '+r.name]));
const routePresets={
 balanced:['Balanced','Round robin · 60 s interval','Use any IP, cache DNS answers, allow DNS fallback and rotate through each balancer’s outbounds.'],
 latency:['Low latency','Fastest path · 15 s checks','Prefer IPv4, cache DNS answers, allow DNS fallback and select the fastest available outbound in each balancer. Automatic checks run every 15 seconds.'],
 privacy:['Privacy','Encrypted DNS · fail closed','Require DNS over HTTPS, cache answers, turn off DNS fallback and send failed balancers to deny. Plain DNS servers switch to their HTTPS equivalent or Cloudflare (1.1.1.1), including domain rules. Existing direct routes still apply.'],
 custom:['Custom','Choose your own settings','Set address preferences and the automatic health check interval.']
};
let routeTab='overview',routeStatus=null,routeReadError='',routeGeneration=0,routeLoading=false;

function applyPreset(data,which){
 const privacy=which==='privacy',fast=which==='latency';
 if(!privacy&&!fast&&which!=='balanced')return;
 data.dnsCache=true;
 data.dnsFallback=!privacy;
 data.ipStrategy=privacy?'ForceIP':fast?'UseIPv4v6':'UseIP';
 data.probeInterval=fast?15:60;
 if(privacy){
  const encrypted=server=>dohServers.includes(server)?server:
   dohServers.find(url=>url==='https://'+server+'/dns-query')||dohServers[0];
  data.dns=[...new Set(data.dns.map(encrypted))];
  if(!data.dns.length)data.dns=[dohServers[0]];
  for(const rule of data.dnsRules)rule.server=encrypted(rule.server);
 }
 for(const pool of data.balancers){
  if(!privacy){
   pool.strategy=fast?'leastPing':'roundRobin';
   delete pool.cooldown;delete pool.marginMs;
  }
  else{
   if(pool.selector.includes('deny'))throw new Error('Remove deny from the selected outbounds in '+pool.tag+' before using it for failover.');
   pool.fallbackTag='deny';
  }
 }
}
function routeOverview(){
 return `<section class="card live-card"><div class="card-head"><h3>Outbound traffic</h3>
 ${btn(icon('Xray')+' Network health','network-health','small')}</div>
 <div id="routeReadings">${routeReadings()}</div></section>
 <section class="card live-card"><div class="card-head"><h3>Routing presets</h3></div>${hint('Choose a starting point for your draft. Your rules, tags and host overrides stay in place.')}
 <div class="route-presets">${Object.entries(routePresets).map(([key,[name,note]],i)=>
 `<button data-action="route:preset:${key}">${icon(['sort','bolt','lock','filter'][i])}<strong>${name}</strong><small>${note}</small></button>`).join('')}</div></section>`;
}
function routeReadings(){
 if(!routeStatus)return hint(routeReadError?'Refresh to try again.':'Reading saved outbounds…');
 const rows=routeStatus.outbounds;
 if(!rows.length)return hint('No outbound readings available.');
 const total=key=>rows.every(row=>row[key]!=null)?rows.reduce((sum,r)=>sum+r[key],0):null;
 const rate=n=>n==null?'—':bytes(n)+'/s';
 const metric=(dir,title)=>`<div><small>${icon(dir)}${title}</small><strong>${rate(total(dir+'Rate'))}</strong><span>${bytes(total(dir))} total</span></div>`;
 const health=r=>r.alive==null?'Unchecked':r.alive?'Available':'Failed';
 const checked=rows.filter(r=>r.alive!=null).length;
 const cell=(label,value,note='')=>`<div><small>${label}</small><strong>${value}</strong>${note?`<span>${note}</span>`:''}</div>`;
 return `<div class="route-metrics">${metric('down','Download')}${metric('up','Upload')}
 ${cell('Available',checked?rows.filter(r=>r.alive).length+' / '+checked:'—',checked?'checked outbounds':'no checks yet')}
 ${cell('Failures',total('failures')??'—','failed checks')}</div>
 <div class="route-readings" role="list" aria-label="Saved outbounds">
 ${rows.map(r=>`<div role="listitem"><div><strong>${esc(r.tag)}</strong><span class="state-label ${r.alive==null?'':r.alive?'ok':'warn'}">${health(r)}</span></div>
 ${cell('Download',rate(r.downRate),bytes(r.down))}${cell('Upload',rate(r.upRate),bytes(r.up))}
 ${cell('Latency',r.latencyMs==null?'—':esc(r.latencyMs)+' ms')}${cell('Failures',esc(r.failures??'—'))}
 ${cell('Last check',r.checkedAt?when(r.checkedAt):'—')}</div>`).join('')}</div>
 ${stickySelections()}
 ${hint('Totals cover saved outbounds since Nodal started. A dash means no reading is available.')}`;
}
function stickySelections(){
 const groups=routeStatus?.sticky||[];
 return groups.map(g=>stat('Sticky · '+esc(g.tag),esc(g.selected||'Awaiting selection')+
  (g.cooldownRemaining>0?' · '+esc(g.cooldownRemaining)+' s remaining':''))).join('');
}
function routeGeo(){
 const geo=routeStatus?.geo;
 return stat('Automatic updates',geo?geo.enabled?'On':'Off':'—')+stat('Last update',geo?.updatedAt?dateTime(geo.updatedAt*1000):'—');
}
async function loadRouting(){
 if(!token||routeLoading||page!=='routing')return;
 const generation=routeGeneration;
 routeLoading=true;
 try{
  const result=await request('routing');
  if(generation!==routeGeneration||page!=='routing')return;
  routeStatus=result;routeReadError='';
 }catch(e){
  if(generation!==routeGeneration||page!=='routing')return;
  if(e.status===401)return lockConsole();
  routeReadError=e.challenge?e.message:'Readings unavailable. Last values may be stale.';
 }finally{
  if(generation===routeGeneration)routeLoading=false;
 }
 const sticky=$('#stickySelections');
 if(sticky)sticky.innerHTML=stickySelections();
 const guard=$('#warpGuard');
 if(guard)guard.innerHTML=warpHealth(routeStatus?.warpGuard);
 const tunnel=$('#warpTunnel');
 if(tunnel)tunnel.innerHTML=warpTunnelHealth(routeStatus?.warpTunnel);
 const readiness=$('#gatewayStatus');
 if(readiness)readiness.textContent=gatewayStatus();
 const readings=$('#routeReadings'),geo=$('#routeGeo'),label=$('#readingStatus');
 if(readings)readings.innerHTML=routeReadings();
 if(geo)geo.innerHTML=routeGeo();
 if(label){label.textContent=routeReadError;label.hidden=!routeReadError}
 for(const el of $$('[data-latency]'))el.textContent=routeLatency(el.dataset.latency);
}
function routeLatency(tag){
 const row=routeStatus?.outbounds.find(r=>r.tag===tag);
 if(row?.alive===false)return 'Failed';
 return row?.latencyMs!=null?row.latencyMs+' ms':'Unchecked';
}
function routeSummary(item,key,clientNames,data){
 if(key==='outbounds'&&item.protocol==='warp')return tunnelMode(data)?'Cloudflare WARP · Tunnel · TCP and UDP':'Cloudflare WARP · Local proxy · TCP only';
 if(key==='outbounds')return item.address?`${outboundProtocols[item.protocol]} · ${item.address} · ${item.port}`:item.protocol==='blackhole'?'Block':`Direct · ${strategies[item.strategy||'UseIP']}`;
 if(key==='balancers')return `${balanceMethods[item.strategy||'random']} · ${item.selector.join(', ')}`+
  (item.strategy==='sticky'?` · ${item.cooldown??120} s / ${item.marginMs??25} ms`:'')+(item.fallbackTag?' → '+item.fallbackTag:'');
 if(key==='dnsRules')return item.domains.join(', ');
 const inbounds=(item.inboundTag||[]).map(tag=>inventory.items.find(r=>r.id===tag)?.name||tag);
 const clients=(item.clients||[]).map(id=>clientNames.get(id)||'Missing client');
 return [clients.join(', '),inbounds.join(', '),(item.domain||[]).join(', '),(item.ip||[]).join(', '),item.port,item.network,(item.protocol||[]).join(', ')].filter(Boolean).join(' · ');
}
function routeTest(kind,index,available){
 return `<button class="btn small" data-action="route:test:${kind}:${index}" ${available?'':'disabled title="Apply the draft before testing"'}>Test</button>`;
}
function savedOutbound(item,data){
 const saved=inventory.routing;
 return (item.protocol!=='warp'||tunnelMode(data)===tunnelMode(saved))&&saved?.outbounds?.some(o=>pretty(o)===pretty(item));
}
function routingCard(key,label,description){
 const data=routes(),items=data[key],rules=key==='rules',outbounds=key==='outbounds';
 const clientNames=new Map(rules?routeClients():[]);
 const row=(item,i)=>{
  const fixed=i<0,enabled=item.enabled!==false;
  const name=rules?`${i+1} → ${item.outboundTag||item.balancerTag}`:item.tag||item.server;
  const saved=fixed||savedOutbound(item,data);
  const editable=!fixed&&!(outbounds&&item.protocol==='warp');
  const tag=editable?'button':'div',action=editable?`data-action="route:${key}:${i}"`:'';
  const handle=rules?`<span class="route-grab" title="Drag to reorder" aria-hidden="true">${icon('grip')}</span>`:'';
  const move=rules?['up','down'].map((dir,j)=>`<button class="btn small icon-btn" aria-label="Move rule ${i+1} ${dir}" data-action="route:${dir}:${i}" ${i===(j?items.length-1:0)?'disabled':''}>${icon(dir)}</button>`).join(''):'';
  const toggle=rules?`<button class="route-switch" role="switch" aria-label="Enable rule ${i+1}" aria-checked="${enabled}" data-action="route:toggle:${i}"><i></i></button>`:'';
  const test=outbounds&&item.protocol!=='blackhole'?`<small ${saved?`data-latency="${esc(item.tag)}"`:''}>${saved?esc(routeLatency(item.tag)):'Draft'}</small>${routeTest('tag',i,saved)}`:'';
  const remove=fixed?'':`<button class="btn small ghost danger icon-btn" data-action="route:remove:${key}:${i}" aria-label="Remove ${esc(name)}">${icon('trash')}</button>`;
  return `<li ${rules?`data-rule="${i}" class="${enabled?'':'disabled-rule'}"`:''}>${handle}
   <${tag} class="route-item" ${action}><strong>${esc(name)}${fixed?' · Built-in':''}</strong><small>${esc(routeSummary(item,key,clientNames,data))}</small></${tag}>
   <div class="actions">${test}${toggle}${move}${remove}</div></li>`;
 };
 const builtins=outbounds?row({protocol:'freedom',tag:'internet',strategy:data.ipStrategy},-1)+row({protocol:'blackhole',tag:'deny'},-2):'';
 return `<section class="card live-card"><div class="card-head"><h3>${label}</h3>${btn(icon('plus')+' Add','route:'+key,'small')}</div>
 ${hint(description)}<ol class="route-list">${builtins}${items.map(row).join('')}</ol></section>`;
}
function routeRules(data){
 const {domains=[],ip=[]}=data.split;
 return routingCard('rules','Routing rules','First match wins after the private network block. Drag the handles or use the arrows to change priority.')+
 `<section class="card live-card"><div class="card-head"><h3>Split tunneling</h3>${btn('Edit bypass','route:split','small')}</div>
 ${hint('These destinations connect directly from every exported Xray JSON and Mihomo profile. URI links and server rules are unchanged.')}
 ${stat('Domains',esc(domains.join(', ')||'None'))}${stat('IP networks',esc(ip.join(', ')||'None'))}</section>`;
}
function routeOutbounds(data){
 const testHint=tunnelMode(data)?'Test shows the latest gateway HTTPS check for WARP. Other outbounds use a TLS request to 1.1.1.1 or its IPv6 equivalent.':
  'Test sends a TLS request to 1.1.1.1 or its IPv6 equivalent to check reachability.';
 return `<div class="panel-grid"><div>${routingCard('outbounds','Outbounds',testHint)}
 ${warpPanel(data)}</div>
 <div>${routingCard('balancers','Balancers','Choose a strategy, then choose where to send traffic if all selected outbounds fail.')}
 <section class="card live-card"><div class="card-head"><h3>Automatic checks</h3>${btn('Configure','route:preset:custom','small')}</div>
 ${stat('Probe interval',duration(data.probeInterval))}${stat('Default address strategy',esc(ipStrategies[data.ipStrategy]))}
 <div id="stickySelections">${stickySelections()}</div>
 ${hint('Lowest latency, sticky latency and failover enable automatic checks against https://www.google.com/generate_204.')}</section></div></div>`;
}
const hasWarp=data=>data.outbounds.some(o=>o.protocol==='warp');
const tunnelMode=data=>data?.warpSettings?.mode==='tunnel';
const usesWarp=pool=>pool.selector.includes('warp')||pool.fallbackTag==='warp';
const warpOnly=pool=>pool.selector.length===1&&pool.selector[0]==='warp';
const unsafeWarpPool=pool=>usesWarp(pool)&&(!warpOnly(pool)||('fallbackTag' in pool&&pool.fallbackTag!=='deny'));
function warpSettings(data){
 const {limit=32,burstLimit=limit===32?48:limit,recovery=true,privacy=!data.balancers.some(unsafeWarpPool)}=data.warpSettings||{};
 return {limit,burstLimit,recovery,privacy};
}
function warpTuningOnly(data,saved){
 if(!saved||!hasWarp(data)||tunnelMode(data)||tunnelMode(saved))return false;
 // Privacy can change Xray's balancer fallback. Only promise a live update for guard tuning.
 saved={...routeDefaults(),...saved};
 const routing=value=>pretty({...value,warpSettings:undefined});
 return routing(data)===routing(saved)&&warpSettings(data).privacy===warpSettings(saved).privacy;
}
const warpRule=(data,rule)=>rule.outboundTag==='warp'||data.balancers.some(b=>b.tag===rule.balancerTag&&usesWarp(b));
function warpConflict(data){
 if([...data.outbounds,...data.balancers].some(item=>item.tag==='warp'))return 'The tag “warp” is in use. Rename that outbound or balancer before adding WARP.';
 // Xray treats balancer selectors as prefixes. Never opt an existing pool into WARP.
 const pool=data.balancers.find(b=>b.selector.some(s=>'warp'.startsWith(s)));
 return pool?'Change the matching tag prefix in balancer “'+pool.tag+'” before adding WARP.':'';
}
function catchAll(data,network){
 return data.rules.findIndex(r=>r.enabled!==false&&[network,'tcp,udp'].includes(r.network)&&
  !['domain','ip','port','protocol','inboundTag','clients'].some(k=>k in r));
}
const warpMetric=(label,value)=>`<div><small>${label}</small><strong>${esc(value??'—')}</strong></div>`;
function warpHealth(guard){
 if(!guard)return '';
 const states={ready:'Ready',recovering:'Recovering',checking:'Checking',offline:'Offline',busy:'Busy'};
 const state=states[guard.state]||'Unknown',tone=guard.state==='ready'?'ok':guard.state==='checking'?'':'warn';
 const metric=warpMetric;
 return `<div class="warp-health"><div class="card-head"><strong>Live proxy</strong>
 <span class="state-label ${tone}">${esc(state)}${guard.retryIn>0?' · retry in '+esc(guard.retryIn)+' s':''}</span></div>
 <div class="warp-metrics">${metric('Active / limit',guard.active+' / '+(guard.effectiveLimit??guard.limit))}${metric('Peak',guard.peak)}${metric('Queued',guard.queued)}
 ${metric('Rescued',guard.rescued)}${metric('Rejected · 1m',guard.rejectedLastMinute)}${metric('Rejected total',guard.rejected)}
 ${metric('Retries',guard.retries)}${metric('Disconnects',guard.disconnects)}${metric('Recoveries',guard.recoveries)}</div>
 ${hint(guard.burstLimit>guard.limit?'Regular limit '+guard.limit+' · Adaptive maximum '+guard.burstLimit:'Fixed cap '+guard.limit)}
 ${guard.effectiveLimit<guard.limit?hint('Stream limit temporarily reduced from '+guard.limit+' during recovery.'):''}
 ${hint('Rescued streams connected after a queue wait or a SOCKS handshake retry.')}
 ${guard.lastReason?hint('Last issue · '+guard.lastReason):''}
 ${hint('SOCKS connect · '+(guard.latencyMs==null?'—':guard.latencyMs+' ms')+' · '+(guard.checkedAt?dateTime(guard.checkedAt):'No checks yet'))}
 ${hint('Privacy '+(guard.privacy?'on':'off')+' · Automatic recovery '+(guard.recovery?'on':'off'))}</div>`;
}
function gatewayStatus(){
 if(routeReadError)return 'Gateway status unavailable. Refresh before applying.';
 if(routeStatus?.warpTunnel?.ready)return 'Gateway ready.';
 return 'Gateway not ready. Run setup over SSH and check the status before applying.';
}
function warpTunnelHealth(gateway){
 const samples=(gateway?.history||[]).map(s=>({at:s.at/1000,alive:Number.isFinite(s.latencyMs),latencyMs:s.latencyMs}));
 const ready=gateway?.ready&&!routeReadError;
 const status=routeReadError?'Unavailable':ready?'Ready':'Not ready';
 const upload=gateway?.uploadMbps;
 return `<div class="warp-health"><div class="card-head"><strong>Tunnel gateway</strong>
 <span class="state-label ${ready?'ok':'warn'}">${status}</span></div>
 ${gateway?`<div class="warp-metrics">
 ${warpMetric('Latency',milliseconds(gateway.latencyMs))}${warpMetric('Jitter',milliseconds(gateway.jitterMs))}
 ${warpMetric('Probe loss',gateway.lossPct==null?'—':gateway.lossPct+'%')}
 ${warpMetric('Upload cap',gateway.shapingError?'Error':upload===0?'Off':upload==null?'—':upload+' Mbps')}${warpMetric('Recoveries',gateway.recoveries)}
 ${warpMetric('Checks',samples.length)}</div>
 ${samples.length?'<div class="health-plot">'+healthTrend(samples)+'</div>':''}
 ${hint(gateway.checkedAt?'Last probe · '+dateTime(gateway.checkedAt):'No probes yet')}
 ${hint('Latency and jitter come from gateway HTTPS probes. Probe loss is the percentage of failed checks. These readings exclude the client connection.')}
 ${gateway.shapingError?hint('The gateway could not apply the upload cap. Check sudo nodal tunnel status.'):''}`:''}
 ${!ready?hint('Check the isolated gateway over SSH with sudo nodal tunnel status.'):''}</div>`;
}
function warpPanel(data){
 const added=hasWarp(data),problem=added?'':warpConflict(data),all=catchAll(data,'tcp');
 const tunnel=tunnelMode(data);
 const count=added?data.rules.filter(r=>r.enabled!==false&&warpRule(data,r)).length:0;
 const state=added?(count?count+' enabled rule'+(count===1?'':'s'):'No enabled rules'):'Optional';
 return `<section class="card live-card warp-panel"><div class="card-head"><h3>Cloudflare WARP</h3><span class="muted">${state}</span></div>
 ${hint(tunnel?'Tunnel · TCP and UDP. WARP matches stop if the gateway fails. DNS and unmatched traffic follow their own settings.':
  'Local proxy · TCP only. Choose Tunnel to route TCP and UDP through an isolated gateway.')}
 ${tunnel?`<div id="warpTunnel">${warpTunnelHealth(routeStatus?.warpTunnel)}</div>`:`<div id="warpGuard">${warpHealth(routeStatus?.warpGuard)}</div>`}
 ${problem?hint(problem):''}
 ${added&&all>=0?hint('Rule '+(all+1)+' matches all remaining TCP. Place more specific rules above it.'):''}
 ${tunnel?'':`<details class="fold"><summary>Local proxy setup and limits</summary><div>
 ${hint('Choose WARP Free, WARP+ Unlimited or Zero Trust over SSH. Enter license keys only at the hidden terminal prompt.')}
 <code>sudo nodal warp setup</code>
 ${hint('Choose Local proxy mode with MASQUE over HTTP/3. Allow outbound UDP for MASQUE and keep SOCKS5 on 127.0.0.1:40000. Verify with')}
 <code>sudo nodal warp check</code>
 ${hint('The proxy drops requests after 10 seconds. UDP and DNS may still go direct. WARP connections fail during a proxy outage unless you configure failover.')}
 </div></details>`}
 <details class="fold"><summary>Tunnel setup and upload cap</summary><div>
 ${hint('Over SSH, enroll the isolated gateway as an additional WARP device. Check that it is ready before switching modes.')}
 <code>sudo nodal tunnel setup</code><code>sudo nodal tunnel status</code>
 ${hint('To cap tunnel uploads at 38 Mbps, or turn the cap off, run one of these commands.')}
 <code>sudo nodal tunnel upload 38</code><code>sudo nodal tunnel upload 0</code>
 </div></details>
 <div class="actions">
 ${problem?'':btn(added?'Configure WARP':'Add WARP','route:warp','small primary')}
 ${added?btn('View rules','route:tab:rules','small'):''}
 ${tunnel?'':btn('Compare exits','route:compare','small')}</div>
 ${tunnel?'':hint('Compare exits checks Direct and the local proxy with Cloudflare. Both public IPs appear only in the dialog.')}</section>`;
}
// Narrow a final WARP route in place. Never make previously shadowed TCP rules active.
function warpCatchAll(data){
 const i=catchAll(data,'tcp'),rule=data.rules[i];
 if(i<0||rule.network!=='tcp'||!hasWarp(data)||data.rules.slice(i+1).some(r=>r.enabled!==false&&r.network!=='udp'))return null;
 return rule.outboundTag==='warp'||data.balancers.some(b=>b.tag===rule.balancerTag&&warpOnly(b))?rule:null;
}
function withWarp(data,tcp,blockUDP,failover,match={}){
 const next={...data,outbounds:[...data.outbounds],rules:[...data.rules],balancers:[...data.balancers]};
 if(!hasWarp(data)){
  const problem=warpConflict(data);
  if(problem)throw new Error(problem);
  next.outbounds.push({protocol:'warp',tag:'warp'});
 }
 if(!tcp)return next;
 const all=catchAll(data,'tcp'),replace=all>=0&&Object.keys(match).length&&warpCatchAll(data);
 if(all>=0&&!replace)throw new Error('Edit the existing rule for all TCP in Rules.');
 if(blockUDP){
  if(catchAll(data,'udp')>=0)throw new Error('Edit the existing rule for all UDP in Rules.');
  next.rules.push({network:'udp',outboundTag:'deny',...match});
 }
 if(replace){
  next.rules[all]={...replace,...match};
 }else if(failover){
  if(data.outbounds.some(o=>o.tag!=='warp'&&o.tag.startsWith('warp')))throw new Error('Rename other outbounds starting with “warp” before enabling direct failover.');
  const tags=[...data.outbounds,...data.balancers].map(item=>item.tag);
  let tag='warp-failover';
  for(let n=2;tags.includes(tag);n++)tag='warp-failover-'+n;
  next.balancers.push({tag,strategy:'roundRobin',selector:['warp'],fallbackTag:'internet'});
  next.rules.push({network:'tcp',balancerTag:tag,...match});
 }else next.rules.push({network:'tcp',outboundTag:'warp',...match});
 return next;
}
// Routing is first-match. Only merge a UDP 443 block with an identical WARP
// scope. A second UDP policy or a shadowing TCP rule requires manual review.
function warpMigration(data){
 const widen=[],blocks=[],review=[];
 if(!hasWarp(data))return {widen,blocks,review};
 const scopes=['clients','inboundTag','domain','ip'];
 const same=(a,b)=>scopes.every(k=>JSON.stringify(a[k]?.slice().sort())===JSON.stringify(b[k]?.slice().sort()));
 const separate=(a,b)=>['clients','inboundTag'].some(k=>a[k]&&b[k]&&!a[k].some(id=>b[k].includes(id)));
 data.rules.forEach((rule,i)=>{
  if(rule.enabled===false||rule.network!=='tcp'||!warpRule(data,rule))return;
  let block=-1;
  const ambiguous=rule.protocol||data.rules.some((other,j)=>{
   if(j===i||other.enabled===false||separate(rule,other))return false;
   if(other.network==='tcp')return j<i;
   if(block<0&&other.network==='udp'&&other.outboundTag==='deny'&&other.port==='443'&&
     !other.protocol&&(!rule.port||rule.port==='443')&&same(rule,other)){
    block=j;return false;
   }
   return true;
  });
  if(ambiguous){review.push(i);return}
  widen.push(i);
  if(block>=0)blocks.push(block);
 });
 return {widen,blocks,review};
}
function warpDraft(data,d){
 const mode=d.get('warpMode'),tunnel=d.get('warpTransport')==='tunnel',privacy=tunnel||d.has('privacy'),match={};
 if(mode==='domain'){
  match.domain=[...new Set(domainEntries(d))];
  if(!match.domain.length)throw new Error('Enter at least one domain.');
  if(match.domain.length>256)throw new Error('Use up to 256 domains per rule.');
  for(const entry of match.domain){
   if(/^geosite:[a-zA-Z0-9_@.-]{1,96}$/.test(entry))continue;
   const name=entry.replace(/^(domain|full):/,''),parts=name.split('.');
   if(name.length>253||parts.length<2||/^\d+$/.test(parts.at(-1))||
    parts.some(part=>!/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(part)))
    throw new Error('Enter domain names without URLs or ports, for example example.org.');
  }
 }else if(mode==='clients'){
  match.clients=d.getAll('clients');
  if(!match.clients.length)throw new Error('Select at least one client.');
  const clients=new Set(routeClients().map(([id])=>id));
  if(match.clients.some(id=>!clients.has(id)))throw new Error('A selected client is missing. Refresh and review the rule.');
 }else if(!['keep','all'].includes(mode)&&!(tunnel&&mode==='migrate'))throw new Error('Choose which traffic to route.');
 if(tunnel){
  if(data.balancers.some(unsafeWarpPool))throw new Error('Tunnel requires WARP-only balancers with no Direct fallback. Review your balancers before switching.');
  const next=withWarp(data,false);
  // Preserve proxy preferences for a future switch back.
  next.warpSettings={...data.warpSettings,mode:'tunnel',privacy:true};
  if(mode==='migrate'){
   const {widen,blocks}=warpMigration(data);
   if(!widen.length)throw new Error('Review the existing WARP and UDP rules in Rules.');
   next.rules=next.rules.map((r,i)=>widen.includes(i)?{...r,network:'tcp,udp'}:r).filter((_,i)=>!blocks.includes(i));
  }else if(mode!=='keep'){
   if(catchAll(data,'tcp')>=0||catchAll(data,'udp')>=0)throw new Error('Edit the existing rule for all TCP or UDP in Rules.');
   next.rules.push({network:'tcp,udp',outboundTag:'warp',...match});
  }
  return next;
 }
 const next=withWarp(data,mode!=='keep',d.has('blockUDP'),!privacy&&d.has('directFailover'),match);
 next.warpSettings={limit:Number(d.get('limit')),burstLimit:Number(d.get('burstLimit')),recovery:d.has('recovery'),privacy};
 // Only the explicitly disclosed failover change is safe. Mixed pools need manual review.
 if(privacy)next.balancers=next.balancers.map(b=>warpOnly(b)&&unsafeWarpPool(b)?{...b,fallbackTag:'deny'}:b);
 return next;
}
function warpForm(data,revision){
 const added=hasWarp(data),tcp=catchAll(data,'tcp'),udp=catchAll(data,'udp'),replace=warpCatchAll(data);
 const settings=warpSettings(data),clients=routeClients();
 const {widen,blocks,review}=warpMigration(data);
 const numbers=indices=>indices.map(i=>i+1).join(', ');
 function modes(tunnel){
  const choices={keep:added?'Keep current rules':'Add outbound only'};
  if(tunnel&&widen.length)choices.migrate='Include UDP on existing WARP rules';
  if(tunnel?tcp<0&&udp<0:tcp<0||replace){
   choices.domain='Selected domains';
   if(clients.length)choices.clients='Selected clients';
   if(tcp<0)choices.all=tunnel?'All remaining TCP and UDP':'All remaining TCP';
  }
  return choices;
 }
 const conflicts=data.balancers.filter(unsafeWarpPool),fallbacks=conflicts.filter(warpOnly);
 const form=editForm(added?'Configure WARP':'Add Cloudflare WARP',
  pick('warpTransport','WARP mode',tunnelMode(data)?'tunnel':'proxy',{proxy:'Local proxy · TCP only',tunnel:'Tunnel · TCP and UDP'})+
  '<div id="warpGateway" class="native-detail"><strong id="gatewayStatus">'+esc(gatewayStatus())+'</strong>'+
  hint('Enroll the isolated gateway as an additional WARP device. Check its status over SSH.')+
  '<code>sudo nodal tunnel setup</code><code>sudo nodal tunnel status</code>'+
  hint('Privacy stays on. WARP matches stop if the tunnel fails. Proxy limits are inactive. DNS settings stay separate.')+
  (conflicts.length?hint('Edit these balancers first. Use only WARP and no Direct fallback in '+conflicts.map(b=>b.tag).join(', ')+'.'):'')+
  (tcp>=0||udp>=0?hint('A rule matches all remaining TCP or UDP. Review it in Rules before adding routes.'):'')+
  (review.length?hint('Review overlapping or protocol-specific rules manually in Rules. Unchanged TCP rules · '+numbers(review)+'.'):'')+'</div>'+
  pick('warpMode','Routing','keep',modes(tunnelMode(data)))+
  '<div id="warpKeep">'+hint('Existing TCP-only rules stay TCP only. UDP may go direct or remain blocked.')+'</div>'+
  '<div id="warpMigrate">'+hint('Route matching TCP and UDP through WARP on rules '+numbers(widen)+'.'+
   (blocks.length?' This replaces matching UDP 443 blocks in rules '+numbers(blocks)+'.':'')+' Other rules keep their order.')+'</div>'+
  '<div id="warpProxyNote">'+
  (tunnelMode(data)&&data.rules.some(r=>warpRule(data,r)&&r.network!=='tcp')?hint('Change all WARP rules to TCP before returning to Local proxy. Review UDP blocks to prevent direct traffic.'):'')+
  (tcp>=0&&!replace?hint('Rule '+(tcp+1)+' already matches all remaining TCP. Review it in Rules before adding a route.'):'')+
  '</div><div id="warpOptions" class="native-detail">'+
  hint(replace?'This narrows rule '+(tcp+1)+' to the selection. Earlier rules still win. Other TCP uses Direct.':
   'Earlier rules take priority. Unmatched traffic uses Direct.')+
  '<div id="warpDomains" class="native-detail">'+domainFields()+
  hint('Domain matches need a visible hostname. Connections by IP can bypass the rule.')+'</div>'+
  '<div id="warpClients">'+(clients.length>5?field('findClient','Filter clients','','search','placeholder="Client or inbound name"'):'')+
  tagChecks('clients',clients)+'</div>'+
  '<div id="warpBlock">'+(udp>=0?hint('Rule '+(udp+1)+' still handles remaining UDP. Edit it in Rules.'):check('blockUDP','Block matching UDP, including QUIC'))+
  (replace?.balancerTag?hint('Keeps balancer “'+replace.balancerTag+'”.'):'')+'</div></div>'+
  '<fieldset id="warpProxy" class="native-detail">'+
  check('privacy','Privacy mode',settings.privacy)+
  hint('WARP matches never use Direct in privacy mode. If WARP fails, matching TCP connections stop.')+
  (fallbacks.length?hint('Turning on privacy changes failover to deny for '+fallbacks.map(b=>b.tag).join(', ')+'.'):'')+
  (conflicts.length>fallbacks.length?hint('Before enabling privacy, edit mixed balancers and remove WARP as a failover destination.'):'')+
  '<div id="warpFailover" class="native-detail">'+check('directFailover','Allow Direct failover for this new rule')+
  hint('Failover enables automatic checks and can expose the server IP, even before the first successful check.')+'</div>'+
  pair(field('limit','Regular stream limit',settings.limit,'number','min="4" max="128" step="1" required'),
   field('burstLimit','Adaptive maximum',settings.burstLimit,'number','max="1000" step="1" required'))+
  hint('Start with 4–128 streams. Nodal can grow to 1,000 under load. High limits can cause WARP to disconnect.')+
  check('recovery','Automatic recovery',settings.recovery)+
  hint('After an outage, Nodal waits between proxy retries and gradually restores capacity. The Cloudflare client reconnects the tunnel.')+
  hint('Local proxy handles TCP only. UDP and DNS lookups may go direct. DNS settings stay separate.')+'</fieldset>',
  'Save draft',d=>stageRoutes(warpDraft(data,d),revision));
 const {warpTransport,warpMode,privacy,directFailover,limit,burstLimit,blockUDP}=form.elements;
 limit.oninput=()=>{burstLimit.min=limit.value||'4'};
 limit.oninput();
 function update(){
  const mode=warpMode.value,tunnel=warpTransport.value==='tunnel';
  $('#warpGateway').hidden=!tunnel;
  $('#warpProxy').hidden=$('#warpProxy').disabled=tunnel;
  $('#warpProxyNote').hidden=$('#warpBlock').hidden=tunnel;
  if(blockUDP)blockUDP.disabled=tunnel;
  $('#warpKeep').hidden=!tunnel||mode!=='keep'||!(widen.length||review.length);
  $('#warpMigrate').hidden=mode!=='migrate';
  $('#warpOptions').hidden=mode==='keep'||mode==='migrate';
  $('#warpDomains').hidden=mode!=='domain';
  $('#warpClients').hidden=mode!=='clients';
  $('#warpFailover').hidden=directFailover.disabled=tunnel||mode==='keep'||privacy.checked||!!replace;
  if(directFailover.disabled)directFailover.checked=false;
 }
 warpTransport.onchange=()=>{
  warpMode.innerHTML=options('keep',modes(warpTransport.value==='tunnel'));
  update();
 };
 warpMode.onchange=privacy.onchange=update;
 filterRouteClients(form);
 update();
}
function warpResults({direct,warp}){
 const row=(name,result,proxy=false)=>stat(name,!result.ok?'<span class="state-label warn">Unreachable</span>':
  `<span class="state-label ${result.warp!==proxy?'warn':proxy?'ok':''}">WARP ${result.warp?'on':'off'}</span>
  <small>${esc([result.ip,result.country,result.ms==null?'':result.ms+' ms'].filter(Boolean).join(' · '))}</small>`);
 return '<div>'+row('Direct',direct)+row('Local proxy',warp,true)+'</div>'+
  (!warp.ok?hint('Check the local proxy with sudo nodal warp check.'):!warp.warp?hint('Cloudflare reports WARP off for the proxy. Check the client before routing traffic.'):'')+
  (!direct.ok?hint('The direct path is unavailable. Check server routing before comparing addresses.'):'')+
  (direct.ok&&direct.warp?hint('The direct path already uses WARP. Check the server’s network settings.'):'')+
  (direct.ok&&warp.ok&&direct.ip===warp.ip?hint('Both paths show the same public IP. The proxy did not change the visible address.'):'')+
  hint('These are server paths to Cloudflare. This check does not test your routing rules.');
}
async function compareExits(){
 if(!token)return;
 const key=token;
 dialog('Compare exits','<div id="warpResult" class="native-detail" role="status">Checking direct and local proxy paths…</div>');
 const output=$('#warpResult');
 try{
  const result=await request('warp',{});
  if(key===token&&output.isConnected)output.innerHTML=warpResults(result);
 }catch(e){
  if(key!==token)return;
  if(e.status===401)return lockConsole();
  output.textContent=e.message||'Comparison failed. Check the local proxy and try again.';
 }
}
const resolvers=data=>[...new Set([...(data?.dns||[]),...(data?.dnsRules||[]).map(r=>r.server)])];
function routeDNS(data){
 const saved=resolvers(inventory.routing);
 return `<div class="panel-grid"><section class="card live-card"><div class="card-head"><h3>DNS resolvers</h3>${btn('Edit DNS','route:dns','small')}</div>
 ${hint(data.dns.length?'Default resolvers are listed in priority order.':'Default lookups use system DNS.')}
 <ol class="route-list">${resolvers(data).map((s,i)=>`<li><div class="route-item"><strong>${esc(s)}</strong><small>${s.startsWith('https://')?'DNS over HTTPS':'UDP'} · ${data.dns.includes(s)?'Default':'Domain rule only'}</small></div>${routeTest('dns',i,saved.includes(s))}</li>`).join('')}</ol>
 ${stat('Cache answers',data.dnsCache?'On':'Off')}${stat('Resolver fallback',data.dnsFallback?'On':'Off')}
 ${stat('Adaptive DNS',data.adaptiveDns?'Recommendations on':'Off')}
 ${data.adaptiveDns?btn('View recommendations','route:tab:health','small'):''}
 ${stat('Host overrides',Object.keys(data.hosts).length)}</section>
 ${routingCard('dnsRules','Domain routing','Send matching domains to a specific resolver. Other lookups use your defaults.')}</div>`;
}
// Health reads are passive. Only the explicit check sends test traffic.
let healthData=null,healthLoading='',healthError='',healthVersion=0;
function clearHealth(){
 healthVersion++;healthData=null;healthLoading='';healthError='';
}
const milliseconds=n=>Number.isFinite(n)?n+' ms':'—';
function healthTrend(samples){
 if(!samples.length)return '<span class="muted">No samples</span>';
 const values=samples.map(s=>typeof s==='number'?s:s?.alive?s.latencyMs:null);
 const peak=Math.max(1,...values.filter(Number.isFinite));
 const x=i=>samples.length===1?176:Math.round(4+172*i/(samples.length-1)),y=v=>Math.round(35-30*v/peak);
 let line='',markers='';
 const labels=values.map((value,i)=>{
  const label=Number.isFinite(value)?milliseconds(value):'Failed';
  const at=samples[i]?.at;
  const title='<title>'+esc((at?dateTime(at*1000):'Check '+(i+1))+' · '+label)+'</title>';
  if(!Number.isFinite(value)){
   markers+=`<path d="M${x(i)-2} 36l4 4m-4 0 4-4" stroke="var(--danger)" stroke-width="2">${title}</path>`;
  }else{
   line+=(Number.isFinite(values[i-1])?'L':'M')+x(i)+' '+y(value);
   markers+=`<circle cx="${x(i)}" cy="${y(value)}" r="${i===values.length-1?3:1.75}" fill="currentColor">${title}</circle>`;
  }
  return label;
 });
 return `<svg class="health-trend" role="img" aria-label="Latency, oldest first. ${esc(labels.join(', '))}" viewBox="0 0 180 44">
 <path stroke="var(--edge)" d="M3 36H177M3 20H177" stroke-dasharray="3 4"/>
 <path stroke="currentColor" stroke-width="2" stroke-linejoin="round" fill="none" d="${line}"/>${markers}</svg>`;
}
function healthRow(row){
 const samples=row.history||[],outbound=row.tag!=null;
 const failures=samples.filter(s=>s==null||s.alive===false).length;
 const label=row.unhealthy?'Unhealthy':row.alive==null?'Unchecked':row.alive?'Available':'Failed';
 const state=row.unhealthy||row.alive===false?'failed':row.alive?'ok':'';
 const metric=(name,value)=>`<div><small>${name}</small><strong>${esc(value)}</strong></div>`;
 const phases=[row.tcpMs!=null?'TCP '+milliseconds(row.tcpMs):'',row.tlsMs!=null?'TLS '+milliseconds(row.tlsMs):''].filter(Boolean);
 const caption=outbound?(row.checkedAt?'Checked '+when(row.checkedAt):''):phases.join(' · ');
 return `<li class="health-row"><div><strong>${esc(row.tag??row.server)}</strong>
 <span class="state-label ${state}">${label}</span>${row.family?' · '+esc(row.family):''}
 ${caption?'<small>'+esc(caption)+'</small>':''}</div>
 <div class="health-plot">${healthTrend(samples)}</div>
 ${metric('Latency',milliseconds(row.latencyMs))}
 ${outbound?metric('Total failures',row.failures??'—'):metric('Average',milliseconds(row.meanMs))}
 ${metric('Jitter',milliseconds(row.jitterMs))}
 ${metric('Success',row.successPct==null?'—':row.successPct+'%')}
 ${metric('Failures',samples.length?failures+' / '+samples.length:'—')}</li>`;
}
function healthReadings(){
 if(!healthData)return hint(healthError?'Refresh to try again.':'Loading saved readings…');
 const section=(title,rows,empty)=>`<section class="card live-card"><div class="card-head"><h3>${title}</h3>
 <small>${rows.filter(r=>r.alive&&!r.unhealthy).length} of ${rows.length} available</small></div>
 ${rows.length?`<ul class="health-list">${rows.map(healthRow).join('')}</ul>`:hint(empty)}</section>`;
 return tcpHealth(healthData.quality)+dnsRank(healthData.adaptiveDns)+section('Direct HTTPS',healthData.paths,'Check now to compare IPv4 and IPv6.')+
  section('DNS resolvers',healthData.dns,'No DNS readings yet. Checks use saved public resolvers.')+
  section('Outbounds',healthData.outbounds,'Test a saved outbound from the Outbounds tab.');
}
function healthStatus(){
 if(healthLoading==='check'||healthData?.running)return 'Checking saved paths…';
 return healthData?.checkedAt?'Last check · '+dateTime(healthData.checkedAt*1000):healthData?'No checks yet':'Loading…';
}
function routeHealth(data){
 const checking=healthLoading==='check'||healthData?.running;
 const saved=!!inventory.routing?.autoBenchmark;
 return `<section class="card live-card health-controls">
 <div class="card-head"><div><h3>Network health</h3><small id="healthStatus" role="status">${healthStatus()}</small></div>
 <div class="actions">${btn(icon('download')+' Download report','route:report')}
 <button type="button" class="btn primary" data-action="route:check" ${checking?'disabled':''}>${icon('Xray')} Check now</button></div></div>
 ${hint('Check saved DNS resolvers and direct HTTPS paths to one.one.one.one over IPv4 and IPv6. Outbound results come from manual tests and monitored balancers.')}
 <div class="stat-row"><span>Automatic checks</span><strong>${saved?'On':'Off'}${data.autoBenchmark!==saved?' · Draft '+(data.autoBenchmark?'on':'off'):''}</strong>
 ${btn('Configure','route:preset:custom','small')}</div>
 ${hint('Charts show recent checks from oldest to newest. Crosses mark failures. Each chart uses its own latency scale.')}
 <div role="alert" class="warn" id="healthError" ${healthError?'':'hidden'}>${esc(healthError)}</div></section>
 <div id="healthReadings">${healthReadings()}</div>`;
}
function updateHealth(){
 const output=$('#healthReadings');
 if(!output)return;
 $('#healthStatus').textContent=healthStatus();
 $('[data-action="route:check"]').disabled=healthLoading==='check'||!!healthData?.running;
 const alert=$('#healthError');
 alert.textContent=healthError;alert.hidden=!healthError;
 const markup=healthReadings();
 if(output.healthMarkup!==markup){output.innerHTML=markup;output.healthMarkup=markup}
}
async function loadHealth(checkNow=false){
 if(!token||page!=='routing'||routeTab!=='health'||healthLoading==='check'||(healthLoading&&!checkNow))return;
 const id=++healthVersion;
 healthLoading=checkNow?'check':'read';
 if(checkNow){healthError='';updateHealth()}
 try{
  const result=await request('health',checkNow?{}:null,token,40000);
  if(id!==healthVersion)return;
  healthData=result;healthError='';
 }catch(e){
  if(id!==healthVersion)return;
  if(e.status===401)return lockConsole();
  healthError=e.message||'Readings unavailable. Refresh to try again.';
  if(checkNow)announce(healthError);
 }finally{
  if(id===healthVersion){healthLoading='';updateHealth()}
 }
}
async function downloadReport(){
 const key=token,button=$('[data-action="route:report"]');
 if(button)button.disabled=true;
 try{
  const report=await request('report');
  if(key===token)download('nodal-network-report.json',pretty(report));
 }catch(e){
  if(key!==token)return;
  if(e.status===401)return lockConsole();
  announce(e.message||'Could not download the report. Try again.');
 }finally{if(button)button.disabled=false}
}
function routeDiagnostics(){
 return `<div class="panel-grid"><section class="card live-card"><div class="card-head"><h3>Route simulator</h3></div>
 ${hint('Test the current draft without sending traffic. Enter an IP to match address rules. The simulator does not resolve names.')}
 <form class="native-form" id="simulateRoute" autocomplete="off">
 ${pair(field('domain','Domain','','text','placeholder="example.org" autocapitalize="off"'),field('ip','IP address','','text','placeholder="192.0.2.5"'))}
 ${pair(field('port','Port',443,'number','min="1" max="65535"'),pick('network','Network','tcp',{tcp:'TCP',udp:'UDP'}))}
 ${pick('protocol','Protocol','tls',{'':'Unspecified',tls:'TLS',http:'HTTP',quic:'QUIC',bittorrent:'BitTorrent'})}
 ${pair(pick('inboundTag','Inbound','',Object.fromEntries([['','Unspecified'],...inventory.items.map(r=>[r.id,r.name])])),pick('clientId','Client','',Object.fromEntries([['','Unspecified'],...routeClients()])))}
 <button class="btn primary" type="submit">Simulate route</button>
 <div id="simulationResult" role="status" hidden></div></form></section>
 <div><section class="card live-card"><div class="card-head"><h3>Rule conflicts</h3>${btn('Check rules','route:lint','small')}</div>
 <div id="ruleIssues" role="status">${hint('Check this draft for conflicting or unreachable rules before applying it.')}</div></section>
 <section class="card live-card"><div class="card-head"><h3>GeoIP and GeoSite</h3>${btn('Commands','guide:geo','small')}</div>
 <div id="routeGeo">${routeGeo()}</div>${hint('Use the server commands to update local datasets or schedule automatic updates.')}</section></div></div>`;
}
async function diagnoseRoute(form){
 const output=form?$('#simulationResult'):$('#ruleIssues'),button=form?$('button[type=submit]',form):$('[data-action="route:lint"]');
 const payload={routing:routes()};
 if(form){
  for(const [k,v] of new FormData(form))if(v.trim())payload[k]=k==='port'?Number(v):v.trim();
  if(!payload.domain&&!payload.ip&&!payload.port){
   output.hidden=false;output.textContent='Enter a domain, an IP address or a port.';return;
  }
 }
 const key=token;
 button.disabled=true;output.hidden=false;output.textContent=form?'Simulating…':'Checking…';
 try{
  const result=await request('diagnose',payload);
  if(token!==key||!output.isConnected)return;
  const title=result.index==null?(result.target==='deny'?'Private network block':'Default route'):'Rule '+(result.index+1);
  output.innerHTML=form?`<strong>${esc(title)} → ${esc(result.target)}</strong>${hint(result.reason)}`:'';
  const issues=$('#ruleIssues');
  issues.innerHTML=result.warnings.length?`<ul>${result.warnings.map(w=>'<li>'+esc(w)+'</li>').join('')}</ul>`:hint('No conflicts detected.');
 }catch(e){
  if(token!==key)return;
  if(e.status===401)return lockConsole();
  output.textContent=e.message||'Check failed. Refresh and try again.';
 }finally{button.disabled=false}
}
async function probeRoute(kind,value){
 const key=token,title=kind==='tag'?'Outbound test':'DNS test';
 dialog(title,hint(value)+'<div id="routeTestResult" role="status">Testing the saved configuration…</div>');
 const output=$('#routeTestResult');
 try{
  const result=await request('probe',{[kind]:value});
  if(key!==token||!output.isConnected)return;
  if(kind==='tag')loadRouting();
  output.innerHTML=stat('Reachability',result.alive?'Available':'Failed')+
   stat('Latency',result.latencyMs==null?'—':esc(result.latencyMs)+' ms')+hint(result.reason||'');
 }catch(e){
  if(key!==token)return;
  if(e.status===401)return lockConsole();
  output.textContent=e.message||'Test failed. Refresh and try again.';
 }
}
function routingView(){
 const head=`<div class="page-head route-head"><h1>Routing</h1><div class="actions">
 <button class="btn icon-btn" data-action="refresh" aria-label="Refresh routing">${icon('refresh')}</button>
 ${btn(icon('config')+' Edit JSON','route:raw')}</div></div>`;
 if(inventory.state!=='ready')return head+stateMessage();
 const data=routes(),stale=routingDraft&&routingDraft.revision!==inventory.revision;
 const content={overview:routeOverview,rules:routeRules,outbounds:routeOutbounds,dns:routeDNS,health:routeHealth,diagnostics:routeDiagnostics}[routeTab](data);
 return head+`<div class="routing"><nav class="route-tabs" aria-label="Routing">
 ${Object.entries(routeTabs).map(([id,title])=>`<button data-action="route:tab:${id}" ${routeTab===id?'aria-current="page"':''}>${title}</button>`).join('')}</nav>
 ${routingDraft?`<section class="card live-card draft-bar"><div><h3>${stale?'Configuration changed':'Unapplied changes'}</h3>
 ${hint(stale?'Copy your draft from Edit JSON, discard it and review it against the current configuration.':'Locking Nodal clears this draft.')}</div>
 <div class="actions">${btn('Discard','route:discard')}${stale?'':btn('Review changes','route:apply','primary')}</div></section>`:''}
 ${['overview','outbounds','diagnostics'].includes(routeTab)?`<div id="readingStatus" class="notice" role="status" ${routeReadError?'':'hidden'}>${esc(routeReadError)}</div>`: ''}
 ${content}</div>`;
}
function initRouting(){
 const form=$('#simulateRoute');
 if(form)form.onsubmit=e=>{e.preventDefault();diagnoseRoute(form)};
 for(const handle of $$('.route-grab'))handle.onpointerdown=e=>{
  if(e.button!==0||!e.isPrimary||saving)return;
  const source=handle.closest('[data-rule]'),rows=$$('[data-rule]'),from=Number(source.dataset.rule);
  let to=from;
  handle.setPointerCapture(e.pointerId);
  source.classList.add('moving');
  const clear=()=>rows[to]?.classList.remove('drop-before','drop-after');
  handle.onpointermove=event=>{
   const target=document.elementFromPoint(event.clientX,event.clientY)?.closest('[data-rule]');
   if(!target)return;
   clear();to=Number(target.dataset.rule);
   if(to!==from)target.classList.add(to<from?'drop-before':'drop-after');
  };
  handle.onlostpointercapture=handle.onpointerup=event=>{
   clear();source.classList.remove('moving');
   handle.onpointermove=handle.onlostpointercapture=handle.onpointerup=null;
   if(event.type==='pointerup'&&from!==to)routeAction('route:move:'+from+':'+to);
  };
 };
}
const stringList=value=>Array.isArray(value)&&value.every(s=>typeof s==='string');
function validateRouteShape(value){
 if(!stringList(value.dns)||!value.hosts||typeof value.hosts!=='object'||Array.isArray(value.hosts)||Object.values(value.hosts).some(x=>typeof x!=='string'))
  throw new Error('DNS must be a list of addresses. Hosts must map domain names to addresses.');
 for(const key of Object.keys(routeLabel)){
  if(!Array.isArray(value[key])||!value[key].every(x=>x&&typeof x==='object'&&!Array.isArray(x)))throw new Error(key+' must be an array of objects.');
 }
 if(!value.outbounds.every(o=>o.protocol==='warp'?o.tag==='warp'&&Object.keys(o).length===2:
  typeof o.protocol==='string'&&Object.hasOwn(outboundProtocols,o.protocol)&&typeof o.tag==='string'
  &&(!('strategy' in o)||typeof o.strategy==='string')&&(!('address' in o)||typeof o.address==='string')&&(!('port' in o)||Number.isInteger(o.port))))throw new Error('Check outbound protocols and tags.');
 if(!value.balancers.every(b=>stringList(b.selector)&&typeof b.tag==='string'&&(!('strategy' in b)||typeof b.strategy==='string')&&(!('fallbackTag' in b)||typeof b.fallbackTag==='string')))throw new Error('Check balancer selectors and tags.');
 const warp=hasWarp(value);
 if(warp&&[...value.outbounds,...value.balancers].filter(item=>item.tag==='warp').length!==1)throw new Error('Use a single outbound with the tag “warp”.');
 if('warpSettings' in value){
  if(!warp)throw new Error('Add the WARP outbound before configuring warpSettings.');
  const settings=value.warpSettings;
  if(!settings||typeof settings!=='object'||Array.isArray(settings)||Object.keys(settings).some(k=>!['mode','limit','burstLimit','privacy','recovery'].includes(k)))
   throw new Error('Use mode, limit, burstLimit, privacy and recovery in warpSettings.');
  if('mode' in settings&&!['proxy','tunnel'].includes(settings.mode))throw new Error('Choose proxy or tunnel for WARP mode.');
  const {limit,burstLimit,privacy,recovery}=warpSettings(value);
  if(!Number.isInteger(limit)||limit<4||limit>128)throw new Error('Use a WARP stream limit from 4 to 128 in whole numbers.');
  if(!Number.isInteger(burstLimit)||burstLimit<limit||burstLimit>1000)throw new Error('Use a whole number from '+limit+' to 1000 for the WARP adaptive maximum.');
  if(typeof privacy!=='boolean'||typeof recovery!=='boolean')throw new Error('Use true or false for WARP privacy and recovery.');
  if(tunnelMode(value)&&!privacy)throw new Error('Tunnel requires WARP privacy and no Direct fallback.');
  const conflict=value.balancers.find(unsafeWarpPool);
  if(privacy&&conflict)throw new Error('WARP privacy requires only warp as the selector and deny or no failover in “'+conflict.tag+'”.');
 }
 if(typeof value.adaptiveDns!=='boolean')throw new Error('Use true or false for adaptiveDns.');
 if(typeof value.autoBenchmark!=='boolean')throw new Error('Use true or false for autoBenchmark.');
 for(const b of value.balancers){
  if(warp&&b.selector.some(s=>('warp'.startsWith(s)&&s!=='warp')||(s==='warp'&&value.outbounds.some(o=>o.tag!=='warp'&&o.tag.startsWith('warp')&&!b.selector.includes(o.tag)))))
   throw new Error('Remove ambiguous WARP tag prefixes in “'+b.tag+'”.');
  if(b.strategy!=='sticky'&&('cooldown' in b||'marginMs' in b))throw new Error('Only sticky balancers use cooldown and margin.');
  for(const [name,max] of [['cooldown',3600],['marginMs',1000]]){
   if(name in b&&(!Number.isInteger(b[name])||b[name]<0||b[name]>max))throw new Error(`Use a whole number from 0 to ${max} for ${name}.`);
  }
 }
 if(!value.dnsRules.every(r=>stringList(r.domains)&&typeof r.server==='string'))throw new Error('Check the DNS domains and resolvers.');
 if(!value.split||typeof value.split!=='object'||Array.isArray(value.split)||!stringList(value.split.domains??[])||!stringList(value.split.ip??[]))throw new Error('Check the bypass domains and IP networks.');
 if(!Number.isInteger(value.probeInterval)||value.probeInterval<10||value.probeInterval>3600)throw new Error('Use a probe interval from 10 to 3600 seconds.');
 if(typeof value.ipStrategy!=='string'||!Object.hasOwn(ipStrategies,value.ipStrategy)||typeof value.dnsCache!=='boolean'||typeof value.dnsFallback!=='boolean')throw new Error('Check the IP strategy and DNS preferences.');
 for(const r of value.rules){
  for(const key of ['outboundTag','balancerTag','port','network'])if(key in r&&typeof r[key]!=='string')throw new Error(`Use a string for ${key}.`);
  for(const key of ['domain','ip','inboundTag','protocol','clients'])if(key in r&&!stringList(r[key]))throw new Error(`Use an array of strings for ${key}.`);
  if('enabled' in r&&typeof r.enabled!=='boolean')throw new Error('Use true or false for enabled.');
  if(warp&&warpRule(value,r)&&!tunnelMode(value)&&r.network!=='tcp')throw new Error('Choose TCP for rule '+(value.rules.indexOf(r)+1)+'. The WARP local proxy and its balancers only support TCP.');
  if('network' in r&&!['tcp','udp','tcp,udp'].includes(r.network))throw new Error('Choose TCP, UDP or both for the rule network.');
 }
}
function stageRoutes(value,revision){
 value={...routeDefaults(),...value};
 validateRouteShape(value);
 routingDraft={value,revision};
 closeSheet();page='routing';render();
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
function domainFields(domains=[],dns=false){
 const legacy=!dns&&domains.some(name=>!name.includes(':'));
 return area('domain','Destination domains',domains.join('\n'),'rows="2" placeholder="example.org"')+
  pick('match','Match new names','domain',{domain:'Domain and subdomains',full:'Exact name only'})+
  hint('Use commas or new lines. Explicit domain: and full: prefixes take priority.'+
   (legacy?' Existing unprefixed names keep their legacy substring match. Add a prefix to change one.':''));
}
function domainEntries(d,legacy=[]){
 const mode=d.get('match')==='full'?'full':'domain';
 return splitList(d.get('domain')).map(name=>{
  if(name.startsWith('geosite:')||legacy.includes(name))return name;
  return (name.includes(':')?'':mode+':')+name.toLowerCase();
 });
}
const dnsHint='Enter a public IP or one of these DNS over HTTPS URLs.';
const dnsOptions=()=>hint(dnsHint)+dohServers.map(url=>`<code class="command-line">${url}</code>`).join('');
function routeFields(key,t,data){
 const tags=outboundOptions(data);
 if(key==='outbounds')return outboundFields(t);
 if(key==='dnsRules')return domainFields(t.domains,true)+field('server','Resolver',t.server||data.dns[0]||'','text','required placeholder="1.1.1.1" autocapitalize="off"')+dnsOptions();
 if(key==='balancers')return field('tag','Unique tag',t.tag,'text','required')+pick('strategy','Strategy',t.strategy||'random',balanceMethods)+
  '<div id="stickyOptions">'+pair(field('cooldown','Cooldown in seconds',t.cooldown??120,'number','min="0" max="3600" required'),
   field('marginMs','Switch margin in ms',t.marginMs??25,'number','min="0" max="1000" required'))+
  hint('Keep the current outbound during cooldown. Afterwards, switch only for a faster path by at least the margin. Failed paths can switch immediately.')+'</div>'+
  '<div><h3>Outbound selectors</h3>'+tagChecks('selector',tags.map(tag=>[tag,tag]),t.selector)+'</div>'+
  pick('fallbackTag','Failover destination',t.fallbackTag||'',Object.fromEntries([['','Default'],...tags.map(tag=>[tag,tag])]))+
  hint('Choose an outbound outside the selection. Lowest latency and sticky latency default to deny until an outbound is available. Other strategies skip checks unless you set a failover destination.');
 const warp=hasWarp(data),tunnel=tunnelMode(data),label=tunnel?' · Tunnel':' · TCP only';
 const targets=Object.fromEntries([...tags.map(tag=>['outboundTag:'+tag,`Outbound · ${tag}`+(warp&&tag==='warp'?label:'')]),
  ...data.balancers.map(b=>['balancerTag:'+b.tag,`Balancer · ${b.tag}`+(warp&&usesWarp(b)?label:'')])]);
 const target=t.balancerTag?'balancerTag:'+t.balancerTag:'outboundTag:'+(t.outboundTag||'internet');
 const choices=inventory.items.map(r=>[r.id,r.name]),clients=routeClients();
 return pick('target','Send matching traffic to',target,targets)+
  (warp?'<p class="hint" id="warpRuleHint" hidden>'+(tunnel?'Tunnel accepts TCP and UDP. If the gateway fails, matching traffic stops. DNS is separate.':
   'WARP needs TCP. UDP and DNS may go direct. Without failover, a proxy outage stops matching connections.')+'</p>':'')+
  domainFields(t.domain)+area('ip','Destination IPs or networks',(t.ip||[]).join('\n'),'rows="2" placeholder="192.0.2.0/24"')+
  hint('With local Geo data, use geosite:NAME for domains and geoip:CODE for addresses.')+
  pair(field('port','Destination ports',t.port,'text','placeholder="80,443"'),pick('network','Network',t.network||'',{'':'Any',tcp:'TCP',udp:'UDP','tcp,udp':'TCP and UDP'}))+
  '<div><h3>Protocols</h3>'+tagChecks('protocol',[['http','HTTP'],['tls','TLS'],['quic','QUIC'],['bittorrent','BitTorrent']],t.protocol)+'</div>'+
  (choices.length?'<div><h3>Limit to inbounds</h3>'+tagChecks('inboundTag',choices,t.inboundTag)+'</div>':'')+
  (clients.length?'<div><h3>Limit to clients</h3>'+hint('Leave empty to include every client.')+
   (clients.length>5?field('findClient','Filter clients','','search','placeholder="Client or inbound name"'):'')+
   tagChecks('clients',clients,t.clients)+'</div>':'');
}
function routeRecord(key,d,existing={}){
 if(key==='dnsRules'){
  const domains=domainEntries(d);
  if(!domains.length)throw new Error('Add at least one domain.');
  return {domains,server:d.get('server').trim()};
 }
 if(key==='rules'){
  const target=d.get('target'),split=target.indexOf(':');
  const rule={[target.slice(0,split)]:target.slice(split+1)};
  for(const key of ['domain','ip','protocol','inboundTag','clients']){
   const values=key==='domain'?domainEntries(d,existing.domain):key==='ip'?splitList(d.get(key)):d.getAll(key);
   if(values.length)rule[key]=values;
  }
  for(const key of ['network','port'])if(d.get(key)?.trim())rule[key]=d.get(key).trim();
  if(Object.keys(rule).length===1)throw new Error('Specify at least one condition for the rule.');
  if(existing.enabled===false)rule.enabled=false;
  return rule;
 }
 const tag=d.get('tag').trim();
 if(!/^[a-zA-Z0-9_-]{1,48}$/.test(tag))throw new Error('Use up to 48 letters, digits, dashes or underscores for the tag.');
 if(key==='balancers'){
  const selector=d.getAll('selector'),fallbackTag=d.get('fallbackTag');
  if(!selector.length)throw new Error('Select an outbound for this balancer.');
  if(selector.includes(fallbackTag))throw new Error('Choose a failover destination outside the selected outbounds.');
  const strategy=d.get('strategy');
  return {tag,selector,strategy,...(strategy==='sticky'?{cooldown:Number(d.get('cooldown')??120),marginMs:Number(d.get('marginMs')??25)}:{}),...(fallbackTag?{fallbackTag}:{})};
 }
 const protocol=d.get('protocol');
 if(protocol==='freedom')return {tag,protocol,strategy:d.get('strategy')};
 if(protocol==='blackhole')return {tag,protocol};
 return {tag,protocol,address:d.get('address').trim(),port:Number(d.get('port'))};
}
function routeAction(code){
 if(saving||inventory.state!=='ready')return;
 const [,key,index,pos]=code.split(':'),i=Number(index);
 if(key==='tab'&&Object.hasOwn(routeTabs,index)){
  routeTab=index;render();
  $('[data-action="'+code+'"]')?.focus({preventScroll:true});
  if(index==='health')return loadHealth();
  if(['overview','outbounds','diagnostics'].includes(index))loadRouting();
  return;
 }
 if(key==='check')return loadHealth(true);
 if(key==='report')return downloadReport();
 if(key==='lint')return diagnoseRoute();
 if(key==='compare')return compareExits();
 const data=JSON.parse(JSON.stringify(routes())),revision=routingDraft?.revision??inventory.revision;
 const stage=()=>stageRoutes(data,revision);
 if(key==='warp')return warpForm(data,revision);
 if(key==='rank'){
  const advice=healthData?.adaptiveDns;
  if(!canRank(data,advice))return announce('Refresh Network health to get the latest suggestion.');
  data.dns=[...advice.order];
  routeTab='dns';
  return stage();
 }
 if(key==='test'){
  const saved=inventory.routing;
  if(index==='dns'){
   const server=resolvers(data)[Number(pos)];
   if(resolvers(saved).includes(server))return probeRoute('dns',server);
  }else if(index==='tag'){
   if(pos==='-1')return probeRoute('tag','internet');
   const item=data.outbounds[Number(pos)];
   if(item&&savedOutbound(item,data))return probeRoute('tag',item.tag);
  }
  return;
 }
 if(key==='preset'&&Object.hasOwn(routePresets,index)){
  const [name,,note]=routePresets[index],custom=index==='custom';
  const bypass=index==='privacy'&&(data.split.domains?.length||data.split.ip?.length);
  return editForm(name,hint(note)+(custom?
   pick('ipStrategy','Default address strategy',data.ipStrategy,ipStrategies)+
   hint('IP preferences affect DNS resolution. Literal addresses keep their original IP family. Encrypted DNS requires HTTPS resolvers for all default and domain lookups.')+
   field('probeInterval','Outbound probe interval in seconds',data.probeInterval,'number','min="10" max="3600" required')+
   check('autoBenchmark','Automatically check DNS and direct HTTPS paths',data.autoBenchmark)+
   hint('Every five minutes, Nodal queries your saved resolvers and checks one.one.one.one over IPv4 and IPv6. Outbound monitoring runs separately.'):
   hint('Review the settings in your draft before applying them.'))+
   (bypass?hint('Privacy removes direct bypasses from exported profiles by default.')+check('keepSplit','Keep existing bypasses and allow those destinations to connect outside the tunnel.'):''),
   'Save draft',d=>{
    if(custom){data.ipStrategy=d.get('ipStrategy');data.probeInterval=Number(d.get('probeInterval'));data.autoBenchmark=d.has('autoBenchmark')}
    else applyPreset(data,index);
    if(bypass&&!d.has('keepSplit'))data.split={domains:[],ip:[]};
    stage();
   });
 }
 if(key==='raw'){
  const info='Edit the Nodal routing settings. The generated Xray configuration is available separately.';
  return editForm('Routing JSON',hint(info)+area('routing','Routing settings',pretty(data),'class="code-view" rows="15" required'),
   'Save draft',d=>stageRoutes(jsonObject(d.get('routing')),revision),'',true);
 }
 if(key==='apply'&&routingDraft&&revision===inventory.revision){
  const summary=`${data.outbounds.length} custom outbounds · ${data.balancers.length} balancers · ${data.rules.length} rules · ${data.dns.length} resolvers`;
  const warning=warpTuningOnly(data,inventory.routing)?'Apply WARP limits and recovery settings without restarting Xray.':
   'Replace routing and DNS settings. Applying changes may disconnect clients.';
  return editor('Review routing',hint(summary)+area('preview','Proposed settings',pretty(data),'readonly class="code-view" rows="12"'),
   'Apply routing',()=>({action:'routing',routing:data}),warning,revision);
 }
 if(key==='discard')return editForm('Discard routing draft?',hint('This removes the unsaved changes in this tab.'),'Discard draft',()=>{
  routingDraft=null;closeSheet();render();
 });
 if(key==='split'){
  return editForm('Split tunneling',hint('All clients using new Xray JSON or Mihomo exports will reach these destinations directly. Enter one domain or network per line.')+
   area('domains','Bypass domains',(data.split.domains||[]).join('\n'),'rows="4" placeholder="example.org"')+
   area('ip','Bypass IPs or networks',(data.split.ip||[]).join('\n'),'rows="4" placeholder="192.0.2.0/24"'),'Save draft',d=>{
    data.split={domains:splitList(d.get('domains').toLowerCase()),ip:splitList(d.get('ip'))};stage();
   });
 }
 if(key==='dns'){
  const hosts=Object.entries(data.hosts).map(([host,addr])=>`${host} ${addr}`).join('\n');
  return editForm('DNS',area('dns','Default resolvers',data.dns.join('\n'),'rows="4" placeholder="1.1.1.1"')+
   hint('Use up to 16 resolvers, one per line. An empty list uses system DNS.')+dnsOptions()+
   check('dnsCache','Cache DNS answers',data.dnsCache)+check('dnsFallback','Try other resolvers if a lookup fails',data.dnsFallback)+
   hint('With fallback off, only the first applicable resolver is used.')+
   check('adaptiveDns','Adaptive DNS recommendations',data.adaptiveDns)+
   hint('Network health compares three recent checks. You review each change before applying it. Enable fallback to compare resolvers.')+
   area('hosts','Host overrides',hosts,'rows="5" placeholder="example.org 192.0.2.1"')+
   hint('Enter one domain and IP address per line, separated by a space.'),'Save draft',d=>{
   data.dns=splitList(d.get('dns'));data.hosts=parseHosts(d.get('hosts'));
   data.dnsCache=d.has('dnsCache');data.dnsFallback=d.has('dnsFallback');data.adaptiveDns=d.has('adaptiveDns');stage();
  });
 }
 if(key==='remove'&&Object.hasOwn(routeLabel,index)){
  const record=data[index][Number(pos)];
  if(!record)return;
  if((index==='outbounds'&&data.balancers.some(b=>b.selector.includes(record.tag)||b.fallbackTag===record.tag))||
    (record.tag&&data.rules.some(r=>(r.outboundTag||r.balancerTag)===record.tag))){
   if(record.protocol==='warp')return dialog('WARP is in use',hint('Change or remove rules that use WARP, then remove it from balancers. Check for separate UDP blocking rules before applying.')+btn('View rules','route:tab:rules'));
   return dialog('Tag in use',hint('Remove this tag from routing rules and balancers before deleting it.'));
  }
  if(record.protocol==='warp')delete data.warpSettings;
  data[index].splice(Number(pos),1);return stage();
 }
 if(key==='toggle'&&data.rules[i]){
  data.rules[i].enabled=data.rules[i].enabled===false;
  stage();$('[data-action="'+code+'"]')?.focus({preventScroll:true});return;
 }
 if(['up','down','move'].includes(key)){
  const next=key==='move'?Number(pos):i+(key==='up'?-1:1);
  if(!data.rules[i]||!data.rules[next]||i===next)return;
  data.rules.splice(next,0,data.rules.splice(i,1)[0]);stage();
  $('[data-action="route:rules:'+next+'"]')?.focus({preventScroll:true});return;
 }
 if(!Object.hasOwn(routeLabel,key))return;
 const existing=data[key][i],name=key==='dnsRules'?'DNS rule':routeLabel[key].toLowerCase();
 if(key==='outbounds'&&existing?.protocol==='warp')return;
 const form=editForm((existing?'Edit ':'New ')+name,routeFields(key,existing||{},data),'Save draft',d=>{
  const t=routeRecord(key,d,existing);
  // Failed validation must leave the form's source unchanged for another attempt.
  const draft=JSON.parse(JSON.stringify(data));
  if(t.tag&&existing?.tag!==t.tag){
   if(['internet','deny','metrics',...data.outbounds.map(o=>o.tag),...data.balancers.map(b=>b.tag)].includes(t.tag)){
    throw new Error('Choose a unique outbound or balancer tag.');
   }
   if(existing){
    const field=key==='outbounds'?'outboundTag':'balancerTag';
    for(const rule of draft.rules)if(rule[field]===existing.tag)rule[field]=t.tag;
    if(key==='outbounds')for(const pool of draft.balancers){
     pool.selector=pool.selector.map(s=>s===existing.tag?t.tag:s);
     if(pool.fallbackTag===existing.tag)pool.fallbackTag=t.tag;
    }
   }
  }
  if(existing)draft[key][i]=t;else draft[key].push(t);
  stageRoutes(draft,revision);
 });
 if(key==='outbounds')setOutboundMode(form);
 if(key==='rules'&&hasWarp(data)){
  const {target,network}=form.elements;
  target.onchange=()=>{
   const [field,tag]=target.value.split(':');
   const warp=warpRule(data,{[field]:tag});
   $('#warpRuleHint').hidden=!warp;
   if(warp&&!existing&&!network.value)network.value=tunnelMode(data)?'tcp,udp':'tcp';
  };
  target.onchange();
 }
 if(key==='balancers'){
  const {strategy,cooldown,marginMs}=form.elements;
  strategy.onchange=()=>{$('#stickyOptions').hidden=cooldown.disabled=marginMs.disabled=strategy.value!=='sticky'};
  strategy.onchange();
 }
 filterRouteClients(form);
}
function filterRouteClients(form){
 const search=form.elements?.findClient;
 if(search)search.oninput=()=>{
  const term=search.value.trim().toLowerCase();
  for(const input of $$('[name=clients]',form))input.parentElement.hidden=!input.parentElement.textContent.toLowerCase().includes(term);
 };
}

// Host history contains Unix seconds, received KiB/s, sent KiB/s and CPU usage.
function liveReadings(){
 const samples=(host?.history||[]).filter(p=>Number.isFinite(p[0])&&Number.isFinite(p[1])&&Number.isFinite(p[2]));
 if(!samples.length)return [];
 const end=samples.at(-1)[0],cutoff=end-parseInt(range,10)*60;
 const rows=samples.filter(p=>p[0]>=cutoff);
 const start=rows[0][0],elapsed=end-start;
 // Timestamps have second resolution. Keep every observation if the host clock repeats.
 const timed=elapsed>0&&rows.every((p,i)=>!i||p[0]>rows[i-1][0]);
 return rows.map(([time,down,up],i)=>({time,down,up,x:timed?(time-start)/elapsed:i/Math.max(1,rows.length-1)}));
}
function liveRate(rate,precise=false){
 if(!Number.isFinite(rate))return ['—',''];
 const units=['KiB/s','MiB/s','GiB/s','TiB/s'];
 let unit=0;
 while(rate>=1024&&unit<units.length-1){rate/=1024;unit++}
 const value=precise||rate>0&&rate<1?rate.toFixed(2).replace(/0$/,''):rate.toFixed(rate>=100?0:1);
 return [value,units[unit]];
}
function liveClock(t,seconds=true){
 const d=new Date(t*1000);
 return [d.getHours(),d.getMinutes(),...(seconds?[d.getSeconds()]:[])].map(n=>String(n).padStart(2,'0')).join(':');
}
function liveDescription(p){
 return `${liveClock(p.time)}, download ${liveRate(p.down,true).join(' ')}, upload ${liveRate(p.up,true).join(' ')}`;
}
function liveCurve(points,key,peak,full){
 // Bound the SVG size for long windows without losing short peaks or troughs.
 // Inspection always uses every original reading.
 const step=Math.ceil(points.length/(full?720:360)),last=points.length-1;
 let path='',prevX=0,prevY;
 function add(index){
  const p=points[index],x=+(1000*p.x).toFixed(2),y=+(200-184*p[key]/(peak||1)).toFixed(2);
  const mid=(prevX+x)/2;
  path+=index?` C${mid} ${prevY} ${mid} ${y} ${x} ${y}`:`M${x} ${y}`;
  prevX=x;prevY=y;
 }
 add(0);
 for(let i=1;i<last;i+=step){
  let low=i,high=i;
  for(let j=i+1;j<Math.min(i+step,last);j++){
   if(points[j][key]<points[low][key])low=j;
   if(points[j][key]>points[high][key])high=j;
  }
  add(Math.min(low,high));
  if(high!==low)add(Math.max(low,high));
 }
 add(last);
 const id='live-'+key+(full?'-wide':'');
 return `<path d="${path} L1000 200 H0Z" fill="url(#${id})"/>
 <path class="line ${key==='down'?'download':'upload'}-line" d="${path}" fill="none" stroke="var(--${key})"
 stroke-width="${key==='down'?2.15:1.9}" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>`;
}
function liveGraph(points,full){
 if(points.length<2)return '<div class="live-wait" role="status">Collecting the first two readings…</div>';
 const latest=points.at(-1),start=points[0].time,span=latest.time-start;
 const peak=points.reduce((v,p)=>Math.max(v,p.down,p.up),0);
 const ticks=span<=0?1:span<6?2:7;
 return `<div class="live-plot" tabindex="0" role="slider" aria-label="Network activity history. Use arrow keys to inspect readings."
 aria-valuemin="1" aria-valuemax="${points.length}" aria-valuenow="${points.length}" aria-valuetext="${liveDescription(latest)}">
 <svg viewBox="0 0 1000 200" preserveAspectRatio="none" aria-hidden="true"><defs>
 ${['down','up'].map(c=>`<linearGradient id="live-${c}${full?'-wide':''}" x1="0" y1="0" x2="0" y2="1">
 <stop stop-color="var(--${c})" stop-opacity="${c==='down'?.29:.18}"/><stop offset="1" stop-color="var(--${c})" stop-opacity=".015"/></linearGradient>`).join('')}
 </defs>${[0,50,100,150,200].map(y=>`<path d="M0 ${y}H1000" stroke="var(--edge)" stroke-dasharray="${y===200?'none':'3 5'}" vector-effect="non-scaling-stroke"/>`).join('')}
 ${liveCurve(points,'down',peak,full)}${liveCurve(points,'up',peak,full)}</svg>
 ${peak?'':'<span class="live-idle">No traffic in this window</span>'}
 <div class="live-hair" aria-hidden="true" hidden><div class="live-tip"><strong></strong><span></span><span></span></div></div>
 </div><div class="live-axis${span<360?' with-seconds':''}" aria-hidden="true">
 ${Array.from({length:ticks},(_,i)=>`<span>${liveClock(ticks===1?latest.time:start+Math.round(span*i/(ticks-1)),span<360)}</span>`).join('')}</div>`;
}
function liveRanges(full){
 const presets=['5m','15m','60m','300m'];
 const short=v=>parseInt(v,10)>=60?parseInt(v,10)/60+'h':v;
 return `<div class="live-tools-wrap"><div class="live-ranges" role="group" aria-label="Network history window">
 ${presets.map(v=>`<button type="button" aria-pressed="${range===v}" data-action="telemetry:${v}" title="${windows[v]}">${short(v)}</button>`).join('')}
 <span class="live-picker${presets.includes(range)?'':' selected'}"><span aria-hidden="true">${short(range)}</span>${icon('chevron')}
 <select aria-label="Network history window">${options(range,windows)}</select></span></div>
 ${full?'':`<button class="live-expand" type="button" data-action="telemetry:expand" aria-label="Expand graph" title="Expand graph">${icon('expand')}</button>`}</div>`;
}
function liveChartContent(full){
 const points=liveReadings(),latest=points.at(-1);
 const rate=(key,label)=>{
  const [value,unit]=liveRate(latest?.[key]);
  return `<div><div class="live-legend live-${key}">${icon(key)}${label}</div><div class="live-rate">${value}<small>${unit}</small></div></div>`;
 };
 const clients=full&&inventory.state==='ready'?inventory.items.flatMap(item=>item.clients||[]):null;
 return `<div class="live-levels">${rate('down','Download')}${rate('up','Upload')}
 ${clients?`<div class="live-clients"><div class="live-legend">${icon('Clients')}Online clients</div><div class="live-rate">${clients.filter(isOnline).length}<small>/ ${clients.length}</small></div></div>`:''}
 ${liveRanges(full)}</div>${liveGraph(points,full)}
 ${full?`<div class="live-summary"><span>Interface counters <b>${bytes(host.traffic)}</b></span>${latest?`<span>Latest reading <b>${liveClock(latest.time)}</b></span>`:''}</div>`:''}`;
}
function liveServerArt(){
 return `<svg class="live-art" viewBox="0 0 190 171" aria-hidden="true">
 <defs>
 <linearGradient id="live-slab"><stop stop-color="#c2dada"/><stop offset=".05" stop-color="#f2ffff"/><stop offset=".45" stop-color="#c2dada"/><stop offset=".49" stop-color="#f2ffff"/><stop offset=".55" stop-color="#8daeb4"/><stop offset=".93" stop-color="#a6c5ca"/><stop offset="1" stop-color="#c2dada"/></linearGradient>
 <linearGradient id="live-roof" x2=".35" y2="1"><stop stop-color="white"/><stop offset=".7" stop-color="#f2ffff"/><stop offset="1" stop-color="#d6f5f3"/></linearGradient>
 <g id="live-unit">
 <path d="M13 51 93 14l82 37v14q0 4-6 7l-66 32q-9 4-17 0L19 72q-6-3-6-7Z" fill="url(#live-slab)" stroke="var(--rim)" stroke-opacity=".22"/>
 <path d="M19 45 86 14Q94 10 102 14l67 31q12 6 0 12l-67 32q-8 4-16 0L19 57Q7 51 19 45Z" fill="url(#live-roof)" stroke="white" stroke-width="1.4"/>
 <path d="M18 57 86 89q8 4 16 0l67-32" stroke="white" fill="none" stroke-width="1.4"/>
 <g transform="translate(26 66) skewY(25.5)" fill="${inventory.running?'var(--led)':'#999'}">
 <rect y="-2" width="38" height="4" rx="2" fill="var(--slot)"/>
 <rect y="-1.6" x="1" width="35" height="3.2" rx="1.6"/><circle cx="47" r="2"/><circle cx="54" r="2" fill="var(--lamp)"/></g>
 <g transform="translate(110 90) skewY(-25.5)" stroke="var(--vent)" stroke-opacity=".6" stroke-width="1.5" stroke-linecap="round">
 ${Array.from({length:17},(_,j)=>`<path d="M${(j*3.15).toFixed(2)} 0v6"/>`).join('')}</g></g>
 </defs><use href="#live-unit" y="46"/><use href="#live-unit" y="23"/><use href="#live-unit"/>
 <g transform="matrix(.31 .148 -.31 .148 71 30)">
 <text x="2" y="55" fill="#132224" font-family="Arial, Helvetica, sans-serif" font-weight="800" font-size="65" letter-spacing="-4.9" textLength="176" lengthAdjust="spacingAndGlyphs">nodal</text>
 <rect x="185" y="49" width="25" height="6.4" rx="1" fill="var(--accent)"/></g></svg>`;
}
function liveMeter(key,label){
 const cpu=key==='cpu',[used,total]=cpu?[host.cpu,100]:(host[key]||[]);
 const pct=Number.isFinite(used)&&total>0?Math.min(100,Math.max(0,Math.round(100*used/total))):null;
 const value=pct===null?'—':pct+'%';
 const detail=cpu?`${host.cores} logical CPUs · CPU history`:`${bytes(used)} of ${bytes(total)} · Host details`;
 const title=esc(`${label} ${value} · ${detail}`);
 return `<button class="live-meter" type="button" data-action="${cpu?'cpu':'host'}" title="${title}" aria-label="${title}">
 <span class="live-meter-label"><span>${label}</span><b>${value}</b></span>
 <span class="live-segments" aria-hidden="true">${Array.from({length:38},(_,i)=>i<Math.round(pct*.38)?'<i class="used"></i>':'<i></i>').join('')}</span></button>`;
}
function liveTelemetry(){
 if(!host)return '<div class="card live-card" role="status">Host readings are unavailable. Check the Linux monitoring service.</div>';
 const name=esc(inventory.domain||'Local host'),uptime=duration(host.uptime);
 const title=`${name} · Uptime ${uptime} · Xray process ${inventory.running?'running':inventory.paused?'paused':'stopped'} · Host details`;
 return `<div class="live-telemetry"><section class="live-chart" aria-label="Network activity">${liveChartContent(false)}</section>
 <section class="live-server" aria-label="System resources"><button class="live-host" type="button" data-action="host" title="${title}" aria-label="${title}">
 <span class="live-host-info"><span>Server</span><b>${name}</b><small>Uptime · ${uptime}</small></span>${icon('launch')}${liveServerArt()}</button>
 <div class="live-meters">${liveMeter('cpu','CPU')}${liveMeter('memory','Memory')}${liveMeter('disk','Disk')}</div></section></div>`;
}
function liveInspect(plot,points){
 const hair=$('.live-hair',plot),tip=$('.live-tip',plot),last=points.length-1;
 let index=last;
 function show(i){
  if(i===index&&!hair.hidden)return;
  const p=points[i];
  index=i;
  plot.setAttribute('aria-valuenow',i+1);
  plot.setAttribute('aria-valuetext',liveDescription(p));
  hair.style.left=100*p.x+'%';
  hair.classList.toggle('leftward',p.x>.5);
  tip.children[0].textContent=liveClock(p.time);
  tip.children[1].textContent='↓ '+liveRate(p.down,true).join(' ');
  tip.children[2].textContent='↑ '+liveRate(p.up,true).join(' ');
  hair.hidden=false;
 }
 function move(e){
  const rect=plot.getBoundingClientRect();
  if(!rect.width)return;
  const x=(e.clientX-rect.left)/rect.width;
  let lo=0,hi=last;
  while(hi-lo>1){
   const mid=(lo+hi)>>1;
   if(points[mid].x<x)lo=mid;else hi=mid;
  }
  show(x-points[lo].x<points[hi].x-x?lo:hi);
 }
 const hide=()=>{hair.hidden=true};
 plot.addEventListener('pointermove',move);
 plot.addEventListener('pointerdown',e=>{
  // Keep a mouse click from pausing automatic refresh after the pointer leaves.
  if(e.pointerType==='mouse')e.preventDefault();
  move(e);
 });
 plot.addEventListener('pointerleave',e=>{if(e.pointerType!=='touch')hide()});
 plot.addEventListener('pointercancel',hide);
 plot.addEventListener('blur',hide);
 plot.addEventListener('focus',()=>show(index));
 plot.addEventListener('keydown',e=>{
  const next={Home:0,End:last,ArrowLeft:index-1,ArrowDown:index-1,ArrowRight:index+1,ArrowUp:index+1};
  if(!Object.hasOwn(next,e.key))return;
  e.preventDefault();show(Math.max(0,Math.min(last,next[e.key])));
 });
}
function liveTelemetryInit(){
 for(const box of $$('.live-chart:not([data-ready])')){
  box.dataset.ready='true';
  const plot=$('.live-plot',box);
  if(plot)liveInspect(plot,liveReadings());
  $('.live-ranges select',box).addEventListener('change',e=>liveTelemetryAct('telemetry:'+e.target.value));
 }
}
function liveTelemetryAct(a){
 if(!host)return;
 const key=a.slice('telemetry:'.length);
 if(key==='expand'){
  dialog('Network activity',`<div class="live-chart live-expanded">${liveChartContent(true)}</div>`,true);
  liveTelemetryInit();
  return;
 }
 if(!Object.hasOwn(windows,key)||key===range)return;
 range=key;
 for(const box of $$('.live-chart')){
  const active=document.activeElement;
  const restore=box.contains(active)&&active.matches(':focus-visible');
  box.innerHTML=liveChartContent(box.classList.contains('live-expanded'));
  delete box.dataset.ready;
  if(restore)$(active.tagName==='SELECT'?'.live-ranges select':`[data-action="telemetry:${key}"]`,box)?.focus({preventScroll:true});
  if(!window.matchMedia('(prefers-reduced-motion: reduce)').matches){
   $('.live-plot>svg',box)?.animate?.([{opacity:.25,transform:'scaleY(.86)'},{opacity:1,transform:'scaleY(1)'}],{duration:320,easing:'cubic-bezier(.2,.78,.24,1)'});
  }
 }
 liveTelemetryInit();
}


// The three list views share the same inventory and server-side edit actions.
const catalogState={dense:false};
function liveCatalogReset(){
 Object.assign(catalogState,{text:'',status:'all',protocol:'',sort:'',asc:true,offset:0,opened:new Map(),childOffsets:new Map()});
}
liveCatalogReset();

function catalogStatuses(clients){
 return {
  all:'All',...(clients?{online:'Online',offline:'Offline'}:{}),enabled:'Enabled',disabled:'Disabled',
  expired:'Expired or depleted',low:'Expiring or low quota',...(!clients?{online:'Online clients'}:{})
 };
}
function catalogMatches({row,client,online},state){
 const item=client||row;
 switch(state){
  case 'online':return !!online;
  case 'offline':return !online;
  case 'enabled':return item.enabled;
  case 'disabled':return !item.enabled;
  case 'expired':return depleted(item)||(!client&&row.clients.some(depleted));
  case 'low':{
   const warning=x=>['Expiring soon','Low quota'].includes(statusText(x));
   return warning(item)||(!client&&row.clients.some(warning));
  }
  default:return true;
 }
}
function catalogData(mode){
 const {protocol,status,text,sort,asc}=catalogState,term=text.trim().toLowerCase(),clients=mode==='clients';
 const entries=[],tabs=Object.keys(catalogStatuses(clients)).slice(0,3),counts={all:0};
 let onlineCount=0;
 const matchClient=c=>[c.name,c.comment].join(' ').toLowerCase().includes(term);
 function include(entry,match){
  for(const key of tabs)if(catalogMatches(entry,key))counts[key]=(counts[key]||0)+1;
  if(match&&catalogMatches(entry,status))entries.push(entry);
 }
 for(const row of inventory.items){
  const online=row.clients.filter(isOnline).length;
  onlineCount+=online;
  if(protocol&&row.protocol!==protocol)continue;
  const base=!term||[row.name,row.port,describe(row),row.network,row.protocol,row.address,row.sni,row.host,row.authority]
    .join(' ').toLowerCase().includes(term);
  if(clients){
   for(const client of row.clients)include({row,client,online:isOnline(client)},base||matchClient(client));
  }else{
   const matches=base?null:row.clients.filter(matchClient);
   include({row,online,matches},base||matches.length);
  }
 }
 if(sort){
  const byName=new Intl.Collator(undefined,{numeric:true,sensitivity:'base'});
  const key=({row,client,online})=>{
   const item=client||row;
   switch(sort){
    case 'port':return row.port;
    case 'protocol':return protocols[row.protocol];
    case 'online':return online;
    case 'traffic':return item.up+item.down;
    case 'status':return Number(client?online:row.enabled);
    default:return item.name;
   }
  };
  entries.sort((a,b)=>{
   const x=key(a),y=key(b);
   return (typeof x==='string'?byName.compare(x,y):x-y)*(asc?1:-1);
  });
 }
 return {entries,tabs,counts,onlineCount};
}
function catalogButton(action,label,glyph,cls=''){
 return `<button type="button" class="lc-icon ${cls}" data-action="${esc(action)}" title="${esc(label)}" aria-label="${esc(label)}">${icon(glyph)}</button>`;
}
function catalogTools(row,client){
 const name=client?.name??row.name;
 const first=client?catalogButton(codeFor('client',row,client),'Edit '+name,'edit','lc-edit'):
  row.clients.length<500?catalogButton(codeFor('add',row),'Add client to '+name,'addUser','lc-edit'):'';
 let share='';
 if(inventory.running&&row.status==='Active'){
  const eligible=client?[client]:row.clients.filter(c=>c.status==='Active');
  if(eligible.length===1&&eligible[0].status==='Active'){
   share=catalogButton(codeFor('profile',row,eligible[0]),'Profile QR for '+eligible[0].name+' · '+row.name,'qr');
  }else if(eligible.length>1)share=catalogButton('catalog:share:'+row.id,'Share profile from '+name,'qr');
 }
 return `<div class="lc-tools">${first}${share}${catalogButton('catalog:more:'+row.id+':'+(client?.id||''),'Actions for '+name,'more')}</div>`;
}
function catalogClientState(c){
 const on=isOnline(c),state=statusText(c);
 const label=on?'Online':!c.enabled?'Disabled':state==='Active'?'Offline':state==='Inbound unavailable'?'Unavailable':state;
 return `<span class="lc-state ${on?'lc-on':''}" title="${esc(state)}"><i></i>${esc(label)}</span>`;
}
function catalogTraffic(item,client){
 const used=item.up+item.down;
 const quota=item.limit?bytes(item.limit):'∞';
 const progress=item.limit?Math.min(100,100*used/item.limit):0;
 return `<div class="lc-traffic" title="${esc(usage(item)+' · All time '+bytes(lifetime(item))+' · Expires '+whenEnds(item))}">
  <span>${bytes(used)}</span>${client?'':` <span class="lc-quota">/ ${quota}</span>
  <progress max="100" value="${progress}" aria-label="Traffic quota for ${esc(item.name)}" aria-valuetext="${esc(usage(item))}"></progress>`}</div>`;
}
function catalogChildren(row,users){
 const size=pageSize(),offset=Math.max(0,Math.min(catalogState.childOffsets.get(row.id)||0,Math.floor((users.length-1)/size)*size));
 // A refresh can remove the last page while its parent is still open.
 catalogState.childOffsets.set(row.id,offset);
 const children=users.slice(offset,offset+size).map(c=>`<div class="lc-child">
  <button type="button" class="lc-child-name" data-action="${esc(codeFor('details',row,c))}">
   <i>${esc(Array.from(c.name)[0]?.toUpperCase())}</i><span class="lc-name">${esc(c.name)}</span>
  </button><small>${bytes(c.up+c.down)}</small>${catalogClientState(c)}${catalogTools(row,c)}</div>`).join('');
 return `<div class="lc-children" id="clients-${esc(row.id)}">${children||hint('No clients yet.')}
  ${catalogPager(users.length,offset,row.id)}
  ${row.clients.length<500?`<button type="button" class="lc-add" data-action="${esc(codeFor('add',row))}">${icon('addUser')}Add client</button>`:''}
 </div>`;
}
function catalogEntry({row,client,online,matches}){
 const item=client||row,open=!client&&(catalogState.opened.get(row.id)??!!matches);
 const expand=`data-action="catalog:expand:${esc(row.id)}" aria-expanded="${open}"${open?` aria-controls="clients-${esc(row.id)}"`:''}`;
 const protocol=protocols[row.protocol]||row.protocol;
 const glyph=Object.hasOwn(iconPaths,protocol)?protocol:row.protocol==='hysteria'?'Xray':row.protocol==='http'?'link':'Inbounds';
 const state=statusText(row),detail=client?codeFor('details',row,client):codeFor('row',row);
 return `<div class="lc-entry lc-grid${open?' lc-open':''}" data-row="${client?'client':'in'}-${esc(item.id)}">
  <div class="lc-lead">
   ${client?'':`<button type="button" class="lc-expand" ${expand} aria-label="Clients for ${esc(row.name)}">${icon('chevron')}</button>`}
   <button type="button" data-action="${esc(detail)}" class="lc-person" title="${esc(item.name)}">
    <span class="lc-badge" data-protocol="${esc(row.protocol)}">${icon(glyph)}</span>
    <span class="lc-description"><span class="lc-name">${esc(item.name)}</span>
     <span class="lc-sub">${esc(client?row.name:describe(row))}<span> · ${esc(row.port)}</span>${client?'':tcpSummary(row)}</span>
    </span>
   </button>
  </div>
  <span class="lc-port">${esc(row.port)}</span>
  ${client?`<span class="lc-protocol">${esc(protocol)}</span>`:
   `<button type="button" class="lc-count" ${expand} aria-label="${online} of ${row.clients.length} clients online for ${esc(row.name)}">${icon('Clients')}${online} <span>/ ${row.clients.length}</span></button>`}
  ${catalogTraffic(item,client)}
  ${client?catalogClientState(client):`<button type="button" class="lc-switch" role="switch" aria-checked="${row.enabled}"
   data-action="catalog:toggle:${esc(row.id)}" aria-label="Enable ${esc(row.name)}" title="${esc(state+' · Expires '+whenEnds(row))}">
   <i></i><span>${esc(state==='Active'?'Enabled':state)}</span></button>`}
  ${catalogTools(row,client)}
 </div>${open?catalogChildren(row,matches||row.clients):''}`;
}
function catalogPager(total,offset,id=''){
 const size=pageSize();
 if(total<=size)return '';
 return `<div class="lc-pager"><button type="button" data-action="catalog:prev:${esc(id)}" ${offset?'':'disabled'}>Previous</button>
  <span>${offset+1}–${Math.min(offset+size,total)} of ${total}</span>
  <button type="button" data-action="catalog:next:${esc(id)}" ${offset+size<total?'':'disabled'}>Next</button></div>`;
}
function catalogRows(mode,{entries,counts}){
 const clients=mode==='clients',state=catalogState,total=entries.length,size=pageSize();
 state.offset=Math.max(0,Math.min(state.offset,Math.floor((total-1)/size)*size));
 const columns=[['name',clients?'Client':'Inbound'],['port','Port'],clients?['protocol','Protocol']:['online','Online'],['traffic','Traffic'],['status','Status']];
 const headers=columns.map(([key,title])=>{
  const sorted=state.sort===key;
  return `<button type="button" data-action="catalog:sort:${key}" aria-label="Sort by ${title}${sorted?(state.asc?', ascending':', descending'):''}">
   ${title}${sorted?icon(state.asc?'up':'down'):key==='name'?icon('sort'):''}</button>`;
 }).join('');
 const rows=entries.slice(state.offset,state.offset+size).map(catalogEntry).join('');
 const filtered=state.protocol||state.status!=='all'||state.text.trim();
 const empty=filtered?hint('No matches for these filters.')+btn('Clear search and filters','catalog:clear'):
  clients?hint('No clients yet.')+btn('Add client','add-client','primary'):
   hint('No inbounds yet.')+actionBtn('Create inbound','new',null,null,'primary');
 const refresh=mode==='overview'?'':`<select id="refreshInterval" aria-label="Auto-refresh ${mode}">
  ${options(autoInbounds,{0:'Manual refresh',5:'Every 5s',15:'Every 15s',30:'Every 30s',60:'Every minute'})}</select>`;
 return `<div class="lc-grid lc-head">${headers}<span>Actions</span></div>
  ${rows||`<div class="lc-empty">${empty}</div>`}
  <div class="lc-foot"><span role="status">${total} of ${counts.all} ${clients?'clients':'inbounds'}</span>
  ${catalogPager(total,state.offset)}${refresh}</div>`;
}
function liveCatalog(mode){
 if(inventory.state!=='ready')return stateMessage();
 const clients=mode==='clients',state=catalogState,labels=catalogStatuses(clients);
 const data=catalogData(mode),{onlineCount,tabs,counts}=data;
 const summary=mode==='overview'?`<div class="lc-summary">
  <button type="button" data-action="inbounds">Inbounds <b>${inventory.items.length}</b></button>
  <button type="button" data-action="catalog:online" title="Clients active in the last minute"><i></i>${onlineCount} online</button></div>`:
  `<div class="lc-tabs">${tabs.map(k=>`<button type="button" data-action="catalog:tab:${k}" aria-pressed="${state.status===k}">${labels[k]}<small>${counts[k]||0}</small></button>`).join('')}</div>`;
 const tag=(title,action)=>`<button type="button" data-action="catalog:${action}" class="lc-tag" aria-label="Clear ${esc(title)} filter">${esc(title)}${icon('close')}</button>`;
 const tags=(state.protocol?tag(protocols[state.protocol],'protocol'):'')+
  (state.status!=='all'&&(mode==='overview'||!tabs.includes(state.status))?tag(labels[state.status],'tab:all'):'');
 return `<section class="live-catalog${state.dense?' lc-dense':''}" data-mode="${mode}" aria-label="${clients?'Clients':'Inbounds'}">
  <div class="lc-bar">${summary}
   <div class="lc-find"><label>${icon('search')}<input type="search" id="find" autocomplete="off" placeholder="${clients?'Search clients':'Search name, port or client'}" aria-label="Search ${clients?'clients':'inbounds'}" value="${esc(state.text)}"></label>
    <button type="button" class="lc-filter" data-action="catalog:filters" aria-label="Filters" aria-haspopup="dialog" data-filtered="${!!state.protocol||state.status!=='all'}">${icon('filter')}<span>Filters</span></button>
    ${catalogButton('catalog:dense',state.dense?'Comfortable rows':'Compact rows',state.dense?'loose':'dense','lc-density')}
   </div>
  </div>${tags?`<div class="lc-tags">${tags}</div>`:''}
  <div id="rows">${catalogRows(mode,data)}</div></section>`;
}

function catalogFilterDialog(mode){
 const clients=mode==='clients',s=catalogState;
 const order={'':'Default',name:clients?'Client':'Inbound',port:'Port',...(clients?{protocol:'Protocol'}:{online:'Online'}),traffic:'Traffic',status:'Status'};
 const fields=pick('state','Status',s.status,catalogStatuses(clients))+
  pick('protocol','Protocol',s.protocol,{'':'All protocols',...protocols})+
  pair(pick('sort','Sort by',s.sort,order),pick('direction','Order',s.asc?'asc':'desc',{asc:'Ascending',desc:'Descending'}))+
  btn('Reset filters','catalog:reset');
 editForm('Filters',fields,'Apply filters',data=>{
  s.status=data.get('state');s.protocol=data.get('protocol');s.sort=data.get('sort');s.asc=data.get('direction')==='asc';
  closeSheet();catalogRedraw(true);
 });
}
function catalogMenu(row,client){
 const item=client||row;
 const toggle=btn(item.enabled?'Disable':'Enable','catalog:toggle:'+row.id+':'+(client?.id||''));
 const actions=client?
  actionBtn('Client details','details',row,client)+actionBtn('Edit client','client',row,client)+
  actionBtn('View inbound','row',row)+toggle+actionBtn('Delete client','delete-client',row,client,'danger'):
  actionBtn('Inbound details','row',row)+actionBtn('Edit inbound','inbound',row)+
  (row.clients.length<500?actionBtn('Add client','add',row)+actionBtn('Add in bulk','bulk',row)+actionBtn('Copy clients','copy',row):'')+
  toggle+actionBtn('More actions','tools',row);
 dialog(item.name,`<div class="native-detail">${hint((client?row.name+' · ':'')+describe(row)+' · Port '+row.port)}
  <div class="actions">${actions}</div></div>`);
}
function catalogShare(row){
 const active=row.clients.filter(c=>c.status==='Active');
 if(!inventory.running||!active.length)return inboundDetails(row);
 dialog('Share profile',`<div class="native-detail">${hint(row.name+' · Choose a client to show its private profile.')}
  <input type="search" id="clientSearch" placeholder="Find a client" aria-label="Search clients">
  <div id="clientRows"></div></div>`);
 const search=$('#clientSearch');
 const update=()=>{
  const q=search.value.trim().toLowerCase();
  $('#clientRows').innerHTML=active.filter(c=>c.name.toLowerCase().includes(q)).map(c=>
   `<button type="button" class="row-btn" data-action="${esc(codeFor('profile',row,c))}"><span>${esc(c.name)}</span>${icon('qr')}</button>`
  ).join('')||hint('No matching clients.');
 };
 search.oninput=update;update();search.focus();
}
function catalogToggle(row,client){
 const item=client||row,enabled=!item.enabled,title=(enabled?'Enable ':'Disable ')+(client?'client':'inbound');
 if(enabled&&needsClientTLS()&&(client?wouldListen(row):row.clients.some(wouldListen)))return guide('clients');
 // Reuse the revision-checked editor. Never send the client collection, counters or runtime state.
 const payload={action:client?'client':'inbound',id:row.id,client:client?.id,enabled,name:item.name,limit:item.limit,
  expiry:item.startDays?0:item.expiry,resetInterval:item.resetInterval};
 if(client)Object.assign(payload,{comment:client.comment,startDays:client.startDays});
 else for(const key of ['port','protocol','network','path','vision','listen','tlsMin','rejectUnknownSni','method','udpIdleTimeout',
  'address','sni','host','authority','multiMode','alpn','fingerprint','sessionResumption','sniff','sniffProtocols','sniffExcludedDomains',
  'sniffExcludedIps','sniffMetadata','sniffRouteOnly'])payload[key]=row[key];
 const summary=(client?client.name+' · ':'')+row.name+' · '+describe(row)+' · Port '+row.port;
 editor(title,hint(summary),title,()=>payload,enabled?'Apply this change. Active connections may be interrupted.':
  client?'Disable access for this client.':'Disable access for all clients on this inbound.');
}
function liveCatalogInit(){
 const catalog=$('.live-catalog');
 if(!catalog)return;
 const mode=catalog.dataset.mode;
 $('#find',catalog).oninput=e=>{
  if(inventory.state!=='ready')return render();
  catalogState.text=e.target.value;catalogRedraw(true,true);
 };
 catalog.onchange=e=>{
  if(e.target.id!=='refreshInterval'||mode==='overview')return;
  autoInbounds=Number(e.target.value);
  if(autoInbounds)refresh(true);
 };
}
function catalogRedraw(reset=false,typing=false){
 const s=catalogState,old=$('.live-catalog');
 if(reset){s.offset=0;s.opened.clear();s.childOffsets.clear()}
 if(!old)return;
 const mode=old.dataset.mode;
 const positions=new Map();
 if(!reducedMotion())for(const el of $$('[data-row]',old))positions.set(el.dataset.row,el.getBoundingClientRect().top);
 const active=document.activeElement,focus=active?.matches(':focus-visible')?active.dataset.action:null;
 if(typing)$('#rows',old).innerHTML=catalogRows(mode,catalogData(mode));
 else{old.outerHTML=liveCatalog(mode);liveCatalogInit()}
 const current=$('.live-catalog');
 if(!current)return;
 if(focus){
  const targets=$$('button[data-action]',current).filter(b=>b.dataset.action===focus&&!b.disabled);
  (targets.find(b=>b.className===active.className)||targets[0])?.focus({preventScroll:true});
 }
 if(!positions.size)return;
 for(const el of $$('[data-row]',current)){
  const top=el.getBoundingClientRect().top,before=positions.get(el.dataset.row);
  if(top>window.innerHeight+70||top< -100||top===before)continue;
  const dy=before==null?5:Math.max(-120,Math.min(120,before-top));
  el.animate?.([{transform:'translateY('+dy+'px)',opacity:.48},{transform:'none',opacity:1}],{duration:240,easing:'ease-out'});
 }
}
function liveCatalogAct(a){
 if(saving||inventory.state!=='ready')return;
 const [,action,id,clientId]=a.split(':'),s=catalogState;
 if(action==='filters')return catalogFilterDialog(page);
 if(action==='online'){
  act('clients');s.status='online';return catalogRedraw(true);
 }
 if(action==='clear'||action==='reset'){
  const text=s.text;liveCatalogReset();if(action==='reset')s.text=text;
  return catalogRedraw();
 }
 if(action==='tab'){s.status=id;return catalogRedraw(true)}
 if(action==='protocol'){s.protocol='';return catalogRedraw(true)}
 if(action==='sort'){s.asc=s.sort!==id||!s.asc;s.sort=id;s.offset=0;return catalogRedraw()}
 if(action==='dense'){s.dense=!s.dense;return catalogRedraw()}
 if(action==='next'||action==='prev'){
  const step=(action==='next'?1:-1)*pageSize();
  if(id)s.childOffsets.set(id,(s.childOffsets.get(id)||0)+step);
  else s.offset+=step;
  catalogRedraw();
  const target=id?document.getElementById('clients-'+id):$('#rows');
  if(target&&target.getBoundingClientRect().top<0)target.scrollIntoView({block:'start'});
  return;
 }
 const row=inventory.items.find(r=>r.id===id),client=row?.clients.find(c=>c.id===clientId);
 if(!row||(clientId&&!client))return refresh(true);
 if(action==='expand'){
  const visible=!!document.getElementById('clients-'+id);
  s.opened.set(id,!visible);s.childOffsets.delete(id);return catalogRedraw();
 }
 if(action==='more')return catalogMenu(row,client);
 if(action==='share')return catalogShare(row);
 if(action==='toggle')return catalogToggle(row,client);
}

// The desktop and phone toolbars share a single navigation state.
let lastPage=null;
const easing='cubic-bezier(.2,.78,.24,1)';
function animateIn(el,frames,duration=340,delay=0){
 if(!reducedMotion())el?.animate?.(frames,{duration,delay,easing,fill:'backwards'});
}
function lift(el,delay=0,y=9){
 animateIn(el,[{opacity:0,translate:'0 '+y+'px'},{opacity:1,translate:'0 0'}],340,delay);
}
function syncLens(){
 const target=$('#nav .active'),lens=$('#navLens');
 if(!lens)return;
 lens.hidden=!target;
 if(!target)return;
 lens.style.width=target.offsetWidth+'px';
 lens.style.height=target.offsetHeight+'px';
 lens.style.transform='translate3d('+target.offsetLeft+'px,'+target.offsetTop+'px,0)';
}
function initShell(){
 const nav=$('#nav');
 if(!nav)return;
 if(window.ResizeObserver)new ResizeObserver(syncLens).observe(nav);
 window.addEventListener?.('resize',syncLens);
 nav.onpointermove=e=>{
  if(e.pointerType==='mouse')nav.style.setProperty('--spot',e.clientX-nav.getBoundingClientRect().left+'px');
 };
 nav.onpointerleave=()=>nav.style.removeProperty('--spot');
}
function revealWorkspace(){
 for(const b of $$('[data-page]',toolbar||document)){
  const active=b.dataset.page===page;
  b.classList.toggle('active',active);
  if(active)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');
 }
 syncLens();
 if(lastPage===page)return;
 lastPage=page;
 if(reducedMotion())return;
 const delay=unlockSweepActive?Math.max(0,pinchTime-100):0;
 lift($('.page-head',screenEl),delay);
 const stagger=(selector,wait,step,max)=>{
  $$(selector,screenEl).slice(0,max).forEach((item,i)=>lift(item,delay+wait+i*step));
 };
 stagger('.live-chart,.live-server,.live-catalog,.panel-grid .card,.activity-sheet',30,42,10);
 stagger('.lc-entry,.event-list li',95,22,10);
 animateIn($('.live-plot>svg'),[{clipPath:'inset(-5px 100% -5px -5px)'},{clipPath:'inset(-5px)'}],790,delay+110);
 animateIn($('.live-art'),[{opacity:0,translate:'0 9px',scale:'.94'},{opacity:1,translate:'0 0',scale:'1'}],520,delay+120);
 $$('.live-segments').forEach((el,i)=>animateIn(el,[{transform:'scaleX(0)'},{transform:'scaleX(1)'}],530,delay+115+i*27));
}
function workspaceHead(mode){
 const ready=inventory.state==='ready',home=mode==='overview',clients=mode==='clients';
 const state=ready?`<button class="engine-state ${inventory.running?'ok':''}" data-page="xray"><i></i>Xray ${processState().toLowerCase()}</button>`:'';
 const add=`<button class="btn ${clients?'primary':'add-client'}" data-action="add-client" aria-label="Add client" title="Add client">${icon('addUser')}<span>Add client</span></button>`;
 const mini=(label,key,glyph)=>`<button class="btn icon-btn" data-action="${key}" title="${label}" aria-label="${label}">${icon(glyph)}</button>`;
 const tools=(home&&ready?'<button class="btn health-shortcut" data-action="network-health" aria-label="Network health" title="Network health">'+icon('Xray')+'<span>Network health</span></button>':'')+(ready&&quickShortcut()&&!clients?mini('Quick create',codeFor('quick'),'bolt'):'')+(home?'':mini('Refresh','refresh','refresh')+(ready?mini('Inbound actions',codeFor('tools'),'more'):''));
 const buttons=ready?(inventory.items.length?add:'')+(!clients||!inventory.items.length?actionBtn(icon('plus')+' New inbound','new',null,null,'primary'):''):'';
 return `<div class="page-head fleet-head"><div class="title-group"><h1>${names[mode]}</h1>${home?state:''}</div>
 <div class="actions">${tools}${buttons}</div></div>`;
}
function overview(){
 const live=host?liveTelemetry():'<div class="notice">Host readings are unavailable. Check the Linux monitoring service.</div>';
 return workspaceHead('overview')+live+profileStart()+(inventory.state==='ready'?liveCatalog('overview'):stateMessage());
}
function inboundView(){
 const head=workspaceHead('inbounds');
 if(inventory.state!=='ready')return head+stateMessage();
 return head+profileStart()+inboundSummary()+liveCatalog('inbounds');
}
function clientsView(){
 return workspaceHead('clients')+(inventory.state==='ready'?liveCatalog('clients'):stateMessage());
}
function chooseInbound(){
 if(inventory.state!=='ready'||saving)return;
 const available=inventory.items.filter(row=>row.clients.length<500);
 if(!inventory.items.length)return editAction('edit:new::');
 if(available.length===1)return recordForm(available[0],null,true);
 dialog('Add client',hint(available.length?'Choose an inbound for this client.':'Each inbound has reached its 500-client limit.')+
  available.map(r=>btn(icon('Inbounds')+esc(r.name)+' <small>'+esc(describe(r))+' · '+r.port+'</small>',codeFor('add',r),'row-btn')).join('')+
  actionBtn('New inbound','new'));
}

let activity=null,changeLog=null,activityVersion=0,activityResult='all',activityLimit=20,activityError=false;
function clearActivity(){
 activityVersion++;activity=null;changeLog=null;activityResult='all';activityLimit=20;activityError=false;
}
async function loadActivity(){
 const requestId=++activityVersion;
 const [events,changes]=await Promise.allSettled([request('events'),request('changes')]);
 if(requestId!==activityVersion||consoleLocked)return;
 if([events,changes].some(r=>r.reason?.status===401))return lockConsole();
 activityError=events.status==='rejected';
 activity=events.value?.events||[];
 changeLog=changes.value||null;
 if(page==='activity')render();
}
function changeHistory(){
 if(!changeLog)return '<section class="card activity-sheet" role="status">Could not load configuration changes. Refresh to retry.</section>';
 return `<section class="card activity-sheet"><div class="card-head"><h3>Configuration changes</h3><small>Revision ${esc(changeLog.revision)}</small></div>
 ${hint('Roll back settings for one change. Adding or removing records and rotating keys are logged only.')}
 <ol id="changes" class="change-list">${changeLog.changes.map(c=>`<li><div>
 <strong>${esc(c.summary)}</strong><small>Revision ${esc(c.revision)} · ${dateTime(c.at*1000)}</small>
 ${hint(c.detail)}</div>${c.canRollback?btn('Roll back','rollback:'+c.revision,'small'):''}</li>`).join('')||'<li>No changes recorded.</li>'}</ol></section>`;
}
function reviewRollback(target){
 const change=changeLog?.changes.find(c=>c.revision===target&&c.canRollback);
 if(!change||saving||page!=='activity')return;
 return editor('Roll back settings',hint(change.summary+' · '+dateTime(change.at*1000))+
  hint(change.detail)+hint('Restore these settings to their values before revision '+target+'. Later edits to the same settings will be replaced. Counters and credentials stay intact.'),
  'Roll back',()=>({action:'rollback',target}),'Apply the previous settings. This can change access and interrupt active connections.',changeLog.revision);
}
function activityView(){
 const head=pageHead('Activity','Configuration history and recent console actions',
  btn(icon('refresh')+' Refresh','reload-events')+`<button id="downloadEvents" data-action="save-events" class="btn primary">${icon('download')} Export log</button>`);
 if(!activity)return head+'<div role="status">Loading activity…</div>';
 if(activityError)return head+'<div role="status" class="notice">Could not load the activity log. Refresh to retry.</div>'+changeHistory();
 return head+`<div class="panel-grid activity-grid">${changeHistory()}<section class="card activity-sheet">
 <div class="card-head"><h3>Console activity</h3><small>Since startup</small></div><div class="event-filters">
 <select id="eventLimit" aria-label="Maximum entries">${options(activityLimit,{10:'10 entries',20:'20 entries',50:'50 entries',100:'100 entries',500:'500 entries'})}</select>
 <select id="eventFilter" aria-label="Action result">${options(activityResult,{all:'All results',ok:'Success',failed:'Failed'})}</select>
 ${btn('Service journal','guide:service','ghost')}</div>
 <ul id="events" class="event-list">${eventRows(selectedActivity())}</ul></section></div>`;
}
function selectedActivity(){
 return (activity||[]).filter(e=>activityResult==='all'||e.ok===(activityResult==='ok')).slice(0,activityLimit);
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
 <div class="actions">${actionBtn('Configure','core')}${btn('Activity log','events')}${btn('Geo data','guide:geo')}${btn('Routing and DNS','routing')}</div></section>
 </div>`;
}
function expiryText(role){
 const seconds=statusInfo.certificates?.[role];
 if(!seconds)return 'Unavailable';
 const days=Math.ceil((seconds*1000-Date.now())/86400000);
 return `<span class="${days<15?'warn':''}">${new Date(seconds*1000).toLocaleDateString()} · ${days<=0?'Expired':days+'d left'}</span>`;
}
function connectionCheck(run=false){
 dialog('Connection check',hint('Five requests measure HTTP response time from this browser to the panel. This includes server processing and any proxy on this route. VLESS latency to other sites is separate.')+
  '<div id="probeResult" role="status">'+(run?'Measuring…':'')+'</div>'+
  '<div class="actions">'+btn('Measure response time','measure-panel','primary')+'</div>'+
  '<h3>Cloudflare on this panel</h3>'+hint('Run the command below on the server to check DNS, TLS, the HTTPS port and challenge headers. The standard Cloudflare proxy does not support port 54321.')+
  '<code>sudo nodal cloudflare-check</code>'+
  '<h3>Repeated challenges on another site?</h3>'+hint('Check that JavaScript and cookies work. Compare the same page with the proxy disconnected. If it keeps looping, send the Ray ID, time and error code to the site owner. Nodal cannot inspect other tabs.'));
 if(run)return measurePanel();
}
async function measurePanel(){
 const sheet=sheetCounter,key=token,result=$('#probeResult'),times=[];
 const active=()=>layer.open&&sheet===sheetCounter&&key===token;
 const button=$('[data-action="measure-panel"]',layer);
 if(button)button.disabled=true;
 try{
  for(let i=0;i<5&&active();i++){
   result.textContent='Measuring request '+(i+1)+' of 5…';
   const start=performance.now();
   try{
    const reply=await request('ping',null,key,4000);
    if(reply.ok===true)times.push(performance.now()-start);
   }catch(e){
    if(!active())return;
    if(e.status===401)return lockConsole();
    if(e.challenge||e.status){
     result.textContent=e.challenge?e.message:'Panel returned HTTP '+e.status+'. Check access to this panel.';
     return;
    }
   }
  }
  if(!active())return;
  times.sort((a,b)=>a-b);
  const n=times.length;
  result.innerHTML=stat('Successful requests',n+' of 5')+(n?
   stat('Median response',((times[(n-1)>>1]+times[n>>1])/2).toFixed(1)+' ms')+
   stat('Range',times[0].toFixed(1)+' – '+times[n-1].toFixed(1)+' ms'):
   hint('No valid replies. Check your connection and panel URL.'));
 }finally{if(active()&&button){button.disabled=false;button.textContent='Measure again'}}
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
 <div class="actions">${btn(panel?'Manage HTTPS':'Set up HTTPS','guide:panel')}${btn('Connection check','connection-check')}</div></section>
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
 const info=[['Kernel',esc(host.kernel||'—')],['Logical CPUs',host.cores],['Swap',host.swap?.[1]?bytes(host.swap[0])+' / '+bytes(host.swap[1]):'Off'],['Load · 1, 5, 15 min',host.load?.map(v=>v.toFixed(2)).join(' / ')||'—'],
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
 ['geo','GeoIP and GeoSite','Run update to refresh datasets now. Enable schedules automatic updates. Disable stops the schedule. To import local files, verify their SHA-256 digests with the publisher first.',[
   'sudo nodal geo status','sudo nodal geo update --yes','sudo nodal geo enable --yes','sudo nodal geo disable --yes','sudo nodal geo install --help']],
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
 // A modal makes the rest of the document inert, including the normal toast.
 if(layer.open)layer.append?.(region);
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
 screenEl.innerHTML=(message?'<div class="notice" role="status">'+esc(message)+'</div>':'')+access+({overview,inbounds:inboundView,clients:clientsView,routing:routingView,activity:activityView,xray:processesView,settings:settingsView})[page]();
 initCharts(screenEl);
 if(page==='overview'&&host)liveTelemetryInit();
 if(page==='routing')initRouting();
 if(['overview','inbounds','clients'].includes(page)&&inventory.state==='ready')liveCatalogInit();
 revealWorkspace();
}
let challengePaused=false;
async function request(path,body,key=token,timeoutMs=20000){
 const headers={};
 if(key)headers.Authorization='Bearer '+key;
 if(body)headers['Content-Type']='application/json';
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),timeoutMs);
 try{
  const response=await fetch('api/'+path,{method:body?'POST':'GET',headers,body:body?JSON.stringify(body):undefined,cache:'no-store',signal:controller.signal});
  if(response.headers?.get?.('cf-mitigated')?.trim().toLowerCase()==='challenge'){
   const ray=response.headers.get('cf-ray')||'';
   const id=/^[0-9a-f]{16,32}(?:-[a-z]{3})?$/i.test(ray)?' Ray ID '+ray+'.':'';
   if(key&&key===token)challengePaused=true;
   throw Object.assign(new Error('Cloudflare challenged this panel request.'+id+' Reopen the panel to complete the browser check.'),{challenge:true});
  }
  if(!response.ok){const info=await response.json().catch(()=>({}));throw Object.assign(new Error(info.message||''),{status:response.status})}
  return await response.json();
 }finally{clearTimeout(timeout)}
}
// Indexes refer to the immutable ordering of one configuration revision.
// Only counters and computed status can change between revisions.
const readingKeys=['up','down','totalUp','totalDown','lastOnline','firstUsed','expiry','nextReset','status','online'];
function mergeReadings(data){
 if(!data.updates)return data;
 if(data.revision!==inventory.revision)throw new Error('Configuration changed.');
 const targets=data.updates.map(([i,j,...values])=>{
  const row=inventory.items[i],item=j===-1?row:row?.clients[j];
  if(!item||values.length!==readingKeys.length)throw new Error('Refresh to reload the client list.');
  return [item,values];
 });
 for(const [item,values] of targets)readingKeys.forEach((k,i)=>{item[k]=values[i]});
 const {updates,...changes}=data;
 return Object.assign(inventory,changes);
}
function mergeHistory(next,previous){
 if(next?.since){
  const earlier=previous?.history;
  if(earlier?.at(-1)?.[0]!==next.since)throw new Error('Refresh to reload network history.');
  next.history=earlier.concat(next.history).slice(-3601);
  delete next.since;
 }
 return next;
}
let polling=false;
async function pollDashboard(){
 if(polling)return;
 polling=true;
 try{await refresh(false,true,true)}
 finally{polling=false}
}
async function refresh(manual=false,includeInbounds=true,incremental=false){
 const id=++sequence;
 try{
  let status,data;
  if(incremental&&inventory.cursor){
   const since=host?.history?.at(-1)?.[0]||0;
   ({status,inventory:data}=await request('live/'+inventory.revision+'/'+inventory.cursor+'/'+since));
  }else{
   [status,data]=await Promise.all([request('status'),includeInbounds?request('inbounds'):null]);
  }
  if(id!==sequence||consoleLocked)return;
  const next=mergeHistory(status.host,host);
  if(data)inventory=mergeReadings(data);
  host=next;statusInfo=status;
  lastPoll=Date.now();error='';challengePaused=false;
 }catch(e){
  if(id!==sequence||consoleLocked)return;
  if(e.status===401){lockConsole();return}
  error=e.challenge?e.message:'Connection interrupted. Readings may be out of date.';
 }
 if(page==='routing'&&manual){
  if(routeTab==='health')loadHealth();else loadRouting();
 }
 if(manual||(!layer.open&&!['settings','activity','routing'].includes(page)&&!screenEl.contains(document.activeElement)&&!$('.line-chart-plot:hover,.live-plot:hover')))render();
}
function lockConsole(){
 const old=token;sequence++;token='';deadline=0;clearInterval(timer);clearTimeout(expiry);challengePaused=false;
 closeSheet();screenEl.innerHTML='';
 statusInfo={};routingDraft=null;autoInbounds=0;lastPoll=0;
 clearHealth();routeTab='overview';routeReadError='';routeStatus=null;routeGeneration++;routeLoading=false;
 const feedback=$('#feedback');if(feedback){feedback.hidden=true;feedback.textContent='';clearTimeout(announce.timeout)}
 host=null;inventory={state:'off'};page='overview';error='';saving=false;clearActivity();liveCatalogReset();lastPage=null;
 consoleLocked=true;finishUnlockSweep(false);resetPIN(true);window.scrollTo(0,0);
 if(old)request('lock',{},old).catch(()=>{});
}
function startSession(session){
 token=session.token;deadline=Date.now()+session.seconds*1000;
 finishOpening();const origin=unlockOrigin();consoleLocked=false;resetPIN();window.scrollTo(0,0);
 expiry=setTimeout(lockConsole,session.seconds*1000);

 timer=setInterval(()=>{
  if(Date.now()>=deadline)return lockConsole();
  if(challengePaused||document.hidden||busy||saving||layer.open||unlockSweepActive)return;
  if(page==='routing'&&routeTab==='health')loadHealth();
  if(page==='routing'&&['overview','outbounds'].includes(routeTab))loadRouting();
  if(['overview','xray'].includes(page)||(['inbounds','clients'].includes(page)&&autoInbounds&&Date.now()-lastPoll>=autoInbounds*1000-500))pollDashboard();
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
   $('#authError').textContent=e.challenge?e.message:e.status===429?'Too many attempts. Try again in five minutes.':e.status===401?'Incorrect PIN. Try again.':'Could not reach Nodal.';
   input.setAttribute('aria-invalid','true');input.focus();input.select()
  }finally{busy=false;submit.disabled=false}
  if(session)startSession(session);
 };
}
const choices=[['Network health','network-health','Xray'],['Connection check · Cloudflare','connection-check','server'],['Host details','host','server'],['Activity log','events','logs'],['Generated configuration','config','config'],
 ['Server commands','guide','menu'],['Backup and restore','guide:backup','backup'],['Set up panel HTTPS','guide:panel','lock'],['Set up client TLS','guide:clients','lock'],['Import inbound','edit:import','plus'],
 ['Subscription settings','edit:feeds','settings'],['Session length','edit:session','lock'],
 ['Quick create','edit:quick','plus'],['New inbound','edit:new','plus'],['Clients','clients','Clients'],['Activity','activity','Activity'],['Overview','overview','Overview'],['Inbounds','inbounds','inbounds'],['Routing and DNS','routing','routing'],['Xray','xray','xray'],['Settings','settings','settings'],['CPU history','cpu','history'],['Refresh','refresh','refresh'],['Appearance','theme','sun'],['Lock console','lock','lock']];
function commands(q=''){
 const term=q.trim().toLowerCase();
 const results=choices.filter(([label])=>label.toLowerCase().includes(term)).map(([label,key,glyph])=>btn(icon(glyph)+label,key,'row-btn'));
 if(term&&inventory.state==='ready'){
  for(const row of inventory.items){
   if(results.length>=32)break;
   if(`${row.name} ${row.port} ${row.protocol}`.toLowerCase().includes(term))
    results.push(btn(icon('Inbounds')+esc(row.name)+' <small>'+row.port+'</small>',codeFor('row',row),'row-btn'));
   for(const c of row.clients){
    if(results.length>=32)break;
    if(c.name.toLowerCase().includes(term))results.push(btn(icon('Clients')+esc(c.name)+' <small>'+esc(row.name)+'</small>',codeFor('details',row,c),'row-btn'));
   }
  }
 }
 return results.join('')||'<p>No matches</p>';
}
function act(a){
 if(a.startsWith('telemetry:')&&!consoleLocked&&!unlockSweepActive)return liveTelemetryAct(a);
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
 if(a.startsWith('catalog:'))return liveCatalogAct(a);
 if(a==='add-client')return chooseInbound();
 if(a==='network-health'){
  routeTab='health';
  if(page==='routing')return routeAction('route:tab:health');
  return act('routing');
 }
 if(a==='reload-events'||(a==='events'&&page==='activity'))return loadActivity();
 if(a.startsWith('rollback:'))return reviewRollback(Number(a.split(':')[1]));
 if(a==='save-events'&&activity&&!activityError)return download('nodal-events.json',pretty(selectedActivity()));
 if(a.startsWith('edit:'))return editAction(a);
 if(a.startsWith('route:'))return routeAction(a);
 if(a==='connection-check'||a==='measure-panel')return connectionCheck(a==='measure-panel');
 if(a==='host')return hostDetails();
 if(a==='events'||a==='config')return inspect(a);
 if(a==='guide'||a.startsWith('guide:'))return guide(a.split(':')[1]);
 if(Object.hasOwn(names,a)){
  liveCatalogReset();clearActivity();page=a;render();window.scrollTo(0,0);
  if(a==='activity')return loadActivity();
  refresh(a==='settings'||a==='routing',true);
  return
 }
 if(a==='lock')return lockConsole();
 if(a==='refresh')return refresh(true);
 if(a==='command'||a==='operations'){
  dialog(a==='command'?'Search':'Operations',(a==='command'?'<input type="search" id="commands" placeholder="Search commands" aria-label="Commands">':'')+'<div id="search-results">'+commands()+'</div>');
  $('#commands')?.focus();return
 }
 if(a==='cpu')return cpuDetails();

}
document.addEventListener('change',e=>{
 if(e.target.id==='cpuRange'){cpuRange=e.target.value;$('#cpuPlot').innerHTML=graph('cpu');initCharts(layer)}
 if(page==='activity'&&!layer.open&&['eventLimit','eventFilter'].includes(e.target.id)){
  activityLimit=Number($('#eventLimit').value);activityResult=$('#eventFilter').value;
  $('#events').innerHTML=eventRows(selectedActivity());
 }
});
document.addEventListener('input',e=>{
 if(e.target.id==='commands')$('#search-results').innerHTML=commands(e.target.value);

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
layer.oncancel=()=>{sheetCounter++;sheetContent('')};
initShell();restoreAppearance();initAuth();initOpening();
