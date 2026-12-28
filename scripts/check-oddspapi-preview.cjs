// Offline timeline smoke test, synthetic display data only.
const assert=require('node:assert/strict')
const vm=require('node:vm')
const source=require('node:fs').readFileSync(require.resolve('../dist/center/pulse.js'),'utf8')
const today='2026-12-28',tomorrow='2026-12-29',noon=today+'T12:00:00+07:00'
const entry=(sport,pair,when,league='Cup')=>({
 dataset:{sport},textContent:pair+' '+league,
 querySelector:k=>({time:{dateTime:when},b:{textContent:pair},small:{textContent:league}}[k])
})
const rows=[
 entry('HB','Ended – Before',today+'T11:59+07:00'),entry('HB','Starts – Now',noon),
 entry('HB','Mal – Formed',today+'T13:00'),entry('ZZ','Bad – Code',today+'T13:00+07:00'),
 entry('HB','BETA – Cafe FC','2026-12-28T05:30Z'),
 entry('HB','Later – First',today+'T15:00+07:00'),entry('HB','Red – Blue',today+'T13:00+07:00','<img onerror="bad">'),
 entry('HB','Blue – RED',today+'T13:01+07:00'),entry('HB','Third – Game',today+'T14:00+07:00'),
 entry('HB','Fourth – Game',today+'T16:00+07:00'),entry('CR','Red – Blue',today+'T14:00+07:00'),
 entry('HB','Next – Day',today+'T17:00Z')
]
let now=Date.parse(noon),timer,box,empty
const template={dataset:{checked:noon},content:{querySelectorAll:()=>rows}}
let extraRows=[]
const extra={dataset:{checked:noon},content:{querySelectorAll:()=>extraRows}}
const document={
 addEventListener(){},getElementById:k=>k==='rb-upcoming'?template:k==='rb-the-odds-events'?extra:{},
 createElement:tag=>({tag,dataset:{},children:[],isConnected:true,append(n){this.children.push(n)},remove(){box=null},
  set innerHTML(v){assert.fail('Preview must never render HTML')}})
}
const window={rbDailyCal:{mount(){}},rbDayStudio:{mount(){},resolve:rows=>({rows})},rbDesk:{}}
vm.runInNewContext(source,{window,document,Date:class extends Date{static now(){return now}},
 setTimeout(fn,delay){timer={fn,delay}},clearTimeout(){timer=null}})
const root={isConnected:true,querySelector:k=>k==='.px-caption'?{after(el){box=el}}:k==='.empty'?empty:null}
const main=Object.freeze({code:'HB',a:'Café F.C.',b:'Beta',league:'Cup',status:'completed'})
const api={hub:'timeline',today,escape:String,select:()=>'',num:String,date:String,fixture:()=>'',time:t=>new Date(+new Date(t)+25200000).toISOString().slice(11,16),
 iso:t=>new Date(t+25200000).toISOString().slice(0,10),data:async()=>({fromDay:today}),stamp:()=> '12.00',
 sports:{IH:['ih','ฮอกกี้น้ำแข็ง'],BB:['bb','บาสเกตบอล'],HB:['hb','แฮนด์บอล'],CR:['cr','คริกเก็ต'],TN:['tn','เทนนิส'],FB:['fb','ฟุตบอล']},state:r=>r.status,states:{},quoteTime:()=>'',priceHistory:{fields:[],cells:()=>[]}}
async function show(params='',list=[]){
 box=null;empty=list.length?null:{}
 const p=new URLSearchParams(params)
 window.rbDesk.dayRows=async()=>list
 const csv=await window.rbPulse.mount(root,p.get('sport')||'',{...api,p})
 assert.equal(typeof csv==='function'?csv().length-1:csv.length,list.length)
 return box?.children.slice(1).map(n=>n.children[1].textContent)
}
;(async()=>{
 assert.deepEqual(await show('sport=HB&page=1',[main]),['Red – Blue','Third – Game','Later – First'])
 assert.equal(box.children[1].children[2].textContent,'แฮนด์บอล · <img onerror="bad"> · OddsPapi')
 assert.deepEqual(box.children[1].dataset,{provider:'OddsPapi',sport:'HB'})
 assert.match(box.children[0].textContent,/OddsPapi/)
 assert.match(box.children[0].children[0].textContent,/ไม่นับรวมและไม่ส่งออก/)
 assert.deepEqual(await show('sort=time',[main]),['Red – Blue','Red – Blue'])
 assert.deepEqual(await show('sport=CR'),['Red – Blue'])
 assert.match(empty.textContent,/ตารางหลัก/)
 assert.deepEqual(await show('day='+tomorrow),['Next – Day'])
 assert.equal(box.children[1].children[0].textContent,'00:00')
 for(const filter of ['page=2','day=bad','sport=ZZ','q=A','league=A','country=TH','ranking=verified','range=live','clubset=x','daily=games','slot=1']){
  assert.equal(await show(filter),undefined,filter)
 }
 for(const checked of ['invalid',today+'T03:59+07:00',today+'T12:01+07:00']){
  template.dataset.checked=checked
  assert.equal(await show('sport=HB'),undefined)
 }
 template.dataset.checked=noon
 extraRows=[
  entry('HB','New – Match',today+'T12:20+07:00'),entry('HB','BÉTA – Café F-C',today+'T12:10+07:00'),
  entry('HB','Blue – Réd',today+'T13:30+07:00'),entry('HB','New – Match',today+'T14:31+07:00'),
  entry('HB','Invalid – League',today+'T13:30+07:00','Simulation'),entry('HB','Too – Late',noon),
  entry('FB','New – Match',today+'T12:40+07:00'),entry('FB','Later – Kickoff',tomorrow+'T16:59Z'),
  entry('TN','Novák, Alex – Smith, Sam',today+'T14:00+07:00'),entry('TN','Sam Smith – Alex Novak',today+'T15:00+07:00')
 ]
 assert.deepEqual(await show('sport=HB',[main]),['New – Match','Red – Blue','Third – Game','Later – First'])
 assert.equal(box.open,false)
 assert.match(box.children[0].textContent,/The Odds API.*OddsPapi/)
 assert.deepEqual(box.children[1].dataset,{provider:'The Odds API',sport:'HB'})
 assert.equal(box.children[1].children[0].dateTime,'2026-12-28T05:20:00.000Z')
 assert.equal(box.children[1].children[2].textContent,'แฮนด์บอล · Cup · The Odds API')
 assert.equal(box.children[2].dataset.provider,'OddsPapi')
 assert.deepEqual(await show('sort=time',[main]),['New – Match','New – Match','Red – Blue','Novák, Alex – Smith, Sam'])
 assert.deepEqual(await show('sport=FB&day='+tomorrow),['Later – Kickoff'])
 assert.equal(box.children[1].children[0].textContent,'23:59')
 assert.equal(box.open,true)
 assert.equal(await show('sport=FB&q=New'),undefined)
 assert.equal(await show('sport=TN',[{...main,code:'TN',a:'Sam Smith',b:'Alex Novak'}]),undefined)
 for(const checked of ['invalid',today+'T09:00+07:00',today+'T12:01+07:00']){
  extra.dataset.checked=checked
  assert.equal(await show('sport=FB'),undefined)
  assert.deepEqual(await show('sport=HB',[main]),['Red – Blue','Third – Game','Later – First'])
 }
 extra.dataset.checked=today+'T09:01+07:00'
 await show('sport=HB',[main])
 assert.equal(timer.delay,60000)
 now+=timer.delay;timer.fn()
 assert.equal(box.open,false)
 assert.deepEqual(box.children.slice(1).map(n=>n.children[1].textContent),['Red – Blue','Third – Game','Later – First'])
 now=Date.parse(noon)
 extra.dataset.checked=noon
 const slot=today+'T14:15+07:00'
 for(const [code,a,b,variant] of [
  ['FB','Porto','Nacional','Nacional – FC Porto'],
  ['IH','K-Espoo','Tappara Tampere','Kiekko-Espoo – Tappara'],
  ['BB','Kentucky Wildcats',"Gardner-Webb Runnin' Bulldogs",'Kentucky Wildcats – Gardner-Webb Bulldogs']
 ]){
  extraRows=[entry(code,variant,slot)]
  const row={...main,code,a,b,start:today+'T07:15:00Z'}
  assert.equal(await show('sport='+code,[row]),undefined)
  for(const delta of [{start:today+'T07:16Z'},{start:null},{b:b+' II'},{code:'HB'}])
   assert.deepEqual(await show('sport='+code,[{...row,...delta}]),[variant])
 }
 extraRows=Array.from({length:21},(_,i)=>entry('HB','League '+i+' – Opponent',today+'T14:15+07:00'))
 assert.equal((await show('sport=HB',[main])).length,23)
 template.dataset.checked='invalid'
 assert.equal((await show('sport=HB',[main])).length,20)
 assert.doesNotMatch(box.children[0].textContent,/OddsPapi/)
 template.dataset.checked=noon
 extraRows=[]
 await show('sport=HB',[main])
 assert.equal(timer.delay,3600000)
 now+=timer.delay;timer.fn()
 assert.deepEqual(box.children.slice(1).map(n=>n.children[1].textContent),['Third – Game','Later – First','Fourth – Game'])
 console.log('PASS OddsPapi and The Odds API previews, Thai dates, filters, expiry, deduplication, display limits and export isolation')
})().catch(error=>{console.error(error);process.exitCode=1})
