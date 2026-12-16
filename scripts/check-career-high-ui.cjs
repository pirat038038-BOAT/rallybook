const fs=require('fs'),vm=require('vm'),assert=require('assert');
const url='https://www.tennisexplorer.com/player/heliovaara/';
const player={id:7,name:'Harri Heliövaara',explorerUrl:url,birthDate:'1989-06-04'};
const womenUrl='https://www.tennisexplorer.com/player/women-test/';
const data={players:{'women:8':{name:'Women Test',explorerUrl:womenUrl,source:'https://www.wtatennis.com/players/8/women-test/stats',provider:'WTA',checkedAt:'2026-12-01',records:{singles:{rank:4,date:'2024-10-28'}}}},explorerPlayers:{[url]:{source:url,name:player.name,tour:'men',birthDate:player.birthDate,provider:'TennisExplorer',checkedAt:'2026-12-09',records:{singles:{rank:194,date:null,observedHigh:{rank:194,date:'2026-01-05'}},doubles:{rank:1,date:null}}}}};
const archiveUrl='https://www.tennisexplorer.com/player/archive-only/';
const archivePlayer={id:10,name:'Archive Player',explorerUrl:archiveUrl};
data.archiveBestPlayers={[archiveUrl]:{name:'Player Archive',tour:'men',source:archiveUrl,records:{singles:{rank:80,date:'2026-04-06'}}}};
const context={window:{},document:{addEventListener(){},createElement(tag){assert.equal(tag,'span');return {textContent:'',title:''}}},players:[{id:8,name:'Women Test',explorerUrl:womenUrl}],malePlayers:[player],Intl,Date,fetch:async()=>({ok:true,json:async()=>data})};
vm.createContext(context);vm.runInContext(fs.readFileSync('dist/career-high-resolver.js','utf8'),context);vm.runInContext(fs.readFileSync('dist/profile.js','utf8'),context);
(async()=>{
 const p=context.window.RallybookProfile;
 const cells=[p.careerHigh(player,'men','singles','rank'),p.careerHigh(player,'men','doubles','rank'),p.careerHigh(player,'men','doubles','date'),p.careerHigh({id:8},'women','singles','rank'),p.careerHigh({id:8},'women','singles','date'),p.careerHigh({id:9,explorerUrl:url,birthDate:'1990-01-01'},'men','singles','rank'),p.careerHigh(player,'men','singles','date'),p.careerHigh(archivePlayer,'men','singles','rank'),p.careerHigh(archivePlayer,'men','singles','date'),p.careerHigh({...archivePlayer,name:'Wrong Player'},'men','singles','rank')];
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(cells[0].textContent,'#194');assert.equal(cells[1].textContent,'#1');assert.equal(cells[2].textContent,'ต้นทางไม่ระบุวันที่');assert.equal(cells[3].textContent,'#4');assert(cells[4].textContent.includes('2024'));assert.equal(cells[5].textContent,'ยังไม่มีข้อมูลยืนยัน');
 assert(cells[6].textContent.includes('2026')&&cells[6].textContent.includes('พบในคลัง'));assert(cells[6].title.includes('ไม่ยืนยันวันแรก'));assert(cells[0].title.includes('TennisExplorer'));assert(cells.every(c=>!c.href));
 assert.equal(cells[7].textContent,'#80 (ดีที่สุดในคลัง)');assert(cells[7].title.includes('ไม่ยืนยันอันดับสูงสุด'));assert(cells[8].textContent.includes('พบในคลัง'));assert.equal(cells[9].textContent,'ยังไม่มีข้อมูลยืนยัน');
 console.log('Inline career highs: exact source, no external navigation, no fabricated dates, official fallback passed');
})().catch(e=>{console.error(e);process.exitCode=1});

(async()=>{
 const resolver=context.window.RallybookCareerHigh;
 const a={...data,combinedCoverage:{checkedAt:'2026-12-15T11:00:00Z'}};
 const b={...data,combinedCoverage:{checkedAt:'2026-12-15T10:00:00Z'}};
 const time=Date.parse('2026-12-15T12:00:00Z');
 let hits=0;
 const load=()=>resolver.loadSaved('regression',async()=>{hits++;return a},()=>true,time);
 assert.equal(load(),load());
 assert.equal(await load(),a);assert.equal(hits,1);
 assert.equal(await resolver.loadSaved('regression',async()=>b,()=>true,time+120001),a);
 assert.equal(await resolver.loadSaved('regression',async()=>{throw Error('Corrupt gzip')},()=>true,time+240002),a);
 assert.equal(await resolver.loadSaved('regression',async()=>({...data,combinedCoverage:{checkedAt:'2099-01-01T00:00:00Z'}}),()=>true,time+360003),a);
 console.log('PASS shared in-flight cache, invalid gzip, older and future snapshot retention');
})().catch(e=>{console.error(e);process.exitCode=1});
