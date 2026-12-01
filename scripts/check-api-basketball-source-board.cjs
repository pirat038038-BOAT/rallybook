const fs=require('fs'),vm=require('vm'),assert=require('assert');
const c={window:{},Intl,Date,Set,URLSearchParams};vm.createContext(c);
vm.runInContext(fs.readFileSync('dist/sports-daily.js','utf8'),c);
const render=c.window.RallybookSports.apiBasketballBoard,date='2026-12-01';
const row={id:'api-basketball-10',provider:'API-Basketball',date,a:'<Alpha>',b:'Beta',status:'completed',score:[80,60],periodScores:[[20,20,20,20],[15,15,15,15]],canonicalId:'m1',mappingStatus:'matched'};
const doc={sport:'basketball',provider:'API-Basketball',sourceOnly:true,date,checkedAt:'2026-12-01T03:00:00Z',matches:[row,{...row,id:'api-basketball-11',canonicalId:null,mappingStatus:'participant_or_competition_unresolved'},row]};
const html=render(doc,date);
assert(html.includes('2 นัด'));assert(html.includes('ตรงกับตารางหลัก 1 นัด'));assert(html.includes('ยังไม่ยืนยันการจับคู่ 1 นัด'));assert(html.includes('&lt;Alpha&gt;'));assert(html.includes('80 : 60'));assert(html.includes('Q4 20:15'));assert(!html.includes('<Alpha>'));assert.equal(render(doc,'2026-12-02'),'');assert.equal(render({...doc,sourceOnly:false},date),'');
console.log('PASS: separate API source board, unique IDs, cross-source counts, escaped team names, periods and date binding');
