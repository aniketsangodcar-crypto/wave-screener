// Shared helpers + small SVG charts (no libraries).
const C={blue:"#257de0",orange:"#f47230",good:"#008a17",bad:"#d63b3c",warn:"#b77900",grid:"#eceef1",ink2:"#5f6672",ink3:"#8a909a"};
function fmt(n,d=0){if(n==null||isNaN(n))return"–";return Number(n).toLocaleString("en-IN",{maximumFractionDigits:d,minimumFractionDigits:0})}
function esc(s){return String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]))}
function unv(s){return esc(s).replace(/UNVERIFIED:?/g,'<span class="unv">UNVERIFIED</span>')}
function boxTag(s){const m={"fresh breakout":"t-good","in box":"t-blue",breakdown:"t-bad",forming:"t-grey"};return `<span class="tag ${m[s]||"t-grey"}">${s||"–"}</span>`}

const AXES=["value","future","past","health","dividend"],LABELS=["Value","Future","Past","Health","Dividend"];
function flakeColor(sf){const t=AXES.reduce((a,k)=>a+(sf[k]||0),0);return t>=20?C.good:t>=13?C.warn:C.bad}
function flakePts(sf,r,cx,cy){return AXES.map((k,i)=>{const a=-Math.PI/2+i*2*Math.PI/5,v=Math.max(.6,(sf[k]||0))/6*r;return[cx+v*Math.cos(a),cy+v*Math.sin(a)]})}
function miniFlake(sf,size){const r=size/2-2,c=size/2,col=flakeColor(sf);
 const ring=AXES.map((_,i)=>{const a=-Math.PI/2+i*2*Math.PI/5;return(c+r*Math.cos(a)).toFixed(1)+","+(c+r*Math.sin(a)).toFixed(1)}).join(" ");
 return `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" style="display:block;margin:auto"><polygon points="${ring}" fill="#f6f7f9" stroke="${C.grid}"/><polygon points="${flakePts(sf,r,c,c).map(p=>p.map(v=>v.toFixed(1)).join(",")).join(" ")}" fill="${col}" fill-opacity=".55" stroke="${col}" stroke-width="1.5" stroke-linejoin="round"/></svg>`}
function bigFlake(sf){const S=260,c=S/2,r=92,col=flakeColor(sf);let g="";
 for(let k=1;k<=3;k++){const rr=r*k/3;g+=`<polygon points="${AXES.map((_,i)=>{const a=-Math.PI/2+i*2*Math.PI/5;return(c+rr*Math.cos(a))+","+(c+rr*Math.sin(a))}).join(" ")}" fill="none" stroke="${C.grid}"/>`}
 const lab=AXES.map((k,i)=>{const a=-Math.PI/2+i*2*Math.PI/5,x=c+(r+24)*Math.cos(a),y=c+(r+24)*Math.sin(a);return `<text x="${x}" y="${y}" text-anchor="middle" dominant-baseline="middle" font-size="12" fill="${C.ink2}">${LABELS[i]} <tspan font-weight="700" fill="#191919">${sf[k]??0}</tspan></text>`}).join("");
 return `<svg viewBox="-45 0 ${S+90} ${S}" width="${S+90}" style="max-width:100%">${g}<polygon points="${flakePts(sf,r,c,c).map(p=>p.join(",")).join(" ")}" fill="${col}" fill-opacity=".45" stroke="${col}" stroke-width="2" stroke-linejoin="round"/>${lab}</svg>`}

// ---- tooltip
function attachTip(el){const tip=document.createElement("div");tip.className="tip";el.appendChild(tip);
 el.addEventListener("mousemove",e=>{const t=e.target.closest("[data-tip]");if(!t){tip.style.display="none";return}
  const b=el.getBoundingClientRect();tip.textContent=t.dataset.tip.replace(/<[^>]*>/g," ");tip.style.display="block";
  tip.style.left=Math.min(e.clientX-b.left+12,b.width-tip.offsetWidth)+"px";tip.style.top=(e.clientY-b.top-36)+"px"});
 el.addEventListener("mouseleave",()=>tip.style.display="none")}

// ---- bar chart: series [[label,value]], one colour, rounded tops
function barChart(id,series,{unit="",color=C.blue,h=180}={}){const el=document.getElementById(id);if(!el)return;
 if(!series||!series.length){el.innerHTML='<p class="muted">No data</p>';return}
 const W=520,pad=28,base=h-24,max=Math.max(...series.map(s=>Math.abs(s[1]||0)))||1,bw=Math.min(46,(W-pad*2)/series.length-14);
 let s=`<line x1="${pad}" x2="${W-pad}" y1="${base}" y2="${base}" stroke="${C.grid}"/>`;
 series.forEach(([l,v],i)=>{const x=pad+i*(W-pad*2)/series.length+((W-pad*2)/series.length-bw)/2,bh=Math.abs(v||0)/max*(base-22),y=base-bh,col=v<0?C.bad:color;
  s+=`<g data-tip="<b>${l}</b>: ${fmt(v,1)}${unit}"><rect x="${x-6}" y="0" width="${bw+12}" height="${h}" fill="transparent"/><path d="M${x},${base}V${y+4}a4,4 0 0 1 4,-4h${bw-8}a4,4 0 0 1 4,4V${base}Z" fill="${col}"/></g>
  <text x="${x+bw/2}" y="${base+16}" text-anchor="middle" font-size="11" fill="${C.ink3}">${l}</text>`});
 const last=series[series.length-1];const lx=pad+(series.length-1)*(W-pad*2)/series.length+((W-pad*2)/series.length)/2;
 s+=`<text x="${lx}" y="${base-Math.abs(last[1]||0)/max*(base-22)-6}" text-anchor="middle" font-size="11" font-weight="600" fill="#191919">${fmt(last[1],1)}${unit}</text>`;
 el.innerHTML=`<svg viewBox="0 0 ${W} ${h}">${s}</svg>`;attachTip(el)}

// ---- price line with box + zones
function priceChart(id,tech){const el=document.getElementById(id);const pts=tech.chart||[];if(!pts.length){el.innerHTML='<p class="muted">No price data</p>';return}
 const W=760,H=280,pl=8,pr=64,pt=10,pb=22;const d=tech.darvas||{},sw=tech.swing||{};
 const lv=[...pts.map(p=>p.c),...(tech.breakout_zones||[]),...(tech.support_zones||[]).slice(0,2),d.top,d.bottom,sw.target,sw.stop].filter(v=>v);
 const lo=Math.min(...lv)*.98,hi=Math.max(...lv)*1.02,X=i=>pl+i/(pts.length-1)*(W-pl-pr),Y=v=>pt+(hi-v)/(hi-lo)*(H-pt-pb);
 let s="";for(let k=0;k<=4;k++){const v=lo+(hi-lo)*k/4;s+=`<line x1="${pl}" x2="${W-pr}" y1="${Y(v)}" y2="${Y(v)}" stroke="${C.grid}"/><text x="${W-pr+6}" y="${Y(v)+4}" font-size="10" fill="${C.ink3}">${fmt(v)}</text>`}
 if(d.top&&d.bottom){const x0=X(Math.max(0,pts.length-1-(d.days_in_box||10)-4));s+=`<rect x="${x0}" y="${Y(d.top)}" width="${W-pr-x0}" height="${Y(d.bottom)-Y(d.top)}" fill="${C.blue}" fill-opacity=".08" stroke="${C.blue}" stroke-dasharray="4 3"/><text x="${x0+4}" y="${Y(d.top)-5}" font-size="10" fill="${C.blue}" font-weight="600">Darvas box</text>`}
 const zl=(v,col,lab)=>`<line x1="${pl}" x2="${W-pr}" y1="${Y(v)}" y2="${Y(v)}" stroke="${col}" stroke-dasharray="2 4"/><g data-tip="${lab}: ₹${fmt(v,1)}"><rect x="${W-pr}" y="${Y(v)-8}" width="${pr}" height="16" rx="4" fill="${col}"/><text x="${W-pr+6}" y="${Y(v)+4}" font-size="10" fill="#fff" font-weight="600">${fmt(v)}</text></g>`;
 (tech.breakout_zones||[]).forEach(v=>s+=zl(v,C.orange,"Breakout zone"));(tech.support_zones||[]).slice(0,2).forEach(v=>s+=zl(v,C.ink3,"Support"));
 s+=`<path d="${pts.map((p,i)=>(i?"L":"M")+X(i).toFixed(1)+","+Y(p.c).toFixed(1)).join("")}" fill="none" stroke="#191919" stroke-width="2" stroke-linejoin="round"/>`;
 const hit=pts.map((p,i)=>i%2?"":`<rect data-tip="${p.d}<br><b>₹${fmt(p.c,1)}</b>" x="${X(i)-3}" y="${pt}" width="${(W-pl-pr)/pts.length*2+1}" height="${H-pt-pb}" fill="transparent"/>`).join("");
 el.innerHTML=`<svg viewBox="0 0 ${W} ${H}">${s}${hit}</svg>`;attachTip(el)}

// ---- DCF range bar
function dcfBar(id,d){const el=document.getElementById(id);if(!d||d.base==null){el.innerHTML=`<p class="muted">${esc((d&&d.flags||["DCF not available"])[0])}</p>`;return}
 const vals=[d.bear,d.base,d.bull,d.price].filter(v=>v);const lo=Math.min(...vals)*.85,hi=Math.max(...vals)*1.1,W=520,X=v=>20+(v-lo)/(hi-lo)*(W-40);
 const s=`<rect x="${X(d.bear)}" y="34" width="${X(d.bull)-X(d.bear)}" height="18" rx="9" fill="${C.good}" fill-opacity=".18"/>
 <line x1="${X(d.base)}" x2="${X(d.base)}" y1="28" y2="58" stroke="${C.good}" stroke-width="3"/><text x="${X(d.base)}" y="20" text-anchor="middle" font-size="12" font-weight="700" fill="${C.good}">Fair ₹${fmt(d.base)}</text>
 <text x="${X(d.bear)}" y="74" text-anchor="middle" font-size="11" fill="${C.ink3}">Bear ₹${fmt(d.bear)}</text><text x="${X(d.bull)}" y="74" text-anchor="middle" font-size="11" fill="${C.ink3}">Bull ₹${fmt(d.bull)}</text>
 ${d.price?`<circle cx="${X(d.price)}" cy="43" r="7" fill="#191919" stroke="#fff" stroke-width="2"/><text x="${X(d.price)}" y="96" text-anchor="middle" font-size="12" font-weight="600">Price ₹${fmt(d.price)}</text>`:""}`;
 el.innerHTML=`<svg viewBox="0 0 ${W} 104">${s}</svg>`}
