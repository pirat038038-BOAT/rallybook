'use strict';
// Read-only inventory of the same league directory used by the football page.
const fs=require('node:fs');
const path=require('node:path');
const zlib=require('node:zlib');
const {footballLeagueDirectory,footballLeagueCoverage}=require('../dist/football.js');
function read(root,file,key){
 const obj=JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(root,file))).toString('utf8'));
 if(!Array.isArray(obj[key])) throw new Error('Invalid archive: '+file);
 return obj[key];
}
function inventory(matches,tables){
 const rows=footballLeagueDirectory(matches,tables);
 const countries=footballLeagueCoverage(rows);
 const totals={registered:rows.length,withMatches:0,withTables:0,both:0,onlyMatches:0,onlyTables:0,noData:0};
 for(const r of rows){
  const m=r.matches>0,t=r.tables>0;
  totals.withMatches+=Number(m);totals.withTables+=Number(t);
  totals.both+=Number(m&&t);totals.onlyMatches+=Number(m&&!t);
  totals.onlyTables+=Number(!m&&t);totals.noData+=Number(!m&&!t);
 }
 return {scope:'Existing site directory; aliases may remain; not worldwide league count or 90% completion evidence',
  totals:{...totals,withAnyData:totals.registered-totals.noData},
  input:{matches:matches.length,tables:tables.length},countries,
  leagues:rows.map(({country,name,category,tier,matches,tables,seasons,providers})=>({country,name,category,tier,matches,tables,seasons,providers,status:matches&&tables?'both':matches?'matches_only':tables?'tables_only':'planned_no_data'}))};
}
if(require.main===module){
 const root=process.argv[2]||path.join(__dirname,'../dist/sports-detail/football');
 const report=inventory(read(root,'history.json.gz','matches'),read(root,'tables.json.gz','tables'));
 process.stdout.write(JSON.stringify(report,null,2)+'\n');
}
module.exports={inventory};
