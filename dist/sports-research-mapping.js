/* RC11 explicit column mapping. No guessing identity, result or dates. */
(function(root){
'use strict';
const fields=['sport','provider','gender','discipline','id','date','aKey','bKey','a','b','winner'];
const aliases=[['sport','กีฬา'],['provider','source','แหล่งข้อมูล'],['gender','เพศ'],['discipline','category','ประเภทการแข่งขัน'],['id','match id','matchid','รหัสการแข่งขัน'],['date','match date','วันที่'],['akey','a key','a id','side a id','รหัส a'],['bkey','b key','b id','side b id','รหัส b'],['a','name a','player a','team a','ชื่อ a'],['b','name b','player b','team b','ชื่อ b'],['winner','result','ผู้ชนะ','ผลการแข่งขัน']];
const norm=v=>typeof v==='string'?v.replace(/^\uFEFF/,'').trim().toLowerCase():'';
function guess(head){return aliases.map(a=>{const hits=head.map((v,i)=>a.includes(norm(v))?i:-1).filter(i=>i>=0);return hits.length===1?hits[0]:-1})}
function remap(grid,h,map,date1904=false){
 if(!Array.isArray(grid)||grid.length>5100||!Number.isInteger(h)||h<0||h>=grid.length||!Array.isArray(grid[h])||grid[h].length>100||!Array.isArray(map)||map.length!==fields.length||new Set(map).size!==map.length||map.some(i=>!Number.isInteger(i)||i<0||i>=grid[h].length))throw Error('Select a unique source column for every field');
 const rows=[fields],lineNumbers=[];
 for(let i=h+1;i<grid.length;i++){
  const raw=grid[i];if(!Array.isArray(raw)||raw.length>100)throw Error('Invalid source row');
  if(raw.every(v=>v==null||v===''))continue;
  if(rows.length>5000)throw Error('Maximum 5000 data rows');
  rows.push(map.map((j,k)=>{const v=raw[j];if(v&&typeof v==='object'){
   const s=v.number;if(typeof s!=='string'||! /^\d+$/.test(s)||!Number.isSafeInteger(Number(s)))return '[INVALID CELL TYPE]';
   if(fields[k]==='date'){const n=Number(s);if(n<(date1904?0:61)||n>2958465)return '[INVALID CELL TYPE]';try{return new Date(Date.UTC(date1904?1904:1899,date1904?0:11,date1904?1:30)+n*86400000).toISOString().slice(0,10)}catch{return '[INVALID CELL TYPE]'}}
   // Numeric IDs may have lost leading zeroes/precision: require text ID columns.
   return fields[k]==='winner'?s:'[INVALID CELL TYPE]';
  }return v??''}));lineNumbers.push(i+1);
 }
 return {rows,lineNumbers};
}
const api={fields,guess,remap};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchMapping=api;
})(typeof globalThis!=='undefined'?globalThis:this);
