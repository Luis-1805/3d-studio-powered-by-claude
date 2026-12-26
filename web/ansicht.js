// 3D-Ansicht: Körper zeigen, Kanten/Flächen wählen, Greifer zum Verschieben, Schnitt, Messen
import * as T from 'three'
import {OrbitControls} from 'three/addons/controls/OrbitControls.js'
import {TransformControls} from 'three/addons/controls/TransformControls.js'
import {LineSegments2} from 'three/addons/lines/LineSegments2.js'
import {LineSegmentsGeometry} from 'three/addons/lines/LineSegmentsGeometry.js'
import {LineMaterial} from 'three/addons/lines/LineMaterial.js'
import {flaeche,vergleiche,einzeln} from './messen.js'
import {de} from './formel.js'

const roh=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0)).buffer
export const f32=s=>new Float32Array(roh(s)), u32=s=>new Uint32Array(roh(s))
const V=a=>new T.Vector3(...a), WAHL=0xf08a24
// Druckplatten je Maß, einmal geladen: {geo,schrift} oder null, solange unbekannt
const platten=new Map
const hell=()=>!matchMedia('(prefers-color-scheme:dark)').matches

export class Ansicht{
  constructor(ort,{klein=false,platte=false}={}){this.platteAn=platte;
    this.ort=ort;this.koerper=new Map();this.wahl=[];this.messpunkte=[];this.modus='wahl';this.beiWahl=()=>{};this.beiZug=()=>{}
    const r=this.r=new T.WebGLRenderer({antialias:true,alpha:true});r.setPixelRatio(Math.min(devicePixelRatio,2));r.localClippingEnabled=true;ort.append(r.domElement)
    this.szene=new T.Scene();this.pk=new T.PerspectiveCamera(35,1,.1,5000);this.ok=new T.OrthographicCamera(-1,1,1,-1,-5000,5000)
    for(const k of[this.pk,this.ok]){k.up.set(0,0,1);k.position.set(120,-160,110)}
    this.k=this.pk;this.o=new OrbitControls(this.k,r.domElement);this.o.addEventListener('change',()=>this.male())
    this.szene.add(new T.HemisphereLight(0xffffff,0x9aa09c,1.7));this.licht=new T.DirectionalLight(0xffffff,2.2);this.szene.add(this.licht,this.licht.target)
    this.gruppe=new T.Group();this.markG=new T.Group();this.messG=new T.Group();this.szene.add(this.gruppe,this.markG,this.messG)
    this.ebene=new T.Plane(new T.Vector3(0,1,0),0);this.schnittAn=false;this.uUeb={value:0};this.uZ={value:0}
    this.bett=new T.Group();this.szene.add(this.bett);this.klein=klein;this.bettL=[{x:-128,y:-128,z:0,b:256,t:256}];this.beiBett=()=>{}
    if(!klein){this.baueBett();this.baueGreifer();this.maus();matchMedia('(prefers-color-scheme:dark)').addEventListener('change',()=>{this.baueBett();this.male()})}
    this.ro=new ResizeObserver(()=>this.groesse());this.ro.observe(ort);this.groesse()
  }
  groesse(){const b=this.ort.clientWidth,h=this.ort.clientHeight;if(!b||!h)return;this.b=b;this.h=h;this.r.setSize(b,h);this.pk.aspect=b/h;this.pk.updateProjectionMatrix();this.orthoMass();this.male()}
  orthoMass(){const d=this.k.position.distanceTo(this.o.target),H=this.k===this.ok?this.ok.top:d*Math.tan(this.pk.fov*Math.PI/360),a=this.b/this.h;Object.assign(this.ok,{top:H,bottom:-H,left:-H*a,right:H*a});this.ok.updateProjectionMatrix()}
  male(){if(this.warte)return;this.warte=requestAnimationFrame(()=>{this.warte=0;this.zeichne()})}
  zeichne(){this.licht.position.copy(this.k.position);const v=new T.Vector3(1,.6,0).applyQuaternion(this.k.quaternion).multiplyScalar(this.k.position.distanceTo(this.o.target)*.5);this.licht.position.add(v);this.licht.target.position.copy(this.o.target);for(const m of this.bettM||[])m.opacity=this.k.position.z<(this.bettL[0]?.z||0)?.18:1;this.r.render(this.szene,this.k);this.schilder()}
  // Druckplatten: [{x,y,z,b,t,name}] mit der linken vorderen Ecke. passen: Kamera zeigt ganze Platten statt nur der Teile
  betten(l,passen=false){const j=JSON.stringify(l);this.mitBett=passen;if(j===this.bettJ)return;this.bettJ=j;this.bettL=l;if(!this.klein||this.platteAn){this.baueBett();this.male()}}
  baueBett(){this.bett.traverse(o=>{if(o.userData.geteilt)return;o.geometry?.dispose();o.material?.map?.dispose();o.material?.dispose()});this.bett.clear();this.bettM=[]
    for(const p of this.bettL){const g=new T.Group();g.position.set(p.x,p.y,(p.z||0)-.03);// Raster wie in Bambu Studio: kaum heller als die Platte, ohne Umriss, endet am abgerundeten Rand
      const R=platten.get(p.b+'x'+p.t)?.ecke||0,rein=(i,n)=>{const d=Math.max(0,Math.min(i,n-i));return d<R?R-Math.sqrt(R*R-(R-d)**2):0},rund=(b,t,E=[1,1,1,1])=>{const s=new T.Shape(),r=E.map(x=>x*R);s.moveTo(r[0],0);s.lineTo(b-r[1],0);if(r[1])s.absarc(b-R,R,R,-Math.PI/2,0);s.lineTo(b,t-r[2]);if(r[2])s.absarc(b-R,t-R,R,0,Math.PI/2);s.lineTo(r[3],t);if(r[3])s.absarc(R,t-R,R,Math.PI/2,Math.PI);s.lineTo(0,r[0]);if(r[0])s.absarc(R,R,R,Math.PI,Math.PI*1.5);return s}
      const fein=[],grob=[],q=(n,s)=>{for(let i=10;i<n-.01;i+=10)s(i)};q(p.b,i=>{const e=rein(i,p.b);(i%50?fein:grob).push(i,e,0,i,p.t-e,0)});q(p.t,i=>{const e=rein(i,p.t);(i%50?fein:grob).push(e,i,0,p.b-e,i,0)})
      const linie=(P,c,o=1)=>{const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(P,3));return new T.LineSegments(g,new T.LineBasicMaterial({color:c,transparent:o<1,opacity:o}))}
      // Platte wie in Bambu Studio: dunkles Grau, Modell und Beschriftung von dort, sonst eine schlichte Fläche
      const m=new T.MeshStandardMaterial({color:0x3a3a43,roughness:.95,metalness:0,transparent:true}),d=platten.get(p.b+'x'+p.t),geo=d?.geo||new T.PlaneGeometry(p.b,p.t),f=new T.Mesh(geo,m);if(d?.geo)f.userData.geteilt=true;else f.position.set(p.b/2,p.t/2,0);f.position.z-=.25;f.renderOrder=-3;this.bettM.push(m);g.add(f)
      if(d===undefined)this.holePlatte(p.b,p.t)
      const L=[linie(fein,0xffffff,.075),linie(grob,0xffffff,.17)];for(const l of L)l.renderOrder=-2;g.add(...L)
      for(const s of d?.schrift||[]){const o=new T.Mesh(new T.PlaneGeometry(s.b,s.h),new T.MeshBasicMaterial({map:s.map,transparent:true,depthWrite:false}));o.userData.geteilt=true;o.position.set(s.x+s.b/2,s.y+s.h/2,.005);o.renderOrder=-1;g.add(o)}
      if(p.zu?.[0]){const z=new T.Mesh(new T.ShapeGeometry(rund(p.zu[0],p.zu[1],[1,0,0,0])),new T.MeshBasicMaterial({color:0xc0392b,transparent:true,opacity:.35,depthWrite:false}));z.position.z=.003;z.renderOrder=-1;g.add(z)}
      if(p.name)g.add(this.schrift(p.name,p.b,p.t));this.bett.add(g)}
    if(!this.bettL[0]?.ecke)this.bett.add(new T.AxesHelper(20))}      // Achsen nur, wo der Nullpunkt mitten auf der Platte liegt
  async holePlatte(b,t){const k=b+'x'+t;platten.set(k,null);try{const{platte:d}=await(await fetch('/api/platte',{method:'POST',headers:{'X-Studio':'1'},body:JSON.stringify({b,t})})).json();if(!d)return
      const q=Uint8Array.from(atob(d.stl),c=>c.charCodeAt(0)),v=new DataView(q.buffer),n=v.getUint32(80,true),P=new Float32Array(n*9);for(let i=0;i<n;i++)for(let j=0;j<9;j++)P[i*9+j]=v.getFloat32(96+i*50+j*4,true)
      const geo=new T.BufferGeometry();geo.setAttribute('position',new T.BufferAttribute(P,3));geo.computeVertexNormals()
      const schrift=await Promise.all(d.schrift.map(async s=>{const i=new Image;i.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(s.svg);await i.decode();const c=document.createElement('canvas'),f=2048/Math.max(s.b,s.h);c.width=Math.round(s.b*f);c.height=Math.round(s.h*f);c.getContext('2d').drawImage(i,0,0,c.width,c.height);const map=new T.CanvasTexture(c);map.colorSpace=T.SRGBColorSpace;map.anisotropy=8;return{...s,map}}))
      platten.set(k,{geo,schrift,ecke:d.ecke||0});this.baueBett();this.male()}catch(e){console.error(e)}}
  schrift(t,breit,tief){const c=document.createElement('canvas'),x=c.getContext('2d'),f='600 64px "Segoe UI",sans-serif';x.font=f;c.width=Math.ceil(x.measureText(t).width)+8;c.height=84;x.font=f;x.fillStyle=hell()?'#3a3833':'#e8e6dc';x.textBaseline='middle';x.fillText(t,4,42)
    const m=new T.CanvasTexture(c);m.colorSpace=T.SRGBColorSpace;m.anisotropy=8;let H=this.bettL.length>4?34:22,B=H*c.width/c.height;if(B>breit){H*=breit/B;B=breit}const o=new T.Mesh(new T.PlaneGeometry(B,H),new T.MeshBasicMaterial({map:m,transparent:true,side:T.DoubleSide,depthWrite:false}));o.position.set(B/2,tief+H/2+10,0);return o}
  // ---------- Körper ----------
  stoff(farbe,flach){const c=new T.Color(farbe),h=.2126*c.r+.7152*c.g+.0722*c.b;if(h<.03)c.lerp(new T.Color(0xffffff),.035-h); // fast schwarze Teile bleiben erkennbar
    const m=new T.MeshStandardMaterial({color:c,roughness:.62,metalness:.05,flatShading:flach,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1})
    m.onBeforeCompile=s=>{s.uniforms.uUeb=this.uUeb;s.uniforms.uZ=this.uZ;s.vertexShader='varying float vWz;\n'+s.vertexShader.replace('#include <project_vertex>','#include <project_vertex>\nvWz=(modelMatrix*vec4(transformed,1.)).z;')
      s.fragmentShader='uniform float uUeb;uniform float uZ;varying float vWz;\n'+s.fragmentShader.replace('#include <normal_fragment_maps>','#include <normal_fragment_maps>\nif(uUeb>.5&&vWz>uZ+.25&&inverseTransformDirection(normal,viewMatrix).z<-.72)diffuseColor.rgb=vec3(.85,.12,.05);')};return m}
  // d: {id,name,farbe,key,rahmen,netz:{pos,nor,fnr,flaechen,kpos,knr,kanten,netz}|{vb,fb}}
  setze(liste){
    const da=new Set(liste.map(d=>d.id))
    for(const[id,k]of this.koerper)if(!da.has(id)||liste.find(d=>d.id===id).key!==k.key){this.gruppe.remove(k.g);k.g.traverse(o=>o.geometry?.dispose());this.koerper.delete(id)}
    for(const d of liste){let k=this.koerper.get(d.id);if(!k){k=this.baue(d);this.koerper.set(d.id,k);this.gruppe.add(k.g)}
      Object.assign(k,{name:d.name,rahmen:d.rahmen});this.faerbe(k,d);k.g.visible=d.sichtbar!==false}
    if(this.modus==='messen'&&JSON.stringify(liste.map(d=>[d.id,d.key,d.sichtbar!==false]))!==this.messJ)this.messWeg();this.messJ=JSON.stringify(liste.map(d=>[d.id,d.key,d.sichtbar!==false]));this.uZ.value=Math.min(...liste.filter(d=>d.sichtbar!==false).map(d=>d.rahmen[2]),1e9);this.dreiecke=[...this.koerper.values()].reduce((s,k)=>s+k.n,0);this.wende();this.waehle([],false);this.male()}
  // Aufgemalte Farben (mal: [[Filament, Dreiecke], …], Dreiecke danach sortiert) liegen je Ecke im Netz
  faerbe(k,d){const M=k.netz.mal;if(!M)return k.mesh.material.color.set(d.farbe||'#8A949E');const j=JSON.stringify([d.farbe,d.palette]);if(k.fj===j)return;k.fj=j;const a=k.mesh.geometry.attributes.color,c=new T.Color();let i=0;for(const[nr,n]of M){c.set(nr&&d.palette?.[nr-1]||d.farbe||'#8A949E');for(const e=i+n*3;i<e;i++)a.setXYZ(i,c.r,c.g,c.b)}a.needsUpdate=true}
  baue(d){const n=d.netz,g=new T.Group();let geo=new T.BufferGeometry(),indiziert=false
    if(n.vb){geo.setAttribute('position',new T.BufferAttribute(f32(n.vb),3));geo.setIndex(new T.BufferAttribute(u32(n.fb),1));indiziert=true}
    else{geo.setAttribute('position',new T.BufferAttribute(f32(n.pos),3));geo.setAttribute('normal',new T.BufferAttribute(f32(n.nor),3))}
    if(n.mal){const g2=geo.toNonIndexed();geo.dispose();geo=g2;geo.setAttribute('color',new T.BufferAttribute(new Float32Array(geo.attributes.position.count*3),3))}
    const mesh=new T.Mesh(geo,this.stoff(n.mal?'#FFFFFF':d.farbe||'#8A949E',indiziert)),innen=new T.Mesh(geo,new T.MeshBasicMaterial({color:0xd9822b,side:T.BackSide}));innen.visible=false;g.add(mesh,innen)
    const anz=(geo.index?geo.index.count:geo.attributes.position.count)/3;if(n.mal){mesh.material.vertexColors=true}let lg,knr=null
    if(n.kpos){const p=f32(n.kpos),nr=u32(n.knr),P=[],N=[];for(let i=0;i<nr.length;i++)if(!n.kanten[nr[i]].naht){for(let j=0;j<6;j++)P.push(p[i*6+j]);N.push(nr[i])}lg=new T.BufferGeometry();lg.setAttribute('position',new T.Float32BufferAttribute(P,3));knr=N}
    else if(anz<150000&&(!this.klein||this.platteAn))lg=new T.EdgesGeometry(geo,28)
    let linien=null;if(lg){linien=new T.LineSegments(lg,new T.LineBasicMaterial({color:0x1b211e,transparent:true,opacity:n.kpos?.75:.35}));g.add(linien)}
    return{id:d.id,key:d.key,g,mesh,innen,linien,knr,netz:n,fnr:n.fnr?u32(n.fnr):null,n:anz}}
  rahmen(nur){const b=new T.Box3();for(const k of this.koerper.values())if(k.g.visible&&(!nur||nur===k.id))b.union(new T.Box3(V(k.rahmen.slice(0,3)),V(k.rahmen.slice(3))));return b}
  // ---------- Kamera ----------
  passend(richtung,seite=1/0){let b=this.rahmen();if(this.mitBett)for(const p of this.bettL)b.union(new T.Box3(new T.Vector3(p.x,p.y-36,p.z||0),new T.Vector3(p.x+p.b,p.y+p.t,p.z||0)));if(b.isEmpty())b=new T.Box3(new T.Vector3(-60,-60,0),new T.Vector3(60,60,40));const m=b.getCenter(new T.Vector3()),f=this.pk.fov*Math.PI/360
    const v=richtung?V(richtung):this.k.position.clone().sub(this.o.target);if(!v.lengthSq())v.set(1,-1.4,1);v.normalize();
    // kleinster Abstand, bei dem alle acht Ecken ins Bild passen
    const re=new T.Vector3(0,0,1).cross(v).normalize(),ho=v.clone().cross(re),t=Math.tan(f)*.9;let d=8;for(let i=0;i<8;i++){const c=new T.Vector3(i&1?b.max.x:b.min.x,i&2?b.max.y:b.min.y,i&4?b.max.z:b.min.z).sub(m);d=Math.max(d,c.dot(v)+Math.max(Math.abs(c.dot(re))/t/Math.min(this.pk.aspect,seite),Math.abs(c.dot(ho))/t))}
    this.o.target.copy(m);this.k.position.copy(m).add(v.normalize().multiplyScalar(d));this.pk.near=Math.max(d/500,.05);this.pk.far=d*20+2000;this.pk.updateProjectionMatrix()
    if(this.k===this.ok){this.ok.zoom=1;const H=d*Math.tan(f);this.ok.top=H}this.orthoMass();this.o.update();this.male()}
  parallel(an){const n=an?this.ok:this.pk,a=this.k;if(n===a)return;if(!an){const d=a.top/a.zoom/Math.tan(this.pk.fov*Math.PI/360);n.position.copy(a.position).sub(this.o.target).setLength(d).add(this.o.target)}else{const d=a.position.distanceTo(this.o.target);n.position.copy(a.position);n.zoom=1;n.top=d*Math.tan(this.pk.fov*Math.PI/360)}
    n.quaternion.copy(a.quaternion);this.k=n;this.o.object=n;if(this.tc)this.tc.camera=n;this.orthoMass();this.o.update();this.male()}
  // ---------- Darstellung ----------
  schnitt(achse,wert){this.schnittAn=!!achse;if(achse){const i='xyz'.indexOf(achse);this.ebene.normal.set(0,0,0).setComponent(i,achse==='y'?1:-1);this.ebene.constant=achse==='y'?-wert:wert}this.wende();this.male()}
  wende(){for(const k of this.koerper.values()){const c=this.schnittAn?[this.ebene]:null;for(const o of[k.mesh,k.innen,k.linien])if(o){if(!!o.material.clippingPlanes!==!!c)o.material.needsUpdate=true;o.material.clippingPlanes=c}
      k.innen.visible=this.schnittAn&&!this.glas;k.mesh.material.transparent=!!this.glas;k.mesh.material.opacity=this.glas?.3:1;k.mesh.material.depthWrite=!this.glas;if(k.linien)k.linien.visible=this.linienAn!==false}}
  schalte(was,an){if(was==='glas')this.glas=an;if(was==='linien')this.linienAn=an;if(was==='ueberhang')this.uUeb.value=an?1:0;this.wende();this.male()}
  // ---------- Auswahl ----------
  proPixel(p){return this.k===this.ok?2*this.ok.top/this.ok.zoom/this.h:2*this.k.position.distanceTo(p)*Math.tan(this.pk.fov*Math.PI/360)/this.h}
  finde(x,y){const rc=this.rc??=new T.Raycaster(),el=this.r.domElement.getBoundingClientRect();rc.setFromCamera(new T.Vector2((x-el.left)/el.width*2-1,1-(y-el.top)/el.height*2),this.k)
    const da=[...this.koerper.values()].filter(k=>k.g.visible),ok=h=>!this.schnittAn||this.ebene.distanceToPoint(h.point)>=-1e-4,zu=new Map(da.flatMap(k=>[[k.mesh,k],[k.linien,k]]))
    const f=rc.intersectObjects(da.map(k=>k.mesh),false).find(ok),px=this.proPixel(f?f.point:this.o.target)
    rc.params.Line.threshold=px*6;const e=this.modus==='messen'&&this.messArt==='flaechen'?null:rc.intersectObjects(da.filter(k=>k.knr).map(k=>k.linien),false).filter(ok).filter(h=>!f||h.distance<=f.distance+px*14).sort((a,b)=>a.distanceToRay-b.distanceToRay||a.distance-b.distance)[0]
    if(e&&this.linienAn!==false){const k=zu.get(e.object),i=k.knr[e.index>>1];return{art:'kante',koerper:k.id,i,info:k.netz.kanten[i],punkt:e.point}}
    if(!f)return null;const k=zu.get(f.object),n=f.face.normal.toArray()
    if(k.fnr){const i=k.fnr[f.faceIndex],info=k.netz.flaechen[i];return{art:'flaeche',koerper:k.id,i,info,punkt:f.point,n:info.art==='PLANE'?info.n:n}}
    return{art:'flaeche',koerper:k.id,i:-1,info:null,punkt:f.point,n,dreieck:f.faceIndex}}
  hervor(w,farbe,op){const k=this.koerper.get(w.koerper);if(!k)return null
    if(w.art==='kante'){const P=[],p=k.linien.geometry.attributes.position.array;k.knr.forEach((n,i)=>{if(n===w.i)P.push(...p.subarray(i*6,i*6+6))});const g=new LineSegmentsGeometry();g.setPositions(P);const m=new LineMaterial({color:farbe,linewidth:4,depthTest:false,transparent:true});m.resolution.set(this.b,this.h);const l=new LineSegments2(g,m);l.renderOrder=5;return l}
    const P=[],p=k.mesh.geometry.attributes.position.array
    if(k.fnr)k.fnr.forEach((n,i)=>{if(n===w.i)for(let j=i*9;j<i*9+9;j++)P.push(p[j])})
    else{const c=new T.Mesh(new T.CircleGeometry(this.proPixel(w.punkt)*9,24),new T.MeshBasicMaterial({color:farbe,transparent:true,opacity:.8,depthTest:false,side:T.DoubleSide}));c.position.copy(w.punkt);c.quaternion.setFromUnitVectors(new T.Vector3(0,0,1),V(w.n));return c}
    const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(P,3));return new T.Mesh(g,new T.MeshBasicMaterial({color:farbe,transparent:true,opacity:op,side:T.DoubleSide,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1}))}
  waehle(l,melden=true){this.wahl=l;this.markG.clear();this.schweb=null;for(const w of l){const o=this.hervor(w,WAHL,.55);o&&this.markG.add(o)}this.male();if(melden)this.beiWahl(l)}
  maus(){const c=this.r.domElement;let ab=null,rf=0
    c.addEventListener('pointerdown',e=>ab=[e.clientX,e.clientY,e.button])
    c.addEventListener('pointerup',e=>{if(!ab||this.tc.dragging||this.gezogen){this.gezogen=false;ab=null;return}const weit=Math.hypot(e.clientX-ab[0],e.clientY-ab[1])>5,links=ab[2]===0;ab=null;if(weit||!links)return
      const w=this.finde(e.clientX,e.clientY);if(this.modus==='messen')return this.messe(w,e)
      if(!w)return this.waehle([]);const g=x=>x.koerper===w.koerper&&x.art===w.art&&x.i===w.i&&w.i>=0
      if(w.art==='kante'&&(e.shiftKey||e.ctrlKey||this.wahl[0]?.art==='kante'&&this.wahl[0].koerper===w.koerper)||(e.shiftKey||e.ctrlKey)&&this.wahl[0]?.art===w.art&&this.wahl[0].koerper===w.koerper)this.waehle(this.wahl.some(g)?this.wahl.filter(x=>!g(x)):[...this.wahl.filter(x=>x.art===w.art&&x.koerper===w.koerper),w])
      else this.waehle(this.wahl.length===1&&this.wahl.some(g)?[]:[w])})
    c.addEventListener('pointermove',e=>{const mf=this.modus==='messen'&&this.messArt==='flaechen';if(e.buttons||e.pointerType==='touch'||!mf&&this.dreiecke>250000)return;const{clientX:x,clientY:y}=e;clearTimeout(this.ruhe);if(this.traege>30){this.ruhe=setTimeout(()=>zeig(x,y),90);return}if(!rf)rf=requestAnimationFrame(()=>{rf=0;zeig(x,y)})})
    const zeig=(x,y)=>{const mf=this.modus==='messen'&&this.messArt==='flaechen',t0=performance.now(),w=this.finde(x,y);if(this.schweb){this.szene.remove(this.schweb);this.schweb=null}if(mf){const F=w&&flaeche(this.koerper.get(w.koerper),w);this.schweb=F?this.flaechenBild(F,.35):null;if(this.schweb)this.szene.add(this.schweb)}else if(w&&(w.i>=0)){this.schweb=this.hervor(w,WAHL,.22);if(this.schweb)this.szene.add(this.schweb)}c.style.cursor=w?'pointer':'';this.traege=performance.now()-t0;this.male()}
    c.addEventListener('dblclick',e=>{if(this.modus==='messen')return;const w=this.finde(e.clientX,e.clientY);if(!w)this.rc.ray.intersectPlane(new T.Plane(new T.Vector3(0,0,1),0),this.rp??=new T.Vector3());const p=w?.punkt||this.rp,i=p?this.bettL.findIndex(b=>p.x>=b.x&&p.x<=b.x+b.b&&p.y>=b.y&&p.y<=b.y+b.t):-1;if(i>=0)this.beiBett(this.bettL[i])})
    c.addEventListener('pointerleave',()=>{clearTimeout(this.ruhe);if(this.schweb){this.szene.remove(this.schweb);this.schweb=null;this.male()}})}
  // ---------- Messen ----------
  // art: punkte (Ecken, Kanten, Mitten) oder flaechen (Abstand und Winkel zweier Flächen)
  messWeg(){this.messF=[];this.messpunkte=[];this.messG.clear();this.schildL=[];this.schilder()}
  messModus(an,art=this.messArt||'punkte'){this.messArt=art;this.messF=[];this.modus=an?'messen':'wahl';this.messpunkte=[];this.messG.clear();this.schildL=[];this.waehle([]);this.schilder()}
  flaechenBild(F,op,farbe=WAHL){const g=new T.BufferGeometry();g.setAttribute('position',new T.BufferAttribute(F.P,3));const m=new T.Mesh(g,new T.MeshBasicMaterial({color:farbe,transparent:true,opacity:op,side:T.DoubleSide,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-2}));m.renderOrder=4;return m}
  messLinie(a,b,strich){const g=new LineSegmentsGeometry();g.setPositions([...a,...b]);const m=new LineMaterial({color:strich?0xffffff:WAHL,linewidth:strich?1.5:3,depthTest:false,transparent:true,opacity:strich?.7:1,dashed:!!strich,dashSize:2,gapSize:1.5});m.resolution.set(this.b,this.h);const l=new LineSegments2(g,m);if(strich)l.computeLineDistances();l.renderOrder=6;this.messG.add(l)
    if(!strich)for(const p of[a,b]){const s=new T.Mesh(new T.SphereGeometry(1,16,12),new T.MeshBasicMaterial({color:WAHL,depthTest:false}));s.position.copy(p);s.scale.setScalar(this.proPixel(p)*4);s.renderOrder=6;this.messG.add(s)}}
  messeFlaeche(w){if(!w||w.art!=='flaeche')return;const F=flaeche(this.koerper.get(w.koerper),w);if(!F)return;if(this.messF.length>=2){this.messF=[];this.messG.clear()}this.messF.push(F);if(this.schweb){this.szene.remove(this.schweb);this.schweb=null}this.messG.add(this.flaechenBild(F,.7,this.messF.length===2?0x3f8fd6:WAHL))
    if(this.messF.length<2)this.schildL=[{p:F.punkt,t:einzeln(F)+'\nJetzt die zweite Fläche anklicken'}];else{const r=vergleiche(...this.messF);if(r.a&&r.b&&r.a.distanceTo(r.b)>.005)this.messLinie(r.a,r.b);if(r.hilf)this.messLinie(...r.hilf,true);const p=r.a&&r.b?r.a.clone().lerp(r.b,.5):this.messF[1].punkt;this.schildL=[{p,t:r.t.filter(Boolean).join('\n')}]}this.male()}
  messe(w,e){if(this.messArt==='flaechen')return this.messeFlaeche(w);if(!w)return;let p=w.punkt.clone();const k=this.koerper.get(w.koerper),kand=[]
    if(k.knr){const pos=k.linien.geometry.attributes.position;for(let i=0;i<k.knr.length;i++){const kk=k.netz.kanten[k.knr[i]];if(kk.art==='LINE'){kand.push(new T.Vector3().fromBufferAttribute(pos,i*2),new T.Vector3().fromBufferAttribute(pos,i*2+1),V(kk.m))}else if(kk.z&&w.art==='kante'&&w.i===k.knr[i])kand.push(V(kk.z))}}
    if(w.art==='kante'&&w.info.z)p=V(w.info.z);else{const el=this.r.domElement.getBoundingClientRect(),q=v=>{const s=v.clone().project(this.k);return Math.hypot((s.x+1)/2*this.b-(e.clientX-el.left),(1-s.y)/2*this.h-(e.clientY-el.top))};let best=14;for(const v of kand){const d=q(v);if(d<best){best=d;p=v}}}
    if(this.messpunkte.length>=2){this.messpunkte=[];this.messG.clear();this.schildL=[]}
    this.messpunkte.push(p.clone());const s=new T.Mesh(new T.SphereGeometry(1,16,12),new T.MeshBasicMaterial({color:WAHL,depthTest:false}));s.position.copy(p);s.scale.setScalar(this.proPixel(p)*4);s.renderOrder=6;this.messG.add(s)
    if(this.messpunkte.length===2){const[a,b]=this.messpunkte,g=new LineSegmentsGeometry();g.setPositions([...a,...b]);const m=new LineMaterial({color:WAHL,linewidth:3,depthTest:false,transparent:true});m.resolution.set(this.b,this.h);const l=new LineSegments2(g,m);l.renderOrder=6;this.messG.add(l);const d=b.clone().sub(a);this.schildL=[{p:a.clone().lerp(b,.5),t:`${de(d.length())} mm   (x ${de(Math.abs(d.x))} · y ${de(Math.abs(d.y))} · z ${de(Math.abs(d.z))})`}]}
    this.male()}
  schilder(){this.schildE?.forEach(e=>e.remove());this.schildE=(this.schildL||[]).map(s=>{const e=document.createElement('div');e.className='schild';e.textContent=s.t;const q=s.p.clone().project(this.k);e.style.left=(q.x+1)/2*this.b+'px';e.style.top=(1-q.y)/2*this.h+'px';this.ort.append(e);return e})}
  // ---------- Greifer ----------
  baueGreifer(){this.griff=new T.Object3D();this.szene.add(this.griff);const tc=this.tc=new TransformControls(this.k,this.r.domElement);tc.setTranslationSnap(1);tc.setRotationSnap(Math.PI/12);tc.setSize(.75);this.szene.add(tc.getHelper())
    tc.addEventListener('change',()=>this.male());tc.addEventListener('dragging-changed',e=>{this.o.enabled=!e.value;const g=this.griff;if(e.value){this.start=[g.position.clone(),g.rotation.clone()];this.gezogen=true}else{const w=r=>[r.x,r.y,r.z].map(q=>T.MathUtils.radToDeg(q)),d=g.position.clone().sub(this.start[0]).toArray();this.beiZug(d,tc.mode==='rotate'?w(g.rotation):null)}})}
  geist(g){for(const c of[...this.griff.children]){c.geometry.dispose();this.griff.remove(c)}if(!g){this.tc.detach();this.male();return}
    this.griff.position.set(...g.lage);this.griff.rotation.set(...g.rot.map(T.MathUtils.degToRad));if(g.pos){const o=new T.BufferGeometry();o.setAttribute('position',new T.BufferAttribute(f32(g.pos),3));this.griff.add(new T.Mesh(o,new T.MeshBasicMaterial({color:g.op==='minus'?0xd0452c:WAHL,transparent:true,opacity:g.op==='minus'?.35:.16,depthWrite:false,depthTest:g.op!=='minus',polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-2})))}
    if(!this.tc.dragging)this.tc.attach(this.griff);this.male()}
  // ---------- Bild ----------
  bild(){const v=[this.bett,this.markG,this.messG,this.griff,this.tc?.getHelper()].filter(Boolean),alt=v.map(o=>o.visible),mb=this.mitBett;this.mitBett=false;v.forEach(o=>o.visible=false);if(this.schweb)this.schweb.visible=false
    const merk=[this.k.position.clone(),this.o.target.clone(),this.k];if(this.k===this.ok)this.k=this.pk;this.passend([1,-1.4,.9],4/3);this.k.lookAt(this.o.target);this.k.updateMatrixWorld();this.zeichne();const q=this.r.domElement,c=document.createElement('canvas');c.width=480;c.height=360;const s=Math.min(q.width/480,q.height/360);c.getContext('2d').drawImage(q,(q.width-480*s)/2,(q.height-360*s)/2,480*s,360*s,0,0,480,360)
    v.forEach((o,i)=>o.visible=alt[i]);this.mitBett=mb;if(this.schweb)this.schweb.visible=true;this.k=merk[2];this.k.position.copy(merk[0]);this.o.target.copy(merk[1]);this.o.object=this.k;this.o.update();this.orthoMass();this.male();return c.toDataURL('image/png')}
}
// Winkel (Grad, Reihenfolge XYZ wie im Kern), damit die lokale z-Achse entlang n zeigt und y möglichst nach oben
export function winkel(n){const z=V(n).normalize(),x=Math.abs(z.z)>.999?new T.Vector3(1,0,0):new T.Vector3(0,0,1).cross(z).normalize(),y=z.clone().cross(x),e=new T.Euler().setFromRotationMatrix(new T.Matrix4().makeBasis(x,y,z),'XYZ');return[e.x,e.y,e.z].map(q=>+T.MathUtils.radToDeg(q).toFixed(4)+0)}
export function lokal(p,pos,rot){const m=new T.Matrix4().compose(V(pos),new T.Quaternion().setFromEuler(new T.Euler(...rot.map(T.MathUtils.degToRad))),new T.Vector3(1,1,1)).invert();return V(p).applyMatrix4(m)}
