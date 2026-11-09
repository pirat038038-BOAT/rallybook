const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert');
(async()=>{let interval,events=[],next,fail=false;const status={firstChild:{textContent:''}},c={window:{addEventListener(){},dispatchEvent(e){events.push(e.type)}},document:{hidden:false,addEventListener(){},getElementById(){return status}},setInterval(fn,ms){interval=ms},CustomEvent:class{constructor(type){this.type=type}},structuredClone,Intl,Date,fetch:async()=>{if(fail)throw Error('offline');return {ok:true,json:async()=>next}}};
vm.createContext(c);vm.runInContext(fs.readFileSync(path.join(__dirname,'../dist/set-details.js'),'utf8'),c);const api=c.window.RallybookSetDetails;
next={updatedAt:'2026-11-02T20:00:00+07:00',matches:{one:{id:'one'}}};await api.getIndex();assert.equal(interval,300000);
next={updatedAt:'2026-11-02T21:00:00+07:00',matches:{one:{id:'one'},two:{id:'two'}}};assert.equal(await api.checkForUpdates(true),true);assert.equal(events[0],'rallybook:stats-updated');assert.equal(Object.keys((await api.getIndex()).matches).length,2);
assert.equal(await api.checkForUpdates(true),false);assert.equal(events.length,1);
next={updatedAt:'2026-11-02T22:00:00+07:00',matches:{}};assert.equal(await api.checkForUpdates(true),false);assert.equal(Object.keys((await api.getIndex()).matches).length,2);
fail=true;assert.equal(await api.checkForUpdates(true),false);assert.equal(Object.keys((await api.getIndex()).matches).length,2);assert(status.firstChild.textContent.includes('ข้อมูลล่าสุด'));
console.log('Auto-update interval, changed-data notification and last-good-data preservation checks passed');})().catch(e=>{console.error(e);process.exit(1)});
