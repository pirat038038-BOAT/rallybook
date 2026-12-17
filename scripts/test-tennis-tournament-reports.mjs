// node --test scripts/test-tennis-tournament-reports.mjs
// Node 20+, offline. Use the original page functions, as the archive builder does.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {gunzipSync} from 'node:zlib';
import '../dist/tennis-tournament-odds.js';

const {matchedQuotes, oddsReport} = globalThis.RallybookTournamentOdds;
const file = path => new URL('../dist/' + path, import.meta.url);
const html = fs.readFileSync(file('tennis-league-center.html'), 'utf8');
const js = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const start = js.indexOf("'use strict';");
const end = js.indexOf("$('archive-load').onclick=loadArchive;");
assert.ok(start > 0 && end > start);
new Function(js); // Parse the event handlers as well as the builder prefix.
const api = new Function(js.slice(start,end) + `
  return {unpack, unique, recordMaster, masterObserved, editionFamilies, perfPlan, scanPerformance,
   performanceAppearances, perfAggregate, perfRate, historyExport, perfCSVText, recordsReport,
   historyHref, profileLinks, performanceChart, recordStats, titleRecords, validArchive,
   fieldCoverage, dailyCoverageGroups, missingCoverageRows, recoveryPriorityRows, recentAppearances, comparePerformance, performanceRankingRows, performanceRankSheet};
`)();
const day = '2026-04-06', key = 'example/2026/atp-men', index = {dates:{[day]:{matches:1}}};
const player = slug => 'https://www.tennisexplorer.com/player/' + slug + '/';
const m = ['te-1','10:30',key,'player/a','player/b','completed',2,'4-6 5-7',[1.2,3.1],
  'F','singles','TH',day,[10,20],null,'men'];
function shard(matches=[m]){
  return {date:day, matches, events:{[key]:{title:'Example',level:'ATP 250',country:'TH',surface:'HARD'}},
    players:Object.fromEntries(['a','b'].map(s=>['player/'+s,{name:'Same name',gender:'men',url:player(s)}]))};
}
const [match] = api.unpack(shard(),day);
const days = new Map();
api.recordMaster(days,[match],[day]);
const families = api.editionFamilies(api.masterObserved(days));
const plan = api.perfPlan(families[0],'');
const app = rows => api.performanceAppearances(rows).rows;
const [a,b] = app([match]);
const quote = {matchId:m[0],market:'moneyline',period:'match',unit:'winner',line:'',selection:'B',
  bookmaker:'Book',price:3.1,provider:'TennisExplorer',a:player('a'),b:player('b')};
const archive = (...records) => ({date:day,sport:'tennis',records});
const scan = (data, signal={aborted:false}) => api.scanPerformance(index,plan,signal,()=>{},async()=>data);
const objectRow = (report, i=0) => Object.fromEntries(report.headers.map((h,j)=>[h,report.rows[i][j]]));

test('cross-year windows split at 93 days, validate date subranges and quarantine IDs across windows',async()=>{
  const first='2025-12-27', last='2026-03-30';
  const family={rows:[{key,type:'MS',season:'2026',first,last}]};
  const long=api.perfPlan(family,'2026');
  assert.deepEqual(long.windows.map(d=>d.length),[93,1]);
  assert.deepEqual([long.from,long.to],[first,last]);
  assert.equal(api.perfPlan(family,'2026','2026-03-28',last).dates.size,3);
  assert.throws(()=>api.perfPlan(family,'2026','2026-02-30',last),/วันที่/);
  assert.throws(()=>api.perfPlan(family,'2026',last,first),/วันที่/);
  assert.throws(()=>api.perfPlan(family,'2026','2026-05-01','2026-06-01'),/ไม่พบวัน/);
  const snap=d=>({...shard([[...m.slice(0,12),d,...m.slice(13)]]),date:d});
  const progress=[];
  const scanned=await api.scanPerformance({dates:{[first]:{matches:1},[last]:{matches:1}}},long,{aborted:false},
    (...steps)=>progress.push(steps),async file=>snap(file.includes(first)?first:last));
  assert.equal(scanned.ok,2);
  assert.equal(scanned.missing.length,92);
  assert.equal(scanned.windows,2);
  assert.equal(scanned.conflicts,1);
  assert.equal(scanned.rows.length,0);
  assert.deepEqual(progress,[[1,2,1],[2,2,2]]);
});

test('player samples, A/B identities, odds bands and worksheet chart ranks share the same data',()=>{
  const late={...b,id:'te-2',date:'2026-05-06',time:'11:30',own:0,ownOdds:null};
  assert.deepEqual(api.recentAppearances([a,b,late],b.key,1),[late]);
  const summary=api.comparePerformance([a],[b]);
  assert.deepEqual(summary.map(s=>[s.side,s.w,s.l]),[['A',0,1],['B',1,0]]);
  assert.equal(api.perfAggregate([b],'odds')[0].label,'> 2.00');
  const rows=api.performanceRankingRows([late,b]);
  assert.deepEqual(rows.map(r=>[r.n,r.own,r.gap,r.odds]),[[1,20,-10,3.1],[2,null,null,null]]);
  const sheet=api.performanceRankSheet([late,b]);
  assert.equal(sheet.chart.kind,'rankingCombo');
  assert.deepEqual(sheet.rows[1].slice(0,6),[1,-10,null,null,20,3.1]);
});

test('coverage excludes upcoming results and leaves unavailable measurements blank',()=>{
  const future={...match,status:'scheduled',score:null,winner:null,prices:null};
  const rows=Object.fromEntries(api.fieldCoverage([match,future]).map(r=>[r[0],r.slice(1)]));
  assert.deepEqual(rows.Score,[1,1,0,100,0,1,'วัดจากแถวที่เข้าเกณฑ์']);
  assert.deepEqual(rows.Winner.slice(0,6),[1,1,0,100,0,1]);
  assert.deepEqual(rows['Odds A'].slice(0,5),[2,1,1,50,1]);
  assert.deepEqual(rows['Previous year ranking A'].slice(0,5),[2,null,null,null,null]);
});

test('odds export retains observations, separates stage and summarizes each bookmaker side',()=>{
  const rows=[{...quote,phase:'opening',quotedAt:'2026-04-06T01:00:00Z'},
    {...quote,price:3.4,stage:'inplay'},{...quote,price:2.9,stage:'inplay'}];
  const result=oddsReport(b,rows,row=>row.stage??'unknown');
  assert.deepEqual(result.report.rows.map(r=>r.slice(0,9)),[
    [day,'10:30','te-1','B',3.1,'Book','TennisExplorer','unknown','opening'],
    [day,'10:30','te-1','B',3.4,'Book','TennisExplorer','inplay',undefined],
    [day,'10:30','te-1','B',2.9,'Book','TennisExplorer','inplay',undefined]
  ]);
  assert.deepEqual(result.extra[0].rows[2],['B','Book','TennisExplorer','inplay',2.9,3.4,2]);
});

test('side B keeps the source score and reverses ranks and prices only',()=>{
  const row = objectRow(api.historyExport({kind:'matches'},[b]));
  assert.deepEqual([row['Player side'],row['Winner side'],row.Result,row['Score (A/B)']],['B','B','W','4-6 5-7']);
  assert.deepEqual([row['Own odds'],row['Opponent odds'],row['Own rank'],row['Opponent rank']],[3.1,1.2,20,10]);
  assert.equal(row['Player key'],'player/b');
  assert.equal(row['Opponent key'],'player/a');
  assert.equal(api.perfAggregate([a,b],'players').length,2);
  assert.match(api.profileLinks(b),/player.html\?source=.*player%2Fb%2F&amp;tour=men/);
  assert.match(api.profileLinks(b,true),/player%2Fa%2F/);
  assert.match(api.historyHref(b),/sport=tennis&date=2026-04-06&id=te-1/);
  assert.equal(api.historyHref({...b,id:null}),'');
  assert.ok(api.historyHref({...b,id:'abc&x=1'}).endsWith('id=abc%26x%3D1'));
});

test('single price survives display and CSV without creating a price comparison',()=>{
  const [left,right]=app([{...match,prices:[1.5,null]}]);
  assert.equal(left.ownOdds,1.5);
  assert.equal(right.oppOdds,1.5);
  assert.equal(right.ownOdds,null);
  assert.equal(objectRow(api.historyExport({kind:'matches'},[right]))['Opponent odds'],1.5);
  assert.equal(api.perfAggregate([right],'annual')[0].oddsUnderdog,0);
  assert.equal(api.perfRate(0,0),null);
  assert.equal(api.perfRate(0,1),0);
});

test('RET, W/O, no winner, even prices, equal or zero ranks have the correct denominators',()=>{
  const results = app([match,{...match,status:'retired'},{...match,status:'walkover'},
    {...match,winner:null},{...match,rankA:0,prices:[2,2],winner:1},{...match,rankB:10,prices:null,winner:1}]);
  const [p]=api.perfAggregate(results.filter(r=>r.key===b.key),'annual');
  assert.deepEqual([p.n,p.w,p.l,p.d,p.ret,p.wo,p.other],[6,1,2,3,1,1,1]);
  assert.deepEqual([p.ru,p.rankUnderdog,p.ou,p.oddsUnderdog],[1,1,1,1]);
  assert.equal(api.perfRate(p.w,p.d),33.33);
  const chart=api.performanceChart([b,{...b,season:'2028'}],'<test>');
  assert.match(chart,/2027/);
  assert.doesNotMatch(chart,/<test>/);
  assert.equal((chart.match(/<rect /g)||[]).length,6);
});

test('duplicate IDs, contradictory fields and out-of-scope rivals are checked before filtering',async()=>{
  assert.equal((await scan(shard([m,m]))).rows.length,1);
  for(const [slot,value] of [[2,'other/2026/atp-men'],[6,1],[8,[1.8,2.2]],[13,[1,2]]]){
    const other=m.slice();other[slot]=value;
    const result=await scan(shard([m,other]));
    assert.equal(result.rows.length,0);
    assert.equal(result.conflicts,1);
  }
  const wrong={...shard(),date:'2026-04-07'};
  assert.deepEqual((await scan(wrong)).failed,[day]);
  await assert.rejects(scan(shard(),{aborted:true}),/cancelled/);
  assert.throws(()=>api.perfPlan({rows:[{first:'2026-02-30',last:'2026-03-15'}]},''),/ทะเบียน/);
});

test('a repeated ID across day files cannot count twice',async()=>{
  const tomorrow='2026-04-07';
  const extra={...families[0].rows[0],last:tomorrow};
  const bounds=api.perfPlan({rows:[extra]},'');
  const res=await api.scanPerformance({dates:{[day]:{},[tomorrow]:{}}},bounds,{aborted:false},()=>{},
    async path=>({...shard(),date:path.includes(day)?day:tomorrow}));
  assert.equal(res.ok,2);
  assert.equal(res.conflicts,1);
  assert.deepEqual(res.rows,[]);
});

test('all five records reports export complete raw rows, escape formulas and distinguish missing rates',()=>{
  for(const kind of ['surface','rank','odds']){
    const stats=api.recordStats(families[0].rows,kind);
    const data=api.recordsReport({kind,query:'=x'},stats.rows);
    const row=objectRow(data);
    assert.equal(row['Rank upset %'],100);
    assert.equal(row['Odds upset %'],100);
    assert.equal(row['Match-days'],1);
    assert.match(api.perfCSVText(data.headers,data.rows),/"'=x"/);
  }
  const titles=api.titleRecords(families);
  const batch=api.recordsReport({kind:'titles'},Array.from({length:130},()=>titles.rows[0]));
  assert.equal(objectRow(batch)['Source key'],'player/b');
  assert.equal(objectRow(batch).Titles,1);
  const csv=api.perfCSVText(batch.headers,batch.rows);
  assert.equal(csv.charCodeAt(0),0xfeff);
  assert.equal(csv.split('\r\n').length,131);
  const health=api.recordsReport({kind:'health'},[['a',0,0],['b',1,0]]);
  assert.equal(objectRow(health)['Coverage %'],null);
  assert.equal(objectRow(health,1)['Coverage %'],0);
  assert.equal(api.perfCSVText(['a'],[['a,"b"']]),'\uFEFF"a"\r\n"a,""b"""');
});

test('only exact date, discipline, market, ID and ordered participants can populate the dialog',()=>{
  const fake=[{matchId:'te-2'},{market:'totals'},{a:quote.b,b:quote.a},{unit:'games'},
    {period:'set-1'},{selection:'draw'},{line:1.5},{b:'https://other.test/player/b/'},{price:null},
    {sport:'football'},{date:'2026-04-07'},{bookmaker:''}].map(p=>({...quote,...p}));
  for(const who of [a,b]){
    const result=matchedQuotes(archive(quote,...fake),who);
    assert.equal(result.rows.length,1);
    assert.equal(result.rows[0].selection,'B');
    assert.equal(result.rejected,fake.length-2);
    assert.throws(()=>matchedQuotes({...archive(quote),date:'2026-04-07'},who));
    assert.throws(()=>matchedQuotes({...archive(quote),sport:'football'},who));
    assert.throws(()=>matchedQuotes(archive(quote),{...who,id:''}));
  }
});

test('team order is immaterial inside one side, with distinct members and profile URLs',()=>{
  const team=(x,y)=>({name:x+' / '+y,gender:'men',url:'https://www.tennisexplorer.com/doubles-team/'+x+'/'+y+'/',
    members:[x,y].map(slug=>({name:slug,url:player(slug),gender:'men'}))});
  const pair={...match,type:'MD',aKey:'doubles-team/b/a',bKey:'doubles-team/c/d',
    playerA:team('b','a'),playerB:team('c','d')};
  const [left,right]=app([pair]);
  assert.equal(left.key,'doubles-team/a/b');
  assert.equal(left.ranked,false);
  assert.equal((api.profileLinks(left).match(/player.html\?/g)||[]).length,2);
  const price={...quote,a:player('a')+' / '+player('b'),b:player('d')+' / '+player('c')};
  assert.equal(matchedQuotes(archive(price),right).rows.length,1);
  assert.equal(matchedQuotes(archive({...price,b:price.a}),left).rows.length,0);
  assert.equal(app([{...pair,bKey:'doubles-team/b/d',playerB:team('b','d')}]).length,0);
  assert.equal(app([{...match,playerB:{...match.playerB,url:'https://other.test/player/b/'}}]).length,0);
});

// Optional read-only integration sample using the existing repository archive.
// The fixtures stay out of git and the ordinary tests never need the full dataset.
test('daily records reconcile with both sides and the real history module',
  {skip:!process.env.RALLYBOOK_TENNIS_SAMPLE},async t=>{
    const d=process.env.RALLYBOOK_TENNIS_SAMPLE;
    assert.match(d,/^20\d\d-\d\d-\d\d$/);
    const read=path=>{
      const bytes=fs.readFileSync(file(path));
      return JSON.parse(bytes[0]===31&&bytes[1]===139?gunzipSync(bytes):bytes);
    };
    const daily=read('daily/dates/'+d+(fs.existsSync(file('daily/dates/'+d+'.json'))?'.json':'.json.gz'));
    assert.equal(daily.date,d);
    const idx=read('daily/index.json');
    const db=new Map(),input=api.unique(api.unpack(daily,d));
    api.recordMaster(db,input.rows,[d]);
    const groups=api.editionFamilies(api.masterObserved(db));
    const all=[];
    for(const family of groups){
      const result=await api.scanPerformance(idx,api.perfPlan(family,''),{aborted:false},()=>{},async()=>daily);
      assert.equal(result.ok,1);
      all.push(...result.rows);
    }
    const appearances=app(all),agg=api.perfAggregate(appearances,'players');
    const wins=agg.reduce((n,p)=>n+p.w,0);
    assert.equal(wins,agg.reduce((n,p)=>n+p.l,0));
    assert.ok(wins>0);
    const prices=read('odds-history/tennis/'+d+'.json.gz');
    const odds=new Function('window',fs.readFileSync(file('odds-history.js'),'utf8')+';return window.RallybookOddsHistory')({});
    const counts={};
    for(const discipline of ['singles','doubles']){
      const candidate=appearances.find(p=>p.side===2&&p.key.startsWith(discipline==='singles'?'player/':'doubles-team/')&&
        prices.records.some(r=>r.matchId===p.id&&r.market==='moneyline'&&r.phase==='source_display'));
      assert.ok(candidate,'select a date with both singles and doubles odds');
      const {rows}=matchedQuotes(prices,candidate);
      const chart=odds.trendGroups(rows).map(g=>odds.trendSeries(g.rows)).find(x=>x.series.length);
      assert.ok(chart?.series.length);
      assert.match(odds.trendSVG(chart.series),/<svg/);
      counts[discipline]=[candidate.id,rows.length];
    }
    t.diagnostic(JSON.stringify({date:d,matched:all.length,verified:appearances.length/2,wins,counts}));
  });

test('performance and records refresh the visible table and invalidate stale exports',async()=>{
  // Model only the form controls used by draw(). This is not a layout test.
  class Field {
    value=''; dataset={}; options=[]; hidden=false; disabled=false; innerHTML='';
    replaceChildren(...items){this.options=items;this.value=items[0]?.value||''}
    querySelectorAll(){return []}
    querySelector(){return null}
    setAttribute(){}
    append(){}
  }
  const fields=new Map([...html.matchAll(/\bid="([\w-]+)"/g)].map(m=>[m[1],new Field()]));
  const $=id=>{assert.ok(fields.has(id),'missing form field '+id);return fields.get(id)};
  const document={getElementById:$,createElement:()=>new Field()};
  function Option(text,value){return {text,value}}
  const page=new Function('document','Option',js.slice(start,end)+`
    return {
     setData(ds){masterDays=ds;},
     drawView(view){tab=view;draw()},
     attach(data){perfResult=data;},
     get report(){return tab==='performance'?perfCSV:recordsCSV}
    };`)(document,Option);
  page.setData(days);
  $('perf-family').value=families[0].id;
  $('perf-source').value='observed';
  $('perf-kind').value='annual';
  page.drawView('performance');
  assert.ok($('perf-export').disabled);
  page.attach({...await scan(shard()),family:families[0].id,year:'',signature:plan.signature});
  page.drawView('performance');
  assert.equal(page.report.rows.length,2);
  $('perf-player').value='player/b';
  page.drawView('performance');
  assert.match($('view').innerHTML,/<svg/);
  assert.equal(objectRow(page.report).W,1);
  $('perf-kind').value='matches';
  page.drawView('performance');
  assert.match($('view').innerHTML,/data-perf-odds="0"/);
  assert.equal(objectRow(page.report)['Player side'],'B');
  $('perf-player-query').value='player/a';
  page.drawView('performance');
  assert.equal($('perf-player').value,'');
  assert.equal(objectRow(page.report)['Player key'],'player/a');
  $('perf-query').value='unknown tournament';
  page.drawView('performance');
  assert.equal(page.report,null);
  assert.ok($('perf-export').disabled);
  for(const kind of ['titles','surface','rank','odds','health']){
    $('records-kind').value=kind;
    page.drawView('records');
    assert.equal(page.report.kind,kind);
    assert.equal((($('view').innerHTML.match(/<tr>/g)||[]).length-1),page.report.rows.length);
    assert.ok(!$('records-export').disabled);
  }
  $('records-source').value='archive';
  page.drawView('records');
  assert.equal(page.report,null);
  assert.ok($('records-export').disabled);
});

test('a slow result from a closed price dialog cannot overwrite the next match',async()=>{
  const fields=new Map();
  const node=id=>{
    if(!fields.has(id))fields.set(id,{querySelector:node,showModal(){this.open=true},replaceChildren(){this.textContent=''}});
    return fields.get(id);
  };
  const requests=[];
  const hub={get:path=>new Promise(resolve=>requests.push({path,resolve}))};
  const rendered=[];
  const odds={historyStageCounts:()=>({unknown:1}),historyStageRows:rows=>rows,
    mountMatchMarket:(element,market,rows,id)=>rendered.push({market,id,n:rows.length})};
  const sandbox={RallybookHubCore:hub,RallybookOddsHistory:odds};
  new Function('document','globalThis',fs.readFileSync(file('tennis-tournament-odds.js'),'utf8'))({getElementById:node},sandbox);
  const run=who=>sandbox.RallybookTournamentOdds.open(who,api.historyHref(who));
  const tick=()=>new Promise(resolve=>setImmediate(resolve));
  const close=()=>{const dlg=node('perf-odds');dlg.open=false;dlg.onclose()};
  run(b);await tick();
  close();
  const next={...a,id:'te-2',date:'2026-04-07'};
  run(next);await tick();
  assert.equal(requests.length,2);
  requests[1].resolve({...archive({...quote,matchId:'te-2'}),date:next.date});
  await tick();
  requests[0].resolve(archive(quote));
  await tick();
  assert.deepEqual(rendered,[{market:'moneyline',id:'te-2',n:1}]);
  assert.equal(node('perf-full-odds').href,api.historyHref(next));
  close();
  assert.equal(node('perf-stage').onchange,null);
});


test('failed odds chart rendering invalidates both export buttons',async()=>{
  const fields=new Map();
  const node=id=>{
    if(!fields.has(id))fields.set(id,{querySelector:node,showModal(){this.open=true},replaceChildren(){this.textContent=''}});
    return fields.get(id);
  };
  const hub={get:async()=>archive(quote)};
  const odds={historyStageCounts:()=>({unknown:1}),historyStageRows:rows=>rows,
    mountMatchMarket:()=>{throw Error('chart failure')}};
  const sandbox={RallybookHubCore:hub,RallybookOddsHistory:odds};
  new Function('document','globalThis',fs.readFileSync(file('tennis-tournament-odds.js'),'utf8'))({getElementById:node},sandbox);
  sandbox.RallybookTournamentOdds.open(b,api.historyHref(b),()=>assert.fail('unexpected export'));
  await new Promise(resolve=>setImmediate(resolve));
  try {
    assert.match(node('perf-odds-status').textContent,/chart failure/);
    assert.equal(node('perf-stage').disabled,true);
    assert.equal(node('perf-stage').onchange,null);
    for(const id of ['perf-odds-csv','perf-odds-xlsx']){
      assert.equal(node(id).disabled,true);
      assert.equal(node(id).onclick,null);
    }
  } finally {
    const dlg=node('perf-odds');dlg.open=false;dlg.onclose();
  }
});

test('daily coverage uses Bangkok midnight and keeps empty tomorrow separate',()=>{
 const rows=[{...match,date:'2026-12-17'},{...match,date:'2026-12-18'}];
 const groups=api.dailyCoverageGroups(rows,new Date('2026-12-17T17:00:00Z'));
 assert.deepEqual(groups.map(g=>[g.date,g.matches.length]),[['2026-12-18',1],['2026-12-19',0]]);
 assert.equal(api.fieldCoverage(groups[1].matches).find(r=>r[0]==='Odds A')[4],null);
});
test('missing field report excludes future results and unmeasured rankings',()=>{
 const future={...match,status:'scheduled',score:null,winner:null,prices:null};
 const rows=api.missingCoverageRows([future]);
 assert.equal(rows.length,1);
 assert.equal(rows[0][2],future.id);
 const missing=rows[0][8].split(', ');
 assert.ok(missing.includes('Odds A'));
 assert.ok(missing.includes('Odds B'));
 assert.ok(!missing.includes('Score'));
 assert.ok(!missing.includes('Winner'));
 assert.ok(!missing.includes('Previous year ranking A'));
 assert.equal(rows[0][7],missing.length);
});

test('recovery priorities include only measured daily deficits and sort today first',()=>{
 const now=new Date('2026-12-17T02:00:00Z');
 const today={...match,date:'2026-12-17',status:'scheduled',score:null,winner:null,prices:null};
 const tomorrow={...today,date:'2026-12-18'};
 const rows=api.recoveryPriorityRows([tomorrow,today],now);
 assert.ok(rows.length>0);
 assert.ok(rows.every(r=>r[6]>0&&r[5]<90));
 assert.deepEqual([...new Set(rows.map(r=>r[0]))],['2026-12-17','2026-12-18']);
 assert.ok(!rows.some(r=>['Score','Winner','Previous year ranking A'].includes(r[1])));
 assert.deepEqual(rows.find(r=>r[0]===today.date&&r[1]==='Odds A'),[today.date,'Odds A',1,0,1,0,1]);
 assert.deepEqual(api.recoveryPriorityRows([],now),[]);
});

test('quality summary tables do not reset tournament pagination',()=>{
 const nodes=new Map();
 const document={getElementById(id){if(!nodes.has(id))nodes.set(id,{});return nodes.get(id)}};
 const ui=new Function('document',js.slice(start,end)+
   'return {table,setPage:n=>{page=n},getPage:()=>page};')(document);
 const rows=Array.from({length:250},(_,i)=>['row-'+i]);
 ui.setPage(2);
 const before=ui.table(['Tournament'],rows);
 assert.match(before,/<td>row-200<\/td>/);
 assert.equal(document.getElementById('page').textContent,'3 / 3');
 const summary=ui.table(['Field'],[['Odds A'],['Odds B']],false);
 assert.match(summary,/<td>Odds A<\/td>/);
 assert.match(summary,/<td>Odds B<\/td>/);
 assert.equal(ui.getPage(),2);
 assert.equal(document.getElementById('page').textContent,'3 / 3');
 assert.equal(document.getElementById('paging').hidden,false);
 assert.equal(ui.table(['Tournament'],rows),before);
});
