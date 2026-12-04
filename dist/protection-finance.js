(function(root){'use strict';
function calculate(input){
 const keys=['income','essentials','debtDue','reserveContribution','available','debt','reserve','reserveTarget','monthlySaving'];
 if(!input||keys.some(k=>!Number.isFinite(input[k])||input[k]<0||input[k]>1e9))return null;
 const required=input.essentials+input.debtDue+input.reserveContribution;
 const balance=input.income-required;
 const gap=Math.max(0,input.reserveTarget-input.reserve);
 const saving=Math.min(Math.max(0,balance),input.monthlySaving);
 return {required,balance,protectedCashGap:Math.max(0,required-input.available),reserveGap:gap,reserveProgress:input.reserveTarget?Math.min(100,100*input.reserve/input.reserveTarget):null,plannedSaving:saving,reserveMonths:gap===0?0:saving>0?Math.ceil(gap/saving):null,status:balance<0||input.available<input.essentials+input.debtDue?'stop':gap>0?'review':'maintain'};
}
function timeline(gap,saving,months){
 if(!Number.isFinite(gap)||gap<0||!Number.isFinite(saving)||saving<0||!Number.isInteger(months)||months<1||months>120)return [];
 return Array.from({length:months+1},(_,month)=>({month,remaining:Math.max(0,gap-saving*month)}));
}
const api={calculate,timeline};if(typeof module==='object'&&module.exports)module.exports=api;else root.ProtectionFinance=api;
})(globalThis);
