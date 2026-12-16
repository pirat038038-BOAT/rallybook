// Audit the retained date shard with the same unpacker and resolver as Daily.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const {execFileSync}=require('node:child_process');
const {gunzipSync}=require('node:zlib');
const {createHash}=require('node:crypto');

const root=path.resolve(__dirname,'..');
const read=filename=>fs.readFileSync(path.join(root,filename));
function load(readCode){
 const context=vm.createContext({
  window:{addEventListener(){}},document:{getElementById(){return null}},location:{search:''},
  setInterval(){},Intl,Date,URLSearchParams
 });
 vm.runInContext(String(readCode('dist/career-high-resolver.js')),context);
 const source=String(readCode('dist/daily.js')),end=source.indexOf("window.addEventListener('rallybook:view'");
 assert(end>0,'Daily audit entry point missing');
 vm.runInContext(source.slice(0,end)+`window.auditDaily={unpack,dailyCareerHighCoverage,buildCareerHighWtaIndex,dailyCareerHigh,careerHighURL,careerHighMembers:typeof careerHighMembers==='function'?careerHighMembers:p=>p?.members||[]};})();`,context);
 return context.window.auditDaily;
}
function audit(api,doc,data,day){
 assert.equal(doc.date,day);
 assert(Array.isArray(doc.matches)&&doc.players&&doc.events);
 const ids=doc.matches.map(tuple=>tuple[0]);
 assert(ids.every(id=>typeof id==='string'&&id)&&new Set(ids).size===ids.length,'Duplicate or invalid fixture ID');
 const rows=doc.matches.map(tuple=>api.unpack(tuple,day,doc));
 const index=api.buildCareerHighWtaIndex(data);
 const report=api.dailyCareerHighCoverage(rows,data,index);
 const available=r=>r.confirmed+r.archiveOnly+r.review;
 const expected=rows.reduce((n,row)=>n+(row.discipline==='doubles'?4:2),0);
 assert.equal(report.total.matches,ids.length);
 assert.equal(report.total.slots,expected);
 assert.equal(available(report.total)+report.total.missing+report.total.unlinked,expected);
 const distinct=new Set();
 const sides={A:{slots:0,confirmed:0,archiveOnly:0,review:0,missing:0,unlinked:0},
  B:{slots:0,confirmed:0,archiveOnly:0,review:0,missing:0,unlinked:0}};
 for(const row of rows){
  for(const label of ['A','B']){
   const side=row[label.toLowerCase()],members=row.discipline==='doubles'?api.careerHighMembers(side).slice(0,2):[side];
   while(row.discipline==='doubles'&&members.length<2)members.push(null);
   for(const member of members){
    sides[label].slots++;
    const url=[member?.explorerUrl,member?.url,member?.profileUrl].map(api.careerHighURL).find(Boolean);
    if(!url||!['singles','doubles'].includes(row.discipline)){sides[label].unlinked++;continue}
    distinct.add(url);
    const rank=api.dailyCareerHigh({...member,gender:member.gender||row.event?.gender},row.discipline,data,index);
    sides[label][rank?.needsReview?'review':rank?.confirmed?'confirmed':rank?'archiveOnly':'missing']++;
   }
  }
 }
 report.linkedDistinctPlayers=distinct.size;
 report.bySide??=sides;
 if(report.bySide){
  assert.equal(report.bySide.A.slots+report.bySide.B.slots,expected);
  assert.equal(available(report.bySide.A)+available(report.bySide.B),available(report.total));
 }
 return report;
}
function main(){
 const day=process.argv[2];
 const date=new Date(day+'T00:00:00Z');
 assert(/^\d{4}-\d\d-\d\d$/.test(day)&&Number.isFinite(+date)&&date.toISOString().slice(0,10)===day,
  'Usage: node scripts/audit-daily-career-high-fixtures.cjs YYYY-MM-DD [baseline-commit]');
 const compressed=read('dist/daily/dates/'+day+'.json.gz'),doc=JSON.parse(gunzipSync(compressed));
 const data=JSON.parse(read('dist/career-high.json'));
 const output={day,asOf:doc.updatedAt,careerHighCheckedAt:data.combinedCoverage?.checkedAt,
  scope:'retained date shard, participant slots, excludes supplemental fixtures',
  fixtureSha256:createHash('sha256').update(compressed).digest('hex'),
  ...audit(load(read),doc,data,day)};
 if(process.argv[3]){
  const ref=execFileSync('git',['rev-parse','--verify','--end-of-options',process.argv[3]+'^{commit}'],
   {cwd:root,encoding:'utf8'}).trim();
  const prior=filename=>execFileSync('git',['show',ref+':'+filename],{cwd:root,maxBuffer:24*1024*1024});
  output.baseline={ref,...audit(load(prior),doc,JSON.parse(prior('dist/career-high.json')),day)};
 }
 console.log(JSON.stringify(output));
}
if(require.main===module)main();
module.exports={load,audit};
