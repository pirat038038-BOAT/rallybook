// Offline regression for the actual inline League Center functions.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),zlib=require('node:zlib');
const html=fs.readFileSync('dist/volleyball-league-center.html','utf8');
const js=html.slice(html.lastIndexOf('<script>')+8,html.lastIndexOf('</script>'));
new vm.Script(js);
const snapshot=JSON.parse(html.match(/<script type="application\/json" id="snapshot">([\s\S]*?)<\/script>/)[1]);
assert.equal(snapshot.targets.length,250);
assert.equal(snapshot.targets.filter(t=>t.priority==='A').length,33);
function section(a,b){const start=js.indexOf(a),end=js.indexOf(b,start+1);assert(start>=0&&end>start,a);return js.slice(start,end)}
const c=vm.createContext({window:{},URL,Date});
vm.runInContext(fs.readFileSync('dist/sports-country-codes.js','utf8'),c);
const code=[
 section('function dateNumber(','function updateSeasonOptions('),
 section('const norm=','function sameScope('),
 section('function textValue(','// V6.76:'),
 section('function validLocalId(','function teamInventory('),
 section('function kickoffMinute(','function timelineGroups('),
 section('function auditPresent(','function auditInventory('),
 section('const mappingHints=','let mappingPage=')
].join('\n');
vm.runInContext(code,c);
const now=Date.parse('2026-12-16T15:00:00Z');
const a={id:'scores24-volleyball-1',provider:'Scores24',country:'Germany',countryBasis:'league',competition:'1st Bundesliga',gender:'men',discipline:'teams',a:'A',b:'B',aId:'1',bId:'2',date:'2026-12-16',time:'19:00',start:'2026-12-16T12:00:00Z',checkedAt:'2026-12-16T10:00:00Z',source:'https://scores24.live/en/volleyball/m-test',season:'2026/27'};
a.sourceContexts=[{provider:'Scores24',providerMatchId:'1',leagueSlug:'germany-1st-bundesliga',tableKey:'Scores24|volleyball|germany-1st-bundesliga',leagueName:a.competition,source:a.source,sourceTeamIds:['1','2'],teamIds:['1','2']}];
const targets=[{key:'VB_GER_M_01',country:'Germany',league:'Bundesliga',gender:'M',priority:'A'},{key:'other',country:'Italy',league:'SuperLega',gender:'M',priority:'A'}];
assert.equal(c.nativeLeagueLead(a,now),'germany-1st-bundesliga');
for(const change of [{checkedAt:'2027-01-01T00:00:00Z'},{sourceContexts:[]},{source:'https://fake.test/en/volleyball/m-test'},{aId:'2'},{countryBasis:'team'},{time:'20:00'},{sourceConflicts:['team']},{discipline:'beach'}])assert.equal(c.nativeLeagueLead({...a,...change},now),'');
const b={...a,provider:'Other',id:'2',competition:'Bundesliga',season:'unknown'},d={...a,id:'scores24-volleyball-4',competition:'Other league',sourceContexts:[{...a.sourceContexts[0],providerMatchId:'4',leagueName:'Other league'}]};
const run=rows=>c.mappingInventory([{rows}],targets,now);
const m=run([a,b,{...b,id:'3',competition:'Unlisted'}]);
assert.equal(m.groups.length,3);
assert(m.groups.some(g=>g.state==='native_candidate'&&g.basis==='explicit_alias_hint'));
assert(m.groups.some(g=>g.state==='name_candidate'&&g.basis==='exact_name'&&g.missingSeason===1));
assert(m.groups.some(g=>g.state==='unassigned'));
assert(run([a,d]).groups.every(g=>g.state==='native_conflict'));
assert.equal(run([a,a]).duplicates,1);
assert.equal(run([a,{...a,season:'2025'}]).conflicts,1);
assert.equal(run([a,{...a,season:'2025'}]).groups.length,0);
const p=c.priorityReadiness(targets,[{t:targets[0],s:{rows:1,percent:50,additional:2}}],m);
assert.equal(p.length,2);assert.equal(p[0].ids.length,1);assert.equal(p[0].labels[0],'2026/27');assert.equal(p[0].additional,2);assert.equal(p[1].percent,null);
assert(m.groups.every(g=>g.providerSeasonId===null));
// Inspect retained boards without assuming provider availability or a fixed count.
const dir='dist/sports-daily/volleyball',report=[];
if(fs.existsSync(dir)){
 for(const name of fs.readdirSync(dir).filter(n=>/^\d{4}-\d{2}-\d{2}\.json\.gz$/.test(n)).sort().slice(-90)){
  const day=name.slice(0,10),doc=JSON.parse(zlib.gunzipSync(fs.readFileSync(dir+'/'+name),{maxOutputLength:32*1024*1024}));
  if(doc.date!==day||doc.sport!=='volleyball'||!Array.isArray(doc.matches))continue;
  report.push({date:day,rows:doc.matches.filter(m=>m&&m.date===day)});
 }
}
const rows=report.reduce((n,d)=>n+d.rows.length,0);
assert(rows<=50000,'retained test range exceeds web audit limit');
const retained=c.mappingInventory(report,snapshot.targets,Date.now());
const priority=c.priorityReadiness(snapshot.targets,[],retained);
assert.equal(priority.length,33);
assert(retained.groups.every(g=>g.providerSeasonId===null));
console.log('VOLLEYBALL_MAPPING_V680 '+JSON.stringify({days:report.length,rows,groups:retained.groups.length,priorityAWithNameLeads:priority.filter(p=>p.providers.length).length,priorityAWithNativeLeads:priority.filter(p=>p.ids.length).length,priorityAWithSeasonLabels:priority.filter(p=>p.labels.length).length,productionValidated:null}));
