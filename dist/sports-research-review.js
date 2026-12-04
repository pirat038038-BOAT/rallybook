/* RC12: review is a local annotation, never an API correction. */
(function(root){
'use strict';
const decisions=['pending','reviewed','request_source_check','exclude_from_manual_sandbox'];
function select(rows,q={},notes=new Map()){
 const query=String(q.search||'').trim().toLowerCase(),status=q.status||'',decision=q.decision||'';
 return rows.map(r=>({...r,decision:notes.get(r.line)?.decision||'pending',note:notes.get(r.line)?.note||''})).filter(r=>(!status||r.status===status)&&(!decision||r.decision===decision)&&(!query||[r.id,r.provider,r.a,r.b,r.sport,r.line].some(v=>String(v).toLowerCase().includes(query))));
}
function annotate(rows,notes,line,decision,note){
 if(!Number.isSafeInteger(line)||!rows.some(r=>r.line===line)||!decisions.includes(decision)||typeof note!=='string'||note.length>500||/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(note))throw Error('Invalid review annotation');
 const out=new Map(notes);if(decision==='pending'&&!note.trim())out.delete(line);else out.set(line,{decision,note:note.trim()});return out;
}
function sandbox(rows,notes){return rows.filter(r=>notes.get(r.line)?.decision!=='exclude_from_manual_sandbox')}
function summary(rows,notes){const status={},decision={};for(const r of select(rows,{},notes)){status[r.status]=(status[r.status]||0)+1;decision[r.decision]=(decision[r.decision]||0)+1}return {status,decision}}
const api={decisions,select,annotate,sandbox,summary};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchReview=api;
})(typeof globalThis!=='undefined'?globalThis:this);
