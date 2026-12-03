/* V8.4.54 public read-only research foundation; no private storage. */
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
const api={SPORTS,rowsFor,summarize,freshPrimary,validDate};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearch=api;
})(typeof globalThis!=='undefined'?globalThis:this);
