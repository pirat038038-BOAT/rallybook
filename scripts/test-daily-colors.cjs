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
console.log('Daily color checks passed: '+count);
