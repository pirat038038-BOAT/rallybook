// Public read-only deployment; no browser or ChatGPT write API.
const reply=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'content-type':'application/json; charset=utf-8','cache-control':'no-store','x-content-type-options':'nosniff'}});
export function assetPath(path){
 let p;try{p=decodeURIComponent(path)}catch{return null}
 if(!p.startsWith('/')||p.includes('\\')||p.split('/').slice(1).some(x=>x.startsWith('.'))||p.includes('//'))return null;
 if(p.endsWith('/'))p+='index.html';else if(!p.split('/').pop().includes('.'))p+='.html';
 return /^\/[a-zA-Z0-9_\-/ .]+\.(json|json\.gz|js|css|html|svg|png|webp|jpg|jpeg|ico|woff2?|csv)$/.test(p)&&!/^\/(api|server|client)\//.test(p)?p:null;
}
export default {async fetch(request,env){try{
 const u=new URL(request.url);
 if(!['GET','HEAD'].includes(request.method))return reply({error:'Read-only site; updates require GitHub deployment'},405);
 if(u.pathname==='/api/updates/status'){
  const r=await env.ASSETS.fetch(new Request(new URL('/release-status.json',u)));
  if(!r.ok)return reply({status:'awaiting-first-deployment'},503);
  const d=await r.json();if(!/^[0-9a-f]{40}$/.test(d.commit||'')||d.engine!=='github-actions')return reply({status:'invalid-release-metadata'},503);
  const res=reply({...d,status:'served',workRequired:false,stale:!Number.isFinite(Date.parse(d.sourceUpdatedAt))||Date.now()-Date.parse(d.sourceUpdatedAt)>3*3600000});
  return request.method==='HEAD'?new Response(null,{status:200,headers:res.headers}):res;
 }
 const raw=u.pathname.startsWith('/api/data/')?u.pathname.slice('/api/data'.length):u.pathname;
 const p=assetPath(raw);if(!p)return reply({error:'Not found'},404);
 u.pathname=p;const res=await env.ASSETS.fetch(new Request(u,request));
 if(![200,304].includes(res.status))return res;
 const headers=new Headers(res.headers);headers.set('cache-control','no-cache, must-revalidate');headers.set('x-content-type-options','nosniff');
 if(p.endsWith('.json.gz'))headers.set('content-type','application/gzip');
 return new Response(res.body,{status:res.status,headers});
}catch{return reply({error:'Public assets temporarily unavailable'},503)}}};
