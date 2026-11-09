/* Scores in the history archive are stored winner first. */
(()=>{'use strict';
function parse(row){
 const score=String(row[8]||'').trim(),tokens=score.split(/\s+/),sets=[];let invalid=false;
 for(const token of tokens){
  if(/^(RET|W\/?O|DEF|ABD)$/i.test(token))continue;
  const m=/^(\[?)(\d+)-(\d+)(?:\((\d+)\))?(\]?)$/.exec(token);
  if(!m){invalid=true;continue}
  let a=Number(m[2]),b=Number(m[3]);if(!row[7])[a,b]=[b,a];
  const special=!!m[1]||!!m[5]||Math.max(a,b)>=10;
  const high=Math.max(a,b),low=Math.min(a,b);
  const complete=special?high>=10&&high-low>=2:(high===6&&low<=4||high===7&&(low===5||low===6)||high>=8&&low>=6&&high-low===2);
  sets.push({a,b,special,complete,win:complete?a>b:null,score:(m[1]?'[':'')+a+'-'+b+(m[4]?'('+m[4]+')':'')+(m[5]?']':'')});
 }
 return {sets:sets.slice(0,5),invalid:invalid||sets.length>5,retired:row[9]==='R'||/RET/i.test(score),score:sets.map(s=>s.score).join(' ')};
}
function summary(rows){
 const result=Array.from({length:5},()=>({w:0,l:0,partial:0,gf:0,ga:0,special:0}));
 for(const row of rows){const parsed=parse(row);if(parsed.invalid)continue;parsed.sets.forEach((s,i)=>{const r=result[i];if(s.complete)r[s.win?'w':'l']++;else r.partial++;if(s.special)r.special++;else{r.gf+=s.a;r.ga+=s.b}})}
 return result;
}
window.RallybookSets=Object.freeze({parse,summary});
})();
