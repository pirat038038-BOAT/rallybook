// UTF-8 CSV, rows sharing an identical match may carry distinct markets.
(function(root){
'use strict';
const node=typeof module!=='undefined'&&module.exports;
const Q=node?require('./research-archive'):root.ResearchArchive;
const C=node?require('./research-deep-core'):root.ResearchDeep;
const provider='CSV · ไฟล์ในเครื่อง';
const required=['sport','id','date','league','a','b','scoreA','scoreB','outcome'];
const headers=[...required,'aId','bId','season','home','periods','country','gender','discipline','level','round','surface','category','method',
 'market','book','line','unit','openPrices','closePrices','prices'];
const points=v=>/^\d{1,5}(?:\.5)?$/.test(v)?Number(v):NaN;
const norm=v=>v.normalize('NFC').toLowerCase().trim();
function convert(x,s){
 const get=k=>x[k]||'';
 if(get('sport')!==s||!C.validDay(x.date)||x.date>new Date(Date.now()+25200000).toISOString().slice(0,10)||
    !['league','id','a','b'].every(k=>get(k))||norm(x.a)===norm(x.b)||
    Object.entries(x).some(([k,v])=>v.length>480||/[<>\u0000-\u001f]/.test(v)||/^[=+@-]/.test(v)&&k!=='line'))return;
 const r={provider,historical:true,quotes:[],periods:[],start:'',time:''};
 for(const k of ['id','date','a','b','league','country','gender','discipline','home','method','season','surface','level','round','category'])r[k]=get(k);
 if(!['','a','b','neutral','unknown'].includes(r.home))return;
 const key=k=>JSON.stringify([provider,s,r.gender,r.discipline,get(k+'Id')||norm(r[k])]);
 r.ak=key('a');r.bk=key('b');
 if(r.ak===r.bk)return;
 if(s==='chess'){r.sideA='white';r.sideB='black'}
 const fight=['mma','muaythai','boxing'].includes(s);
 if(fight&&(x.scoreA||x.scoreB))return;
 r.score=fight?null:[points(x.scoreA),points(x.scoreB)];
 if(get('outcome')&&!['A','B','D'].includes(x.outcome))return;
 r.outcome=({A:'w',B:'l',D:'d'})[x.outcome]||'';
 if(!Q.scoreOK(s,r))return;
 if(s==='chess'&&r.outcome&&r.outcome!==({0:'l',0.5:'d',1:'w'})[r.score[0]])return;
 if(get('periods')){
  r.periods=x.periods.split('|').map(v=>v.split(':').map(points));
  if(!Q.validPeriods(s,r).length)return;
 }
 const m=get('market');
 if(m||get('openPrices')||get('closePrices')||get('prices')||get('book')||get('line')||get('unit')){
  if(!Object.hasOwn(Q.lengths,m)||!get('book'))return;
  const line=get('line')===''?null:/^[+-]?\d+(\.\d+)?$/.test(x.line)?Number(x.line):NaN;
  const unit=get('unit')||null;
  if(unit&&(!['ah','ou'].includes(m)||!C.sets(s)||!C.value({r,flip:false},s,'ft',unit)))return;
  if(C.sets(s)&&['ah','ou'].includes(m)&&!unit)return;
  for(const [col,phase] of [['openPrices','archiveOpen'],['closePrices','archiveClose'],['prices','archiveSnapshot']]){
   if(!get(col))continue;
   const values=x[col].split('|');
   if(values.some(v=>!/^\d+(\.\d+)?$/.test(v)))return;
   const q={market:m,book:x.book,phase,unit,line,period:'ft',at:null,prices:values.map(Number)};
   if(!Q.validQuote(q))return;
   r.quotes.push(q);
  }
  if(!r.quotes.length)return;
 }
 return r;
}
function build(s,files){
 const seen=new Map(),keys=new Map();
 let read=0,bad=0;
 for(const file of files){
  if(!required.every(k=>file.headers.includes(k))||file.headers.some(k=>!headers.includes(k)))throw Error('ใช้หัวตารางตามแม่แบบ CSV ของ Rallybook');
  for(const x of file.rows){
   read++;
   const r=convert(x,s);
   if(!r){bad++;continue}
   const pair=JSON.stringify([r.date,norm(r.league),r.round,[r.ak,r.bk].sort()]);
   const prev=seen.get(r.id);
   // A result conflict or a contradictory price at one slot quarantines this ID.
   // Different bookmakers, lines, markets and phases are separate observations.
   const signature=JSON.stringify({...r,quotes:[]});
   if(prev===undefined)seen.set(r.id,{r,signature,slots:new Map(),accepted:0});
   const group=seen.get(r.id);
   if(group){
    if(group.signature!==signature)seen.set(r.id,null);
    else{
     const before=group.slots.size;
     for(const q of r.quotes){
      const slot=JSON.stringify([q.book,q.market,q.period,q.phase,q.unit,q.line]);
      const old=group.slots.get(slot);
      if(old&&JSON.stringify(old.prices)!==JSON.stringify(q.prices)){seen.set(r.id,null);break}
      group.slots.set(slot,q);
     }
     if(!group.accepted||before!==group.slots.size)group.accepted++;
    }
   }
   if(keys.has(pair)&&keys.get(pair)!==r.id){
    seen.set(keys.get(pair),null);seen.set(r.id,null);
   }else keys.set(pair,r.id);
  }
 }
 const groups=[...seen.values()].filter(Boolean);
 const accepted=groups.reduce((n,g)=>n+g.accepted,0);
 const input=groups.map(g=>({...g.r,quotes:[...g.slots.values()]}));
 const rows=input.length?Q.normalize({sport:s,rows:input,sources:[]},s).rows:[];
 const summary=[['นัดที่ใช้',rows.length],['มีราคาครบทุกฝั่ง',rows.filter(r=>r.quotes.length).length],
  ['มีสกอร์รายช่วง',rows.filter(r=>r.periods.length).length],['แถวที่นำมาใช้',accepted],['ข้อมูลไม่ถูกต้อง',bad],['แถวซ้ำหรือขัดแย้ง',read-bad-accepted]];
 return {provider,read,accepted,rejected:read-accepted,rows,summary};
}
const api={headers,build,convert};
if(node)module.exports=api;
else root.ResearchImportUniversal=api;
})(globalThis);
