'use strict';
// Independent classification dimensions. Label clues remain provisional; never mutate the archive.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const {footballLeagueDirectory}=require('../dist/football.js');
const {inventory}=require('./football-v11-league-inventory.cjs');
const norm=v=>typeof v==='string'?v.normalize('NFKC').trim().toLowerCase():'';
const G=new Map([['men','men'],['male','men'],['women','women'],['female','women'],['mixed','mixed']]);
const F=new Map([['league','league'],['division','league'],['cup','cup'],['friendly','friendly'],['playoff','playoff'],['playoffs','playoff']]);
const T=new Map([['senior','senior'],['youth','youth'],['reserve','reserve'],['national','national']]);
function evidence(rows,key,allowed){
 const values=new Set(rows.map(r=>allowed.get(norm(r[key]))).filter(Boolean));
 return {values:[...values].sort(),knownRows:rows.filter(r=>allowed.has(norm(r[key]))).length,conflict:values.size>1};
}
function classify(l){
 const n=norm(l.name),rows=(l.matchRows||[]).filter(r=>!r.supplemental&&!r.sourceConflicts?.length);
 const gender=evidence(rows,'gender',G),format=evidence(rows,'competitionType',F),team=evidence(rows,'teamCategory',T);
 const hints={
  gender:/\b(women|female|girls|ladies|femenina|femenino|feminine|vrouwen)\b/u.test(n)?'women':null,
  format:/\b(cup|copa|coupe|pokal|trophy)\b/u.test(n)?'cup':/\b(friendlies|friendly)\b/u.test(n)?'friendly':null,
  team:/\b(u[ -]?\d{2}|under[ -]?\d{2}|youth|junior|academy)\b/u.test(n)?'youth':/\b(reserve[s]?|team b)\b/u.test(n)?'reserve':null,
  sport:/\b(futsal|beach soccer)\b/u.test(n)?'other':null
 };
 const dimensions={gender,format,team};
 const resolved={},reasons=[];
 for(const [k,v] of Object.entries(dimensions)){
  const hint=hints[k];
  if(v.conflict){resolved[k]=null;reasons.push(k+'_source_conflict');continue;}
  if(v.values.length===1&&hint&&v.values[0]!==hint){resolved[k]=null;reasons.push(k+'_label_source_conflict');continue;}
  resolved[k]=v.values[0]||null;
  if(!resolved[k])reasons.push(k+'_source_evidence_missing');
 }
 if(hints.sport)reasons.push('non_association_football_label_review');
 const knownDivision=['senior','women'].includes(l.category)&&Number.isInteger(l.tier)&&l.tier>0;
 const incompatible=(resolved.format&&resolved.format!=='league')||(resolved.team&&resolved.team!=='senior')||hints.format==='cup'||hints.format==='friendly'||Boolean(hints.team)||Boolean(hints.sport)||(l.category==='senior'&&resolved.gender==='women')||(l.category==='women'&&resolved.gender==='men');
 if(knownDivision&&incompatible)reasons.push('existing_division_classification_review');
 return {existingCategory:l.category,existingTier:l.tier,matchRows:rows.length,dimensions,resolved,labelHints:hints,reviewReasons:reasons,status:reasons.length?'review_required':'consistent_source_labels',priorityAEligibleCandidate:Boolean(knownDivision&&!incompatible&&!reasons.length),canonicalClassificationChanged:false};
}
function report(matches,tables){
 const leagues=footballLeagueDirectory(matches,tables),inv=inventory(matches,tables);
 if(leagues.length!==inv.leagues.length)throw Error('Directory mismatch');
 const out=leagues.map((l,i)=>({directoryId:inv.leagues[i].directoryId,country:l.country,league:l.name,...classify(l)}));
 const counts={},reasons={};for(const x of out){counts[x.status]=(counts[x.status]||0)+1;for(const reason of x.reviewReasons)reasons[reason]=(reasons[reason]||0)+1;}
 return {scope:'Independent observed gender, format and team category; name hints are not authoritative. Missing source values remain unknown. No changes to production classification or Priority A.',registered:out.length,statusCounts:counts,reasonCounts:reasons,strictPriorityACandidates:out.filter(x=>x.priorityAEligibleCandidate).length,canonicalWrites:0,leagues:out};
}
function test(){
 const assert=require('node:assert/strict');
 const base={name:'Women Cup',category:'women',tier:null,matchRows:[{gender:'women',competitionType:'cup',teamCategory:'senior'}]};
 const a=classify(base);assert.equal(a.resolved.gender,'women');assert.equal(a.resolved.format,'cup');assert.equal(a.priorityAEligibleCandidate,false);
 const b=classify({...base,matchRows:[{gender:'men'}]});assert.equal(b.resolved.gender,null);assert(b.reviewReasons.includes('gender_label_source_conflict'));
 const c=classify({name:'Example League',category:'senior',tier:1,matchRows:[]});assert.equal(c.resolved.gender,null);assert.equal(c.priorityAEligibleCandidate,false);
 const d=classify({name:'Example League',category:'senior',tier:1,matchRows:[{gender:'men',competitionType:'league',teamCategory:'senior'}]});assert.equal(d.priorityAEligibleCandidate,true);
}
if(require.main===module){
 test();
 const root=path.join(__dirname,'../dist/sports-detail/football'),read=(f,k)=>JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(root,f))))[k];
 const out=report(read('history.json.gz','matches'),read('tables.json.gz','tables'));
 fs.writeFileSync('football-league-classification-review.json',JSON.stringify(out,null,2));
 console.log('Classification review:',out.statusCounts,'strict Priority A:',out.strictPriorityACandidates,'reasons:',out.reasonCounts);
}
module.exports={classify,report};
