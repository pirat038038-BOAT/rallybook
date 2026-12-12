'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {spawnSync} = require('node:child_process');
const {select, summarize, csvText} = require('../dist/volleyball-analysis.js');

const python = spawnSync('python3', ['-c', `
import sys,json
sys.path.insert(0,'scripts')
from runpy import run_path
f=run_path('scripts/test-volleyball-set-statistics-v47.py')
fixture,DAY,NOW=(f[k] for k in ('fixture','DAY','NOW'))
from volleyball_set_statistics_v47 import summarize,select,source_match
examples = [fixture(), fixture(id='missing',periodScores=None),
  fixture(id='beach',discipline='beach',score=[2,1],periodScores=[[21,19,15],[18,21,11]])]
rows = [source_match(r,DAY,NOW,'beach' if r['discipline']=='beach' else 'indoor')[0] for r in examples]
scope = dict(team=rows[0]['teams'][0][0],as_of=NOW.isoformat())
print(json.dumps({'rows':rows,'team':scope['team'],'asOf':scope['as_of'],'totals':summarize(select(rows,**scope))}))
`], {encoding:'utf8'});
assert.equal(python.status,0,python.stderr);
const sample = JSON.parse(python.stdout);
const eligible = select(sample.rows,{team:sample.team,asOf:sample.asOf});
const metrics = summarize(eligible);
const round = value=>typeof value==='number'?Math.round(value*100)/100:value;
for(const [key, value] of Object.entries(sample.totals)) {
  assert.deepEqual(round(metrics[key]),value,key);
}
assert.equal(summarize([]).points_for,null);
assert.equal(select(sample.rows,{team:sample.team,asOf:'2026-12-12T01:59:00Z'}).length,0);
assert.equal(select(sample.rows,{team:sample.team,asOf:sample.asOf,side:'away'}).length,0);
assert.equal(select(sample.rows,{team:sample.team,asOf:sample.asOf,gender:'men'}).length,0);
assert.equal(select(sample.rows,{asOf:sample.asOf}).length,3);
assert.equal(select(sample.rows,{team:sample.team,asOf:sample.asOf,opponent:'unknown'}).length,0);
assert.throws(()=>select(sample.rows,{asOf:sample.asOf,start:'2026-12-12',end:'2026-12-11'}),/date/);
assert.equal(csvText(['Date','Time','Team','Difference'],[['2026-12-12','00:30',' =SUM(7,2)',-3]]),
  '\ufeff"Date","Time","Team","Difference"\r\n"2026-12-12","00:30","\' =SUM(7,2)","-3"\r\n');

const ctx={window:{},Intl,Date,Set,URL,URLSearchParams};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('dist/hub-core.js','utf8'),ctx);
vm.runInContext(fs.readFileSync('dist/sports-daily.js','utf8'),ctx);
const daily=ctx.window.RallybookSports;
const fixture={...sample.rows[0],date:'2026-12-12',start:'2026-12-11T17:30Z',time:'00:30',status:'completed',a:'A',b:'B',
  discipline:'teams',aId:'1',bId:'2',score:[3,2],winner:1,periodScores:[[22,26,18,25,17],[25,24,25,19,15]],
  round:'Quarter-final',prices:[1.8,2.1],priceInfo:{checkedAt:'2026-12-12T07:00Z'},standings:[{rank:1,points:15},{rank:2,points:12}],
  sourceContexts:[{provider:'ESPN',leagueSlug:'college',feed:'volleyball/college',tableKey:'ESPN|volleyball/college|2026',seasonYear:2026,teamIds:['1','2']}]};
const headers=daily.columns('volleyball'),cells=daily.rowCells(fixture,'volleyball');
const forColumn=(column, row)=>row[headers.indexOf(column)];
assert.equal(forColumn('เซต 5',cells),'17 – 15');
assert.equal(forColumn('ฤดูกาล',cells),'2026');
assert.equal(forColumn('ผู้ชนะ',cells),'A');
assert.match(forColumn('ราคา A',cells),/#146641/);
assert.match(forColumn('ราคา B',cells),/#a84b09/);
assert.match(cells[3],/#e2f0ff/);
assert.match(cells[4],/#ffeaf0/);
assert.equal(forColumn('เซต 5',daily.rowCells({...fixture,periodScores:[[25],[11]]},'volleyball')),'—');
assert.equal(forColumn('ผู้ชนะ',daily.rowCells({...fixture,sourceConflicts:true},'volleyball')),'—');
assert.equal(daily.filter([fixture],{volleyballSeason:'2026',volleyballData:'sets'}).length,1);
assert.equal(daily.filter([fixture],{volleyballSeason:'2025'}).length,0);
assert.equal(daily.filter([{...fixture,periodScores:null}],{volleyballData:'sets'}).length,0);
console.log('PASS: Python/JS metric consistency, point-in-time H2H, CSV safety and Daily volleyball columns');
