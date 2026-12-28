// Offline timeline smoke test, synthetic display data only.
const assert=require('node:assert/strict')
const vm=require('node:vm')
const source=require('node:fs').readFileSync(require.resolve('../dist/center/pulse.js'),'utf8')
const today='2026-12-28',tomorrow='2026-12-29',noon=today+'T12:00:00+07:00'
const entry=(sport,pair,when,league='Cup')=>({
 dataset:{sport},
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
const document={
 addEventListener(){},getElementById:k=>k==='rb-upcoming'?template:{},
 createElement:tag=>({tag,children:[],isConnected:true,append(n){this.children.push(n)},remove(){box=null},
  set innerHTML(v){assert.fail('Preview must never render HTML')}})
}
const window={rbDailyCal:{mount(){}},rbDayStudio:{mount(){},resolve:rows=>({rows})},rbDesk:{}}
vm.runInNewContext(source,{window,document,Date:class extends Date{static now(){return now}},
 setTimeout(fn,delay){timer={fn,delay}},clearTimeout(){timer=null}})
const root={isConnected:true,querySelector:k=>k==='.px-caption'?{after(el){box=el}}:k==='.empty'?empty:null}
const main=Object.freeze({code:'HB',a:'Café F.C.',b:'Beta',league:'Cup',status:'completed'})
const api={hub:'timeline',today,escape:String,select:()=>'',num:String,date:String,fixture:()=>'',time:t=>new Date(t+25200000).toISOString().slice(11,16),
 iso:t=>new Date(t+25200000).toISOString().slice(0,10),data:async()=>({fromDay:today}),stamp:()=> '12.00',
 sports:{HB:['hb','แฮนด์บอล'],CR:['cr','คริกเก็ต']},state:r=>r.status,states:{},quoteTime:()=>'',priceHistory:{fields:[],cells:()=>[]}}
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
 assert.equal(box.children[1].children[2].textContent,'แฮนด์บอล · <img onerror="bad">')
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
 await show('sport=HB',[main])
 assert.equal(timer.delay,3600000)
 now+=timer.delay;timer.fn()
 assert.deepEqual(box.children.slice(1).map(n=>n.children[1].textContent),['Third – Game','Later – First','Fourth – Game'])
 console.log('PASS OddsPapi preview date, filters, expiry, deduplication, display limits and export isolation')
})().catch(error=>{console.error(error);process.exitCode=1})
