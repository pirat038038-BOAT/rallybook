const {test}=require("node:test");
const assert=require("node:assert/strict");
const {chromium}=require("playwright");
const fs=require("node:fs");
const path=require("node:path");
const root=path.resolve(__dirname,"../../dist");
const url="https://example.invalid/protection-backup-monitor.html";
const sample={as_of_utc:"2026-12-04T00:00:00+00:00",total:4,success:2,failed:1,pending:1,stale_pending:1,stale_hours:24,success_rate:200/3,last_success_started_utc:"2026-12-03T00:00:00+00:00",last_success_age_seconds:86400,last_verification_utc:null,verification:{match:1,mismatch:1,unavailable:0,unchecked:0},recorded_success_bytes:1048576};
test("backup monitoring browser states",async t=>{
 const browser=await chromium.launch({headless:true});
 t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width:390,height:844}});
 let status=200, payload=sample,requests=0;
 const errors=[];
 page.on("pageerror",e=>errors.push(e.message));
 await page.route("https://example.invalid/**",async route=>{
 const p=new URL(route.request().url()).pathname;
 if(p==="/api/protection/admin/backup-summary"){
 requests++;return route.fulfill({status,contentType:"application/json",body:JSON.stringify(payload)});
 }
 if(p==="/protection-backup-monitor.html"||p==="/protection-backup-monitor.js")return route.fulfill({contentType:p.endsWith(".js")?"application/javascript":"text/html; charset=utf-8",body:fs.readFileSync(path.join(root,p.slice(1)))});
 return route.fulfill({status:404,body:""});
 });
 await page.goto(url);
 assert.equal(requests,0);
 assert.equal(await page.locator("#results").isVisible(),false);
 const refresh=async expected=>{
 await page.locator("#refresh").click();
 await page.waitForFunction(s=>document.querySelector("#status").textContent===s,expected);
 };
 await refresh("โหลดข้อมูลจริงสำเร็จ");
 assert.equal(await page.locator("#cards .card").count(),7);
 assert.equal(await page.locator("#verification .bar").count(),4);
 assert.match(await page.locator("#alert").textContent(),/Checksum/);
 assert.equal(await page.locator("#results").isVisible(),true);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
 for(const [code,message] of [[401,"กรุณาเข้าสู่ระบบ"],[403,"ไม่มีสิทธิ์ผู้ดูแล"],[404,"ยังไม่ได้เปิดใช้งาน Monitoring API"],[503,"ฐานข้อมูลไม่พร้อมใช้งาน"]]){
 status=code;await refresh(message);
 assert.equal(await page.locator("#results").isVisible(),false);
 assert.equal(await page.locator("#cards .card").count(),0);
 }
 status=200;payload={...sample,total:99};
 await refresh("ไม่สามารถโหลดหรือยืนยันข้อมูลจาก Server ได้");
 assert.equal(await page.locator("#results").isVisible(),false);
 payload={...sample,total:0,success:0,failed:0,pending:0,stale_pending:0,success_rate:null,last_success_started_utc:null,last_success_age_seconds:null,verification:{match:0,mismatch:0,unavailable:0,unchecked:0},recorded_success_bytes:0};
 await refresh("โหลดข้อมูลจริงสำเร็จ");
 assert.match(await page.locator("#cards").textContent(),/ไม่มีข้อมูล/);
 await page.evaluate(()=>window.dispatchEvent(new Event("pagehide")));
 assert.equal(await page.locator("#results").isVisible(),false);
 assert.equal(await page.locator("#cards .card").count(),0);
 assert.deepEqual(errors,[]);
});
