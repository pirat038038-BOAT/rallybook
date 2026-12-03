/* Football RC3: verified venue, regulation scores and observed pre-kickoff rank evidence. */
(function(root){
'use strict';
const dayOk=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
const stamp=s=>typeof s==='string'&&/(Z|[+-]\d{2}:\d{2})$/.test(s)?Date.parse(s):NaN;
const int=v=>Number.isSafeInteger(v)&&v>=0,positive=v=>int(v)&&v>0,teamId=v=>typeof v==='string'&&/^[1-9]\d*$/.test(v);
const scope=r=>JSON.stringify([r.gender,r.tableKey]);
function adapt(doc,P){
 const parsed=P.fromSports(doc,'football'),valid=new Map(parsed.rows.map(r=>[JSON.stringify([r.provider,r.id]),r])),rows=[],counts={base:parsed.rows.length,venue:0,neutral:0,regulation:0,rank:0,league:0},reasons={};const reject=k=>{reasons[k]=(reasons[k]||0)+1};
 for(const r of doc.matches){
  const v=valid.get(JSON.stringify([r.provider,r.id])),m=r.matchMetadata,a=String(r.aId),b=String(r.bId);
  if(!v)continue;
  if(r.provider!=='ESPN'){reject('non_ESPN');continue}if(!m){reject('missing_metadata');continue}if(m.provider!=='ESPN'||r.id!=='espn-football-'+m.eventId||!teamId(a)||!teamId(b)||a===b||!Array.isArray(m.teamIds)||m.teamIds.length!==2||m.teamIds[0]!==a||m.teamIds[1]!==b||m.start!==r.start){reject('identity_mismatch');continue}if(m.homeAwayVerified!==true||typeof m.neutralSite!=='boolean'){reject('venue_not_verified');continue}
  counts.venue++;if(m.neutralSite)counts.neutral++;
  const h=m.regulationHalves;
  if(h?.basis!=='ESPN explicit period IDs, regulation final'||JSON.stringify(h.periods)!=='[1,2]'||!Array.isArray(h.scores)||h.scores.length!==2||!h.scores.every(x=>Array.isArray(x)&&x.length===2&&x.every(int))){reject('missing_regulation_halves');continue}
  const x=h.scores[0][0]+h.scores[1][0],y=h.scores[0][1]+h.scores[1][1];
  if(!int(x)||!int(y)||x>30||y>30||Number(r.score[0])!==x||Number(r.score[1])!==y){reject('regulation_score_mismatch');continue}
  counts.regulation++;
  const keys=[...new Set((Array.isArray(r.tableKeys)?r.tableKeys:[]).filter(k=>typeof k==='string'&&/^ESPN\|soccer\/[a-zA-Z0-9._-]+\|\d{4}$/.test(k)))];
  if(keys.length!==1){reject('league_scope_missing_or_ambiguous');continue}counts.league++;
  const rank=r.preKickoffRanks,at=stamp(rank?.checkedAt),start=stamp(r.start);
  const ranks=rank?.basis==='observed_pre_kickoff'&&rank.tableKey===keys[0]&&rank.matchId===r.id&&rank.start===r.start&&typeof rank.source==='string'&&rank.source.trim()&&typeof rank.scope==='string'&&rank.scope.trim()&&typeof rank.season==='string'&&rank.season.trim()&&JSON.stringify(rank.teamIds)===JSON.stringify([a,b])&&Array.isArray(rank.ranks)&&rank.ranks.length===2&&rank.ranks.every(positive)&&rank.ranks[0]!==rank.ranks[1]&&Number.isFinite(at)&&at<start&&start-at<=7*86400000?rank.ranks.slice():null;
  if(ranks)counts.rank++;
  rows.push({...v,tableKey:keys[0],competition:r.competition||keys[0],neutral:m.neutralSite,goalsA:x,goalsB:y,ranks,rankCheckedAt:ranks?rank.checkedAt:null});
 }
 return {rows,counts,reasons,excluded:parsed.excluded,duplicates:parsed.duplicates};
}
function scopes(rows){const m=new Map();for(const r of rows){const k=scope(r),v=m.get(k)||{key:k,label:r.competition+' · '+r.gender+' · '+r.tableKey,n:0};v.n++;m.set(k,v)}return [...m.values()].sort((a,b)=>b.n-a.n||a.key.localeCompare(b.key))}
function venue(rows,q){
 if(!q.scope||!dayOk(q.before)||!q.team)throw Error('Invalid venue scope');
 const selected=rows.filter(r=>scope(r)===q.scope&&r.date<q.before&&(r.aKey===q.team||r.bKey===q.team)),groups=['home','away','neutral'].map(key=>({key,n:0,w:0,d:0,l:0,gf:0,ga:0,rankN:0}));
 const rankGroups=['higher ranked','lower ranked','unknown'].map(key=>({key,n:0,w:0,d:0,l:0}));
 for(const r of selected){const a=r.aKey===q.team,g=groups[r.neutral?2:a?0:1],gf=a?r.goalsA:r.goalsB,ga=a?r.goalsB:r.goalsA,rank=r.ranks,rg=rankGroups[!rank?2:rank[a?0:1]<rank[a?1:0]?0:1],out=gf>ga?'w':gf<ga?'l':'d';g.n++;g[out]++;g.gf+=gf;g.ga+=ga;if(rank)g.rankN++;rg.n++;rg[out]++}
 return {groups,rankGroups,n:selected.length};
}
function pmf(l){const p=[Math.exp(-l)];for(let i=1;i<=50;i++)p.push(p[i-1]*l/i);return p}
function dist(a,b,rho=0){
 if(![a,b].every(v=>typeof v==='number'&&Number.isFinite(v)&&v>=.05&&v<=8)||!Number.isFinite(rho)||Math.abs(rho)>.2)throw Error('Invalid goal model input');
 const A=pmf(a),B=pmf(b),out=[0,0,0];let total=0;
 const tau=(x,y)=>x===0&&y===0?1-a*b*rho:x===0&&y===1?1+a*rho:x===1&&y===0?1+b*rho:x===1&&y===1?1-rho:1;
 for(let x=0;x<A.length;x++)for(let y=0;y<B.length;y++){const t=tau(x,y);if(t<=0)return null;const p=A[x]*B[y]*t;total+=p;out[x>y?0:x<y?2:1]+=p}
 if(Math.abs(total-1)>1e-9)throw Error('Goal distribution mass');
 return out.map(v=>v/total);
}
function test(rows,q,M){
 if(!q.scope||!dayOk(q.from)||!dayOk(q.split)||!dayOk(q.to)||!(q.from<q.split&&q.split<=q.to))throw Error('Invalid football period');
 const all=rows.filter(r=>scope(r)===q.scope&&!r.neutral&&r.date>=q.from&&r.date<=q.to).sort((a,b)=>a.date.localeCompare(b.date)||a.id.localeCompare(b.id));
 const state=new Map(),pending=[],train=[],hold=[];let last='',n=0,ha=0,aa=0,skipped=0;
 const get=id=>state.get(id)||{hn:0,hf:0,hc:0,an:0,af:0,ac:0};
 function flush(){for(const r of pending){const a=get(r.aKey),b=get(r.bKey);state.set(r.aKey,{...a,hn:a.hn+1,hf:a.hf+r.goalsA,hc:a.hc+r.goalsB});state.set(r.bKey,{...b,an:b.an+1,af:b.af+r.goalsB,ac:b.ac+r.goalsA});ha+=r.goalsA;aa+=r.goalsB;n++}pending.length=0}
 const clamp=x=>Math.min(8,Math.max(.05,x)),shr=(s,n,prior)=>(s+5*prior)/(n+5);
 for(const r of all){if(r.date!==last){flush();last=r.date}const h=get(r.aKey),a=get(r.bKey);
  if(n>=20&&h.hn>=3&&a.an>=3){const H=(ha+20*1.4)/(n+20),A=(aa+20*1.1)/(n+20),la=clamp(shr(h.hf,h.hn,H)*shr(a.ac,a.an,H)/H),lb=clamp(shr(a.af,a.an,A)*shr(h.hc,h.hn,A)/A);
   const rec={id:r.id,date:r.date,a:r.a,b:r.b,lambdaA:la,lambdaB:lb,y:r.goalsA>r.goalsB?0:r.goalsA<r.goalsB?2:1};(r.date<q.split?train:hold).push(rec);
  }else if(r.date>=q.split)skipped++;
  pending.push(r);
 }
 const grid=[-.15,-.1,-.05,0,.05,.1,.15],candidates=[];
 for(const rho of grid){let ll=0,ok=true;for(const r of train){const p=dist(r.lambdaA,r.lambdaB,rho);if(!p){ok=false;break}ll-=Math.log(Math.max(1e-15,p[r.y]))}if(ok)candidates.push({rho,logloss:train.length?ll/train.length:null})}
 const chosen=train.length>=30?[...candidates].sort((a,b)=>a.logloss-b.logloss||Math.abs(a.rho)-Math.abs(b.rho)||a.rho-b.rho)[0]?.rho??0:0;
 // Invalid correction at unseen rates is explicitly recorded and falls back to independent Poisson.
 let fallback=0;const base=[],corrected=[];for(const r of hold){const p=dist(r.lambdaA,r.lambdaB,0),c=dist(r.lambdaA,r.lambdaB,chosen);if(!c)fallback++;base.push({...r,p});corrected.push({...r,p:c||p})}
 const models=hold.length>=20?[{name:'Independent Poisson',...M.metrics(base,3)},{name:'DC-style correction',...M.metrics(corrected,3)}]:[];
 return {count:all.length,trainN:train.length,testN:hold.length,skipped,rho:chosen,fallback,candidates,models,base,corrected};
}
const api={adapt,scopes,venue,dist,test};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchFootball=api;
})(typeof globalThis!=='undefined'?globalThis:this);
