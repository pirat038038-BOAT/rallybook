/* RC18: explicit ESPN event route evidence, isolated research projection. */
(function(root){
'use strict';
const routes={'basketball':{'nba':'men','wnba':'women','mens-college-basketball':'men','womens-college-basketball':'women'},'volleyball':{'mens-college-volleyball':'men','womens-college-volleyball':'women'}};
const sports=['basketball','volleyball'],key=r=>JSON.stringify([r.provider,r.id]);
const stamp=v=>typeof v==='string'&&/(Z|[+-]\d{2}:\d{2})$/.test(v)&&Number.isFinite(Date.parse(v))?Date.parse(v):null;
const numberId=v=>/^[1-9]\d*$/.test(String(v))&&(typeof v==='string'||Number.isSafeInteger(v));
function proof(r,sport){
 if(!Object.hasOwn(routes,sport)||r?.provider!=='ESPN')return {status:'unsupported_provider'};
 const m=new RegExp('^espn-'+sport+'-([1-9]\\d*)$').exec(r.id||'');
 if(!m||!numberId(r.aId)||!numberId(r.bId)||String(r.aId)===String(r.bId)||stamp(r.start)===null||stamp(r.checkedAt)===null)return {status:'invalid_identity'};
 if(r.sourceConflicts||r.periodScoreConflict||r.status!=='completed')return {status:'not_confirmed'};
 if(![null,undefined,'','unknown'].includes(r.gender))return {status:'nonblank_gender'};
 const route=/^https:\/\/www\.espn\.com\/([a-z-]+)\/(?:game|match)\/_\/gameId\/([1-9]\d*)(?:\/[a-zA-Z0-9._%-]+)?\/?$/.exec(r.source||'');
 if(!route||route[2]!==m[1]||!Object.hasOwn(routes[sport],route[1]))return {status:'no_exact_event_route'};
 const feed=sport+'/'+route[1],gender=routes[sport][route[1]];
 // A canonical event route alone is not enough: require matching retained source league key.
 const tables=Array.isArray(r.tableKeys)?r.tableKeys:[],keys=tables.filter(k=>typeof k==='string'&&k.startsWith('ESPN|'+sport+'/'));
 if(!keys.some(k=>new RegExp('^ESPN\\|'+feed+'\\|(?:19|20)\\d{2}$').test(k)))return {status:'no_matching_feed_key'};
 if(keys.some(k=>{const parts=k.split('|'),f=parts[1]?.split('/')[1];return Object.hasOwn(routes[sport],f)&&routes[sport][f]!==gender}))return {status:'conflicting_feed_key'};
 return {status:'candidate',gender,feed,basis:'exact_ESPN_event_route_and_retained_feed_key'};
}
function audit(doc,sport,P){
 if(!sports.includes(sport)||doc?.sport!==sport||!Array.isArray(doc.matches)||doc.matches.length>100000)throw Error('Invalid archive');
 const baseline=P.fromSports(doc,sport),counts=new Map(),reasons={},candidates=[],replacements=new Map();
 for(const r of doc.matches)counts.set(key(r),(counts.get(key(r))||0)+1);
 for(const r of doc.matches){
  if(['men','women','mixed'].includes(r.gender))continue;
  let v=counts.get(key(r))===1?proof(r,sport):{status:'duplicate_identity'};
  reasons[v.status]=(reasons[v.status]||0)+1;
  if(v.status!=='candidate')continue;
  replacements.set(key(r),{...r,gender:v.gender});
  candidates.push({id:r.id,provider:r.provider,date:r.date,gender:v.gender,feed:v.feed,basis:v.basis});
 }
 const after=P.fromSports({...doc,matches:doc.matches.map(r=>replacements.get(key(r))||r)},sport),before=new Set(baseline.rows.map(key)),next=new Set(after.rows.map(key));
 if([...before].some(k=>!next.has(k)))throw Error('Baseline lost');
 const additional=after.rows.filter(r=>!before.has(key(r))),added=new Set(additional.map(key));
 return {sport,raw:doc.matches.length,baselineAccepted:baseline.rows.length,previewAccepted:after.rows.length,eligibleAdditional:additional.length,candidateCount:candidates.length,reasons,examples:candidates.map(r=>({...r,eligible:added.has(key(r))})).sort((a,b)=>Number(b.eligible)-Number(a.eligible)||b.date.localeCompare(a.date)||a.id.localeCompare(b.id)).slice(0,30)};
}
function build(io,P,today){const rows=[],errors=[];for(const sport of sports)try{rows.push(audit(io.gz('sports-detail/'+sport+'/history.json.gz'),sport,P))}catch{errors.push(sport+':route_audit')}return {schema:'rallybook.research.route.v1',today,mode:'isolated_preview',rows,errors}}
const api={proof,audit,build};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchRoute=api;
})(typeof globalThis!=='undefined'?globalThis:this);
