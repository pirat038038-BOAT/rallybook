// Exercise the actual profile renderer with isolated, in-memory receipts.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const scripts = ["career-high-resolver","history-controls","players-directory"].map(file =>
  new vm.Script(fs.readFileSync(`dist/${file}.js`, "utf8"), {filename:file}));
const slug = "example-player";
const query = {source:`rb:${slug}`,tour:"men",day:"2026-12-26",fixture:"lta-tennis-42",side:"b",member:"1"};
const record = {date:query.day,id:query.fixture,time:"13:00",event:"ITF <Tour>",a:"One / Two",b:"Three / Example A.",
  side:2,member:1,gender:"men",draw:"doubles",provider:"LiveTennisAPI",status:"completed",winner:2,score:"1-2"};
const offer = {...record,provider:"MoviOdds",id:"mo-tennis-4321-fcab",draw:"singles",a:"Example A.",b:"Two",side:1,member:0};
const card = {name:"Example Albert",gender:"men"};
const offerQuery = {fixture:offer.id,side:"a",member:"0"};
async function render({params={},extra="",history=[record],offers=[offer],name=card,archive,reviewed=[]}={}) {
  const index = {players:{},reviewedByAthlete:{[slug]:reviewed},dailyByAthlete:{[slug]:history},sourceListings:{[slug]:offers},dailyNames:{[slug]:name}};
  const elements = Object.fromEntries(["player-status","player-profile","player-history","profile-year","profile-recent","profile-matches"]
    .map(id=>[id,{innerHTML:"",insertAdjacentHTML(position,text){this.innerHTML += text}}]));
  const url = `https://www.tennisexplorer.com/player/${slug}/`;
  const context = vm.createContext({URL,URLSearchParams,Intl,location:{search:"?"+new URLSearchParams({...query,...params})+extra},
    document:{getElementById:id=>elements[id],addEventListener(){}},window:{
      rallybookArchiveKey:key=>key===query.source?url:key,
      RallybookRankHistory:{placeholder:()=>""},RallybookCareerMatches:{placeholder:()=>"",mount:async()=>{}},
      RallybookHubCore:{esc:s=>String(s??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;"),
        get:async path=>path==="careers/index.json.gz"?index:path==="daily/dates/"+query.day+".json.gz"?archive:{players:{}}}}});
  for(const script of scripts)script.runInContext(context);
  await context.window.RallybookPlayersDirectory.showProfile("men",{
    players:[{name:"Example A.",url,movement:{kind:"unknown"}}],rankDate:query.day,statsYear:"2026"});
  await new Promise(resolve=>setImmediate(resolve));
  return {profile:elements["player-profile"].innerHTML,recent:elements["profile-recent"].innerHTML};
}
(async()=>{
  const panel = /id="player-daily-origin"/;
  const link = /index\.html\?section=daily&amp;day=2026-12-26&amp;fixture=lta-tennis-42/;
  const {profile,recent}=await render();
  assert.match(profile,panel);
  assert.match(profile,/ITF &lt;Tour&gt;/);
  assert.match(profile,/Example Albert · ฝั่ง B คนที่ 2/);
  assert.match(profile,link);
  assert.match(recent,link);
  assert.match(recent,/มีผลยืนยัน 1 นัด · ชนะ 1/);
  assert.match(recent,/id="player-source-listings"/);
  const navigation={...record,profileOnly:true,score:null,winner:null};
  const only=await render({history:[],reviewed:[navigation]});
  assert.match(only.profile,panel);
  assert.match(only.recent,/player-reviewed-listings/);
  assert.doesNotMatch(only.recent,/player-live-records|1-2/);
  assert.doesNotMatch((await render({history:[],reviewed:[{...navigation,side:1}]})).profile,panel);
  const drawArchive={...navigation,id:'net-55',provider:'TennisExplorer.net',method:'draw-history'};
  const net=await render({params:{fixture:drawArchive.id},history:[],reviewed:[drawArchive]});
  assert.match(net.profile,panel);
  assert.match(net.profile,/ตรวจสอบตัวผู้เล่นจากสายแข่งขัน/);
  assert.doesNotMatch(net.recent,/player-live-records|1-2/);
  assert.doesNotMatch((await render({params:{fixture:drawArchive.id},history:[],
    reviewed:[{...drawArchive,provider:'MoviOdds'}]})).profile,panel);
  const market=await render({params:offerQuery,history:[]});
  assert.match(market.profile,/รายการจากราคาต่อรอง/);
  assert.match(market.profile,/fixture=mo-tennis-4321-fcab/);
  assert.doesNotMatch(market.recent,/player-live-records|1-2/);
  assert.match((await render({history:[{...record,gender:"mixed"}]})).profile,panel);
  for(const params of [{member:"0"},{member:"01"},{side:"a"},{day:"2026-12-27"},{fixture:"other"},{tour:"women"},{source:"rb:other"}])
    assert.doesNotMatch((await render({params})).profile,panel);
  for(const extra of ["&day=2026-12-26","&fixture=lta-tennis-42","&side=b","&member=1","&source=rb:example-player"])
    assert.doesNotMatch((await render({extra})).profile,panel);
  for(const history of [[],[record,record],[{...record,gender:"women"}],[{...record,member:undefined}],[{...record,draw:"singles"}]])
    assert.doesNotMatch((await render({history})).profile,panel);
  assert.doesNotMatch((await render({params:offerQuery,offers:[{...offer,provider:"other"}]})).profile,panel);
  for(const name of [{...card,gender:"women"},{...card,name:"Other Albert"},{...card,name:"Example Bert"}])
    assert.match((await render({name})).profile,/<h1>Example A\.<\/h1>/);
  const prefix="https://www.tennisexplorer.com/";
  const keys=["doubles-team/one/two","doubles-team/three/example-player"];
  const players=Object.fromEntries(keys.map(key=>[key,{url:prefix+key+"/",name:key,members:
    key.split("/").slice(1).map(name=>({name,url:prefix+"player/"+name+"/",gender:"men"}))}]));
  const game=["te-1","11:00","e",...keys,null,null,null,null,null,"doubles",null,null,null,null,"men"];
  const archive={date:query.day,events:{e:{title:"Historic Open"}},players,matches:[game]};
  const archived=async (doc,changes={})=>(await render({params:{fixture:"te-1",...changes},history:[],archive:doc})).profile;
  assert.match(await archived(archive),/Historic Open/);
  assert.match(await archived(archive),/ฝั่ง B คนที่ 2/);
  assert.doesNotMatch(await archived(archive,{member:"0"}),panel);
  assert.doesNotMatch(await archived(archive,{side:"a"}),panel);
  for(const invalid of [null,{}, {...archive,date:"2026-12-27"},{...archive,matches:[game,game]},
    {...archive,players:{...players,[keys[1]]:{...players[keys[1]],members:[...players[keys[1]].members].reverse()}}},
    {...archive,matches:[game.map((v,i)=>i===15?"women":v)]}]){
    assert.doesNotMatch(await archived(invalid),panel);
  }
  console.log("Daily → profile → exact fixture passed for doubles, mixed, price-only, spoofing, duplicate and name safeguards");
})().catch(error=>{console.error(error);process.exitCode=1});
