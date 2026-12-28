// Offline quality checks exercise the Daily renderer's own profile and receipt model.
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../dist/daily.js'),'utf8').replace(
 "window.addEventListener('rallybook:view'",
 "window.quality={dailySupplementRequests,dailySupplementRows,loadSupplementEnrichment,bindTennisWinnerPrices,bindDailyProfiles,supplementalPlayerHTML,liveDailyFieldCoverage,liveDailyFieldCoverageHTML,liveTennisDailySummary,profileLinkSummary,setProfiles:dir=>index={tennisProfiles:dir}};window.addEventListener('rallybook:view'");
const context={window:{addEventListener(){}},document:{getElementById(){return {value:'history'}},createElement(){return {dataset:{}}}},
 location:{search:''},URL,URLSearchParams,Intl,Date,setInterval(){}};
vm.runInNewContext(source,context);
const api=context.window.quality;
const date='2025-01-09',checkedAt='2025-01-09T06:00:00Z',now=Date.parse(checkedAt);
const one={date,time:'12:00',start:'2025-01-09T05:00:00Z',id:'lta-tennis-1',event:{title:'Test',gender:'women',level:'ITF W35'},
 a:{name:'Player Alpha',providerRank:{rank:21,checkedAt}},b:{name:'Player Beta'},status:'completed',finalResult:{winnerSide:1,line:'6–4 6–2'},
 verification:{checkedAt},discipline:'singles',supplemental:true,provider:'LiveTennisAPI',net:{prices:[1.2,3],checkedAt}};
const issue={...one,id:'lta-tennis-2',sourceCheck:{result:'conflict'},status:'unconfirmed',net:{prices:[1.4,null],checkedAt},
 time:'13:00',a:{name:'Player Gamma',providerRank:{rank:0,checkedAt}},verification:{checkedAt:'2025-01-09T07:00:00Z'}};
const saved={...one,id:'te-4',supplemental:false,provider:undefined,net:null,score:'6-4 6-2',winner:1,ranks:[11,null],
 prices:[1.35,null],verification:{checkedAt:'2025-01-09T06:30:00'}};
const tie={...one,id:'lta-tennis-3',teamTie:true,status:'scheduled',net:null,discipline:''};
const report=api.liveDailyFieldCoverage([one,issue,tie,saved,{...one,provider:'MoviOdds'}],now);
const field=(x,key)=>x.rows.find(r=>r.label===key);
assert.equal(report.fixtures,4);
assert.equal(report.excluded,1);
assert.equal(report.conflicts,1);
assert.equal(field(report,'อันดับ A').shown,2);
assert.equal(field(report,'อันดับ A').eligible,3);
assert.equal(field(report,'ราคา A').percent,50);
assert.equal(field(report,'ราคา B').percent,25);
assert.equal(field(report,'วันและเวลาไทย').shown,3);
assert.equal(field(report,'ผลจบพร้อมสกอร์').shown,2);
assert.equal(field(report,'สกอร์รายเซต').eligible,3);
assert.equal(field(report,'สถานะ').shown,3);
assert.equal(field(api.liveDailyFieldCoverage([{...saved,score:'N/A'}],now),'สกอร์รายเซต').shown,0);
assert.equal(field(api.liveDailyFieldCoverage([{...one,start:'2025-01-09T05:00:00'}],now),'วันและเวลาไทย').shown,0);
assert.equal(field(api.liveDailyFieldCoverage([{...one,time:'00:30',start:'2025-01-08T17:30:00Z'}],now),'วันและเวลาไทย').shown,1);
assert.equal(field(api.liveDailyFieldCoverage([tie],now),'สกอร์รายเซต').percent,null);
assert.equal(report.sources.find(s=>s.name==='คลัง Rallybook').checkedAt,'');
assert.equal(report.sources.find(s=>s.name==='LiveTennisAPI').checkedAt,checkedAt);
assert.match(api.liveDailyFieldCoverageHTML([one,tie]),/50\.00%/);
assert.doesNotMatch(api.liveDailyFieldCoverageHTML([tie]),/NaN|Infinity/);
const earlier={...one,verification:{checkedAt:'2025-01-09T05:30:00Z'},net:{checkedAt:'invalid'}};
assert.match(api.liveTennisDailySummary([issue,earlier,one],now),/data-checked-at="2025-01-09T06:00:00Z"/);
assert.match(api.liveTennisDailySummary([earlier],now),/ยังไม่ยืนยันเวลา/);

// Rank A and the profile counter must reflect both members of a pair.
// Loading a second profile doesn't make an old ranking current.
const pair={...one,id:'lta-tennis-5',discipline:'doubles',a:{name:'Player Alpha / Player Beta'},b:{name:'Player Gamma / Player Delta'}};
const dir={byName:{'alpha player':'alpha','beta player':'beta'},byId:{alpha:'women'},
 cards:{alpha:{ranks:{doubles:{rank:21,date,source:'WTA'}}},beta:{ranks:{doubles:{rank:31,date:'2024-12-01',source:'WTA'}}}}};
api.setProfiles(dir);
const count=label=>field(api.liveDailyFieldCoverage([pair],now),label).shown;
assert.equal(count('เปิดโปรไฟล์ A'),0);
assert.equal(count('อันดับ A'),0);
dir.byId.beta='women';
assert.equal(count('เปิดโปรไฟล์ A'),1);
assert.equal(count('อันดับ A'),0);
dir.cards.beta.ranks.doubles.date=date;
assert.equal(count('อันดับ A'),1);

let summary;
const local={hasAttribute:()=>true,href:'https://example.org/player.html?source=rb%3Aalpha'};
const outside=slug=>({hasAttribute:()=>false,querySelector:()=>slug?{href:'https://tennisexplorer.net/player/'+slug+'/'}:null});
const root={querySelectorAll:()=>[[local,outside('gamma'),outside('delta'),outside(null)],[outside('gamma'),local],[local]].map(row=>({querySelectorAll:()=>row})),
 querySelector:()=>({before:p=>summary=p})};
api.profileLinkSummary(root,[pair,one,tie]);
assert.deepEqual(summary.dataset,{total:6,linked:2,external:3,pending:1,distinctInternal:1,distinctExternal:2,distinctConfirmed:3});
assert.match(summary.textContent,/83\.33%/);
console.log('PASS Daily profile identity counts, filtered coverage, both partners, conflicting results and latest valid receipts');
const bothRanked={...one,b:{name:'Player Beta',providerRank:{rank:25,checkedAt}}};
const measured=[...Array.from({length:9},(_,i)=>({...bothRanked,id:'lta-tennis-'+(10+i)})),one,tie,{...one,provider:'MoviOdds'}];
const together=field(api.liveDailyFieldCoverage(measured,now),'อันดับครบทั้ง A และ B');
assert.equal(together.eligible,10);
assert.equal(together.shown,9);
assert.match(api.liveDailyFieldCoverageHTML(measured),/อันดับครบทั้ง A และ B 9\/10 .*ขาดอีก 1 แมตช์/);
assert.doesNotMatch(api.liveDailyFieldCoverageHTML([tie]),/data-rank-progress/);
console.log('PASS both-side ranking denominator and strict >90% gap');

if(process.argv[2]==='--retained'){
 // Replay the same bindings and HTML as Daily, with no network or production writes.
 const folder=path.resolve(process.argv[3]);
 function read(relative){
  const file=path.resolve(folder,relative);
  assert.ok(file.startsWith(folder+path.sep));
  if(!fs.existsSync(file))return null;
  const data=fs.readFileSync(file);
  return JSON.parse(file.endsWith('.gz')?require('node:zlib').gunzipSync(data):data);
 }
 Object.assign(context,{setTimeout,clearTimeout,TextDecoder,fetch:async file=>{
  const data=read(file);
  return {ok:!!data,status:data?200:404,json:async()=>data,
   arrayBuffer:async()=>new TextEncoder().encode(JSON.stringify(data)).buffer};
 }});
 context.window.RallybookHubCore={get:read};
 const dir=read('profiles.json');
 api.setProfiles(dir);
 async function measure(day){
  const overlays=await api.dailySupplementRequests(day);
  const inputs=api.dailySupplementRows(overlays,day);
  const rows=api.bindTennisWinnerPrices(await api.loadSupplementEnrichment(inputs,day));
  const coverage=api.liveDailyFieldCoverage(rows);
  const slots={members:0,internal:0,external:0,reviewed:0};
  const ids=new Set();
  for(const row of rows){
   assert.equal(row.date,day);
   assert.ok(!ids.has(row.id),'Repeated Daily identity');
   ids.add(row.id);
   if(row.teamTie)continue;
   const bound=api.bindDailyProfiles(row);
   for(const side of ['a','b']){
    const html=api.supplementalPlayerHTML(bound[side],day,bound.event.gender,bound.discipline);
    slots.members+=(html.match(/data-tennis-member/g)||[]).length;
    slots.internal+=(html.match(/data-daily-profile/g)||[]).length;
    slots.external+=(html.match(/data-explorer-profile/g)||[]).length;
    slots.reviewed+=(html.match(/data-binding="reviewed"/g)||[]).length;
   }
  }
  slots.pending=slots.members-slots.internal-slots.external;
  assert.ok(slots.pending>=0);
  const fields=Object.fromEntries(coverage.rows.map(r=>{
   assert.ok(r.shown>=0&&r.shown<=r.eligible);
   return [r.label,r.shown+'/'+r.eligible];
  }));
  console.log('Tennis Daily retained supplements',JSON.stringify({day,fixtures:coverage.fixtures,
   listings:coverage.excluded,slots,fields}));
 }
 (async()=>{for(const day of process.argv.slice(4))await measure(day)})()
  .catch(error=>{console.error(error);process.exitCode=1});
}
