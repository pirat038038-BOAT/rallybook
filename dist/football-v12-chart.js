'use strict';
// Football V12.5: match-bound historical chart series, no current-rank fallback.
(function(root){
const token=v=>v!=null&&typeof v!=='boolean'&&!['','0','-1','-2','null','undefined','None'].includes(String(v));
const stamp=v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(v)?Date.parse(v):NaN;
const identity=r=>!r||r.sourceConflicts||r.supplemental||r.kickoffConfirmed===false||!Number.isFinite(stamp(r.start))||![r.id,r.aId,r.bId,r.provider,r.competition,r.date].every(token)||String(r.aId)===String(r.bId)?null:JSON.stringify([String(r.id),r.provider,String(r.aId),String(r.bId),r.start,r.date,r.competition,r.country??null,r.gender??null,r.discipline??null]);
const rankScope=v=>JSON.stringify([v.provider,v.season,v.league??null,v.scope??null,v.group??null,v.conference??null,v.split??null]);
function rank(v,kick){return v&&Number.isSafeInteger(v.rank)&&v.rank>0&&v.provider&&v.source&&v.season&&(v.league||v.scope)&&Number.isFinite(stamp(v.checkedAt))&&stamp(v.effectiveAt??v.checkedAt)<=stamp(v.checkedAt)&&stamp(v.checkedAt)<kick?v:null}
function quote(p,r){
 const info=p?.priceInfo, phase=String(info?.phase||'').toLowerCase();
 if(!p||p.start!==r.start||!info||!(stamp(info.checkedAt)<stamp(r.start))||info.inPlay===true||['live','inplay','in_play'].includes(phase)||!(info.inPlay===false||['prematch','pre_match','pregame','open','opening','close','closing'].includes(phase))||!Array.isArray(p.prices)||p.prices.length!==2||!p.prices.every(v=>typeof v==='number'&&Number.isFinite(v)&&v>1))return null;
 return p;
}
function model(history,overlay){
 if(!Array.isArray(history?.matches)||overlay?.sport!=='football'||overlay.version!==1||!Array.isArray(overlay.entries))throw Error('Invalid football archives');
 const counts=new Map(), entries=new Map(), duplicate=new Set(), teams=new Map(), rows=[];
 for(const r of history.matches)if(token(r?.id)){const k=String(r.id);counts.set(k,(counts.get(k)||0)+1)}
 for(const e of overlay.entries){if(typeof e?.identity!=='string')continue;if(entries.has(e.identity))duplicate.add(e.identity);else entries.set(e.identity,e)}
 for(const r of history.matches){
  const key=identity(r);
  if(!key||counts.get(String(r.id))!==1||r.status!=='completed'||![1,2,'draw'].includes(r.winner)||!Array.isArray(r.score)||r.score.length!==2||!r.score.every(v=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0||typeof v==='string'&&/^\d{1,6}$/.test(v)))continue;
  const e=duplicate.has(key)?null:entries.get(key), valid=e&&String(e.id)===String(r.id);
  const ranks=[0,1].map(i=>valid&&!e.rankConflicts?.[i]?rank(e.ranks?.[i],stamp(r.start)):null);
  const p=valid&&!e.prematchConflict?quote(e.prematch,r):null;
  const comparable=!!(ranks[0]&&ranks[1]&&rankScope(ranks[0])===rankScope(ranks[1]));
  const scope=JSON.stringify([r.country??null,r.competition,r.gender??null]);
  const keys=[r.aId,r.bId].map(id=>JSON.stringify([r.provider,String(id)]));
  for(const [i,k] of keys.entries()){if(!teams.has(k))teams.set(k,{key:k,name:String((i?r.b:r.a)||[r.aId,r.bId][i]),provider:r.provider,scopes:new Map()});teams.get(k).scopes.set(scope,[r.country,r.competition,r.gender].filter(Boolean).join(' · '))}
  rows.push({r,keys,scope,ranks,p,comparable});
 }
 return {rows,teams};
}
function select(m,key,scope,limit){
 return m.rows.filter(v=>v.keys.includes(key)&&v.scope===scope).sort((a,b)=>stamp(b.r.start)-stamp(a.r.start)||String(a.r.id).localeCompare(String(b.r.id))).slice(0,limit).reverse().map(v=>{
 const i=v.keys.indexOf(key),a=v.ranks[i],b=v.ranks[1-i],r=v.r;
 return {id:r.id,date:r.date,start:r.start,opponent:i?r.a:r.b,side:i?'B':'A',result:r.winner==='draw'?'D':r.winner===i+1?'W':'L',score:[r.score[i],r.score[1-i]].join(' – '),own:a?.rank??null,opponentRank:b?.rank??null,gap:v.comparable?b.rank-a.rank:null,ownScope:a?rankScope(a):null,opponentScope:b?rankScope(b):null,ownRankAt:a?.checkedAt??null,opponentRankAt:b?.checkedAt??null,ownOdds:v.p?.prices[i]??null,opponentOdds:v.p?.prices[1-i]??null,oddsAt:v.p?.priceInfo.checkedAt??null};
 });
}
const api={identity,rank,quote,model,select};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.FootballV12Chart=api;
})(typeof globalThis!=='undefined'?globalThis:this);
