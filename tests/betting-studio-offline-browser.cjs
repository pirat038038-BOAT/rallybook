// Standalone build smoke test; no live data or external services.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const fs=require("node:fs"),os=require("node:os"),path=require("node:path");
const {spawn,execFileSync}=require("node:child_process");
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"rb-offline-"));
const dest=path.join(tmp,"studio"), origin="http://127.0.0.1:8768", url=origin+"/betting-studio.html";
const pass="Synthetic standalone passphrase 123";
let server,browser;
(async()=>{
try{
 execFileSync("python3",["scripts/betting-studio-offline.py","--install",dest],{stdio:"inherit"});
 server=spawn("python3",[path.join(dest,"betting-studio-offline.py"),"--no-browser"],{stdio:["ignore","pipe","pipe"]});
 await new Promise((resolve,reject)=>{
  const timeout=setTimeout(()=>reject(Error("Local server did not start")),10000);
  server.stdout.on("data",d=>{if(d.toString().includes(origin)){clearTimeout(timeout);resolve();}});
  server.on("error",e=>{clearTimeout(timeout);reject(e);});
  server.on("exit",c=>{clearTimeout(timeout);reject(Error("Server exited "+c));});
 });
 browser=await chromium.launch({headless:true});
 const context=await browser.newContext({acceptDownloads:true});
 const external=[],errors=[];
 await context.route("**/*",route=>{const u=route.request().url();if(u.startsWith(origin+"/"))return route.continue();external.push(u);return route.abort();});
 const p=await context.newPage();
 p.on("pageerror",e=>errors.push(e.message));p.on("dialog",d=>d.accept());
 await p.goto(url);
 const wait=s=>p.waitForFunction(v=>document.querySelector("#vaultStatus")?.textContent.includes(v),s,{timeout:30000});
 await wait("Temporary session");
 assert.equal(await p.locator("header a").count(),0);
 await p.locator("#vaultPass").fill(pass);await p.locator("#vaultConfirm").fill(pass);await p.locator("#vaultCreate").click();await wait("Revision 1");
 await p.locator("#target").selectOption("MATCH DB");await p.locator("#demo").click();await p.locator("#commit").click();await wait("Saved · Revision 2");
 assert.equal(await p.locator("#matchCount").textContent(),"1");
 const download=p.waitForEvent("download");await p.locator("#vaultExport").click();const backup=await download;
 const backupFile=path.join(dest,"Backups","test.rbvault");await backup.saveAs(backupFile);
 const envelope=JSON.parse(fs.readFileSync(backupFile,"utf8"));assert.equal(envelope.format,"rallybook-rev37-vault");assert.ok(!JSON.stringify(envelope).includes("DEMO-M1"));
 await p.reload();await wait("Locked");await p.locator("#vaultPass").fill(pass);await p.locator("#vaultUnlock").click();await wait("Unlocked");
 assert.equal(await p.locator("#matchCount").textContent(),"1");
 await p.locator("#autoSport").selectOption("football");await p.locator("#autoDate").fill("2026-12-03");await p.locator("#autoMode").selectOption("preview");await p.locator("#autoRun").click();
 await p.waitForFunction(()=>document.querySelector("#sourceRuns")?.textContent.includes("Standalone Offline"));
 assert.equal(await p.locator("#matchCount").textContent(),"1");
 assert.equal(await p.evaluate(async()=>{try{await fetch("/betting-studio.html");return false;}catch{return true;}}),true);
 assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
 console.log("Standalone browser: encrypted save, disk export, reload, and blocked source verified.");
}finally{if(browser)await browser.close();if(server&&server.exitCode===null){server.kill();await new Promise(r=>server.once("exit",r));}fs.rmSync(tmp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
