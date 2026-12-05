'use strict';
// Local owner gate only. Never expose this HTTP listener to a LAN or Internet.
const http = require('node:http');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const HOST = '127.0.0.1', PORT = 8767, ORIGIN = 'http://127.0.0.1:8767';
const TTL = 15 * 60 * 1000;
function gateSettings(minutes=15,maxSessions=8){
  if(![5,15,30].includes(minutes)||![1,2,4,8].includes(maxSessions))throw Error('Invalid local gate policy');
  return {minutes,maxSessions};
}
function createPolicy({now=Date.now, token=()=>crypto.randomBytes(32).toString('hex'),minutes=15,maxSessions=8}={}) {
  const settings=gateSettings(minutes,maxSessions);
  const sessions = new Map(), audit = [];
  let failures = [], blockedUntil = 0;
  const record = action => {
    audit.push({at:new Date(now()).toISOString(),action});
    if(audit.length>200) audit.shift();
  };
  const prune = () => {
    for(const [id,s] of sessions) if(s.expires<=now()) sessions.delete(id);
  };
  return {
    blocked(){return now()<blockedUntil},
    fail(){const t=now();failures=failures.filter(x=>x>t-60000);failures.push(t);record('denied');if(failures.length>=8){blockedUntil=t+60000;failures=[]}},
    issue(){prune();if(sessions.size>=settings.maxSessions){sessions.delete(sessions.keys().next().value);record('evicted')}const id=token(),issued=now();sessions.set(id,{issued,expires:issued+settings.minutes*60000});failures=[];record('login');return id},
    settings(){return {...settings}},
    list(id){prune();if(!sessions.has(id))return null;return [...sessions].map(([key,s])=>({current:key===id,issued:new Date(s.issued).toISOString(),expires:new Date(s.expires).toISOString()}))},
    revokeOthers(id){prune();if(!sessions.has(id))return null;let count=0;for(const key of sessions.keys())if(key!==id){sessions.delete(key);count++}if(count)record('revokeOthers');return count},
    valid(id){prune();return typeof id==='string'&&sessions.has(id)},
    revoke(id){if(sessions.delete(id))record('logout')},
    history(){return audit.map(e=>({...e}))}
  };
}
const loginPage = '<!doctype html><html lang="th"><meta charset="utf-8"><title>Rallybook Local Login</title><h1>Rallybook · Local owner access</h1><p>ใช้รหัสเข้าเซิร์ฟเวอร์ชั่วคราวจากหน้าต่าง Terminal ไม่ใช่ Master Password ของคลัง</p><form action="/login" method="post"><label>Access code <input type="password" name="code" required autocomplete="off" maxlength="64"></label><button>เข้าสู่ระบบ</button></form><p>คลังข้อมูลจะขอ Master Password แยกอีกครั้ง</p></html>';
function createServer({accessCode,html,policy=createPolicy()}={}) {
  if(typeof accessCode!=='string'||! /^[0-9a-f]{64}$/.test(accessCode))throw Error('64 hex launch code required');
  if(typeof html!=='string'||!html.includes("connect-src 'none'"))throw Error('Unexpected vault HTML');
  const marker='<meta name="rallybook-local-gate" content="required">';
  const protectedHtml=html.replace('<head>','<head>'+marker).replace("connect-src 'none'","connect-src 'self'");
  if(!protectedHtml.includes(marker))throw Error('Vault head missing');
  const cookieName='rb_local_'+crypto.randomBytes(8).toString('hex');
  const digest=v=>crypto.createHash('sha256').update(v).digest(), expected=digest(accessCode);
  const readCookie=req=>{const matches=(req.headers.cookie||'').split(';').map(x=>x.trim()).filter(x=>x.startsWith(cookieName+'='));return matches.length===1?matches[0].slice(cookieName.length+1):''};
  const sessionCookie=id=>cookieName+'='+id+'; HttpOnly; SameSite=Strict; Path=/; Max-Age='+policy.settings().minutes*60;
  const expiredCookie=cookieName+'=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0';
  const reply=(res,status,body='',type='text/plain; charset=utf-8',headers={})=>{
    res.writeHead(status,{'Content-Type':type,'Cache-Control':'no-store','Pragma':'no-cache','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer','Cross-Origin-Resource-Policy':'same-origin','Content-Security-Policy':"frame-ancestors 'none'; base-uri 'none'; object-src 'none'",...headers});res.end(body)
  };
  const json=(res,status,value)=>reply(res,status,JSON.stringify(value),'application/json; charset=utf-8');
  const redirect=(res,to,headers={})=>reply(res,303,'','text/plain; charset=utf-8',{Location:to,...headers});
  const body=async req=>{const chunks=[];let n=0;for await(const chunk of req){n+=chunk.length;if(n>1024)throw Error('body too large');chunks.push(chunk)}return Buffer.concat(chunks).toString('utf8')};
  const server=http.createServer(async(req,res)=>{
    try{
      if(req.headers.host!==HOST+':'+PORT)return reply(res,403,'Invalid host');
      const route=req.url, method=req.method;
      if(method==='GET'&&route==='/health')return json(res,200,{service:'rallybook-local-gate'});
      if(method==='GET'&&(route==='/'||route==='/login'))return reply(res,200,loginPage,'text/html; charset=utf-8',{'Content-Security-Policy':"default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"});
      if(method==='POST'&&['/login','/logout','/sessions/revoke-others'].includes(route)){
        if(req.headers.origin!==ORIGIN)return reply(res,403,'Origin rejected');
        if(route==='/logout'){policy.revoke(readCookie(req));return reply(res,204,'','text/plain; charset=utf-8',{'Set-Cookie':expiredCookie})}
        if(route==='/sessions/revoke-others'){const count=policy.revokeOthers(readCookie(req));return count===null?json(res,401,{authenticated:false}):json(res,200,{revoked:count})}
        if(policy.blocked())return reply(res,429,'Too many attempts. Retry later.');
        if(!String(req.headers['content-type']||'').startsWith('application/x-www-form-urlencoded'))return reply(res,415,'Invalid content type');
        const params=new URLSearchParams(await body(req)), code=params.get('code');
        if(params.getAll('code').length!==1||typeof code!=='string'||code.length!==64||!crypto.timingSafeEqual(expected,digest(code))){policy.fail();return reply(res,401,'Access denied. Return to /login.')}
        policy.revoke(readCookie(req));
        return redirect(res,'/account-database.html',{'Set-Cookie':sessionCookie(policy.issue())});
      }
      if(method==='GET'&&['/account-database.html','/session','/audit','/sessions'].includes(route)){
        if(!policy.valid(readCookie(req)))return route==='/account-database.html'?redirect(res,'/login'):json(res,401,{authenticated:false});
        if(route==='/session')return json(res,200,{authenticated:true,role:'owner'});
        if(route==='/audit')return json(res,200,{events:policy.history()});
        if(route==='/sessions'){const sessions=policy.list(readCookie(req));return sessions===null?json(res,401,{authenticated:false}):json(res,200,{role:'owner',policy:policy.settings(),sessions})}
        return reply(res,200,protectedHtml,'text/html; charset=utf-8');
      }
      return reply(res,404,'Not found');
    }catch{if(!res.headersSent)reply(res,400,'Invalid request');else res.end()}
  });
  server.requestTimeout=10000;server.headersTimeout=10000;server.keepAliveTimeout=5000;
  return server;
}
if(require.main===module){
  const accessCode=crypto.randomBytes(32).toString('hex');
  const html=fs.readFileSync(path.join(__dirname,'../dist/account-database.html'),'utf8');
  const settings=gateSettings(Number(process.env.RALLYBOOK_SESSION_MINUTES??15),Number(process.env.RALLYBOOK_MAX_SESSIONS??8));
  const server=createServer({accessCode,html,policy:createPolicy(settings)});
  server.listen(PORT,HOST,()=>{
    console.log('Rallybook local owner gate: '+ORIGIN+'/login');
    console.log('Temporary access code (do not share): '+accessCode);
    console.log('Session minutes: '+settings.minutes+'; max sessions: '+settings.maxSessions);
    console.log('Master Password remains separate. Stop server to revoke all sessions.');
  });
}
module.exports={gateSettings,createPolicy,createServer,TTL,HOST,PORT,ORIGIN};
