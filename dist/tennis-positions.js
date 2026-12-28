// This is a separate latest-edition badge, never used to score pre-match coverage.
;(()=>{
'use strict'
if(!window.customElements||customElements.get('rb-racket-position'))return
const cache=new Map()
const own=(obj,k)=>obj&&k&&Object.hasOwn(obj,k)?obj[k]:null
const norm=v=>String(v||'').normalize('NFKC').trim().toLowerCase().replace(/\s+/g,' ')
async function read(code){
 const res=await fetch('/api/data/center/data/tour/positions-'+code+'.json.gz',{cache:'no-cache'})
 if(!res.ok)throw Error('Ranking feed unavailable')
 const raw=new Uint8Array(await res.arrayBuffer())
 const d=raw[0]===31&&raw[1]===139?await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(raw))
 if(d.code!==code)throw Error('Ranking sport mismatch')
 return d
}
customElements.define('rb-racket-position',class extends HTMLElement{
 async connectedCallback(){
  const {sport,match,full,pid,category}=this.dataset
  if(!['TN','BD'].includes(sport)||!full||this.childElementCount)return
  let slot=cache.get(sport)
  if(!slot||slot.expires<Date.now()){
   slot={expires:Date.now()+300000,task:read(sport)}
   cache.set(sport,slot)
  }
  let pack
  try{pack=await slot.task}catch{return}
  if(!this.isConnected||this.childElementCount)return
  const event=own(pack.games,match)
  const i=event?.[0]===full?0:event?.[1]===full?1:-1
  const ref=pid?.startsWith('https://www.tennisexplorer.com/player/')?own(pack.racket,pid):
   event?(i>=0?event[i+2]:null):own(pack.world,norm(full))
  if(!ref||ref[1]!=='world'||!Number.isInteger(ref[0])||ref[0]<1||category&&ref[2]!==sport+'-'+category)return
  const [rank,,group,edition,source,,,,id]=ref
  const small=document.createElement('small')
  small.style.cssText='display:block;color:#006b59;font-weight:600;margin-top:4px'
  small.textContent='ล่าสุดในคลัง #'+rank+' · '+edition+' · '+source
  if(id&&(sport!=='TN'||rank<=500)){
   const link=document.createElement('a')
   link.href='/sports-center.html?'+new URLSearchParams({hub:'world',sport,group:group.slice(3),player:id,week2:edition})
   link.textContent=small.textContent
   small.replaceChildren(link)
  }
  this.append(small)
 }
})
})()
