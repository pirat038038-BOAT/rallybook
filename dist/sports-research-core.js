/* V8.4.55 public read-only research foundation; no private storage. */
(function(root){
'use strict';
const SPORTS={tennis:'เทนนิส',football:'ฟุตบอล',basketball:'บาสเกตบอล',volleyball:'วอลเลย์บอล',badminton:'แบดมินตัน'};
const count=v=>Number.isSafeInteger(v)&&v>=0?v:null;
const validDate=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
const stamp=v=>typeof v==='string'&&/(Z|[+-]\d{2}:\d{2})$/.test(v)&&Number.isFinite(Date.parse(v))?Date.parse(v):null;
const pct=(n,d)=>n!==null&&d!==null&&d>0&&n<=d?100*n/d:null;
function rowsFor(sport,docs,from,to){
 if(!Object.hasOwn(SPORTS,sport)||!validDate(from)||!validDate(to)||from>to)throw Error('Invalid scope or dates');
 const index=sport==='tennis'?docs.tennis?.dates:docs.sports?.sports?.[sport]?.dates;
 if(!index||typeof index!=='object'||Array.isArray(index))return null;
 return Object.entries(index).filter(([date])=>validDate(date)&&date>=from&&date<=to).sort(([a],[b])=>a.localeCompare(b)).map(([date,r])=>{
  const matches=count(r?.matches);let priced=null,checked=null;
  if(sport==='tennis'){const n=count(r?.priced);if(matches!==null&&n!==null&&n<=matches)priced=n}
  else{
   const e=docs.enrichment?.dates?.[sport]?.[date],n=count(e?.pricedMatches);
   checked=stamp(r?.checkedAt);
   const source=stamp(e?.sourceUpdatedAt),enriched=stamp(e?.enrichedAt);
   if(matches!==null&&count(e?.matches)===matches&&n!==null&&n<=matches&&checked!==null&&source===checked&&enriched!==null&&enriched>=source)priced=n;
  }
  return {date,matches,priced,coverage:pct(priced,matches),checked};
 });
}
function summarize(rows){
 if(rows===null)return {days:null,matches:null,priced:null,coverage:null,priceDays:null,priceDenominator:null};
 const known=rows.filter(r=>r.matches!==null),priceRows=known.filter(r=>r.priced!==null);
 const sum=(a,k)=>a.reduce((s,r)=>s+r[k],0);
 const total=rows.length&&known.length===rows.length?sum(known,'matches'):null;
 const priceDenominator=priceRows.length?sum(priceRows,'matches'):null;
 const priced=priceRows.length?sum(priceRows,'priced'):null;
 return {days:rows.length,matches:total,priced,priceDays:priceRows.length,priceDenominator,coverage:priceRows.length===rows.length?pct(priced,total):null};
}
function freshPrimary(sport,health,date,now){
 const report=health?.oddsFreshness,market=sport==='football'?'1x2':'moneyline',r=report?.sports?.[sport],m=r?.markets?.[market],generated=stamp(report?.generatedAt);
 if(report?.date!==date||generated===null||!Number.isFinite(now)||now<generated||now-generated>3600000)return {market,matches:null,complete:null,coverage:null,generated};
 const matches=count(r?.matches),n=count(m?.matchesWithCompleteFreshPrices),coverage=pct(n,matches);
 return {market,matches,complete:coverage===null?null:n,coverage,generated};
}
// Calendar days not indexed are explicit unknowns, never zero fixtures.
function quality(sport,docs,from,to,period='day'){
 if(!['day','week','month'].includes(period))throw Error('Invalid period');
 const rows=rowsFor(sport,docs,from,to),start=Date.parse(from+'T00:00:00Z'),end=Date.parse(to+'T00:00:00Z');
 if((end-start)/86400000>=3660)throw Error('Date range exceeds 3660 days');
 const byDate=new Map((rows||[]).map(r=>[r.date,r])),groups=new Map();
 for(let t=start;t<=end;t+=86400000){
  const d=new Date(t),date=d.toISOString().slice(0,10);
  const key=period==='month'?date.slice(0,7):period==='week'?new Date(t-((d.getUTCDay()+6)%7)*86400000).toISOString().slice(0,10):date;
  const g=groups.get(key)||{period:key,expectedDays:0,rows:[],missingDays:0,invalidCountDays:0,missingPriceDays:0};
  g.expectedDays++;const r=byDate.get(date);
  if(!r)g.missingDays++;
  else {g.rows.push(r);if(r.matches===null)g.invalidCountDays++;if(r.priced===null)g.missingPriceDays++}
  groups.set(key,g);
 }
 const target=sport==='tennis'?90:80;
 return [...groups.values()].map(g=>{
  const s=summarize(rows===null?null:g.rows);
  const needed=s.coverage!==null?Math.max(0,Math.ceil(s.matches*target/100)-s.priced):null;
  return {period:g.period,expectedDays:g.expectedDays,indexedDays:rows===null?null:g.rows.length,missingDays:rows===null?null:g.missingDays,invalidCountDays:rows===null?null:g.invalidCountDays,missingPriceDays:rows===null?null:g.missingPriceDays,matches:s.matches,priced:s.priced,priceDenominator:s.priceDenominator,coverage:s.coverage,target,needed,indexAvailable:rows!==null};
 });
}
function qualityCSV(rows){
 const fields=['period','expectedDays','indexedDays','missingDays','invalidCountDays','missingPriceDays','matches','priced','priceDenominator','coverage','target','needed','indexAvailable'];
 const cell=v=>v===null||v===undefined?'':typeof v==='number'?String(v):String(v).replace(/^[=+\-@\t\r]/,"'const api={SPORTS,rowsFor,summarize,freshPrimary,validDate};");
 // Only generated ISO period keys, boolean and numeric values; quote every cell.
 return '\uFEFF'+[fields.join(','),...rows.map(r=>fields.map(k=>'"'+cell(r[k]).replace(/"/g,'""')+'"').join(','))].join('\r\n')+'\r\n';
}
const api={SPORTS,rowsFor,summarize,freshPrimary,validDate,quality,qualityCSV};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearch=api;
})(typeof globalThis!=='undefined'?globalThis:this);
