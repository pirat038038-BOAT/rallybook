(function(root){'use strict';
function evaluate(s,o,d,critical=false){
if(![s,o,d].every(n=>Number.isInteger(n)&&n>=1&&n<=10))return null;
const rpn=s*o*d;
return {rpn,priority:critical||s>=9?'immediate':rpn>=200?'high':rpn>=80?'review':'monitor'};
}
function compare(before,after){if(!before||!after)return null;return {difference:before.rpn-after.rpn,percent:Math.round((before.rpn-after.rpn)/before.rpn*10000)/100};}
const api={evaluate,compare};if(typeof module==='object'&&module.exports)module.exports=api;else root.ProtectionFMEA=api;
})(globalThis);
