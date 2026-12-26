'use strict';
// Offline replay of the exact browser projection. No network, keys or DOM.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const context={window:{},Date,URL,URLSearchParams,Intl};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../dist/sports-daily.js'),'utf8'),context);
const S=context.window.RallybookSports;
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const view=S.badmintonDailyBoard(input);
if(process.argv.includes('--receipts')){
 const counts=Object.create(null);
 for(const [key,items] of [['published',view.rows],['review',view.review],['deduplicated',view.duplicates]]){
  for(const {provider} of items){
   counts[provider]??={published:0,review:0,deduplicated:0};
   counts[provider][key]++;
  }
 }
 process.stdout.write(JSON.stringify(counts));
}else{
 const rows=view.rows.map(row=>({...row,verifiedFresh:S.badmintonFreshPair(row,input.now)}));
 process.stdout.write(JSON.stringify({rows,review:view.review.length,duplicates:view.duplicates.length}));
}
