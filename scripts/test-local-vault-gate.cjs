'use strict';
const assert = require('node:assert/strict');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { gateSettings, createPolicy, createServer, TTL, ORIGIN } = require('./local-vault-gate.cjs');
async function main(){
  let now=100000, seq=0;
  const p=createPolicy({now:()=>now,token:()=>String(++seq)});
  const first=p.issue();assert.equal(p.valid(first),true);now+=TTL;assert.equal(p.valid(first),false);
  const next=p.issue();p.revoke(next);assert.equal(p.valid(next),false);
  for(let i=0;i<8;i++)p.fail();assert.equal(p.blocked(),true);now+=60000;assert.equal(p.blocked(),false);
  const old=p.issue();for(let i=0;i<8;i++)p.issue();assert.equal(p.valid(old),false);
  for(let i=0;i<250;i++)p.fail();assert.equal(p.history().length,200);
  assert.deepEqual(Object.keys(p.history()[0]).sort(),['action','at']);
  assert.throws(()=>gateSettings(0,8));assert.throws(()=>gateSettings(15,100));assert.throws(()=>gateSettings('5',2));
  assert.deepEqual(gateSettings(5,2),{minutes:5,maxSessions:2});
  const small=createPolicy({now:()=>now,token:()=>String(++seq),minutes:5,maxSessions:2});
  const sa=small.issue(),sb=small.issue(),sc=small.issue();
  assert.equal(small.valid(sa),false);assert.equal(small.list(sa),null);
  assert.equal(small.list(sc).length,2);
  assert.equal(small.list(sc).filter(x=>x.current).length,1);
  assert.deepEqual(Object.keys(small.list(sc)[0]).sort(),['current','expires','issued']);
  assert.equal(small.revokeOthers(sa),null);
  assert.equal(small.revokeOthers(sc),1);assert.equal(small.valid(sb),false);assert.equal(small.valid(sc),true);
  assert.equal(small.revokeOthers(sc),0);now+=300000;assert.equal(small.valid(sc),false);
  assert.equal(small.history().some(e=>e.action==='evicted'),true);
  assert.equal(small.history().some(e=>e.action==='revokeOthers'),true);
  const policy=createPolicy({now:()=>now,minutes:5,maxSessions:2}),code='a'.repeat(64);
  const html=fs.readFileSync(path.join(__dirname,'../dist/account-database.html'),'utf8');
  const server=createServer({accessCode:code,html,policy});
  await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve)});
  function call(url,method='GET',headers={},body=''){
    return new Promise((resolve,reject)=>{
      const req=http.request({hostname:'127.0.0.1',port:server.address().port,path:url,method,headers:{Host:'127.0.0.1:8767',...headers}},res=>{
        const chunks=[];res.on('data',x=>chunks.push(x));res.on('end',()=>resolve({status:res.statusCode,headers:res.headers,body:Buffer.concat(chunks).toString('utf8')}));
      });req.on('error',reject);req.end(body);
    });
  }
  try{
    const loginHeaders={Origin:ORIGIN,'Content-Type':'application/x-www-form-urlencoded'};
    let r=await call('/account-database.html');assert.equal(r.status,303);assert.equal(r.headers.location,'/login');
    assert.equal((await call('/health')).status,200);
    assert.equal((await call('/session')).status,401);
    assert.equal((await call('/audit')).status,401);
    assert.equal((await call('/sessions')).status,401);
    assert.equal((await call('/sessions/revoke-others','POST',{Origin:ORIGIN})).status,401);
    assert.equal((await call('/scripts/local-vault-gate.cjs')).status,404);
    assert.equal((await call('/health','GET',{Host:'evil.example'})).status,403);
    assert.equal((await call('/login','POST',{...loginHeaders,Origin:'http://evil.example'},'code='+code)).status,403);
    assert.equal((await call('/login','POST',loginHeaders,'code='+'b'.repeat(64))).status,401);
    r=await call('/login','POST',loginHeaders,'code='+code);assert.equal(r.status,303);
    assert.match(r.headers['set-cookie'][0],/HttpOnly; SameSite=Strict/);
    assert.match(r.headers['set-cookie'][0],/Max-Age=300/);
    const cookie=r.headers['set-cookie'][0].split(';')[0];
    r=await call('/account-database.html','GET',{Cookie:cookie});assert.equal(r.status,200);
    assert.match(r.body,/name="rallybook-local-gate" content="required"/);assert.match(r.body,/connect-src 'self'/);
    assert.equal(r.headers['cache-control'],'no-store');
    assert.deepEqual(JSON.parse((await call('/session','GET',{Cookie:cookie})).body),{authenticated:true,role:'owner'});
    assert.equal(JSON.parse((await call('/audit','GET',{Cookie:cookie})).body).events.length,2);
    const other=await call('/login','POST',loginHeaders,'code='+code),otherCookie=other.headers['set-cookie'][0].split(';')[0];
    assert.notEqual(otherCookie,cookie);
    const inv=await call('/sessions','GET',{Cookie:cookie}),v=JSON.parse(inv.body);
    assert.equal(inv.status,200);assert.deepEqual(v.policy,{minutes:5,maxSessions:2});
    assert.equal(v.sessions.length,2);assert.equal(v.sessions.filter(x=>x.current).length,1);
    assert.equal(inv.body.includes(cookie.split('=')[1]),false);
    assert.equal(inv.body.includes(otherCookie.split('=')[1]),false);
    assert.equal((await call('/sessions/revoke-others','POST',{Cookie:cookie,Origin:'http://evil.example'})).status,403);
    assert.equal((await call('/session','GET',{Cookie:otherCookie})).status,200);
    assert.deepEqual(JSON.parse((await call('/sessions/revoke-others','POST',{Cookie:cookie,Origin:ORIGIN})).body),{revoked:1});
    assert.equal((await call('/session','GET',{Cookie:otherCookie})).status,401);
    assert.equal((await call('/sessions','GET',{Cookie:otherCookie})).status,401);
    assert.equal((await call('/session','GET',{Cookie:cookie})).status,200);
    assert.equal((await call('/logout','POST',{Cookie:cookie,Origin:'http://evil.example'})).status,403);
    assert.equal((await call('/logout','POST',{Cookie:cookie,Origin:ORIGIN})).status,204);
    assert.equal((await call('/session','GET',{Cookie:cookie})).status,401);
    r=await call('/login','POST',loginHeaders,'code='+code);now+=300000;
    assert.equal((await call('/session','GET',{Cookie:r.headers['set-cookie'][0].split(';')[0]})).status,401);
    for(let i=0;i<8;i++)assert.equal((await call('/login','POST',loginHeaders,'code='+'b'.repeat(64))).status,401);
    assert.equal((await call('/login','POST',loginHeaders,'code='+code)).status,429);
    console.log('Local vault gate HTTP and session tests passed');
  }finally{await new Promise(resolve=>server.close(resolve))}
}
main().catch(e=>{console.error(e);process.exitCode=1});
