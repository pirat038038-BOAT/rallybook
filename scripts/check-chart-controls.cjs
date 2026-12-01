const fs=require('fs'),vm=require('vm'),assert=require('assert');const events={};const c={document:{addEventListener(type,fn){events[type]=fn}},Map,Date};c.window=c;vm.createContext(c);vm.runInContext(fs.readFileSync('dist/rank-chart.js','utf8'),c);vm.runInContext(fs.readFileSync('dist/chart-controls.js','utf8'),c);const row=(date,rank)=>{const r=[];r[0]=date;r[5]='Opponent';r[6]=rank;r[7]=1;r[8]='6-4';return r};const html=c.compareMatchRankLines([{name:'A'},{name:'B'}],[{rows:[row('2026-01-01',4),row('2026-06-01',6)]},{rows:[row('2026-06-01',8)]}],String);assert(html.includes('data-chart-range'));assert(html.includes('tabindex="0" role="button"'));const body={innerHTML:''},output={textContent:''};const root={dataset:{chartId:'1'},querySelector(s){return s==='output'?output:body}};events.change({target:{value:'30',matches(s){return s==='[data-chart-range]'},closest(){return root}}});assert(!body.innerHTML.includes('2026-01-01'));assert(body.innerHTML.includes('2026-06-01'));events.click({type:'click',target:{closest(){return {closest(){return root},querySelector(){return {textContent:'A · 2026-06-01 · Opponent #6'}}}}}});assert(output.textContent.includes('Opponent #6'));console.log('Chart range filtering, touch/keyboard targets and visible point detail passed');


const won=row('2026-06-02',12),lost=row('2026-06-03',23);lost[7]=0;
const otherWon=row('2026-06-04',34),otherLost=row('2026-06-05',45);otherLost[7]=0;
const markerChart=c.compareMatchRankLines([{name:'A'},{name:'B'}],[{rows:[won,lost]},{rows:[otherWon,otherLost]}],String);
const markers=[...markerChart.matchAll(/<(circle|rect)\b[^>]*fill="([^"]+)"[^>]*><title>(.*?)<\/title>/g)];
assert.equal(markers.length,4);
for(const [,shape,color,title] of markers){assert.equal(color,title.includes('ชนะ')?'#0057C2':'#C62828');assert.equal(shape,title.includes('ชนะ')?'circle':'rect')}
assert(markerChart.includes('stroke="#16644f"')&&markerChart.includes('stroke="#a0471e"')&&markerChart.includes('stroke-dasharray="7 4"'));
assert(markerChart.includes('color:#0057C2">● ชนะ')&&markerChart.includes('color:#C62828">■ แพ้'));
const single=c.matchRankLine([won,lost],'A',String);
assert(/<circle\b[^>]*fill="#0057C2"><title>.*?ชนะ/.test(single));
assert(/<rect\b[^>]*fill="#C62828"><title>.*?แพ้/.test(single));
console.log('Both players and individual chart: blue wins, red losses, original series identity and colored legend passed');


const unresolved=row('2026-06-06',50);unresolved[7]=null;
const unknownChart=c.compareMatchRankLines([{name:'A'},{name:'B'}],[{rows:[won,unresolved]},{rows:[otherLost]}],String);
const unknownMarkers=[...unknownChart.matchAll(/<(circle|rect)\b[^>]*fill="([^"]+)"[^>]*><title>(.*?)<\/title>/g)];
assert.equal(unknownMarkers.length,3);
assert(unknownMarkers.some(([,shape,color,title])=>shape==='circle'&&color==='#667085'&&title.includes('ยังไม่ยืนยันผล')));
assert(unknownChart.lastIndexOf('class="comparison-series"')<unknownChart.indexOf('class="comparison-result-markers"'));
assert(unknownChart.includes('stroke="#fff" stroke-width="1" fill="#0057C2"'));
assert(unknownChart.includes('stroke="#fff" stroke-width="1" fill="#C62828"'));
for(const v of [null,undefined,'0','1',2,-1]){
 const u=row('2026-06-06',50);u[7]=v;
 const h=c.matchRankLine([u],'A',String);
 assert(/<circle\b[^>]*fill="#667085"><title>.*?ยังไม่ยืนยันผล/.test(h));
}
console.log('Result markers above series lines; white outline and explicit unknown outcome guard passed');

const datedWin=row('2026-05-01',11),recentWin=row('2026-06-08',21),recentLoss=row('2026-06-10',31),recentUnknown=row('2026-06-12',41),badDate=row('2026-02-30',51);
recentLoss[7]=0;recentUnknown[7]=null;
const filterHTML=c.compareMatchRankLines([{name:'A'},{name:'B'}],[{rows:[datedWin,recentWin,badDate]},{rows:[recentLoss,recentUnknown]}],String);
assert(filterHTML.includes('data-chart-result'));
assert(!filterHTML.includes('2026-02-30'));
const filterRoot={dataset:{chartId:filterHTML.match(/data-chart-id="([^"]+)"/)[1]},querySelector(s){return s==='output'?output:body}};
function selectFilter(kind,value){events.change({target:{value,matches(s){return s===kind},closest(){return filterRoot}}})}
function renderedMarkers(){return [...body.innerHTML.matchAll(/<(circle|rect)\b[^>]*fill="([^"]+)"[^>]*><title>(.*?)<\/title>/g)]}
selectFilter('[data-chart-range]','30');assert.equal(renderedMarkers().length,3);
selectFilter('[data-chart-result]','win');assert.equal(renderedMarkers().length,1);assert(body.innerHTML.includes('2026-06-08'));assert(!body.innerHTML.includes('2026-05-01'));
selectFilter('[data-chart-result]','loss');assert.equal(renderedMarkers().length,1);assert.equal(renderedMarkers()[0][2],'#C62828');
selectFilter('[data-chart-result]','unknown');assert.equal(renderedMarkers().length,1);assert.equal(renderedMarkers()[0][2],'#667085');
selectFilter('[data-chart-range]','all');assert.equal(renderedMarkers().length,1);
selectFilter('[data-chart-result]','win');assert.equal(renderedMarkers().length,2);
selectFilter('[data-chart-result]','all');assert.equal(renderedMarkers().length,4);
assert(!body.innerHTML.includes('2026-02-30'));
assert(!body.innerHTML.includes('NaN'));
console.log('Combined date and outcome filters, original date anchor, all-result reset and invalid date exclusion passed');


const noRank=row('2026-06-11',null);noRank[7]=0;
const summaryChart=c.compareMatchRankLines([{name:'A'},{name:'B'}],[{rows:[datedWin,recentWin,badDate,noRank]},{rows:[recentLoss,recentUnknown]}],String);
assert(summaryChart.includes('A</strong> · 3 แมตช์'));
assert(summaryChart.includes('วาดได้ 2 จุด · ไม่ทราบอันดับ 1'));
assert(summaryChart.includes('B</strong> · 2 แมตช์'));
const summaryRoot={dataset:{chartId:summaryChart.match(/data-chart-id="([^"]+)"/)[1]},querySelector(s){return s==='output'?output:body}};
function summarySelect(kind,value){events.change({target:{value,matches(s){return s===kind},closest(){return summaryRoot}}})}
summarySelect('[data-chart-range]','30');
assert(body.innerHTML.includes('A</strong> · 2 แมตช์'));
assert(body.innerHTML.includes('วาดได้ 1 จุด · ไม่ทราบอันดับ 1'));
summarySelect('[data-chart-result]','loss');
assert(body.innerHTML.includes('A</strong> · 1 แมตช์'));
assert(body.innerHTML.includes('วาดได้ 0 จุด · ไม่ทราบอันดับ 1'));
assert(body.innerHTML.includes('B</strong> · 1 แมตช์'));
assert.equal(renderedMarkers().length,1);
summarySelect('[data-chart-result]','unknown');
assert(body.innerHTML.includes('A</strong> · 0 แมตช์'));
assert(body.innerHTML.includes('B</strong> · 1 แมตช์'));
assert.equal(renderedMarkers().length,1);
assert(body.innerHTML.includes('color:#667085">ยังไม่ยืนยัน 1'));
console.log('Per-player filtered match counts, missing ranking counts and actual plotted markers passed');


vm.runInContext(fs.readFileSync('dist/drilldown.js','utf8'),c);
const results=[true,1,false,0,null,undefined,'1','0',2].map((v,i)=>{const r=row('2026-06-01',5);r[7]=v;return r});
const absent=row('2026-06-01',null);absent[7]=1;
const bars=c.outcomeChart([...results,absent]);
assert(bars.includes('สีน้ำเงิน = ชนะ')&&bars.includes('สีแดง = แพ้'));
assert(bars.includes('style="background:#C62828"><i style="width:50%;background:#0057C2"'));
assert(bars.includes('<td style="color:#0057C2">2</td><td style="color:#C62828">2</td><td>50%</td>'));
assert(bars.includes('ยังไม่ยืนยันผล (มีอันดับ) 5 แมตช์'));
assert(bars.includes('ไม่มีอันดับคู่แข่ง 1 แมตช์'));
assert.equal(results.filter(r=>c.RallybookDrill.resultMatches(r,'win')).length,2);
assert.equal(results.filter(r=>c.RallybookDrill.resultMatches(r,'loss')).length,2);
assert.equal(results.filter(r=>c.RallybookDrill.resultMatches(r)).length,4);
const onlyUnknown=c.outcomeChart(results.slice(4));
assert(!onlyUnknown.includes('background:#0057C2"></i>'));
console.log('Rank-bucket blue/red bars and confirmed-result denominator match drilldown filters');
