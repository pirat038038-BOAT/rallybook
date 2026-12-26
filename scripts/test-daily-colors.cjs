// Run: node scripts/test-daily-colors.cjs
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const js=fs.readFileSync(path.join(__dirname,'../dist/sports-daily.js'),'utf8');
const start=js.indexOf('const css=(i,m)=>');
const end=js.indexOf("\n  return '<table",start);
assert.ok(start>=0&&end>start);
const factory=new Function('headers','sport','extraSports',js.slice(start,end)+'return css;');
const headers=['อันดับในลีกปัจจุบัน ทีม A','อันดับในลีก/ทัวร์นาเมนต์ก่อน ทีม B','ชนะ ทีมA','เสมอ ทีมB','แพ้ ทีมA','อันดับโลก A','ราคา A','ราคา X','ราคา B'];
let count=0;
for(const sport of ['football','basketball','volleyball','badminton']){
 const classify=factory(headers,sport,new Set());
 const base={status:'completed',winner:1,prices:[1.5,2.5],priceInfo:{draw:3}};
 const check=(i,m,expected)=>{assert.equal(classify(i,m).split(' ').filter(x=>x.startsWith('rb-')).join(' '),expected,sport+' '+headers[i]);count++;};
 ['rb-rank-current','rb-rank-previous','rb-stat-win','rb-stat-draw','rb-stat-loss','rb-rank-current'].forEach((c,i)=>check(i,base,c));
 for(const [winner,expected] of [[1,['win','loss','loss']],[2,['loss','loss','win']],['draw',['loss','draw','loss']]])expected.forEach((c,i)=>check(i+6,{...base,winner},'rb-odds-'+c));
 for(const m of [{...base,status:'scheduled'},{...base,status:'live'},{...base,winner:null},{...base,sourceConflicts:['conflict']},{...base,priceInfo:null}])[6,7,8].forEach(i=>check(i,m,''));
 check(6,{...base,prices:[null,2.5]},'');
 check(6,{...base,prices:[Infinity,2.5]},'');
}
const cssText=fs.readFileSync(path.join(__dirname,'../dist/sports-board.css'),'utf8');
const html=fs.readFileSync(path.join(__dirname,'../dist/sports.html'),'utf8');
const palette=[['rank-current','#003399'],['rank-previous','#006400'],['stat-win','#0000FF'],['stat-draw','#000000'],['stat-loss','#000000'],['odds-win','#D6EEFF'],['odds-draw','#FFE4CC'],['odds-loss','#FFD6E0']];
for(const [name,color] of palette){
 assert.ok(cssText.split('\n').some(line=>line.includes('#sports-results td.rb-'+name)&&line.includes(color)&&line.includes('!important')),name+' CSS missing');count++;
}
assert.ok(html.includes('sports-board.css?v='));count++;
assert.ok(html.includes('sports-daily.js?v='));count++;

 // Exercise actual row/header and price renderers, isolating unrelated provider lookups.
 const section=(a,b)=>{const i=js.indexOf(a),j=js.indexOf(b,i+1);assert.ok(i>=0&&j>i,a);return js.slice(i,j);};
 const noop=()=>'', dash=()=> '—';
 const context={window:{},Date,URL,URLSearchParams,Intl};
 require('node:vm').runInNewContext(js,context);
 const deps={badmintonDailyPair:context.window.RallybookSports.badmintonDailyPair,extraSports:new Set(),esc:v=>String(v??''),matchLink:()=> '#',sourceEvidence:noop,footballHistorySummary:noop,footballHistoryGoalSummary:noop,countryText:noop,sourceLink:noop,badmintonCalendarLine:noop,volleyballVenueLine:noop,statuses:{completed:'Completed'},result:()=> 'A wins',basketballPeriods:()=>[],periodPair:dash,footballDailyHalves:()=>null,bwfCell:dash,standingCell:dash,footballGoalCell:noop,previousRank:dash,basketballWinRateCell:dash,seasonRecord:dash,volleyballFormLine:noop,footballMarketCell:dash,window:{},checkEvidence:noop,dailyPriceAgeNote:noop,volleyballPriceNotice:noop};
 const actual=new Function(...Object.keys(deps),section('const commonColumns','function basketballPeriods')+section('function priceCell','function priceComparison')+section('function historyIdentity','function historyBinding')+section('function monitorSeasonEvidence','function monitorSeasonLabel')+section('function dailySeason','function table')+'return {columns,rowCells,priceCell,teamPrice};')(...Object.values(deps));
 const fixture={id:'scores24-badminton-123',provider:'Scores24',date:'2026-12-16',status:'completed',winner:1,a:'A',b:'B',competition:'Test',prices:[1.5,2.5],priceInfo:{draw:3,
   market:'match_winner',phase:'prematch',provider:'Scores24',sourceMatchId:'123',
   identityVerified:true,sameBookmaker:true,sides:[{price:1.5,bookmaker:'Book'},{price:2.5,bookmaker:'Book'}],
   source:'https://scores24.live/en/badminton/m-123',checkedAt:'2026-12-16T00:00:00Z'}};
 for(const sport of ['football','basketball','volleyball','badminton']){
   for(const showDraw of [false,true]){
     const h=actual.columns(sport,showDraw),cells=actual.rowCells(fixture,sport,showDraw);
     assert.equal(cells.length,h.length,sport+' column alignment');count++;
     assert.ok(cells[h.indexOf('ราคา A')].includes('1.50'));count++;
     assert.ok(cells[h.indexOf('ราคา B')].includes('2.50'));count++;
     const hasDraw=showDraw&&sport!=='basketball';
     assert.equal(h.includes('ราคา X'),hasDraw);count++;
     if(sport==='basketball'){
       assert.ok(h.includes('Win % ทีมA')&&h.includes('Win % ทีมB'));
       assert.ok(!h.some(label=>label.startsWith('เสมอ ทีม')));count+=2;
     }
     if(hasDraw){assert.ok(cells[h.indexOf('ราคา X')].includes('3.00'));count++;}
     for(const value of [null,undefined,NaN,Infinity,-Infinity,0,1,-2,'2.5']){
       const bad={...fixture,prices:[value,value],priceInfo:{...fixture.priceInfo,draw:value}};
       assert.ok(actual.priceCell(bad,0,sport).includes('sports-unknown'));count++;
       assert.ok(actual.teamPrice(bad,1,sport).includes('sports-unknown'));count++;
       if(hasDraw){const draw=actual.rowCells(bad,sport,showDraw)[h.indexOf('ราคา X')];
         if(sport==='football')assert.ok(draw.includes('sports-unknown')&&draw.includes('ยังไม่มีราคาเสมอยืนยัน'));
         else assert.equal(draw,'—');count++;}
     }
   }
 }

console.log('Daily color, asset, and row checks passed: '+count);

