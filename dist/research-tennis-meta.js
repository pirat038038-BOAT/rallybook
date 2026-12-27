// Compact, indexed evidence from scripts/research_sources/player_tennis.py.
// The daily result ID is scoped to its provider. Never join on a display name.
(function(root){
'use strict';
const node=typeof module!=='undefined'&&module.exports;
const C=node?require('./research-deep-core.js'):root.ResearchDeep;
const provider='Rallybook tennis snapshot';
const text=s=>typeof s==='string'&&s===s.trim()&&s.length<=512&&!/[\u0000-\u001f]/.test(s);
const round=/^(?:[1-4]R|R(?:16|32|64|128)|Q-R(?:16|32|64|128)|Q[1-4]|QUAL|QF|SF|RR|F)$/;
const courts=['','HARD','CLAY','GRASS','CARPET'];
const tier=/^(?:ATP (?:250|500|Masters 1000|Challenger|Finals)|WTA (?:125|250|500|1000|Finals)|Grand Slam|ITF (?:M(?:15|25)|W(?:15|25|35|50|75|100))|UTR Series|Team competition|Exhibition)$/;
function liveLevel(r){
 if(r.provider!=='LiveTennisAPI')return '';
 const m=/^(?:ITF )?(M15|M25|W15|W25|W35|W50|W75|W100)\s+\S/.exec(r.league);
 return m&&r.gender===(m[1][0]==='M'?'men':'women')?'ITF '+m[1]:'';
}
function result(sets,a,b){
 if(!Array.isArray(sets)||!Number.isInteger(a)||!Number.isInteger(b)||a===b||
    ![2,3].includes(Math.max(a,b))||Math.min(a,b)<0||sets.length!==a+b)return false;
 let x=0,y=0;
 for(const p of sets){
  if(!Array.isArray(p)||p.length!==2||p.some(v=>!Number.isInteger(v)||v<0||v>99))return false;
  const hi=Math.max(...p),lo=Math.min(...p);
  const tiebreak=hi===10&&lo<=8&&x===1&&y===1&&sets.length===3;
  if(!(hi===6&&lo<=4||hi===7&&(lo===5||lo===6)||hi>=8&&hi-lo===2||tiebreak))return false;
  if(p[0]>p[1])x++;else y++;
 }
 return x===a&&y===b&&(sets.at(-1)[0]>sets.at(-1)[1])===(a>b);
}
function person(p){
 return Array.isArray(p)&&p.length===2&&p.every(text)&&p[1]&&
   /^(?:player\/[a-z0-9_-]+|doubles-team\/[a-z0-9_-]+\/[a-z0-9_-]+)$/.test(p[0]);
}
function edition(event){
 if(!Array.isArray(event)||event.length!==7||!event.every(text))return false;
 const [league,,season,gender,discipline,level,surface]=event;
 if(!league||season&&!/^20\d\d$/.test(season)||!['men','women','mixed','unknown'].includes(gender)||
   !['singles','doubles'].includes(discipline)||!courts.includes(surface)||level&&!tier.test(level))return false;
 if(/^(?:ATP |ITF M)/.test(level)&&gender!=='men'||/^(?:WTA |ITF W)/.test(level)&&gender!=='women')return false;
 if(/^ITF M/.test(level)&&!league.startsWith(level.slice(4)+' '))return false;
 return true;
}
// Duplicate listings can have distinct ids and start times. Quarantine both
// when the date, players and every set coincide, even in reverse orientation.
function unique(rows){
 const omit=new Set(),today=new Map();
 let day='';
 for(const r of rows){
  if(r.date!==day){day=r.date;today.clear()}
  if(!r.periods.length)continue;
  const flip=r.ak>r.bk;
  const k=JSON.stringify([r.provider,flip?r.bk:r.ak,flip?r.ak:r.bk,
   flip?r.periods.map(([u,v])=>[v,u]):r.periods]);
  if(today.has(k)){omit.add(r);omit.add(today.get(k))}
  else today.set(k,r);
 }
 return omit.size?rows.filter(r=>!omit.has(r)):rows;
}
function merge(rows,doc){
 if(!doc)return rows.map(r=>({...r,level:liveLevel(r)}));
 if(doc.schema!==1||doc.sport!=='tennis'||doc.provider!==provider||
    !Array.isArray(doc.events)||!Array.isArray(doc.people)||!Array.isArray(doc.matches)||
    !doc.matches.length||doc.matches.length>200000||doc.events.length>50000||doc.people.length>100000||
    !doc.events.every(edition)||!doc.people.every(person))throw Error('ข้อมูลรายการเทนนิสไม่ตรงกับคลัง');
 const current=new Map(),seen=new Set(),bad=new Set(),out=[];
 let first='';
 for(const r of rows){
  if(r.provider===provider){
   current.set(r.id,r);
   if(!first||r.date<first)first=r.date;
  }
 }
 // A repeated match id is ambiguous even when one copy has a broken score.
 for(const card of doc.matches){
  if(!Array.isArray(card))continue;
  if(seen.has(card[0]))bad.add(card[0]);
  seen.add(card[0]);
 }
 const updates=new Map();
 for(const card of doc.matches){
  if(!Array.isArray(card)||card.length!==10)continue;
  const [id,date,time,ai,bi,ei,stage,x,y,periods]=card;
  if(!text(id)||!/^te-\d+$/.test(id)||bad.has(id)||!C.validDay(date)||!text(time)||
     time&&!/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(time)||!text(stage)||stage&&!round.test(stage)||
     !Number.isInteger(ai)||!Number.isInteger(bi)||!Number.isInteger(ei)||
     !doc.people[ai]||!doc.people[bi]||!doc.events[ei]||!result(periods,x,y))continue;
  const [ak,a]=doc.people[ai],[bk,b]=doc.people[bi];
  const [league,country,season,gender,discipline,level,surface]=doc.events[ei];
  if(ak===bk||a.toLowerCase()===b.toLowerCase()||discipline==='singles'&&
      (!ak.startsWith('player/')||!bk.startsWith('player/')))continue;
  const r=current.get(id);
  if(r){
   if(r.date!==date||r.time!==time||r.ak!==ak||r.bk!==bk||r.discipline!==discipline||r.gender!==gender||
      r.score[0]!==x||r.score[1]!==y||r.periods.length!==periods.length||
      !periods.every(([u,v],i)=>u===r.periods[i][0]&&v===r.periods[i][1]))continue;
   const native=/^(?:ITF M|ATP Challenger)/.test(level);
   if(!native&&league!==r.league)continue;
   const changed={...r,level,round:stage};
   if(native)Object.assign(changed,{league,country,season,surface});
   else if(!r.surface&&surface)changed.surface=surface;
   if(native)changed.group=JSON.stringify([country,league,gender,discipline]);
   updates.set(id,changed);
  }else if(level&&discipline==='singles'&&date<first){
   // Refreshes may overlap. Within the current archive only the main
   // importer can add or remove a match, never a stale auxiliary snapshot.
   const group=JSON.stringify([country,league,gender,discipline]);
   out.push({id,date,time,provider,league,country,season,gender,discipline,level,surface,
    round:stage,kind:'tournament',home:'unknown',ak,bk,a,b,score:[x,y],periods,quotes:[],group,
    start:time?new Date(date+'T'+time+':00+07:00').toISOString():''});
  }
 }
 for(const r of rows)out.push(r.provider===provider&&updates.has(r.id)?updates.get(r.id):{...r,level:liveLevel(r)});
 return unique(out.sort((a,b)=>b.date.localeCompare(a.date)||b.time.localeCompare(a.time)||a.id.localeCompare(b.id)));
}
const api=Object.freeze({merge});
if(node)module.exports=api;
else root.ResearchTennisMeta=api;
})(globalThis);
