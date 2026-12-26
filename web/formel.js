// Formeln wie im Kern (kern.py): + - * / % **, Klammern, Funktionen, Parameter
const FN={min:Math.min,max:Math.max,abs:Math.abs,sqrt:Math.sqrt,wurzel:Math.sqrt,round:Math.round,runden:Math.round,floor:Math.floor,ceil:Math.ceil,sin:x=>Math.sin(x*Math.PI/180),cos:x=>Math.cos(x*Math.PI/180),tan:x=>Math.tan(x*Math.PI/180)}
export function rechne(text,werte={}){
  let s=String(text).trim(); if(!s)return NaN; if(!s.includes('('))s=s.replace(/(\d),(\d)/g,'$1.$2')
  const t=s.match(/\d*\.?\d+(?:e[+-]?\d+)?|[\p{L}_][\p{L}\p{N}_]*|\*\*|[-+*/%(),]|\S/gu)||[]; let i=0
  const nimm=x=>t[i]===x&&(i++,true)
  const summe=()=>{let a=prod();for(;;){if(nimm('+'))a+=prod();else if(nimm('-'))a-=prod();else return a}}
  const prod=()=>{let a=vz();for(;;){if(nimm('*'))a*=vz();else if(nimm('/'))a/=vz();else if(nimm('%')){const b=vz();a=((a%b)+b)%b}else return a}}
  const vz=()=>nimm('-')?-vz():nimm('+')?vz():pot()
  const pot=()=>{const a=atom();return nimm('**')?a**vz():a}
  const atom=()=>{const x=t[i++];if(x===undefined)return NaN
    if(x==='('){const a=summe();return nimm(')')?a:NaN}
    if(/^[\d.]/.test(x))return parseFloat(x)
    if(t[i]==='('&&Object.hasOwn(FN,x)){i++;const a=[summe()];while(nimm(','))a.push(summe());return nimm(')')?FN[x](...a):NaN}
    return Object.hasOwn(werte,x)?werte[x]:x==='pi'?Math.PI:NaN}
  const r=summe(); return i===t.length&&isFinite(r)?r:NaN
}
export const istZahl=t=>/^\s*-?\d*[.,]?\d+\s*$/.test(String(t))
export const rund=(x,n=3)=>String(+(+x).toFixed(n))
// verschiebt einen Wert um d; eine Formel bleibt dabei erhalten
export function plus(text,d,werte){d=+d.toFixed(3);if(istZahl(text)||!String(text).trim())return rund(rechne(text||'0',werte)+d)
  const m=String(text).match(/^\((.*)\) ([+-]) (\d*\.?\d+)$/);let b=text,c=d;if(m){b=m[1];c=+((m[2]==='-'?-1:1)*m[3]+d).toFixed(3)}
  return c?`(${b}) ${c<0?'-':'+'} ${rund(Math.abs(c))}`:b}
export const de=(x,n=2)=>(+x).toLocaleString('de-DE',{maximumFractionDigits:n})
