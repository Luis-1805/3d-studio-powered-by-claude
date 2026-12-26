// Skizzen-Editor: Rechteck, Kreis, Langloch, Vieleck; Maße dürfen Formeln sein
import {rechne,rund,istZahl,plus} from './formel.js'
import {IC} from './schritte.js'
const NS='http://www.w3.org/2000/svg', FORM={rechteck:['Rechteck',[['b','Breite'],['h','Höhe'],['r','Eckradius'],['w','Drehung °']]],kreis:['Kreis',[['d','Durchmesser']]],langloch:['Langloch',[['l','Länge'],['b','Breite'],['w','Drehung °']]],neck:['Regelm. Vieleck',[['n','Ecken'],['sw','Schlüsselweite'],['w','Drehung °']]],vieleck:['Vieleck',[]]}
const svg=(t,a={})=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);return e}

export function skizziere({el,formen,werte,unterlage,drehen}){return new Promise(fertig=>{
  let F=structuredClone(formen),an=F.length?0:-1,werkz=F.length?'wahl':'rechteck',raster=1,neu=null,zurueck=[],ziehe=null,sicht=null
  const W=t=>{const x=rechne(t,werte);return isFinite(x)?x:0},merke=()=>{zurueck.push(JSON.stringify(F));if(zurueck.length>80)zurueck.shift()}
  const blatt=svg('svg',{class:'blatt'}),seite=el('aside'),kopf=el('div',{class:'sk-kopf'}),dlg=el('dialog',{class:'skizze'},kopf,el('div',{class:'sk-rumpf'},blatt,seite))
  const ende=ok=>{dlg.close();dlg.remove();ro.disconnect();fertig(ok?F:null)}
  const fang=v=>Math.round(v/raster)*raster
  const ort=e=>{const r=blatt.getBoundingClientRect();return[sicht.x+(e.clientX-r.left)/r.width*sicht.b,-(sicht.y+(e.clientY-r.top)/r.height*sicht.h)]}
  const ecken=(b,h,r)=>r>0?`M${-b/2+r} ${-h/2}H${b/2-r}A${r} ${r} 0 0 1 ${b/2} ${-h/2+r}V${h/2-r}A${r} ${r} 0 0 1 ${b/2-r} ${h/2}H${-b/2+r}A${r} ${r} 0 0 1 ${-b/2} ${h/2-r}V${-h/2+r}A${r} ${r} 0 0 1 ${-b/2+r} ${-h/2}Z`:`M${-b/2} ${-h/2}H${b/2}V${h/2}H${-b/2}Z`
  function vieleck(P){const n=P.length;let s='';for(let i=0;i<n;i++){const a=P[(i+n-1)%n],b=P[i],c=P[(i+1)%n],r=b[2],u=[a[0]-b[0],a[1]-b[1]],v=[c[0]-b[0],c[1]-b[1]],lu=Math.hypot(...u),lv=Math.hypot(...v);let e=b,f=b
      if(r>0&&lu&&lv){const w=Math.acos(Math.max(-1,Math.min(1,(u[0]*v[0]+u[1]*v[1])/lu/lv))),d=r/Math.tan(w/2);if(w>.01&&w<3.13&&d<=Math.min(lu,lv)+1e-6){e=[b[0]+u[0]/lu*d,b[1]+u[1]/lu*d];f=[b[0]+v[0]/lv*d,b[1]+v[1]/lv*d];s+=`${i?'L':'M'}${e[0]} ${-e[1]}A${r} ${r} 0 0 ${u[0]*v[1]-u[1]*v[0]>0?1:0} ${f[0]} ${-f[1]}`;continue}}
      s+=`${i?'L':'M'}${b[0]} ${-b[1]}`}return s+'Z'}
  function pfad(f){if(f.typ==='vieleck')return vieleck(f.punkte.map(p=>p.map(W)));if(f.typ==='rechteck'){const b=W(f.b),h=W(f.h);return ecken(b,h,Math.min(W(f.r||0),b/2,h/2))}
    if(f.typ==='kreis'){const r=W(f.d)/2;return`M${-r} 0A${r} ${r} 0 1 0 ${r} 0A${r} ${r} 0 1 0 ${-r} 0Z`}if(f.typ==='langloch'){const l=W(f.l),b=W(f.b);return ecken(l,b,Math.min(l,b)/2)}
    const n=Math.max(3,W(f.n)|0),R=W(f.sw)/2/Math.cos(Math.PI/n);return Array.from({length:n},(_,i)=>`${i?'L':'M'}${R*Math.cos(2*Math.PI*i/n)} ${-R*Math.sin(2*Math.PI*i/n)}`).join('')+'Z'}
  const lage=f=>f.typ==='vieleck'?'':`translate(${W(f.x)} ${-W(f.y)}) rotate(${-W(f.w||0)})`
  function einpassen(){const r=blatt.getBoundingClientRect(),q=[[-25,-20],[25,20]];for(const f of F){if(f.typ==='vieleck')q.push(...f.punkte.map(p=>[W(p[0]),W(p[1])]));else{const m=Math.max(...['b','h','d','l','sw'].map(k=>f[k]?W(f[k]):0))/2;q.push([W(f.x)-m,W(f.y)-m],[W(f.x)+m,W(f.y)+m])}}for(const s of unterlage||[])q.push([s[0],s[1]],[s[2],s[3]])
    const x0=Math.min(...q.map(p=>p[0])),x1=Math.max(...q.map(p=>p[0])),y0=Math.min(...q.map(p=>p[1])),y1=Math.max(...q.map(p=>p[1])),a=(r.width||900)/(r.height||600);let h=Math.max(y1-y0,(x1-x0)/a)*1.25;sicht={b:h*a,h,x:(x0+x1)/2-h*a/2,y:-(y0+y1)/2-h/2}}
  function male(){blatt.setAttribute('viewBox',`${sicht.x} ${sicht.y} ${sicht.b} ${sicht.h}`);blatt.replaceChildren();const px=sicht.h/(blatt.clientHeight||600);let st=raster;while(st/px<9)st*=st/raster%4===0?2.5:2
    let d='';for(let x=Math.ceil(sicht.x/st)*st;x<sicht.x+sicht.b;x+=st)d+=`M${x} ${sicht.y}v${sicht.h}`;for(let y=Math.ceil(sicht.y/st)*st;y<sicht.y+sicht.h;y+=st)d+=`M${sicht.x} ${y}h${sicht.b}`
    blatt.append(svg('path',{d,class:'netz'}),svg('path',{d:`M${sicht.x} 0h${sicht.b}M0 ${sicht.y}v${sicht.h}`,class:'achse'}))
    if(drehen){const t=svg('text',{x:4*px,y:sicht.y+16*px,'font-size':12*px,style:`font-size:${12*px}px`});t.textContent='Drehachse';blatt.append(t)}
    if(unterlage?.length)blatt.append(svg('path',{class:'unter',d:unterlage.map(s=>`M${s[0]} ${-s[1]}L${s[2]} ${-s[3]}`).join('')}))
    F.forEach((f,i)=>{const p=svg('path',{d:pfad(f),transform:lage(f),class:`form ${f.aus?'aus':''} ${i===an?'an':''}`});p.dataset.i=i;blatt.append(p)})
    const griff=(x,y,g)=>{const c=svg('circle',{cx:x,cy:-y,r:5.5*px,class:'griff'});c.dataset.g=g;blatt.append(c)};const f=F[an]
    if(f?.typ==='vieleck')f.punkte.forEach((p,i)=>griff(W(p[0]),W(p[1]),i));else if(f){const w=W(f.w||0)*Math.PI/180,[a,b]=f.typ==='rechteck'?[W(f.b)/2,W(f.h)/2]:f.typ==='kreis'?[W(f.d)/2,0]:f.typ==='langloch'?[W(f.l)/2,0]:[W(f.sw)/2/Math.cos(Math.PI/Math.max(3,W(f.n)|0)),0];griff(W(f.x)+a*Math.cos(w)-b*Math.sin(w),W(f.y)+a*Math.sin(w)+b*Math.cos(w),'g')}
    if(neu?.typ==='vieleck'){blatt.append(svg('path',{class:'form an',style:'fill:none',d:neu.punkte.map((p,i)=>`${i?'L':'M'}${p[0]} ${-p[1]}`).join('')+(neu.maus?`L${neu.maus[0]} ${-neu.maus[1]}`:'')}));neu.punkte.forEach((p,i)=>griff(+p[0],+p[1],'n'+i))}}
  function leiste(){kopf.replaceChildren(...[['wahl','Auswählen','M5 3l14 8-6 2-3 6z'],['rechteck','Rechteck','M4 6h16v12H4z'],['kreis','Kreis','M12 4a8 8 0 100 16 8 8 0 000-16'],['langloch','Langloch','M8 7h8a5 5 0 010 10H8A5 5 0 018 7'],['neck','Regelm. Vieleck','M7 4h10l4 8-4 8H7l-4-8z'],['vieleck','Vieleck','M4 18L7 5l8 4 5-4-2 14z']].map(([k,n,i])=>el('button',{'aria-pressed':werkz===k,onclick:()=>{werkz=k;neu=null;leiste();male();rechts()}},el.i(i),n)),
    el('label',{class:'reihe klein leise',style:'margin-left:8px'},'Raster',el('select',{style:'width:auto',onchange:e=>{raster=+e.target.value;male()}},...[.1,.5,1,2,5,10].map(r=>el('option',{value:r,selected:r===raster},String(r).replace('.',',')+' mm')))),
    el('button',{class:'nur',title:'Rückgängig (Strg+Z)',onclick:undo},el.i(IC.rueck)),el('button',{class:'nur',title:'Einpassen',onclick:()=>{einpassen();male()}},el.i(IC.ganz)),el('span',{class:'luft'}),
    el('button',{onclick:()=>ende(false)},'Abbrechen'),el('button',{class:'haupt',onclick:()=>ende(true)},'Übernehmen'))}
  function undo(){if(neu){if(neu.punkte?.length>1)neu.punkte.pop();else neu=null}else if(zurueck.length){F=JSON.parse(zurueck.pop());an=Math.min(an,F.length-1)}male();rechts()}
  function zahl(o,k,l){const e=el('input',{value:o[k]??'0','aria-label':l,oninput:()=>{if(!e.m){merke();e.m=1}o[k]=e.value;e.classList.toggle('falsch',!isFinite(rechne(e.value,werte)));male()},onkeydown:v=>{if((v.key==='ArrowUp'||v.key==='ArrowDown')&&istZahl(e.value)){v.preventDefault();e.value=rund(W(e.value)+(v.key==='ArrowUp'?1:-1)*(v.shiftKey?.1:1));e.oninput()}}});return e}
  function rechts(){const f=F[an],hilfe={wahl:'Form anklicken und ziehen. Der orange Punkt ändert die Größe.',vieleck:'Punkte nacheinander anklicken. Mit Klick auf den ersten Punkt oder Enter schließen.'}[werkz]||'Im Blatt aufziehen. Ein einfacher Klick setzt eine Standardgröße.'
    seite.replaceChildren(el('p',{class:'klein leise'},hilfe))
    if(f){const[n,feld]=FORM[f.typ];seite.append(el('h2',{},n),el('div',{class:'gruppe'},el('button',{'aria-pressed':!f.aus,onclick:()=>{merke();f.aus=false;male();rechts()}},'Material'),el('button',{'aria-pressed':!!f.aus,onclick:()=>{merke();f.aus=true;male();rechts()}},'Ausschnitt')))
      const zeile=(l,e)=>el('div',{class:'feld'},el('label',{},l),e)
      if(f.typ==='vieleck'){seite.append(el('div',{class:'drei klein leise'},el('span',{},'x'),el('span',{},'y'),el('span',{},'Radius')));f.punkte.forEach((p,i)=>seite.append(el('div',{class:'drei'},...[0,1,2].map(j=>zahl(p,j,`Punkt ${i+1}`)))))
        seite.append(el('button',{onclick:()=>{merke();const a=f.punkte.at(-1),b=f.punkte[0];f.punkte.push([rund((W(a[0])+W(b[0]))/2),rund((W(a[1])+W(b[1]))/2),'0']);male();rechts()}},'Punkt hinzufügen'),f.punkte.length>3?el('button',{onclick:()=>{merke();f.punkte.pop();male();rechts()}},'Letzten Punkt entfernen'):'')}
      else seite.append(zeile('Mitte x',zahl(f,'x','x')),zeile('Mitte y',zahl(f,'y','y')),...feld.map(([k,l])=>zeile(l,zahl(f,k,l))))
      seite.append(el('div',{class:'reihe'},el('button',{onclick:()=>{merke();const c=structuredClone(f);if(c.typ==='vieleck')c.punkte.forEach(p=>p[0]=plus(p[0],5,werte));else c.x=plus(c.x,5,werte);F.push(c);an=F.length-1;male();rechts()}},'Duplizieren'),el('button',{class:'weg',onclick:loesche},'Löschen')))}
    if(F.length)seite.append(el('h3',{style:'margin-top:8px'},'Formen'),...F.map((g,i)=>el('div',{class:'zeile','aria-selected':i===an,onclick:()=>{an=i;werkz='wahl';leiste();male();rechts()}},el('span',{class:'t'},FORM[g.typ][0]+(g.aus?' (Ausschnitt)':'')))))}
  function loesche(){if(an<0)return;merke();F.splice(an,1);an=-1;male();rechts()}
  function schliesse(){if(neu?.punkte.length>=3){merke();F.push({typ:'vieleck',punkte:neu.punkte.map(p=>[rund(p[0]),rund(p[1]),'0'])});an=F.length-1;werkz='wahl'}neu=null;leiste();male();rechts()}
  blatt.addEventListener('pointerdown',e=>{blatt.setPointerCapture(e.pointerId);const p=ort(e),g=e.target.dataset?.g,i=e.target.dataset?.i
    if(e.button===1||e.button===2){ziehe={art:'schieben',x:e.clientX,y:e.clientY,s:{...sicht}};return}
    if(werkz==='vieleck'){if(g==='n0'&&neu?.punkte.length>=3)return schliesse();neu??={typ:'vieleck',punkte:[]};neu.punkte.push([+rund(fang(p[0])),+rund(fang(p[1]))]);return male()}
    if(g!==undefined&&!g.startsWith('n')){merke();ziehe={art:'griff',g,p,f:structuredClone(F[an])};return}
    if(werkz==='wahl'){if(i!==undefined){an=+i;merke();ziehe={art:'form',p,f:structuredClone(F[an]),neu:true}}else{an=-1;ziehe={art:'schieben',x:e.clientX,y:e.clientY,s:{...sicht}}}male();rechts();return}
    merke();const x=rund(fang(p[0])),y=rund(fang(p[1])),f={typ:werkz,x,y};if(werkz==='rechteck')Object.assign(f,{b:'0',h:'0',r:'0',w:'0'});if(werkz==='kreis')f.d='0';if(werkz==='langloch')Object.assign(f,{l:'0',b:'5',w:'0'});if(werkz==='neck')Object.assign(f,{n:'6',sw:'0',w:'0'});F.push(f);an=F.length-1;ziehe={art:'neu',p:[+x,+y]}})
  blatt.addEventListener('pointermove',e=>{const p=ort(e);if(neu?.typ==='vieleck'){neu.maus=[fang(p[0]),fang(p[1])];male()}if(!ziehe)return;const f=F[an]
    if(ziehe.art==='schieben'){const r=blatt.getBoundingClientRect();sicht.x=ziehe.s.x-(e.clientX-ziehe.x)/r.width*sicht.b;sicht.y=ziehe.s.y-(e.clientY-ziehe.y)/r.height*sicht.h;return male()}
    if(ziehe.art==='neu'){const dx=fang(p[0])-ziehe.p[0],dy=fang(p[1])-ziehe.p[1],r=fang(Math.hypot(dx,dy));if(f.typ==='rechteck'){f.b=rund(Math.abs(dx));f.h=rund(Math.abs(dy));f.x=rund(ziehe.p[0]+dx/2);f.y=rund(ziehe.p[1]+dy/2)}if(f.typ==='kreis')f.d=rund(2*r);if(f.typ==='neck')f.sw=rund(2*r);if(f.typ==='langloch'){f.l=rund(Math.abs(dx)+5);f.x=rund(ziehe.p[0]+dx/2)}}
    if(ziehe.art==='form'){const d=[fang(p[0]-ziehe.p[0]),fang(p[1]-ziehe.p[1])],o=ziehe.f;if(f.typ==='vieleck')f.punkte=o.punkte.map(q=>[plus(q[0],d[0],werte),plus(q[1],d[1],werte),q[2]]);else{f.x=plus(o.x,d[0],werte);f.y=plus(o.y,d[1],werte)}}
    if(ziehe.art==='griff'){if(f.typ==='vieleck'){const q=ziehe.f.punkte[ziehe.g];f.punkte[ziehe.g]=[plus(q[0],fang(p[0])-W(q[0]),werte),plus(q[1],fang(p[1])-W(q[1]),werte),q[2]]}
      else{const w=-W(f.w||0)*Math.PI/180,dx=p[0]-W(f.x),dy=p[1]-W(f.y),a=Math.abs(dx*Math.cos(w)-dy*Math.sin(w)),b=Math.abs(dx*Math.sin(w)+dy*Math.cos(w)),m=v=>rund(Math.max(raster,fang(2*v)));if(f.typ==='rechteck'){f.b=m(a);f.h=m(b)}else if(f.typ==='langloch')f.l=m(a);else if(f.typ==='kreis')f.d=m(Math.hypot(dx,dy));else f.sw=m(Math.hypot(dx,dy)*Math.cos(Math.PI/Math.max(3,W(f.n)|0)))}}
    male()})
  blatt.addEventListener('pointerup',()=>{if(!ziehe)return;const f=F[an];if(ziehe.art==='neu'){if(f.typ==='rechteck'&&(!W(f.b)||!W(f.h)))Object.assign(f,{b:'20',h:'20',x:rund(ziehe.p[0]),y:rund(ziehe.p[1])});if(f.typ==='kreis'&&!W(f.d))f.d='10';if(f.typ==='neck'&&!W(f.sw))f.sw='10';if(f.typ==='langloch'&&W(f.l)<=5)f.l='20';werkz='wahl';leiste()}ziehe=null;male();rechts()})
  blatt.addEventListener('wheel',e=>{e.preventDefault();const p=ort(e),k=Math.exp(e.deltaY*.0012);sicht={x:p[0]-(p[0]-sicht.x)*k,y:-p[1]-(-p[1]-sicht.y)*k,b:sicht.b*k,h:sicht.h*k};male()},{passive:false});blatt.addEventListener('contextmenu',e=>e.preventDefault())
  dlg.addEventListener('cancel',e=>{e.preventDefault();if(neu){neu=null;male()}else ende(false)})
  dlg.addEventListener('keydown',e=>{e.stopPropagation();if(e.target.matches('input,select'))return;if(e.key==='Enter'&&neu){e.preventDefault();schliesse()}if(e.key==='Delete')loesche();if(e.ctrlKey&&e.key==='z'){e.preventDefault();undo()}})
  const ro=new ResizeObserver(()=>{if(blatt.clientWidth){einpassen();male()}});document.body.append(dlg);dlg.showModal();einpassen();leiste();male();rechts();ro.observe(blatt)
})}
