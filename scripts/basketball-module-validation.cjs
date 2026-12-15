'use strict';
// Offline portfolio evidence audit. Never fetch providers or modify source boards.
const A=require('../dist/basketball-center.js');
function build(master,reports,now=Date.now()){
 const day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
 const portfolio=A.leaguePortfolioValidation(master,reports,day,now);
 if(!portfolio)throw Error('invalid portfolio');
 const {rows,...summary}=portfolio;
 return {...summary,sourceReports:Object.fromEntries(['readiness','daily','historical','hourly'].map(k=>[k,reports[k]?.checkedAt??null]))};
}
function main(){
 const fs=require('node:fs'),path=require('node:path'),folder=path.resolve(__dirname,'../dist/basketball-api');
 const read=name=>JSON.parse(fs.readFileSync(path.join(folder,name),'utf8'));
 const optional=name=>{try{return read(name)}catch{return null}};
 const report=build(read('league-master-priority-a.json'),{readiness:optional('league-readiness.json'),daily:optional('priority-column-plan.json'),historical:optional('historical-coverage.json'),hourly:optional('hourly-health.json')});
 const out=path.join(folder,'module-validation.json');
 fs.writeFileSync(out+'.tmp',JSON.stringify(report));fs.renameSync(out+'.tmp',out);
 console.log('BASKETBALL_MODULE_VALIDATION '+JSON.stringify({checkedAt:report.checkedAt,leagueCount:report.leagueCount,checkCount:report.checkCount,fullyValidatedLeagues:report.fullyValidatedLeagues,summary:report.summary}));
}
if(require.main===module)main();
module.exports={build};
