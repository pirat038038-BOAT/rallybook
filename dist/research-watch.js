(function(root){
'use strict';
const key='rallybook.study.watch.v1';
function list(){
 try{
  const a=JSON.parse(localStorage.getItem(key)||'[]');
  return Array.isArray(a)?a.filter(x=>x&&typeof x.params==='string'&&typeof x.id==='string'&&typeof x.label==='string'&&Number.isFinite(x.limit)).slice(0,30):[];
 }catch{return []}
}
function save(item){
 const next=[item,...list().filter(r=>r.id!==item.id)];
 if(next.length>30)throw Error('บันทึกเต็ม 30 รายการ ลบรายการเดิมก่อน');
 localStorage.setItem(key,JSON.stringify(next));
}
function drop(id){localStorage.setItem(key,JSON.stringify(list().filter(x=>x.id!==id)))}
function check(t){
 const value={wins:t.rate,n:t.n,prices:t.prices,average:t.total}[this.metric];
 return t.n&&Number.isFinite(value)?(this.direction==='under'?value<=this.limit:value>=this.limit):null;
}
function message(item,status){
 return (status==null?'ไม่มีฐาน':status?'ตรงเงื่อนไข':'ยังไม่ตรง')+' · '+item.label;
}
root.ResearchWatch={list,save,drop,check,message};
})(globalThis);
