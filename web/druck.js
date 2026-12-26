// Druckplatten, Druckzeit und Verbrauch, Filamente
import {IC} from './schritte.js'
import {de} from './formel.js'
export const dauer=s=>s>=3600?`${s/3600|0} h ${String(Math.round(s%3600/60)).padStart(2,'0')} min`:`${Math.max(1,Math.round(s/60))} min`
export const gramm=g=>de(g,g<10?1:0)+' g'
export const kurzDruck=d=>d?.gramm?`${dauer(d.zeit)} · ${gramm(d.gramm)}`:''
const SPULE='M12 3a9 9 0 100 18 9 9 0 000-18M12 9a3 3 0 100 6 3 3 0 000-6'
const dunkel=f=>{const n=parseInt(f.slice(1),16);return(n>>16)*.3+(n>>8&255)*.59+(n&255)*.11<140}

export function macheDruck({id,el,api,versuche,dialog,menue}){
  let kat=null,fuer=null                                          // Sorten hängen an der Düse, die je Projekt anders sein kann
  const katalog=async()=>{const i=id();if(!kat||fuer!==i){const k=await api('filamente',{id:i});kat=k;fuer=i}return kat}, frisch=()=>kat=null
  const typ=p=>kat?.sorten.find(s=>s.profil===p)?.typ||p.replace(/^(Bambu|Generic) /,'').split(' ')[0]
  const fname=(p,f)=>kat?.sorten.find(s=>s.profil===p)?.farben.find(x=>x.farbe.toUpperCase()===f.toUpperCase())?.name||f.toUpperCase()
  const punkt=(nr,farbe,a={})=>el(a.onclick?'button':'span',{class:'fpunkt',style:`background:${farbe};color:${dunkel(farbe)?'#fff':'#141413'}`,...a},String(nr))

  // Sorte und Farbe wählen. Ergebnis {profil,farbe} oder null
  async function waehle(w,{titel='Filament',entfernen}={}){const k=await versuche(katalog);if(!k)return null;return new Promise(r=>{let a=null;const v={...w},merk=el('input',{type:'checkbox'}),ort=el('div',{class:'ffarben'}),frei=el('input',{type:'color','aria-label':'Eigene Farbe',oninput:e=>{v.farbe=e.target.value.toUpperCase();male()}}),name=el('span',{class:'klein leise'})
      const gr=new Map();for(const s of k.sorten)gr.set(s.typ,[...(gr.get(s.typ)||[]),s]);const erst=['PLA','PETG','ABS','ASA','TPU'],G=[...gr].sort((x,y)=>(erst.indexOf(x[0])+9)%9-(erst.indexOf(y[0])+9)%9||x[0].localeCompare(y[0]))
      const sorte=el('select',{'aria-label':'Sorte',onchange:e=>{v.profil=e.target.value;male()}},k.sorten.some(s=>s.profil===v.profil)?'':el('option',{value:v.profil,selected:true},v.profil||'Unbekannt'),G.map(([t,l])=>el('optgroup',{label:t},l.map(s=>el('option',{value:s.profil,selected:s.profil===v.profil},s.profil)))))
      const male=()=>{const f=k.sorten.find(s=>s.profil===v.profil)?.farben||[];frei.value=v.farbe;name.textContent=fname(v.profil,v.farbe);ort.replaceChildren(...f.map(x=>el('button',{style:`background:${x.farbe}`,title:x.name,'aria-label':x.name,'aria-pressed':String(x.farbe.toUpperCase()===v.farbe.toUpperCase()),onclick:()=>{v.farbe=x.farbe.toUpperCase();male()}})));ort.hidden=!f.length}
      const rollen=el('div',{class:'frollen'},k.rollen.map(x=>el('button',{title:x.profil,onclick:()=>{a={profil:x.profil,farbe:x.farbe};d.close()}},el('i',{style:`background:${x.farbe}`}),x.name||`${x.profil.replace('Bambu ','')} ${fname(x.profil,x.farbe)}`)))
      const d=dialog(titel,[el('h3',{},'Meine Rollen'),rollen,el('h3',{},'Sorte und Farbe'),sorte,ort,el('div',{class:'reihe'},frei,name),el('label',{class:'reihe klein'},merk,'Zu meinen Rollen hinzufügen')],entfernen?el('button',{class:'weg',onclick:()=>{a='weg';d.close()}},'Entfernen'):'',el('button',{class:'haupt',onclick:async()=>{if(merk.checked)await versuche(async()=>{await api('einstellungen',{rollen:[...k.rollen,{profil:v.profil,farbe:v.farbe}]});frisch()});a=v;d.close()}},'Übernehmen'));d.addEventListener('close',()=>r(a));male()})}
  const menueWahl=(anker,F,setz,neu)=>menue(anker,[...F.map((f,i)=>[SPULE,`${i+1}  ${f.profil||f.typ||'Filament'}  ${fname(f.profil||'',f.farbe)}`,()=>setz(i+1)]),neu?[IC.plus,'Anderes Filament …',neu]:null])

  // Liste der Filamente mit Verbrauch, wenn bekannt
  function filamentBlock(F,summe,{aendern,neu,fuss}={}){const v=new Map((summe?.filamente||[]).map(f=>[f.nr,f]))
    return el('section',{class:'block'},el('header',{},el('h2',{},'Filamente'),neu?el('button',{class:'nur still',title:'Filament hinzufügen','aria-label':'Filament hinzufügen',onclick:neu},el.i(IC.plus)):''),F.map((f,i)=>{const x=v.get(i+1),p=f.profil||f.typ||'Unbekannt';return el('div',{class:'zeile fil',...(aendern?{role:'button',tabindex:0,title:'Sorte oder Farbe ändern',onclick:()=>aendern(i),onkeydown:e=>{if(e.key==='Enter')aendern(i)}}:{})},punkt(i+1,f.farbe),el('span',{class:'t',title:`${p}, ${fname(p,f.farbe)}`},p.replace('Bambu ',''),el('span',{class:'klein leise'},' '+fname(p,f.farbe))),x?el('span',{class:'klein',title:`${de(x.meter,1)} m`},gramm(x.gramm)):'')}),fuss||'')}

  const QUELLE={bambu:'Berechnet mit Bambu Studio',datei:'In der Datei gespeichert'}
  // platten: [{nr,name,inhalt}], d: Antwort von /api/druck
  function plattenBlock(P,d,{wahl,waehle,rechne,halt,neu,fremd,mehr}){const S=d?.summe,offen=d?.offen||[],da=d?.platten||{},q=[...new Set(Object.values(da).map(x=>x.quelle))]
    const zeile=(p,i)=>{if(p.weg)return'';const x=p.leer?null:da[p.nr],hin=x?.fehler||x?.warnung;return el('div',{class:'zeile platte',role:'button',tabindex:0,'aria-selected':String(wahl===i),title:[p.name||p.inhalt,x?.stuetzen?'mit Stützen':'',hin].filter(Boolean).join('\n'),onclick:()=>waehle(wahl===i&&P.length>1?null:i),onkeydown:e=>{if(e.key==='Enter'&&e.target===e.currentTarget)waehle(i)},oncontextmenu:e=>{if(mehr){e.preventDefault();mehr(e.currentTarget,i)}}},el('span',{class:'pnr'},String(p.nr)),el('span',{class:'t'},p.name||p.inhalt||'Ohne Namen',el('span',{class:'klein '+(x?.fehler?'rot':'leise')},p.leer?'Leer':x?.fehler?'Lässt sich nicht slicen':x?.gramm?kurzDruck(x):d?.jetzt===p.nr?'Wird berechnet …':offen.includes(p.nr)?'Wartet':'')),hin&&!x.fehler?el('strong',{class:'gelb','aria-label':'Hinweis von Bambu Studio'},'!'):'',mehr?el('button',{class:'nur still',title:'Platte bearbeiten','aria-label':`Platte ${p.nr} bearbeiten`,onclick:e=>{e.stopPropagation();mehr(e.currentTarget,i)}},el.i(IC.mehr)):'')}
    return el('section',{class:'block',id:'druckplatten'},el('header',{},el('h2',{},P.length>1?`Druckplatten (${P.length})`:'Druckplatte')),P.length>1?el('div',{class:'zeile platte',role:'button',tabindex:0,'aria-selected':String(wahl===null),onclick:()=>waehle(null),onkeydown:e=>{if(e.key==='Enter')waehle(null)}},el('span',{class:'pnr'},'∑'),el('span',{class:'t'},'Alle Platten',el('span',{class:'klein leise'},S?.gramm?kurzDruck(S)+(S.platten<P.length?` (${S.platten} von ${P.length})`:''):''))):'',P.map(zeile),fremd?el('p',{class:'klein gelb',style:'margin:6px 0 0'},`Diese Datei ist für den ${fremd} eingestellt. Du siehst sie auf deinem Bett, Zeit und Verbrauch gelten für den ${fremd}.`):'',
      el('div',{class:'klein leise druckfuss'},q.map(x=>QUELLE[x]).join(', '),offen.length?el('button',{class:'still',onclick:halt},'Anhalten'):S&&S.platten<P.length&&S.platten<P.filter(p=>!p.leer).length&&!Object.values(da).some(x=>x.fehler)||!S?.platten?el('button',{onclick:rechne},'Druckzeit berechnen'):el('button',{class:'still',title:'Mit Bambu Studio und den Einstellungen dieser Datei neu slicen',onclick:neu},'Neu berechnen')))}
  return{katalog,frisch,typ,fname,punkt,waehle,menueWahl,filamentBlock,plattenBlock}
}
