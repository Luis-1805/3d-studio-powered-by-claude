// Messen von Fläche zu Fläche wie in Bambu Studio: Flächen erkennen (auch in Netzen), Abstand und Winkel
import * as T from 'three'
import {de} from './formel.js'
const v3=(a,i)=>new T.Vector3(a[i*3],a[i*3+1],a[i*3+2])

// Nachbarschaft eines Netzes: gleiche Punkte zusammenfassen, Kante -> Dreiecke. Einmal je Körper
function netz(k){if(k.nb)return k.nb;const g=k.mesh.geometry,P=g.attributes.position.array,I=g.index?.array,n=(I?I.length:P.length/3)/3,ecke=(f,j)=>I?I[f*3+j]:f*3+j,N=new Float32Array(n*3),a=new T.Vector3(),b=new T.Vector3(),c=new T.Vector3()
  for(let f=0;f<n;f++){a.fromArray(P,ecke(f,0)*3);b.fromArray(P,ecke(f,1)*3).sub(a);c.fromArray(P,ecke(f,2)*3).sub(a);b.cross(c).normalize().toArray(N,f*3)}
  // Streutabellen in festen Feldern statt Map: auch eine Million Dreiecke dauern so nur Sekundenbruchteile
  const V=P.length/3,w=new Int32Array(V),tab=k=>new Int32Array(1<<Math.ceil(Math.log2(Math.max(8,k*2)))).fill(-1),mische=(a,b,c)=>{let h=Math.imul(a,73856093)^Math.imul(b,19349663)^Math.imul(c,83492791);h=Math.imul(h^h>>>15,0x85ebca6b);return h^h>>>13},R=x=>Math.round(x*1e4)
  {const t=tab(V),M=t.length-1;for(let i=0;i<V;i++){const x=R(P[i*3]),y=R(P[i*3+1]),z=R(P[i*3+2]);let h=mische(x,y,z)&M;for(;;){const o=t[h];if(o<0){t[h]=i;w[i]=i;break}if(R(P[o*3])===x&&R(P[o*3+1])===y&&R(P[o*3+2])===z){w[i]=o;break}h=h+1&M}}}
  const nach=new Int32Array(n*3).fill(-1),t=tab(n*3),M=t.length-1;for(let f=0;f<n;f++)for(let j=0;j<3;j++){const p=w[ecke(f,j)],q=w[ecke(f,(j+1)%3)],a=Math.min(p,q),b=Math.max(p,q);if(a===b)continue;let h=mische(a,b,7)&M;for(;;){const o=t[h];if(o<0){t[h]=f*3+j;break}const g=o/3|0,u=w[ecke(g,o%3)],v=w[ecke(g,(o%3+1)%3)];if(nach[o]<0&&g!==f&&Math.min(u,v)===a&&Math.max(u,v)===b){nach[f*3+j]=g;nach[o]=f;break}h=h+1&M}}
  return k.nb={P,n,N,nach,ecke}}
function sammle(w,start,passt,max=1/0){const da=new Set([start]),l=[start];while(l.length&&da.size<=max){const f=l.pop();for(let j=0;j<3;j++){const g=w.nach[f*3+j];if(g>=0&&!da.has(g)&&passt(g,f)){da.add(g);l.push(g)}}}return da}
const punkte=(w,F)=>{const o=new Float32Array(F.length*9);let i=0;for(const f of F)for(let j=0;j<3;j++){const e=w.ecke(f,j)*3;o[i++]=w.P[e];o[i++]=w.P[e+1];o[i++]=w.P[e+2]}return o}

// Rundung in einem Netz: Alle Normalen stehen senkrecht auf einer Achse, alle Punkte liegen auf einem Kreis
function zylinder(w,f){const n0=v3(w.N,f),R=[...sammle(w,f,(g,h)=>w.N[g*3]*w.N[h*3]+w.N[g*3+1]*w.N[h*3+1]+w.N[g*3+2]*w.N[h*3+2]>.9,20000)];if(R.length<8||R.length>20000)return null
  let z=null,b=.3;for(const g of R){const c=n0.clone().cross(v3(w.N,g)),l=c.length();if(l>b){b=l;z=c.divideScalar(l)}}if(!z)return null
  for(const g of R)if(Math.abs(z.dot(v3(w.N,g)))>.02)return null
  const x=n0.clone(),y=z.clone().cross(x),P=punkte(w,R),m=[0,0,0,0,0,0,0,0,0],r=[0,0,0],U=[];for(let i=0;i<P.length;i+=3){const p=new T.Vector3(P[i],P[i+1],P[i+2]),u=p.dot(x),v=p.dot(y),q=u*u+v*v;U.push([u,v,p.dot(z)]);m[0]+=u*u;m[1]+=u*v;m[2]+=u;m[4]+=v*v;m[5]+=v;m[8]++;r[0]+=u*q;r[1]+=v*q;r[2]+=q}
  const M=new T.Matrix3().set(m[0],m[1],m[2],m[1],m[4],m[5],m[2],m[5],m[8]);if(Math.abs(M.determinant())<1e-9)return null;const s=new T.Vector3(...r).applyMatrix3(M.invert()),cu=s.x/2,cv=s.y/2,rad=Math.sqrt(Math.max(0,s.z+cu*cu+cv*cv));let l=1e9,h=-1e9
  for(const[u,v,t]of U){if(Math.abs(Math.hypot(u-cu,v-cv)-rad)>rad*.01+.02)return null;l=Math.min(l,t);h=Math.max(h,t)}
  return{rund:true,r:rad,z,c:x.multiplyScalar(cu).add(y.multiplyScalar(cv)).add(z.clone().multiplyScalar((l+h)/2)),P,F:new Set(R)}}

// Angeklickte Stelle -> Fläche {eben,n,c,P} oder {rund,z,c,r,P}
export function flaeche(k,w){if(w.info&&k.fnr){const P=[],p=k.mesh.geometry.attributes.position.array;k.fnr.forEach((n,i)=>{if(n===w.i)for(let j=i*9;j<i*9+9;j++)P.push(p[j])});const o={P:new Float32Array(P),punkt:w.punkt.clone(),koerper:w.koerper,i:w.i}
    if(w.info.art==='PLANE')return{...o,eben:true,n:new T.Vector3(...w.info.n),c:new T.Vector3(...w.info.c)};if(w.info.achse){const z=new T.Vector3(...w.info.achse[1]),a=new T.Vector3(...w.info.achse[0]);return{...o,rund:true,r:w.info.r,z,c:a.add(z.clone().multiplyScalar(new T.Vector3(...w.info.c).sub(a).dot(z)))}}
    return{...o,eben:true,schief:true,n:new T.Vector3(...w.n),c:w.punkt.clone()}}
  const f=w.dreieck??-1;if(f<0)return null;const N=netz(k);if(k.letzte?.F.has(f))return{...k.letzte,punkt:w.punkt.clone(),koerper:w.koerper}
  const n=v3(N.N,f),d=n.dot(w.punkt),in_=g=>{if(N.N[g*3]*n.x+N.N[g*3+1]*n.y+N.N[g*3+2]*n.z<.99996)return false;for(let j=0;j<3;j++){const e=N.ecke(g,j)*3;if(Math.abs(N.P[e]*n.x+N.P[e+1]*n.y+N.P[e+2]*n.z-d)>.02)return false}return true}
  const z=zylinder(N,f);if(z){k.letzte=z;return{...z,punkt:w.punkt.clone(),koerper:w.koerper}}const F=sammle(N,f,in_)
  const P=punkte(N,[...F]),b=new T.Box3().setFromArray(P);k.letzte={eben:true,n,c:b.getCenter(new T.Vector3()).projectOnPlane(n).add(n.clone().multiplyScalar(d)),P,F};return{...k.letzte,punkt:w.punkt.clone(),koerper:w.koerper}}

// Kleinster Abstand zweier Flächen: Ecken gegen Dreiecke und Kanten gegen Kanten, bei sehr feinen Netzen nur Ecken
function naechste(A,B){let best={d:1e9};const n=A.length/9,m=B.length/9;if(n*m>4e5)return null;const t=new T.Triangle(),p=new T.Vector3(),q=new T.Vector3(),merk=(a,b)=>{const d=a.distanceTo(b);if(d<best.d)best={d,a:a.clone(),b:b.clone()}}
  const seite=(X,Y,um)=>{for(let j=0;j<Y.length;j+=9){t.a.fromArray(Y,j);t.b.fromArray(Y,j+3);t.c.fromArray(Y,j+6);for(let i=0;i<X.length;i+=3){p.fromArray(X,i);t.closestPointToPoint(p,q);um?merk(q,p):merk(p,q)}}};seite(A,B,false);seite(B,A,true)
  if(n*m<=6e4){const a=new T.Vector3(),b=new T.Vector3(),c=new T.Vector3(),d=new T.Vector3(),k=(X,i,j,u,v)=>{u.fromArray(X,i+j*3);v.fromArray(X,i+(j+1)%3*3)},o=new T.Vector3(),s=new T.Vector3()
    for(let i=0;i<A.length;i+=9)for(let x=0;x<3;x++){k(A,i,x,a,b);for(let j=0;j<B.length;j+=9)for(let y=0;y<3;y++){k(B,j,y,c,d);if(kanten(a,b,c,d,o,s))merk(o,s)}}}
  return best}
function kanten(p1,q1,p2,q2,o,s){const d1=q1.clone().sub(p1),d2=q2.clone().sub(p2),r=p1.clone().sub(p2),a=d1.dot(d1),e=d2.dot(d2),f=d2.dot(r),c=d1.dot(r),b=d1.dot(d2),n=a*e-b*b;if(a<1e-12||e<1e-12||n<1e-9)return false;const u=(b*f-c*e)/n,v=(a*f-b*c)/n;if(u<0||u>1||v<0||v>1)return false;o.copy(p1).addScaledVector(d1,u);s.copy(p2).addScaledVector(d2,v);return true}
const mm=x=>de(Math.abs(x)<5e-4?0:x)+' mm'
const grad=x=>de(x,Math.abs(x-Math.round(x))<.05?0:1)+'°'

// Ergebnis: Linie von a nach b, Hilfslinie (falls die Flächen nicht übereinander liegen) und Textzeilen
export function vergleiche(A,B){
  const inB=(p,F)=>{const t=new T.Triangle(),P=F.P,q=new T.Vector3();for(let i=0;i<P.length;i+=9){t.a.fromArray(P,i);t.b.fromArray(P,i+3);t.c.fromArray(P,i+6);if(t.closestPointToPoint(p,q).distanceTo(p)<.03)return true}return false}
  if(A.rund&&B.rund){const w=Math.acos(Math.min(1,Math.abs(A.z.dot(B.z))))*180/Math.PI;if(w<.3){const a=A.c.clone(),b=B.c.clone().add(A.z.clone().multiplyScalar(a.clone().sub(B.c).dot(A.z))),d=a.distanceTo(b);return{a,b,t:[`Achsabstand ${mm(d)}`,`Ø ${mm(2*A.r)} und Ø ${mm(2*B.r)}`+(d<.005?' · gleiche Mitte':'')]}}
    const n=naechste(A.P,B.P);return{a:n?.a,b:n?.b,t:[`Achsen im Winkel von ${grad(w)}`,n?`kleinster Abstand ${mm(n.d)}`:'']}}
  if(A.rund||B.rund){const R=A.rund?A:B,E=A.rund?B:A,s=Math.asin(Math.min(1,Math.abs(R.z.dot(E.n))))*180/Math.PI;if(s<.3){const h=R.c.clone().sub(E.c).dot(E.n),a=R.c.clone(),b=a.clone().addScaledVector(E.n,-h);return{a,b,hilf:inB(b,E)?null:[b,E.punkt],t:[`Mitte bis Fläche ${mm(Math.abs(h))}`,`Ø ${mm(2*R.r)} · Rand bis Fläche ${mm(Math.abs(Math.abs(h)-R.r))}`]}}
    return{a:R.c,b:E.punkt,t:[s>89.7?'Achse steht senkrecht auf der Fläche':`Achse und Fläche im Winkel von ${grad(s)}`,`Ø ${mm(2*R.r)}`]}}
  const co=Math.min(1,Math.abs(A.n.dot(B.n))),w=Math.acos(co)*180/Math.PI
  if(w<.15&&!A.schief&&!B.schief){const h=B.c.clone().sub(A.c).dot(A.n);let a=A.punkt.clone(),b=a.clone().addScaledVector(A.n,h),hilf=null;if(!inB(b,B)){const p=B.punkt.clone().addScaledVector(A.n,-h);if(inB(p,A)){a=p;b=B.punkt.clone()}else hilf=[b,B.punkt]}
    if(Math.abs(h)<.005)return{a:A.punkt,b:B.punkt,t:['Beide Flächen liegen in einer Ebene',`Abstand ${mm(naechste(A.P,B.P)?.d??A.punkt.distanceTo(B.punkt))}`]};const n=hilf&&naechste(A.P,B.P);return{a,b,hilf,t:[mm(Math.abs(h)),n&&n.d>Math.abs(h)+.005?`parallel · kürzester Weg ${mm(n.d)}`:'parallel']}}
  const n=naechste(A.P,B.P);return{a:n?n.a:A.punkt,b:n?n.b:B.punkt,t:[`Winkel ${grad(w)}`+(w<89.95?` (${grad(180-w)})`:''),n?n.d>.005?`kleinster Abstand ${mm(n.d)}`:'Flächen berühren sich':'']}}
export const einzeln=F=>F.rund?`Ø ${mm(2*F.r)}`:F.schief?'Gekrümmte Fläche, es zählt die Richtung an dieser Stelle':'Fläche 1 gewählt'
