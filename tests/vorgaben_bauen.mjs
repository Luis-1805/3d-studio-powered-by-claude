// Schreibt vorgaben.json (Felder und Vorgaben je Schritt) aus web/schritte.js, damit Claude und Oberfläche dieselben Bausteine kennen.
// Nach Änderungen an schritte.js: node tests/vorgaben_bauen.mjs
import {readFileSync,writeFileSync} from 'node:fs'
const q=readFileSync(new URL('../web/schritte.js',import.meta.url)),{TYP,GRUND,vorgabe}=await import('data:text/javascript;base64,'+q.toString('base64')),o={}
for(const t in TYP)o[t]={name:TYP[t].n,grund:GRUND.includes(t),vorgabe:vorgabe(t),felder:TYP[t].f.filter(f=>f.l).map(f=>({k:f.k,l:f.l,...(f.o?{o:f.o.map(x=>x[0])}:{})}))}
writeFileSync(new URL('../vorgaben.json',import.meta.url),JSON.stringify(o,null,1))
