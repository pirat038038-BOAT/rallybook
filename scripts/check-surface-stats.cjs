const fs=require('fs'),vm=require('vm'),assert=require('assert');
const window={RallybookHubCore:{esc:String}},document={getElementById:()=>null};vm.runInNewContext(fs.readFileSync('dist/surface-stats.js','utf8'),{window,document});const S=window.RallybookSurfaceStats;
assert.equal(S.pct(1,4),'25.0%');assert.equal(S.pct(0,0),'—');assert.equal(S.sum([{wins:3,losses:1,walkovers:2,unresolved:7}]).finished,4);
assert.deepEqual(['ITF M15','ATP 500','Grand Slam','ATP Masters 1000','WTA 500','ATP Challenger 125'].sort(S.levelSort),['Grand Slam','ATP Masters 1000','ATP 500','WTA 500','ATP Challenger 125','ITF M15']);
const grouped=S.group([{event:'a',wins:2,losses:1},{event:'b',wins:1,losses:0}],{events:{a:{surface:'HARD',level:'ITF W15'},b:{}}});assert.equal(grouped[0].court,'HARD');assert.equal(grouped[1].court,'OTHER');assert.equal(grouped[1].level,'ยังไม่ยืนยันระดับ');
const daily=fs.readFileSync('dist/daily.js','utf8');
assert(daily.includes('linkPlayer({...p,gender:p.gender||e.gender},r.date,r.discipline)+surfaceLink(p,r.date)'));
assert(daily.includes("p.members.map(m=>linkPlayer({...m,gender:m.gender||p.gender},date,'doubles'))"));
assert(daily.includes('profile(a,ages[0])')&&daily.includes('profile(b,ages[1])'));assert(daily.includes('esc(country(p.country))'));
console.log('Surface/level ordering, verified-count denominators, unknown separation, and daily A/B/member links passed');


assert.equal(S.outcomeCell(3,4,'win'),'<td style="color:#0057C2">3 (75.0%)</td>');
assert.equal(S.outcomeCell(1,4,'loss'),'<td style="color:#C62828">1 (25.0%)</td>');
assert.equal(S.outcomeCell(0,0,'win'),'<td style="color:#0057C2">0 (—)</td>');
assert.equal(S.outcomeCell(0,0,'loss'),'<td style="color:#C62828">0 (—)</td>');
const source=fs.readFileSync('dist/surface-stats.js','utf8');
assert(source.includes("outcomeCell(s.wins,s.finished,'win')+outcomeCell(s.losses,s.finished,'loss')"));
assert(source.includes('color:#0057C2">ชนะ')&&source.includes('color:#C62828">แพ้'));
console.log('Surface and tournament-level win/loss counts and percentages use blue/red consistently');
