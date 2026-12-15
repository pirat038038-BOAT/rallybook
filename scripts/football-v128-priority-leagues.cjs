'use strict';
// Football V12.8: review queue for high-demand competition scopes.
// This is a standings-gap audit, not the historical A/B/C league inventory.
function build(doc){
 const c=doc?.latestCheck;
 if(!c||!Array.isArray(c.bySourceLeague)||!Number.isFinite(Date.parse(c.checkedAt)))throw Error('Missing retained league evidence');
 const scopes=new Set(),groups=[];
 for(const g of c.bySourceLeague){
  const keys=['provider','country','competition','gender'];
  if(!g||!keys.every(k=>typeof g[k]==='string'&&g[k].trim()))throw Error('Invalid scope');
  const key=JSON.stringify(keys.map(k=>g[k]));
  if(scopes.has(key))throw Error('Duplicate scope');scopes.add(key);
  const n=g.activeFixtures,m=g.missingFields,e=g.eligibleFixtures,em=g.eligibleMissingFields;
  if(![n,m,e,em,g.fixturesWithGaps].every(v=>Number.isSafeInteger(v)&&v>=0)||e>n||g.fixturesWithGaps>n||m>10*n||em>10*e||em>m||m-em>10*(n-e))throw Error('Invalid standings counts: '+key);
  const reasons=g.excludedGapReasons||{};
  if(!Object.values(reasons).every(v=>Number.isSafeInteger(v)&&v>=0))throw Error('Invalid exclusion counts');
  const missingTo90=Math.max(0,Math.ceil(n*10*.9)-(10*n-m));
  // Labels only flag review; they do not assign competition type or gender.
  const review=/\b(?:cup|copa|beker|pokal|coupe|taca|coppa)\b/i.test(g.competition)?'verify_cup_stage_and_table_applicability':
   /\b(?:short football|futsal|beach soccer|virtual|[2-9]\s*[x×]\s*[2-9])\b/i.test(g.competition)?'verify_format_and_separate_scope':
   em>0?'review_existing_authorized_fallback':
   reasons.noSupportedLeagueContext?'verify_native_league_season_and_team_ids':
   reasons.genderOutsideScope?'find_gender_specific_approved_source':
   'review_exclusion_and_source_binding';
  groups.push({provider:g.provider,country:g.country,competition:g.competition,gender:g.gender,activeFixtures:n,
   missingFields:m,eligibleMissingFields:em,excludedMissingFields:m-em,fieldCoveragePct:n?Math.round((10*n-m)*10000/(10*n))/100:null,
   missingTo90,review,urgency:missingTo90>=70?'A-gap':missingTo90>=20?'B-gap':'C-gap',excludedGapReasons:reasons});
 }
 if(Number.isSafeInteger(c.activeFixtures)&&groups.reduce((s,g)=>s+g.activeFixtures,0)!==c.activeFixtures)throw Error('Active fixture total mismatch');
 if(Number.isSafeInteger(c.ineligibleMissingFields)&&groups.reduce((s,g)=>s+g.excludedMissingFields,0)!==c.ineligibleMissingFields)throw Error('Excluded field total mismatch');
 groups.sort((a,b)=>b.missingTo90-a.missingTo90||b.activeFixtures-a.activeFixtures||a.competition.localeCompare(b.competition));
 const queue=groups.filter(g=>g.missingTo90>0);
 const countBy=key=>queue.reduce((o,g)=>(o[g[key]]=(o[g[key]]||0)+1,o),Object.create(null));
 return {checkedAt:c.checkedAt,scope:'Retained active fixtures in existing recovery report',observedScopes:groups.length,
  activeFixtures:groups.reduce((s,g)=>s+g.activeFixtures,0),missingFields:groups.reduce((s,g)=>s+g.missingFields,0),
  excludedMissingFields:groups.reduce((s,g)=>s+g.excludedMissingFields,0),
  reviewScopes:queue.length,urgencyCounts:countBy('urgency'),reviewCounts:countBy('review'),
  priorityA:queue.filter(g=>g.urgency==='A-gap'),queue,networkRequests:0,canonicalWrites:0,
  policy:'A-gap >=70 fields to 90%, B-gap >=20, else C-gap. Ten standings cells per active fixture; exclusions may be inapplicable. Do not auto-join names, expand provider permissions, or infer rankings.'};
}
module.exports={build};
if(require.main===module){
 const fs=require('node:fs'),path=require('node:path');
 const file=process.argv[2]||path.join(__dirname,'../data/football-data-recovery-health.json');
 console.log(JSON.stringify(build(JSON.parse(fs.readFileSync(file,'utf8'))),null,2));
}
