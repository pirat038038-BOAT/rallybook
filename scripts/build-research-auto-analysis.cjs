/* Read only already-normalized public archive. No provider requests or credentials. */
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const base=path.resolve(__dirname,'../dist'),A=require('../dist/sports-research-auto.js');
const lib={R:require('../dist/sports-research-core.js'),E:require('../dist/sports-research-tennis-elo.js'),P:require('../dist/sports-research-performance.js'),M:require('../dist/sports-research-models.js'),G:require('../dist/sports-research-glicko.js'),F:require('../dist/sports-research-football.js'),Q:require('../dist/sports-research-monitor.js'),L:require('../dist/sports-research-scopes.js'),K:require('../dist/sports-research-leaders.js')};
function read(rel,gzip){
 const p=path.join(base,rel);if(!p.startsWith(base+path.sep)||fs.lstatSync(p).isSymbolicLink()||fs.statSync(p).size>24*1024*1024)throw Error('Unsafe input');
 const b=fs.readFileSync(p);return JSON.parse((gzip?zlib.gunzipSync(b,{maxOutputLength:24*1024*1024}):b).toString('utf8'));
}
function generate(now=Date.now()){return A.validate(A.build({json:p=>read(p,false),gz:p=>read(p,true)},lib,now))}
function generateExtended(now=Date.now()){return require('../dist/sports-research-extended.js').build({json:p=>read(p,false),gz:p=>read(p,true)},lib,A.windowFor(now).today)}
function assemble(now=Date.now(),prior=null){
 const report=generate(now),T=require('../dist/sports-research-trends.js');
 if(prior)A.validate(prior);
 report.trends=T.append(prior?.trends||null,report);
 // Keep observed history before optional detail sections. Bad optional history must not block core reporting.
 try{const qualityHistory=require('../dist/sports-research-quality-history.js').append(prior?.qualityHistory||null,report);if(Buffer.byteLength(JSON.stringify({...report,qualityHistory}))<=899000)report.qualityHistory=qualityHistory;else report.errors.push('quality_history:report_limit')}catch{report.errors.push('quality_history:invalid_prior_or_observation')}
 // Extended audit is optional: never block the existing 90-day report.
 try{const ext=generateExtended(Date.parse(report.generatedAt));if(Buffer.byteLength(JSON.stringify({...report,extended:ext}))<=900000){report.extended=ext;try{const recovery=require('../dist/sports-research-recovery.js').build(ext);if(Buffer.byteLength(JSON.stringify({...report,recovery}))<=900000)report.recovery=recovery;else report.errors.push('recovery:report_limit')}catch{report.errors.push('recovery:unavailable')}}else report.errors.push('extended:report_limit')}catch{report.errors.push('extended:unavailable')}
 try{const metadata=require('../dist/sports-research-metadata.js').build({json:p=>read(p,false),gz:p=>read(p,true)},lib.P,report.window.today);if(Buffer.byteLength(JSON.stringify({...report,metadata}))<=900000)report.metadata=metadata;else report.errors.push('metadata:report_limit')}catch{report.errors.push('metadata:unavailable')}
 try{const route=generateRoute(Date.parse(report.generatedAt));if(Buffer.byteLength(JSON.stringify({...report,route}))<=900000)report.route=route;else report.errors.push('route:report_limit')}catch{report.errors.push('route:unavailable')}
 try{const scopeRoot=generateScopeRoot(Date.parse(report.generatedAt));if(Buffer.byteLength(JSON.stringify({...report,scopeRoot}))<=899000)report.scopeRoot=scopeRoot;else report.errors.push('scope_root:report_limit')}catch{report.errors.push('scope_root:unavailable')}
 // Observed provenance only: not a recovery run or a simulated gain.
 try{const recoveryMonitor=require('../dist/sports-research-recovery-monitor.js').build({gz:p=>read(p,true)},lib.P,report.generatedAt,prior?.recoveryMonitor||null);if(Buffer.byteLength(JSON.stringify({...report,recoveryMonitor}))<=899000)report.recoveryMonitor=recoveryMonitor;else report.errors.push('recovery_monitor:report_limit')}catch{report.errors.push('recovery_monitor:unavailable')}
 if(Buffer.byteLength(JSON.stringify(report))>900000)throw Error('Research report exceeds UI limit');
 return report;
}
function writeReport(target,report){
 const tmp=target+'.tmp',json=JSON.stringify(A.validate(report))+'\n';if(Buffer.byteLength(json)>900001)throw Error('Research report exceeds UI limit');
 fs.mkdirSync(path.dirname(target),{recursive:true});fs.writeFileSync(tmp,json);fs.renameSync(tmp,target);
}
if(require.main===module){
 const target=path.join(base,'research','auto-analysis.json'),prior=fs.existsSync(target)?A.validate(read('research/auto-analysis.json',false)):null;
 const report=assemble(Date.now(),prior);writeReport(target,report);
 console.log('Research auto-analysis',JSON.stringify(report.sports.map(s=>({sport:s.sport,status:s.status,accepted:s.accepted,testN:s.testN}))));
}
function generateMetadata(now=Date.now()){return require('../dist/sports-research-metadata.js').build({json:p=>read(p,false),gz:p=>read(p,true)},lib.P,A.windowFor(now).today)}
function generateRoute(now=Date.now()){return require('../dist/sports-research-route.js').build({gz:p=>read(p,true)},lib.P,A.windowFor(now).today)}
function generateScopeRoot(now=Date.now()){return require('../dist/sports-research-scope-root.js').build({gz:p=>read(p,true)},lib.P,A.windowFor(now).today)}
module.exports={generate,generateExtended,generateMetadata,generateRoute,generateScopeRoot,assemble,writeReport};
