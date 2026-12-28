'use strict';
const test=require('node:test'), assert=require('node:assert/strict');
const E=require('../dist/research-events-core'), CSV=require('../dist/research-import-csv');
const synthetic={
 football:[1,0,2,1,0,1,66],tennis:['Hard','WTA 500',1,5,8],badminton:['singles',2,18,19,1],tabletennis:[1,10,11,0],
 snooker:[3,73,1],chess:['black','300+3',1900,120,85,'D'],mma:[1,'Light',2,4,90,180],boxing:[2,3,3,0],
 muaythai:['Ring','Light','3',1,'W'],futsal:['flying','2',180,3,2],basketball:['A','Q2',23,19,20,21],
 volleyball:[3,4,12,20],beachvolleyball:['C','Final',2,5,10],baseball:['reliever','First',1,3],
 hockey:['powerPlay','3',180,1,0],americanfootball:['home',1],handball:['fewer','2',5,10],rugby:['union','2','away',7,2],cricket:['T20',0,2,'late',42,30,1]
};
const expected=[100,62.5,100,0,100,.5,50,100,100,1,115,60,50,9,20,100,50,3.5,8.4];
function make(s,n=1){
 const values=[s,'m'+n,'2024-05-01','Open','Alice','Bob','1',...synthetic[s]];
 return Object.fromEntries(E.defs[s].columns.map((k,i)=>[k,values[i]]));
}
for(const [i,s]of Object.keys(synthetic).entries())test('events '+s+' template, valid rate, filters, conflict and invalid date',()=>{
 const raw=make(s),headers=E.defs[s].columns;
 const f=CSV.parse(E.csv([headers,headers.map(k=>raw[k])]));
 const rows=E.build(s,f.rows).valid;
 assert.equal(rows.length,1);
 const result=E.analyze(s,rows).total;
 assert.equal(result.values[0].rate,expected[i]);
 assert.equal(E.analyze(s,rows,{from:'2024-06-01'}).total.n,0);
 const b=E.build(s,[raw,raw,{...raw,date:'2024-02-30'},{...raw,subject:'Bob'}]);
 assert.equal(b.valid.length,1);
 assert.equal(b.duplicates,1);
 assert.equal(b.invalid.length,2);
 assert.equal(E.build(s,[raw,{...raw,opponent:'Rob'}]).valid.length,0);
});
test('weighted totals, filter, zero denominator and unsafe formula',()=>{
 const x=make('tennis');
 const valid=E.build('tennis',[x,{...make('tennis',2),saved:0,faced:2,surface:'Clay'}]).valid;
 assert.equal(E.analyze('tennis',valid).total.values[0].rate,50);
 assert.equal(E.analyze('tennis',valid,{where:'surface',is:'Hard'}).total.values[0].rate,62.5);
 assert.equal(E.analyze('tennis',E.build('tennis',[{...x,saved:0,faced:0}]).valid).total.values[0].rate,null);
 assert.equal(E.build('tennis',[{...x,saved:9}]).valid.length,0);
 assert.equal(E.build('tennis',[x,{...x,setNo:0,unitId:'all'}]).valid.length,0);
 assert(E.csv([['=5']]).includes("'=5"));
});
for(const s of ['football','tennis','chess','americanfootball','cricket','basketball','baseball','mma','hockey'])test('licensed archive '+s,()=>{
 const f=require('path').resolve(__dirname,'../dist/research-data/events-'+s+'.json.gz');
 const data=JSON.parse(require('zlib').gunzipSync(require('fs').readFileSync(f)));
 assert.deepEqual(data.columns,E.defs[s].columns);
 const b=E.build(s,data.data.map(r=>Object.fromEntries(data.columns.map((k,j)=>[k,r[j]]))));
 assert.equal(b.invalid.length,0);
 assert.equal(b.valid.length,data.data.length);
 const {groups,total}=E.analyze(s,b.valid);
 assert.equal(groups.reduce((sum,x)=>sum+x.n,0),total.n);
 assert(total.matches>1);
 assert.equal(E.analyze(s,b.valid,{last:'5'}).total.matches,5);
});
