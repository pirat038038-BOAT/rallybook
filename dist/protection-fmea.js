(function(root){'use strict';
function evaluate(s,o,d,critical=false){
if(![s,o,d].every(n=>Number.isInteger(n)&&n>=1&&n<=10))return null;
const rpn=s*o*d;
return {rpn,priority:critical||s>=9?'immediate':rpn>=200?'high':rpn>=80?'review':'monitor'};
}
function compare(before,after){if(!before||!after)return null;return {difference:before.rpn-after.rpn,percent:Math.round((before.rpn-after.rpn)/before.rpn*10000)/100};}
function controlStatus(record,today){
 if(!record||!record.before||typeof record.due!=='string'||typeof today!=='string')return null;
 const overdue=record.due<today&&!record.verified;
 return {overdue,priority:record.before.priority,verified:!!record.verified,status:record.verified?'verified':overdue?'overdue':record.implemented?'awaiting_review':'planned'};
}
function verify(record,scores,evidence,date){
 if(!record||!record.implemented||typeof evidence!=='string'||!evidence.trim()||evidence.length>500||!/^\d{4}-\d{2}-\d{2}$/.test(date)||date<record.implemented||!Array.isArray(scores)||scores.length!==3)return null;
 const result=evaluate(...scores,record.critical===true);
 if(!result)return null;
 return {date,evidence:evidence.trim(),scores:[...scores],result};
}
const api={evaluate,compare,controlStatus,verify};if(typeof module==='object'&&module.exports)module.exports=api;else root.ProtectionFMEA=api;
})(globalThis);
