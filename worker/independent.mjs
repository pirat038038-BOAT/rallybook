import {readSetArchive} from './set-archive.mjs';
import {legacyRedirect,supplementalPage} from './center/routes.mjs';
import {sportAPI,refreshSports} from './center/database.mjs';
export {SportCenter} from './center/database.mjs';
import {serveVolleyDay,queueVolleyDay,refreshPublicThai,publicThaiApi} from './volleyday/serve.mjs';
export {ScheduleStore,LeagueFeed} from './volleyday/serve.mjs';
// VolleyDay allows public schedule reads. Updates require owner authorization.
const reply=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'content-type':'application/json; charset=utf-8','cache-control':'no-store','x-content-type-options':'nosniff'}});
export function assetPath(path){
 let p;try{p=decodeURIComponent(path)}catch{return null}
 if(!p.startsWith('/')||p.includes('\\')||p.split('/').slice(1).some(x=>x.startsWith('.'))||p.includes('//'))return null;
 if(p.endsWith('/'))p+='index.html';else if(!p.split('/').pop().includes('.'))p+='.html';
 return /^\/[a-zA-Z0-9_\-/ .]+\.(json|json\.gz|js|css|html|svg|png|webp|jpg|jpeg|ico|woff2?|csv)$/.test(p)&&!/^\/(api|server|client|_rb-set-v1)\//.test(p)?p:null;
}
const coreSports=['tennis','football','basketball','volleyball','badminton'];
export function freshnessStatus(release, now=Date.now()){
 const currentDay=new Date(now+7*3600000).toISOString().slice(0,10);
 const classify=(row,day)=>{
  const stamp=Date.parse(row?.checkedAt),age=now-stamp;
  const ageMinutes=Number.isFinite(age)&&age>=0?Math.round(age/600)/100:null;
  const sameDay=day===currentDay;
  const recent=sameDay&&row?.sourceVerified===true&&ageMinutes!==null&&age<=3600000&&
   ['recent_success_timestamp','recent_check_with_ok_source','recent_check_partial_or_unverified'].includes(row?.state);
  const state=!row||!sameDay?'missing':ageMinutes===null?'unverified':age>3600000?'stale':row.sourceVerified===true?row.state:'unverified';
  return {...row,ageMinutes,state,stale:!recent};
 };
 const sportFreshness=Object.fromEntries(coreSports.map(sport=>[sport,classify(release.sportFreshness?.[sport],release.sportFreshnessDate)]));
 const partial=coreSports.filter(sport=>sportFreshness[sport].state?.includes('partial')||sportFreshness[sport].connectionStatus==='partial');
 return {sportFreshness,sportFreshnessDate:currentDay,partialSports:partial,coverageScope:'daily-five',stale:coreSports.some(sport=>sportFreshness[sport].stale)};
}
export default {
 async scheduled(event,env,ctx){
  // ScheduleStore checks league start times and seasons across six windows,
  // recovers partial calendars by day or league. Standings have their own retry clock.
  // Keep the ten-minute cron as its heartbeat even when the site has no visitors.
  const publicCenter=event.cron==='*/2 * * * *'||event.cron==='42 * * * *'
  if(!publicCenter)ctx.waitUntil(refreshPublicThai(env))
  ctx.waitUntil(publicCenter?refreshSports(env,event.scheduledTime):queueVolleyDay(env,event.scheduledTime))
 },
 async fetch(request,env,ctx){try{
 const u=new URL(request.url);
 if(u.pathname==='/api/volleyday'&&['GET','HEAD'].includes(request.method)){u.pathname+='/';return Response.redirect(u.href,308)}
 if(u.pathname.startsWith('/api/volleyday/'))return await serveVolleyDay(request,env);
 if(!['GET','HEAD'].includes(request.method))return reply({error:'Read-only site; updates require GitHub deployment'},405);
 if(u.pathname==='/api/volleyball/thailand'||/^\/api\/(center-status|center-state|catalog|league|details|day)\//.test(u.pathname)){
  const data=await publicThaiApi(u,env,()=>sportAPI(request,env,ctx));
  return request.method==='HEAD'?new Response(null,{status:data.status,headers:data.headers}):data;
 }
 if(u.pathname==='/api/updates/status'){
  const r=await env.ASSETS.fetch(new Request(new URL('/release-status.json',u)));
  if(!r.ok)return reply({status:'awaiting-first-deployment'},503);
  const d=await r.json();if(!/^[0-9a-f]{40}$/.test(d.commit||'')||d.engine!=='github-actions')return reply({status:'invalid-release-metadata'},503);
  const res=reply({...d,status:'served',workRequired:false,...freshnessStatus(d)});
  return request.method==='HEAD'?new Response(null,{status:200,headers:res.headers}):res;
 }
 const redirect=await legacyRedirect(u,env);if(redirect)return redirect;
 const program=u.pathname==='/sports-center.html' && ['fixtures','odds','results','calendar','live','pending','seasons','timeline','duel','world','athletes','tracked','overview','watch'].includes(u.searchParams.get('hub'));
 const raw=program?'/center/program.html':supplementalPage(u)?'/center/extra.html':u.pathname.startsWith('/api/data/')?u.pathname.slice('/api/data'.length):u.pathname;
 const p=assetPath(raw);if(!p)return reply({error:'Not found'},404);
 if(p.startsWith('/set-details/matches/')){
  const member=await readSetArchive(request,env.ASSETS,p);
  if(member)return member;
 }
 u.pathname=p;const res=await env.ASSETS.fetch(new Request(u,request));
 if(![200,304].includes(res.status))return res;
 const headers=new Headers(res.headers);headers.set('cache-control','no-cache, must-revalidate');headers.set('x-content-type-options','nosniff');
 if(p.endsWith('.json.gz'))headers.set('content-type','application/gzip');
 return new Response(res.body,{status:res.status,headers});
}catch{return reply({error:'Public assets temporarily unavailable'},503)}}};
