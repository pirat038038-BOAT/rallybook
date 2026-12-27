'use strict';
// Offline build only. Point at a directory containing the 12 league CSVs and
// ufc_event_details.csv + ufc_fight_results.csv. Publish group counts only.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),assert=require('node:assert/strict');
const CSV=require('../dist/research-import-csv'),F=require('../dist/research-import-football');
const M=require('../dist/research-import-mma'),E=require('../dist/research-player-extra');
const markets=require('../dist/research-markets');
const codes='E0 E1 D1 F1 I1 SP1 P1 N1 B1 T1 SC0 G1'.split(' ');
function scores(rows){
 const counts=[0,0,0,0,0,0];
 for(const [a,b] of rows.filter(Boolean)){
  counts[0]++;counts[a>b?1:a===b?2:3]++;counts[4]+=a+b;
  if(a&&b)counts[5]++;
 }
 return counts;
}
function grades(rows,phase,market,index){
 const counts=[0,0,0,0,0,0];
 for(const r of rows){
  const q=r.quotes.find(v=>v.market===market&&v.phase===phase);
  if(!q)continue;
  const i=['W','HW','P','HL','L'].indexOf(markets.grade(market,index,r.score,q.line));
  assert(i>=0);counts[0]++;counts[i+1]++;
 }
 return counts;
}
function league(rows){
 const name=rows[0].league;
 assert(rows.length>=100&&rows.every(r=>r.league===name&&r.season==='2025-26'));
 const record={name,ft:scores(rows.map(r=>r.score)),h1:scores(rows.map(r=>r.periods[0])),h2:scores(rows.map(r=>r.periods[1]))};
 for(const phase of ['archive','archiveClose']){
  record[phase]={};
  for(const [k,m,i] of [['home','1x2',0],['draw','1x2',1],['away','1x2',2],['over','ou',0],['under','ou',1],['ahHome','ah',0],['ahAway','ah',1]])
   record[phase][k]=grades(rows,phase,m,i);
 }
 return record;
}
function fights(rows){
 const out={};
 for(const r of rows){
  const year=r.date.slice(0,4);
  const group=out[year]??=[0,0,0,0,0,0,0];
  const m=r.method;
  group[0]++;
  if(/^T?KO/.test(m))group[1]++;
  else if(m==='Submission')group[2]++;
  else if(m==='Decision - Unanimous')group[3]++;
  else if(m.startsWith('Decision - '))group[4]++;
  else if(m==='DQ')group[5]++;
  else throw Error('Unknown method');
  if(r.round==='1')group[6]++;
 }
 return out;
}
function build(dir){
 const file=name=>CSV.parse(fs.readFileSync(path.join(dir,name+'.csv'),'utf8'),name+'.csv');
 const football={};
 for(const code of codes){
  const input=file(code);
  assert(input.rows.every(r=>r.Div===code));
  const result=F.build([],[input]);
  assert.equal(result.rejected,0,code);
  football[code]=league(result.rows);
 }
 const input=JSON.parse(z.gunzipSync(fs.readFileSync(path.join(__dirname,'../dist/center-feeds/EX-mma.json.gz'))));
 const mma=M.build(E.adapt(input,'mma').rows,[file('ufc_event_details'),file('ufc_fight_results')]);
 assert(mma.rows.length>0);
 return {football,ufc:fights(mma.rows),checked:mma.read,matched:mma.rows.length};
}
if(require.main===module){
 const data=build(process.argv[2]);
 fs.writeFileSync(path.join(__dirname,'../dist/research-import-stats.js'),'// Derived counts only. Rebuild with scripts/build-research-import-stats.cjs\nwindow.ResearchImportStats='+JSON.stringify(data)+';\n');
 console.log('League samples',Object.values(data.football).map(d=>d.ft[0]),'Matched fights',data.matched);
}
module.exports={league,fights,build};
