// Bilder groß ansehen: Pfeile blättern, Klick oder Mausrad vergrößert, Ziehen verschiebt, Esc schließt
const el=(tag,a={},...k)=>{const e=document.createElement(tag);for(const[n,v]of Object.entries(a))n.startsWith('on')?e[n]=v:e.setAttribute(n,v);e.append(...k.flat());return e}
// bilder: [{src,klein,text}], start: welches zuerst, beiWechsel: merkt sich die Stelle in der Galerie
export function grossbild(bilder,start=0,beiWechsel){if(!bilder.length)return;let n=start<0?0:start,z=1,x=0,y=0,zug=null,weit=false
  const b=el('img',{alt:'',draggable:'false'}),t=el('span',{class:'gbtext'}),flaeche=el('div',{class:'gbflaeche'},b),knopf=(k,l,f)=>el('button',{class:'nur '+k,'aria-label':l,title:l,onclick:f},l==='Schließen'?'✕':l==='Zurück'?'‹':'›')
  const lage=()=>{b.style.transform=`translate(${x}px,${y}px) scale(${z})`;flaeche.classList.toggle('nah',z>1)}
  const stufe=(neu,cx,cy)=>{neu=Math.min(8,Math.max(1,neu));const r=flaeche.getBoundingClientRect(),px=cx-r.left-r.width/2,py=cy-r.top-r.height/2;x=px-(px-x)*neu/z;y=py-(py-y)*neu/z;z=neu;if(z===1)x=y=0;lage()}
  const zeig=i=>{n=(i+bilder.length)%bilder.length;const q=bilder[n];z=1;x=y=0;lage();b.src=q.klein||q.src;if(q.klein){const g=new Image;g.onload=()=>{if(bilder[n]===q)b.src=q.src};g.src=q.src}t.textContent=q.text||(bilder.length>1?`Bild ${n+1} von ${bilder.length}`:'');beiWechsel?.(n)}
  const d=el('dialog',{class:'grossbild','aria-label':'Bild vergrößert'},flaeche,t,knopf('gbzu','Schließen',()=>d.close()),bilder.length>1?[knopf('gblinks','Zurück',()=>zeig(n-1)),knopf('gbrechts','Weiter',()=>zeig(n+1))]:[])
  flaeche.onwheel=e=>{e.preventDefault();stufe(z*(e.deltaY<0?1.25:.8),e.clientX,e.clientY)}
  flaeche.onpointerdown=e=>{if(e.button)return;zug=[e.clientX-x,e.clientY-y,e.clientX,e.clientY];weit=false;flaeche.setPointerCapture(e.pointerId)}
  flaeche.onpointermove=e=>{if(!zug)return;if(Math.hypot(e.clientX-zug[2],e.clientY-zug[3])>5)weit=true;if(weit&&z>1){x=e.clientX-zug[0];y=e.clientY-zug[1];lage()}}
  flaeche.onpointerup=e=>{if(!zug)return;zug=null;if(weit)return;const r=b.getBoundingClientRect(),auf=e.clientX>=r.left&&e.clientX<=r.right&&e.clientY>=r.top&&e.clientY<=r.bottom;if(!auf)return d.close();stufe(z>1?1:2.5,e.clientX,e.clientY)}
  d.onkeydown=e=>{const w={ArrowLeft:-1,ArrowRight:1}[e.key];if(w&&bilder.length>1){e.preventDefault();e.stopPropagation();zeig(n+w)}else if(e.key==='+'||e.key==='-'){const r=flaeche.getBoundingClientRect();stufe(z*(e.key==='+'?1.4:.7),r.left+r.width/2,r.top+r.height/2)}}
  d.addEventListener('close',()=>d.remove());document.body.append(d);zeig(n);d.showModal()}
