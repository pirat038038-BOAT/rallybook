/* Read-only league readiness report. Reuse browser league validation; no provider calls. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),assert=require('node:assert/strict');
const ROOT=path.resolve(__dirname,'..'),DIST=path.join(ROOT,'dist');
const A=require('./basketball-center-readiness-core.cjs');
function read(file){const bytes=fs.readFileSync(file);return JSON.parse(file.endsWith('.gz')?zlib.gunzipSync(bytes,{maxOutputLength:64*1024*1024}).toString('utf8'):bytes.toString('utf8'))}
function dates(folder){try{return fs.readdirSync(folder).filter(n=>/^\d{4}-\d{2}-\d{2}\.json\.gz$/.test(n)).map(n=>n.slice(0,-8)).filter(A.dateOk).sort()}catch(e){if(e.code==='ENOENT')return [];throw e}}
function main(){
 const before=read(path.join(DIST,'basketball-api','league-master-priority-a.json'));
 const folders={canonical:path.join(DIST,'sports-daily','basketball'),api:path.join(DIST,'basketball-api'),boxscore:path.join(DIST,'sports-detail','basketball','boxscores')};
 const archiveDates={canonical:dates(folders.canonical),api:dates(folders.api)};
 const report=A.build(before,archiveDates,(kind,date)=>read(path.join(folders[kind],date+'.json.gz')));
 const readOptional=name=>{try{return read(path.join(ROOT,'data',name))}catch{return null}};
 report.fixtureRecovery=A.fixtureRecovery(report,readOptional('api-sports-extra-probe-report.json')?.sports?.basketball,readOptional('api-basketball-reservation-status.json'),readOptional('api-basketball-games-date-cooldown.json'),Date.parse(report.checkedAt));
 const out=path.join(DIST,'basketball-api','league-readiness.json');
 fs.writeFileSync(out+'.tmp',JSON.stringify(report));fs.renameSync(out+'.tmp',out);
 console.log('BASKETBALL_LEAGUE_READINESS '+JSON.stringify(report.summary));
}
if(require.main===module){if(process.argv[2]==='--self-test')A.selfTest(assert);else main()}
