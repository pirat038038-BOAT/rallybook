/* RC10 manual research sandbox. User assertions are never promoted into API evidence. */
(function(root){
'use strict';
const fields=['sport','provider','gender','discipline','id','date','aKey','bKey','a','b','winner'],sports=['tennis','football','basketball','volleyball','badminton'],MAX=5000;
const dayOk=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
const key=r=>JSON.stringify([r.sport,r.provider,r.id]),scope=r=>JSON.stringify([r.provider,r.gender,r.discipline]);
function preview(grid,today){
 if(!dayOk(today)||!Array.isArray(grid)||grid.length>MAX+1||!Array.isArray(grid[0]))throw Error('Invalid file or over 5000 rows');
 const head=grid[0].map(v=>String(v??'').replace(/^\uFEFF/,'').trim());
 if(head.length!==fields.length||new Set(head).size!==fields.length||fields.some(k=>!head.includes(k)))throw Error('Use exact template headers');
 const idx=fields.map(k=>head.indexOf(k)),issues=[],candidates=[],seen=new Map();
 for(let i=1;i<grid.length;i++){
  const row=grid[i];if(!Array.isArray(row)){issues.push({line:i+1,reason:'invalid_row'});continue}
  if(row.every(v=>String(v??'').trim()===''))continue;
  const r=Object.fromEntries(fields.map((k,j)=>[k,String(row[idx[j]]??'').trim()]));
  if(r.sport&&r.provider&&r.id){const k=key(r);seen.set(k,(seen.get(k)||0)+1)}
  if(row.length!==head.length||fields.some(k=>!r[k]||r[k].length>240||/[\x00-\x1f\x7f]/.test(r[k])||['[FORMULA NOT IMPORTED]','[INVALID CELL TYPE]'].includes(r[k]))){issues.push({line:i+1,reason:'missing_or_invalid_field'});continue}
  if(!sports.includes(r.sport)||!['men','women','mixed'].includes(r.gender)||!['singles','doubles','teams'].includes(r.discipline)||(['tennis','badminton'].includes(r.sport)?r.discipline==='teams'||r.gender==='mixed'&&r.discipline==='singles':r.discipline!=='teams')){issues.push({line:i+1,reason:'invalid_scope'});continue}
  if(!dayOk(r.date)||r.date>=today){issues.push({line:i+1,reason:'invalid_or_nonhistorical_date'});continue}
  if(r.aKey===r.bKey||!['1','2',...(r.sport==='football'?['draw']:[])].includes(r.winner)){issues.push({line:i+1,reason:'invalid_participants_or_outcome'});continue}
  candidates.push({...r,winner:r.winner==='draw'?'draw':Number(r.winner),line:i+1});
 }
 const rows=candidates.filter(r=>{if(seen.get(key(r))===1)return true;issues.push({line:r.line,reason:'duplicate_identity_all_excluded'});return false});
 return {rows,issues:issues.sort((a,b)=>a.line-b.line)};
}
function compare(manual,auto){
 if(!Array.isArray(manual)||manual.length>MAX||!auto||!sports.includes(auto.sport)||!Array.isArray(auto.rows))throw Error('Load a verified Performance sample first');
 const by=new Map();
 for(const r of auto.rows){const k=key({...r,sport:auto.sport}),a=by.get(k)||[];a.push(r);by.set(k,a)}
 return manual.map(r=>{
  let status='not_in_loaded_sample',basis='none',actual=null;
  if(r.sport!==auto.sport)status='different_sport';
  else{const hits=by.get(key(r))||[];
   if(hits.length>1)status='ambiguous_auto_identity';
   else if(hits.length===1){const a=hits[0];actual=a.winner;
    if(scope(r)!==scope(a)||r.date!==a.date)status='scope_or_date_conflict';
    else{const same=r.aKey===a.aKey&&r.bKey===a.bKey,flip=r.aKey===a.bKey&&r.bKey===a.aKey;
     if(!same&&!flip)status='participant_conflict';
     else{basis=flip?'reversed':'same';actual=flip&&a.winner!=='draw'?3-a.winner:a.winner;status=r.winner===actual?'agrees_with_loaded_sample':'outcome_conflict'}
    }
   }
  }
  return {...r,status,basis,autoWinner:actual};
 });
}
function run(rows,q,M,G){
 if(!Array.isArray(rows)||rows.length>MAX)throw Error('Invalid manual sample');
 const selected=rows.filter(r=>r.sport===q.sport&&scope(r)===q.scope);
 return M.compare(selected,{...q,advanced:true,recent:10,surface:''},G);
}
const api={fields,sports,MAX,preview,compare,run,scope};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchManual=api;
})(typeof globalThis!=='undefined'?globalThis:this);
