// Exercise the actual home and score scripts offline, including the archive
// path used by the deployed dashboard. Midnight in Bangkok is 17:00 UTC.
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {runInNewContext}=require('node:vm');
const flush=()=>new Promise(resolve=>setImmediate(resolve));
class Element extends EventTarget{
  constructor(){super();this.dataset={};this.value='';this.style={};this.validity={valid:true};this.nodes=new Map()}
  querySelector(selector){
    if(!this.nodes.has(selector))this.nodes.set(selector,new Element());
    return this.nodes.get(selector);
  }
  querySelectorAll(){return []}
  append(){}
  replaceChildren(){}
  toggleAttribute(){}
  setAttribute(){}
  removeAttribute(){}
  insertAdjacentHTML(){}
}
function page(sport,center=false,query=''){
  const location=new URL('https://example.test/'+(center?'sports-center':'sports-home')+'.html?sport='+sport+query);
  const history={replaceState(a,b,url){location.href=url}};
  const document=new Element(),window=new EventTarget(),tab=new Element(),shortcut=new Element();
  const id=name=>document.querySelector('#'+name);
  tab.dataset.game=sport;tab.href=location.href;
  shortcut.dataset.league=sport;shortcut.href=location.origin+'/sports-center.html?sport='+(sport==='basketball'?'BB':'VB');
  document.querySelectorAll=sel=>sel==='#sport-picker [data-game]'?[tab]:sel==='#main-sports [data-league]'?[shortcut]:[];
  document.createElement=document.createDocumentFragment=()=>new Element();
  document.getElementById=id;
  id('home-dashboard').nodes.set('input',id('home-date'));
  const state={clock:Date.parse('2026-12-31T16:59:59Z'),commit:'a',archive:0,hourly:0,calls:[],timers:new Set()};
  class Clock extends Date{
    constructor(...args){super(...(args.length?args:[state.clock]))}
    static now(){return state.clock}
  }
  window.rbArchive={
    invalidate(){state.archive++},
    catalog:async()=>({leagues:{}}),
    daily:async(s,d)=>{
      state.calls.push([s,d]);
      return {leagues:{},rows:[],checked:new Date(state.clock).toISOString()};
    }
  };
  window.hourly={invalidate(){state.hourly++}};
  const context={document,window,location,history,Date:Clock,Intl,Event,URL,URLSearchParams,AbortController,AbortSignal,
    rbArchive:window.rbArchive,fetch:async path=>({ok:true,json:async()=>path==='release-status.json'?{commit:state.commit}:{sports:{},dates:{}}}),
    setTimeout(fn,ms){const t={fn,ms};state.timers.add(t);return t},
    clearTimeout(t){state.timers.delete(t)},
    setInterval(fn){state.interval=fn}
  };
  for(const script of center?['center/scores']:['sports-home-dashboard','sports-home-games','sports-home-workspace']){
    runInNewContext(readFileSync(__dirname+'/../dist/'+script+'.js','utf8'),context,{filename:script});
  }
  async function tick(){
    if(center)state.interval();
    else{
      assert.equal(state.timers.size,1);
      const [t]=state.timers;state.timers.delete(t);t.fn();
    }
    await flush();
  }
  async function hidden(value){
    document.hidden=value;
    document.dispatchEvent(new Event('visibilitychange'));await flush();
  }
  return {id,state,location,tick,hidden,document,window};
}
async function check(){
  const {id,state,location,tick,hidden,window}=page('basketball');
  await flush();
  assert.equal(id('games-day').value,'2026-12-31');
  assert.equal(state.timers.size,1);
  assert.ok([...state.timers][0].ms<=1100);
  state.clock+=1100;await tick();
  assert.equal(id('home-date').value,'2027-01-01');
  assert.equal(id('games-day').value,id('home-date').value);
  assert.ok(!location.searchParams.has('date'));
  assert.equal(state.calls.filter(([s,d])=>s==='BB'&&d==='2027-01-01').length,1);
  assert.deepEqual([state.archive,state.hourly],[1,1]);
  state.commit='b';await tick();await tick();
  assert.deepEqual([state.archive,state.hourly],[2,2]);
  await hidden(true);assert.equal(state.timers.size,0);
  state.clock+=86400000;await hidden(false);
  assert.equal(id('games-day').value,'2027-01-02');
  id('games-day').value='2026-12-20';id('games-day').dispatchEvent(new Event('change'));
  state.clock+=86400000;await tick();
  assert.equal(id('games-day').value,'2026-12-20');
  assert.equal(location.searchParams.get('date'),'2026-12-20');
  const pinned=page('volleyball',false,'&day=2026-12-31');
  await flush();pinned.state.clock+=2000;await pinned.tick();
  assert.equal(pinned.id('games-day').value,'2026-12-31');
  assert.equal(new URL(pinned.id('all-games').href).searchParams.get('day'),'2026-12-31');

  // A late request from the previous release must not remove a new in-flight read.
  const jobs=[],api=window.RallybookHomeGames;
  window.rbArchive.daily=()=>new Promise(resolve=>jobs.push(resolve));
  const read=()=>api.read('basketball','2026-12-31');
  const old=read();api.invalidate();const fresh=read();
  jobs[0]({rows:[]});await old;
  const joined=read();assert.equal(jobs.length,2);
  jobs[1]({rows:[],checked:'new'});assert.equal((await fresh).checkedAt,'new');assert.equal((await joined).checkedAt,'new');

  for(const code of ['BB','VB']){
    const scores=page(code,true);await flush();
    scores.state.clock+=2000;await scores.tick();
    assert.deepEqual(scores.state.calls.at(-1),[code,'2027-01-01']);
    assert.equal(scores.id('date').value,'2027-01-01');
    scores.id('date').onchange({target:{value:'2026-12-24'}});await flush();
    scores.state.clock+=86400000;await scores.tick();
    assert.equal(scores.id('date').value,'2026-12-24');
    const fixed=page(code,true,'&day=2026-12-31');await flush();
    fixed.state.clock+=2000;await fixed.tick();
    assert.deepEqual(fixed.state.calls,[[code,'2026-12-31']]);
  }
  console.log('PASS: Bangkok day rollover, release invalidation, shared in-flight reads, hidden tabs and selected dates');
}
module.exports=check;
if(require.main===module)check().catch(e=>{console.error(e);process.exitCode=1});
