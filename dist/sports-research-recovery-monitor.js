/* RC32: observe retained recovery provenance in derived archives.
 * A consistent tag is NOT independent verification of the original donor.
 * Counts are snapshot stocks, not recovered-match flows or CI rebuild gains.
 */
(function(root){
'use strict';
const schema='rallybook.research.recovery-monitor.v1',sports=['football','basketball','volleyball','badminton'],DAY=86400000;
const bases={football:'verified_aiscore_rfef_league_id',basketball:'exact_scores24_basketball_category',volleyball:'exact_same_day_volleyball_standings_gender',badminton:'exact_retained_badminton_category'};
const count=v=>Number.isSafeInteger(v)&&v>=0,stamp=v=>typeof v==='string'&&/(Z|[+-]\d{2}:\d{2})$/.test(v)&&Number.isFinite(Date.parse(v))?Date.parse(v):null;
const iso=t=>new Date(t).toISOString().slice(0,10),day=t=>iso(t+7*3600000),key=r=>JSON.stringify([String(r?.provider??'').trim(),String(r?.id??'').trim()]);
const fields=['raw','accepted','tagged','consistent','inconsistent','acceptedTagged','rejectedTagged','acceptedInconsistent'];
function badCategory(n){
 if(typeof n!=='string')return null;
 const c=/(?:^|[,(: /-]\s*)(MS|WS|MD|WD|XD)\)?$/i.exec(n.trim());
 if(c)return {MS:['men','singles'],WS:['women','singles'],MD:['men','doubles'],WD:['women','doubles'],XD:['mixed','doubles']}[c[1].toUpperCase()];
 const m=/(?:^|[,(: /-]\s*)(men(?:['’]s)?|women(?:['’]s)?|mixed)\s+(singles|doubles)\)?$/i.exec(n.trim());
 return m?[m[1].toLowerCase().replace(/['’]s$/,''),m[2].toLowerCase()]:null;
}
function consistent(r,p,sport,field){
 if(!p||p.basis!==bases[sport]||p.sourceMatchId!==r.id||p.provider!==r.provider||stamp(p.checkedAt)===null)return false;
 if(field!=='gender'&&sport!=='badminton')return false;
 if(sport==='football'){
  const names={'2ezk96id84t2kn5':'Spanish Tercera División RFEF','8vmqy9i60uek9r3':'Spanish Segunda División RFEF'};
  return r.provider==='AiScore'&&r.gender==='men'&&Object.hasOwn(names,p.leagueId)&&p.category===names[p.leagueId]&&r.competition===p.category&&p.tableKey==='AiScore|football|'+p.leagueId&&p.source===r.source&&/^https:\/\/www\.aiscore\.com\/(?:en\/)?match-[A-Za-z0-9._%-]+\/[A-Za-z0-9_-]+\/?$/.test(p.source);
 }
 if(r.provider!=='Scores24')return false;
 if(sport==='basketball')return typeof p.category==='string'&&Object.hasOwn({nba:1,wnba:1},p.category.trim().toLowerCase())&&r.gender===(p.category.trim().toLowerCase()==='nba'?'men':'women')&&typeof r.competition==='string'&&r.competition.trim().toLowerCase()===p.category.trim().toLowerCase()&&p.source===r.source&&/^https:\/\/scores24\.live\/en\/basketball\/m-[A-Za-z0-9._%-]+\/?$/.test(p.source)&&/^Scores24\|basketball\|[A-Za-z0-9_-]+$/.test(p.tableKey);
 if(sport==='volleyball')return ['men','women'].includes(r.gender)&&p.gender===r.gender&&typeof p.leagueSlug==='string'&&/^[A-Za-z0-9_-]+$/.test(p.leagueSlug)&&p.source==='https://scores24.live/en/volleyball/l-'+p.leagueSlug+'/standings'&&Array.isArray(p.teamIds)&&p.teamIds.length===2&&p.teamIds[0]===r.aId&&p.teamIds[1]===r.bId&&typeof p.season==='string'&&!!p.season.trim()&&day(stamp(p.checkedAt))===r.date;
 const c=badCategory(p.category);
 return !!c&&!(c[0]==='mixed'&&c[1]==='singles')&&c[0]===r.gender&&c[1]===r.discipline&&p.source===r.source&&/^https:\/\/scores24\.live\/en\/badminton\/m-[A-Za-z0-9._%-]+\/?$/.test(p.source)&&typeof p.leagueSlug==='string'&&/^[A-Za-z0-9_-]+$/.test(p.leagueSlug);
}
function audit(doc,sport,P){
 if(!sports.includes(sport)||doc?.sport!==sport||!Array.isArray(doc.matches)||doc.matches.length>100000||stamp(doc.generatedAt)===null)throw Error('Invalid recovery archive');
 const sample=P.fromSports(doc,sport),accepted=new Set(sample.rows.map(key)),r={sport,archiveAt:doc.generatedAt,...Object.fromEntries(fields.map(k=>[k,0]))};
 r.raw=doc.matches.length;r.accepted=sample.rows.length;
 for(const row of doc.matches){
  const e=row?.fieldEvidence;
  // Count a record once even when both gender and discipline are tagged.
  const tags=['gender','discipline'].filter(f=>Object.values(bases).includes(e?.[f]?.basis));
  if(!tags.length)continue;
  const good=tags.every(f=>consistent(row,e[f],sport,f)),ok=accepted.has(key(row));
  r.tagged++;r[good?'consistent':'inconsistent']++;r[ok?'acceptedTagged':'rejectedTagged']++;if(ok&&!good)r.acceptedInconsistent++;
 }
 return r;
}
function validate(h){
 if(h?.schema!==schema||!Array.isArray(h.daily)||h.daily.length>30)throw Error('Invalid recovery monitor');
 let prior='';for(const p of h.daily){
  const t=stamp(p.at);if(t===null||p.day!==day(t)||p.day<=prior||!Array.isArray(p.rows)||p.rows.length!==4)throw Error('Invalid monitor date');prior=p.day;
  p.rows.forEach((r,i)=>{
   if(r?.sport!==sports[i])throw Error('Invalid monitor sport');
   if(r.archiveAt===null){if(!fields.every(k=>r[k]===null))throw Error('Unavailable archive counts');return}
   if(stamp(r.archiveAt)===null||!fields.every(k=>count(r[k]))||r.raw>100000||r.accepted>r.raw||r.tagged>r.raw||r.consistent+r.inconsistent!==r.tagged||r.acceptedTagged+r.rejectedTagged!==r.tagged||r.acceptedTagged>r.accepted||r.rejectedTagged>r.raw-r.accepted||r.acceptedInconsistent>Math.min(r.inconsistent,r.acceptedTagged))throw Error('Invalid monitor counts');
  });
 }
 return h;
}
function build(io,P,at,old=null){
 const t=stamp(at);if(t===null)throw Error('Invalid monitor clock');if(old)validate(old);
 if(old?.daily.length&&stamp(old.daily.at(-1).at)>t)throw Error('Out-of-order recovery observation');
 const errors=[],rows=sports.map(sport=>{try{return audit(io.gz('sports-detail/'+sport+'/history.json.gz'),sport,P)}catch{errors.push(sport+':recovery_monitor_unavailable');return {sport,archiveAt:null,...Object.fromEntries(fields.map(k=>[k,null]))}}});
 const p={day:day(t),at,rows},cutoff=iso(Date.parse(p.day)-29*DAY);
 const daily=[...(old?.daily||[]).filter(v=>v.day!==p.day&&v.day>=cutoff),p].sort((a,b)=>a.day.localeCompare(b.day)).slice(-30);
 return validate({schema,daily,errors});
}
function rows(h,sport){
 validate(h);if(sport&&!sports.includes(sport))throw Error('Invalid sport');
 return h.daily.flatMap(p=>p.rows.filter(r=>!sport||r.sport===sport).map(r=>({day:p.day,at:p.at,...r,acceptedConsistent:r.acceptedTagged===null?null:r.acceptedTagged-r.acceptedInconsistent,tagCoveragePct:r.accepted>0?100*r.acceptedTagged/r.accepted:null,status:r.archiveAt===null?'unavailable':r.inconsistent?'review_inconsistent_tags':r.tagged?'tagged_observed':'no_known_recovery_tags'})));
}
const api={audit,build,validate,rows};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchRecoveryMonitor=api;
})(typeof globalThis!=='undefined'?globalThis:this);
