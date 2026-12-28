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
  let ref=event?(i>=0?event[i+2]:null):own(pack.world,norm(full))
  if(sport==='TN'){
   if(/[/&+]/.test(full)||event&&event[0]===event[1])return
   if(pid){
    const wta=pid.match(/^https:\/\/www\.wtatennis\.com\/players\/([1-9]\d*)\/?$/)
    const key=wta?'wta-'+wta[1]:pid
    const direct=own(pack.racket,key)
    // A missing or conflicting player ID cannot be repaired by a name match.
    if(!direct||ref&&ref[8]!==direct[8]||event&&i>=0&&!ref)return
    ref=direct
   }
   if(!ref||!['TN-MS','TN-WS'].includes(ref[2])||!ref[4]?.startsWith('Rallybook Tennis · '))return
   const age=Date.now()-Date.parse(ref[3]+'T00:00:00+07:00')
   if(!(age>=0&&age<14*86400000))return
  }
  if(!ref||ref[1]!=='world'||!Number.isInteger(ref[0])||ref[0]<1||category&&ref[2]!==sport+'-'+category)return
  const [rank,,group,edition,source,,,,id]=ref
  const small=document.createElement('small')
  small.style.cssText='display:block;color:#006b59;font-weight:600;margin-top:4px'
  small.textContent=(ref[16]===true?'✓ ':'')+'ล่าสุดในคลัง #'+rank+' · '+edition+' · '+source
  if(id){
   const link=document.createElement('a')
   link.href='/sports-center.html?'+new URLSearchParams({hub:'world',sport,group:group.slice(3),player:id,week2:edition})
   link.textContent=small.textContent
   small.replaceChildren(link)
  }
  this.append(small)
 }
})
})()
