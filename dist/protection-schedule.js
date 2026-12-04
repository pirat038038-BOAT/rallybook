(function(root){'use strict';
function validDate(s){if(typeof s!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(s))return false;const d=new Date(s+'T00:00:00Z');return Number.isFinite(+d)&&d.toISOString().slice(0,10)===s;}
function occurrences(task,start,end){
 if(!task||!validDate(task.start)||!validDate(start)||!validDate(end)||start>end||!['once','daily','weekly','monthly','yearly'].includes(task.repeat))return [];
 const a=new Date(start+'T00:00:00Z'),b=new Date(end+'T00:00:00Z'),base=new Date(task.start+'T00:00:00Z'),out=[];
 if((b-a)/86400000>366)return [];
 for(let d=new Date(a);d<=b;d.setUTCDate(d.getUTCDate()+1)){
 if(d<base)continue;
 const last=new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).getUTCDate(),day=Math.min(base.getUTCDate(),last);
 const match=task.repeat==='once'?+d===+base:task.repeat==='daily'?true:task.repeat==='weekly'?((d-base)/86400000)%7===0:task.repeat==='monthly'?d.getUTCDate()===day:d.getUTCMonth()===base.getUTCMonth()&&d.getUTCDate()===day;
 if(match)out.push(d.toISOString().slice(0,10));
 }return out;
}
function status(date,time,now,done){return done?'done':date+'T'+time<now?'overdue':date===now.slice(0,10)?'today':'upcoming';}
const api={validDate,occurrences,status};if(typeof module==='object'&&module.exports)module.exports=api;else root.ProtectionSchedule=api;
})(globalThis);
