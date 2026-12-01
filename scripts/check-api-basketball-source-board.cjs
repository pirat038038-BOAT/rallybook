const fs=require('fs'),vm=require('vm'),assert=require('assert');
const c={window:{},Intl,Date,Set,URLSearchParams};vm.createContext(c);
vm.runInContext(fs.readFileSync('dist/sports-daily.js','utf8'),c);
const render=c.window.RallybookSports.apiBasketballBoard,date='2026-12-01';
const row={id:'api-basketball-10',provider:'API-Basketball',date,a:'<Alpha>',b:'Beta',status:'completed',score:[80,60],periodScores:[[20,20,20,20],[15,15,15,15]],canonicalId:'m1',mappingStatus:'matched'};
const doc={sport:'basketball',provider:'API-Basketball',sourceOnly:true,date,checkedAt:'2026-12-01T03:00:00Z',matches:[row,{...row,id:'api-basketball-11',canonicalId:null,mappingStatus:'participant_or_competition_unresolved'},row]};
const html=render(doc,date);
assert(html.includes('2 นัด'));assert(html.includes('ตรงกับตารางหลัก 1 นัด'));assert(html.includes('ยังไม่ยืนยันการจับคู่ 1 นัด'));assert(html.includes('&lt;Alpha&gt;'));assert(html.includes('80 : 60'));assert(html.includes('Q4 20:15'));assert(!html.includes('<Alpha>'));assert.equal(render(doc,'2026-12-02'),'');assert.equal(render({...doc,sourceOnly:false},date),'');
console.log('PASS: separate API source board, unique IDs, cross-source counts, escaped team names, periods and date binding');

const catalogue=c.window.RallybookSports.apiBasketballCatalogue;
const catalogueDoc={provider:'API-Basketball',coverageIsEntitlement:false,leagues:Array.from({length:55},(_,i)=>({leagueId:String(i+1),country:i===0?'USA':'France',name:i===0?'NBA':'League '+i,seasons:[{season:'2026-2027',coverage:{standings:true,odds:false}},{season:'2024',coverage:{odds:i===0}}]}))};
let all=catalogue(catalogueDoc);assert.equal(all.leagues,55);assert.equal(all.seasonCount,110);assert.equal(all.total,110);assert.equal(all.rows.length,50);assert.equal(catalogue(catalogueDoc,{page:8}).rows.length,10);assert.equal(catalogue(catalogueDoc,{query:'nba',season:'2024',coverage:'odds'}).total,1);assert.equal(catalogue(catalogueDoc,{season:'2026-2027',coverage:'odds'}).total,0);assert.equal(catalogue({...catalogueDoc,coverageIsEntitlement:true}).total,0);
console.log('PASS: source league catalogue filters, explicit provider coverage, pagination and entitlement distinction');

const scope=c.window.RallybookSports.apiBasketballScope,metadata=c.window.RallybookSports.apiBasketballMetadata;
assert.equal(scope('teams','12','2026-2027'),'basketball-api/teams/12/2026-2027.json.gz');
assert.equal(scope('standings','12','2024'),'basketball-api/standings/12/2024.json.gz');
for(const args of [['../','12','2026'],['teams','../12','2026'],['teams','12','../../2026'],['teams','0','2026'],['teams','12',2026]])assert.equal(scope(...args),null);
const teamDoc={provider:'API-Basketball',sourceOnly:true,leagueId:'12',season:'2026-2027',status:'ok',checkedAt:'2026-12-01T03:00:00Z',attemptedAt:'2026-12-01T03:00:00Z',teams:[{teamId:'10',name:'<Alpha>',country:'USA',national:false},{teamId:'11',name:'Duplicate'},{teamId:'11',name:'Duplicate2'}]};
let teamHtml=metadata(teamDoc,'teams','12','2026-2027');
assert(teamHtml.includes('&lt;Alpha&gt;'));assert(!teamHtml.includes('<Alpha>'));assert(!teamHtml.includes('Duplicate'));assert(teamHtml.includes('ไม่ใช่'));
assert(!metadata(teamDoc,'teams','13','2026-2027').includes('Alpha'));
assert(!metadata({...teamDoc,checkedAt:null},'teams','12','2026-2027').includes('Alpha'));
const standing={...teamDoc,status:'plan_restricted',tables:[{stage:'Regular Season',group:'<East>',rows:[{teamId:'10',name:'Alpha',rank:1,played:10,wins:8,losses:2,pointsFor:900,pointsAgainst:800,leaguePoints:16,form:'WWL'},{teamId:'12',name:'Beta',rank:2,played:10,wins:8,losses:5,pointsFor:0,pointsAgainst:9,form:'<script>'}]}]};
let standingsHtml=metadata(standing,'standings','12','2026-2027');
assert(standingsHtml.includes('&lt;East&gt;'));assert(standingsHtml.includes('80.00%'));assert.equal((standingsHtml.match(/80\.00%/g)||[]).length,1);assert(standingsHtml.includes('<td>100</td>'));assert(standingsHtml.includes('<td>-9</td>'));assert(standingsHtml.includes('Free Plan จำกัดสิทธิ์'));assert(!standingsHtml.includes('<script>'));
assert(!metadata({...standing,tables:[standing.tables[0],standing.tables[0]]},'standings','12','2026-2027').includes('Alpha'));
console.log('PASS scoped team and standings metadata, valid numeric zero, win percentages, duplicate veto, path safety, retained status and escaped HTML');
