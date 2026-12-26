// MakerWorld: In der App liegt über #marktflaeche die echte Webseite als eigene Ansicht (app/src/main.rs), im Browser öffnet sie sich in einem neuen Tab.
// Das Studio liest dort nichts aus und klickt nichts an. Es übernimmt nur Dateien, die der Nutzer selbst heruntergeladen hat.
export const NETZ='M12 3a9 9 0 100 18 9 9 0 000-18M3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18'
const NEU='M20 12a8 8 0 11-2.3-5.7M20 4v5h-5', VOR='M5 12h14M13 6l6 6-6 6', HAUS='M4 11l8-7 8 7M6 10v10h12V10', RAUS='M14 4h6v6M20 4l-9 9M18 14v6H4V6h6', ZURUECK='M19 12H5M11 6l-6 6 6 6', START='https://makerworld.com/'
export function macheMarkt({el,ort,api,melde,versuche,oeffne}){
  const app=!!window.studioApp?.markt,ruf=t=>window.ipc.postMessage('markt '+t),nur=(ic,t,f)=>el('button',{class:'nur still',title:t,'aria-label':t,onclick:f},el.i(ic))
  const info=el('div',{id:'marktinfo',role:'status'}),flaeche=el('div',{id:'marktflaeche'}),stand=el('p',{class:'klein leise'});let war=''
  const warte=()=>versuche(async()=>{await api('markt_warten');stand.textContent='Das Studio wartet eine Stunde lang auf neue Downloads.'}),tab=link=>{open(link||START,'_blank','noopener');warte()}
  ort.append(info,app?flaeche:el('div',{class:'marktleer'},el.i(NETZ),el('h2',{},'MakerWorld ist in einem neuen Tab offen'),el('p',{},'Such dir dort ein Modell aus und lade es herunter. Es erscheint dann von selbst hier als Projekt.'),el('button',{class:'haupt',onclick:()=>tab()},'MakerWorld öffnen'),stand))
  // Die Webseite liegt über der Oberfläche. Sie weicht deshalb, solange ein Dialog oder Menü offen ist
  const lage=()=>{let t='weg';if(document.body.dataset.modus==='markt'&&!document.querySelector('dialog[open],.menue')){const r=flaeche.getBoundingClientRect(),d=devicePixelRatio;if(r.width<1||r.height<1)return;t='zeig '+[r.left,r.top,r.width,r.height].map(x=>Math.round(x*d)).join(' ')}if(t!==war&&(war||t!=='weg')){war=t;ruf(t)}}
  if(app){new ResizeObserver(lage).observe(flaeche);new MutationObserver(lage).observe(document.body,{attributes:true,attributeFilter:['data-modus','open'],childList:true,subtree:true});addEventListener('resize',lage)}
  const da=m=>{const z=el('div',{class:m.fehler?'rot':''},el('span',{},m.fehler?m.fehler+'.':m.neu?`„${m.projekt}“ liegt jetzt in „Meine Modelle“.`:`Zu „${m.projekt}“ hinzugefügt.`),m.fehler?'':el('button',{class:'haupt',onclick:()=>oeffne(m.projekt)},'Öffnen'),el('button',{class:'still',onclick:()=>z.remove()},'Ausblenden'));info.prepend(z);while(info.children.length>4)info.lastChild.remove();if(document.body.dataset.modus!=='markt')melde(m.fehler||`„${m.projekt}“ von MakerWorld übernommen`,!!m.fehler)}
  // Meldung der App: Download fertig oder abgebrochen
  window.marktDatei=async(pfad,link,ok)=>{if(!ok)return da({fehler:`„${pfad.split('\\').pop()}“ wurde nicht heruntergeladen`});try{da(await api('download',{pfad,link}))}catch(e){da({fehler:e.message})}}
  return{app,da,auf:link=>{if(!app)return tab(link);if(link)ruf('url '+link)},
    kopf:()=>app?[nur(ZURUECK,'Seite zurück',()=>ruf('zurueck')),nur(VOR,'Seite vor',()=>ruf('vor')),nur(NEU,'Neu laden',()=>ruf('neu')),nur(HAUS,'Startseite von MakerWorld',()=>ruf('start')),nur(RAUS,'Im Browser öffnen',()=>{ruf('browser');warte();melde('Downloads aus dem Browser übernimmt das Studio auch.')})]:[]}
}
