// Team-centric queries against the already loaded competition. No extra requests.
;(() => {
  'use strict'
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({
    '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
  })[c])
  const dates = new Intl.DateTimeFormat('th-TH-u-ca-gregory',{
    day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Bangkok'
  })
  const times = new Intl.DateTimeFormat('th-TH',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})
  const venueNames = {home:'เหย้า',away:'เยือน',neutral:'สนามกลาง',unknown:'ไม่ระบุฝั่ง'}
  const rankTypes = {recorded:'บันทึกก่อนแข่ง',estimated:'คำนวณโดยประมาณ',unknown:'ไม่มีอันดับ'}
  const outcomes = {W:'ชนะ',D:'เสมอ',L:'แพ้'}
  const units = {FB:'ประตู',BB:'แต้ม',VB:'เซต',BV:'เซต',TT:'เกม',IH:'ประตู',BS:'รัน',AF:'แต้ม'}
  const phases = {
    FB:{ht:'ครึ่งแรก',second:'ครึ่งหลัง'},
    BB:{ht:'ครึ่งแรก',p1:'ควอเตอร์ 1',p2:'ควอเตอร์ 2',p3:'ควอเตอร์ 3',p4:'ควอเตอร์ 4',ot:'รวมต่อเวลาเฉพาะช่วง OT'},
    VB:{p1:'เซต 1',p2:'เซต 2',p3:'เซต 3',p4:'เซต 4',p5:'เซต 5'}
  }
  const extra = {
    FB:[['shots','ยิง'],['sot','ตรงกรอบ'],['corners','เตะมุม'],['possession','ครองบอล (%)']],
    BB:[['assists','แอสซิสต์'],['rebounds','รีบาวด์'],['turnovers','เสียการครองบอล'],['fieldGoalPct','ยิงลง (%)']],
    VB:[['aces','เอซ'],['kills','ตบทำแต้ม'],['blocks','บล็อก'],['attackPct','ตบสำเร็จ (%)']]
  }
  const numbered=(word,n)=>Object.fromEntries(Array.from({length:n},(_,i)=>['p'+(i+1),word+' '+(i+1)]))
  Object.assign(phases,{AF:phases.BB,BS:numbered('อินนิง',9),IH:numbered('ช่วง',3),TT:numbered('เกม',7),BV:numbered('เซต',3)})
  Object.assign(extra,{AF:[['passingYards','ระยะขว้าง (หลา)'],['rushingYards','ระยะวิ่ง (หลา)']],BS:[['hits','ฮิต'],['errors','ผิดพลาด']],IH:[['shots','ยิง'],['saves','เซฟ']],BV:extra.VB,TT:[]})
  const pair = p => Array.isArray(p) && p.length===2 && p.every(n=>Number.isInteger(n)&&n>=0)
  const result = p => !p?'missing':p[0]===p[1]?'D':p[0]>p[1]?'W':'L'
  const orient = (p,i) => p && [p[i],p[1-i]]
  const score = p => p ? p.join(' – ') : '—'
  const time = s => Number.isFinite(Date.parse(s)) ? times.format(new Date(s)) : ''
  const pct = (n,total) => total?(100*n/total).toFixed(1).replace(/\.0$/,'')+'%':'—'
  const mean = vals => vals.length?(vals.reduce((n,v)=>n+v,0)/vals.length).toFixed(2):'—'
  const sum = pairs => pairs.reduce((a,p)=>[a[0]+p[0],a[1]+p[1]],[0,0])
  const member = (m,t) => m.home===t || m.away===t
  function dayNumber(s){
    if(!/^\d{4}-\d{2}-\d{2}$/.test(s))return null
    const n=Date.parse(s)
    return Number.isFinite(n)&&new Date(n).toISOString().slice(0,10)===s?n/86400000:null
  }
  function finals(rows,details) {
    const ids=new Set(),events=new Set(),games=[]
    for(const row of rows){
      if(!row?.home||!row.away||row.home===row.away||!pair(row.ft)||row.live||row.liveScore)continue
      const day=dayNumber(row.date)
      if(day==null)continue
      const ref=row.eventRef && [row.code,row.eventRef].join('|')
      const id=row.id||JSON.stringify([row.code,row.season,row.date,row.utc,row.home,row.away])
      if(ids.has(id)||(ref&&events.has(ref)))continue
      ids.add(id)
      if(ref)events.add(ref)
      const d=details?.[row.id]
      const same=d&&['home','away','date','code','season'].every(k=>d[k]==null||row[k]==null||d[k]===row[k])&&
        (!d.ft||pair(d.ft)&&d.ft.every((v,i)=>v===row.ft[i]))
      games.push({...row,...(same?d:{}),ft:row.ft,day})
    }
    return games.sort((a,b)=>a.day-b.day||(Date.parse(a.utc)||0)-(Date.parse(b.utc)||0))
  }
  function periodScore(m,key,sport){
    const periods=Array.isArray(m.periods)?m.periods:[]
    if(key.startsWith('p')){
      const p=periods[Number(key.slice(1))-1]
      return pair(p)?p:null
    }
    if(key==='ot'){
      if(periods.length<=4||!periods.every(pair))return null
      if(sum(periods).some((v,i)=>v!==m.ft[i]))return null
      return sum(periods.slice(4))
    }
    let ht=m.ht
    if(!pair(ht)&&['BB','AF'].includes(sport)&&pair(periods[0])&&pair(periods[1]))ht=sum(periods.slice(0,2))
    if(!pair(ht)||ht.some((v,i)=>v>m.ft[i]))return null
    return key==='second'?m.ft.map((v,i)=>v-ht[i]):ht
  }
  function rankOf(m,side){
    const n=m.rank?.[side]
    if(!Number.isInteger(n)||n<1)return {n:null,type:'unknown'}
    const proof=m.rankSource?.[side]
    return {n,proof,type:proof?'recorded':'estimated'}
  }
  function teamSample(games,team){
    let prev=null
    return games.filter(m=>member(m,team)).map(m=>{
      const i=m.home===team?0:1,ft=orient(m.ft,i)
      const entry={
        m,i,ft,res:result(ft),opp:i?m.home:m.away,
        own:rankOf(m,i),rank:rankOf(m,1-i),
        venue:m.unverifiedSides?'unknown':m.neutral?'neutral':i?'away':'home',
        // Count calendar days in Thailand between fixtures before applying
        // any user filter. The first observed game has no known rest interval.
        rest:prev?Math.max(0,m.day-prev.day-1):null,previous:prev?.date
      }
      prev=m
      return entry
    })
  }
  const bands = {
    venue:[['home','เหย้า'],['away','เยือน'],['neutral','กลาง']],
    rest:[['short','0–1 วัน'],['mid','2–3 วัน'],['long','4–6 วัน'],['week','7 วันขึ้นไป'],['unknown','ไม่ทราบ']],
    rank:[['top','#1–5'],['middle','#6–10'],['lower','#11–20'],['other','#21 ขึ้นไป'],['unknown','ไม่ทราบ']],
    period:[['W','ชนะช่วง'],['D','เสมอช่วง'],['L','แพ้ช่วง'],['missing','ไม่มีสกอร์']]
  }
  function bucket(x,key){
    if(key==='rest')return x.rest==null?'unknown':x.rest<2?'short':x.rest<4?'mid':x.rest<7?'long':'week'
    if(key==='rank')return !x.rank.n?'unknown':x.rank.n<=5?'top':x.rank.n<=10?'middle':x.rank.n<=20?'lower':'other'
    return key==='period'?result(x.period):x.venue
  }
  function filter(sample,f,sport){
    const out=[]
    for(const x of sample){
      if(f.from&&x.m.date<f.from||f.to&&x.m.date>f.to||f.venue&&f.venue!==x.venue||
        f.source&&f.source!==x.rank.type||f.rest&&f.rest!==bucket(x,'rest')||
        f.low&&(!x.rank.n||x.rank.n<+f.low)||f.high&&(!x.rank.n||x.rank.n>+f.high))continue
      const period=orient(periodScore(x.m,f.phase,sport),x.i)
      if(f.outcome&&f.outcome!==result(period))continue
      out.push({...x,period})
    }
    return out.reverse()
  }
  function select(key,label,options,choice=''){
    return `<label>${label}<select name="${key}">${options.map(([v,t])=>
      `<option value="${esc(v)}" ${v===choice?'selected':''}>${esc(t)}</option>`).join('')}</select></label>`
  }
  const field=(name,label,type,extra='')=>`<label>${label}<input type="${type}" name="${name}" ${extra}></label>`
  function form(teams,selected,sport){
    const all=['','ทั้งหมด']
    return `<form class="rl-filters" aria-label="เงื่อนไขการวิจัย">
      <div class="rl-title"><h3>วิเคราะห์ผลงานรายทีม</h3><button type="reset">ล้างตัวกรอง</button></div>
      <div class="rl-fields">
        ${select('team','ทีมที่วิเคราะห์',teams.map(t=>[t,t]),selected)}
        ${select('venue','สนาม',[all,...Object.entries(venueNames)])}
        ${field('from','ตั้งแต่วันที่','date')}${field('to','ถึงวันที่','date')}
        ${select('source','ที่มาอันดับคู่แข่ง',[all,...Object.entries(rankTypes)])}
        <div class="rl-range">${field('low','อันดับตั้งแต่','number','min="1" step="1" placeholder="ต่ำสุด"')}${field('high','ถึงอันดับ','number','min="1" step="1" placeholder="สูงสุด"')}</div>
        ${select('rest','วันพักก่อนแข่ง',[all,...bands.rest])}
        ${select('phase','ช่วงที่วิเคราะห์',Object.entries(phases[sport]))}
        ${select('outcome','ผลเฉพาะช่วง',[all,...Object.entries(outcomes),['missing','ไม่มีสกอร์ช่วงนี้']])}
        ${select('group','แยกกราฟตาม',[['venue','สนาม'],['rest','วันพัก'],['rank','อันดับคู่แข่ง'],['period','ผลเฉพาะช่วง']])}
      </div>
    </form>`
  }
  const counts=rows=>['W','D','L'].map(r=>rows.filter(x=>x.res===r).length)
  function split(rows,key,phase){
    const groupName={venue:'สนาม',rest:'วันพัก',rank:'อันดับคู่แข่ง',period:'ผล'+phase}[key]
    const legends=['ชนะ','เสมอ','แพ้']
    return `<section class="rl-split"><div class="rl-title"><h4>ผลจบเกมตาม${groupName}</h4>
        <div class="rl-legend">${legends.map((l,i)=>`<span class="rl-c${i}">${l}</span>`).join('')}</div></div>
      <div class="rl-band rl-label"><span>${groupName}</span><span>สัดส่วนผล</span><span>ชนะ / เสมอ / แพ้</span><span>ชนะ %</span></div>
      ${bands[key].map(([v,label])=>{
        const group=rows.filter(x=>bucket(x,key)===v),n=group.length
        if(!n)return ''
        const tallies=counts(group)
        let start=0
        const bars=tallies.map((x,i)=>{
          const y=start
          start+=x
          return `<rect class="rl-c${i}" x="${y}" width="${x}" height="1"/>`
        }).join('')
        return `<div class="rl-band"><span>${label} <small>${n} นัด</small></span>
          <svg aria-hidden="true" viewBox="0 0 ${n} 1" preserveAspectRatio="none">${bars}</svg>
          <span>${tallies.join(' / ')}</span><b>${pct(tallies[0],n)}</b></div>`
      }).join('')}</section>`
  }

  function summary(rows,sample,f,sport,phase){
    const [w,d,l]=counts(rows),unit=units[sport],n=rows.length
    const [gf,ga]=sum(rows.map(x=>x.ft))
    const facts=[['นัดที่เข้าเกณฑ์',n+' / '+sample.length],['ชนะ / เสมอ / แพ้',[w,d,l].join(' / ')],['อัตราชนะ',pct(w,n)],
      [unit+'ได้ / เสีย',gf+' / '+ga],['เฉลี่ยได้ / เสีย',mean(rows.map(x=>x.ft[0]))+' / '+mean(rows.map(x=>x.ft[1]))]]
    const extraStats=extra[sport].map(([k,t])=>{
      const vals=rows.map(x=>x.m.stats?.[k]?.[x.i]).filter(Number.isFinite)
      return vals.length?`<div><dt>${t}</dt><dd>${mean(vals)} <small>จาก ${vals.length} นัด</small></dd></div>`:''
    }).join('')
    const rankN=rows.filter(x=>x.rank.type==='recorded').length
    const estN=rows.filter(x=>x.rank.type==='estimated').length
    const phaseN=rows.filter(x=>x.period).length
    return `<div class="rl-heading"><h3>${window.center?.badge?.(f.team,rows[0].m.code)||''}${esc(f.team)}</h3>
      <span role="status">${n} นัดที่เข้าเกณฑ์จาก ${sample.length} นัดที่จบแล้ว</span></div>
      <dl class="rl-kpis">${facts.map(([name,v])=>`<div><dt>${name}</dt><dd>${v}</dd></div>`).join('')}</dl>
      ${n<5?'<p class="rl-warning">ตัวอย่างน้อยกว่า 5 นัด ควรอ่านอัตราชนะควบคู่กับจำนวนนัด</p>':''}
      <div class="rl-grid">${split(rows,f.group,phase)}
      <section class="rl-more"><h4>ข้อมูลที่ใช้คำนวณ</h4>
        <p>อันดับคู่แข่ง · บันทึกก่อนแข่ง ${rankN} นัด · ประมาณ ${estN} นัด · ไม่ทราบ ${n-rankN-estN} นัด</p>
        <p>มีสกอร์${phase} ${phaseN} นัด · ทราบช่วงพัก ${rows.filter(x=>x.rest!=null).length} นัด</p>
        ${extraStats?`<h4>ค่าเฉลี่ยเต็มเกมของทีม</h4><dl>${extraStats}</dl>`:''}
      </section></div>`
  }
  function rankCell(r){
    if(!r.n)return '—'
    const p=r.proof
    const stamp=p?.checkedAt&&time(p.checkedAt)?dates.format(new Date(p.checkedAt))+' '+time(p.checkedAt):''
    return `#${r.n}<small title="${esc([p?.scope,stamp].filter(Boolean).join(' · '))}">${p?'บันทึก':'ประมาณ'}${p?.provider?' · '+esc(p.provider):''}</small>`
  }
  function table(rows,phase,sport,max){
    return `<section class="rl-games"><div class="rl-title"><h4>ผลการแข่งขัน · ${rows.length} นัด</h4>
      ${typeof window.saveRows==='function'?'<div><button data-rl-export="csv">ดาวน์โหลด CSV</button> <button data-rl-export="xlsx">Excel</button></div>':''}</div>
      <p>สกอร์ทีมที่วิเคราะห์อยู่ด้านหน้าเสมอ · เลือกชื่อคู่แข่งเพื่อดูรายละเอียดนัดนั้น</p>
      <div class="rl-scroll" tabindex="0" role="region" aria-label="รายการนัดที่เข้าเกณฑ์">
      <table><thead><tr>${['วันแข่ง (ไทย)','คู่แข่ง','สนาม','อันดับทีม','อันดับคู่แข่ง','วันพัก',phase,'จบเกม','ผล'].map(h=>'<th scope="col">'+h+'</th>').join('')}</tr></thead>
      <tbody>${rows.slice(0,max).map(({m,opp,venue,own,rank,rest,period,ft,res})=>{
        const url='/sports-center.html?'+new URLSearchParams({sport,day:m.date,game:m.id})
        return `<tr><td>${dates.format(new Date(m.date))}<small>${time(m.utc)}</small></td>
        <th scope="row">${m.id?`<a href="${esc(url)}">${esc(opp)} ↗</a>`:esc(opp)}</th><td>${venueNames[venue]}</td>
        <td>${rankCell(own)}</td><td>${rankCell(rank)}</td><td>${rest??'—'}</td><td>${score(period)}</td>
        <td><b>${score(ft)}</b></td><td><span class="rl-${res}">${outcomes[res]}</span></td></tr>`
      }).join('')}</tbody></table></div>
      ${rows.length>max?`<button data-rl-next>แสดงเพิ่มอีก ${Math.min(25,rows.length-max)} นัด</button>`:''}</section>`
  }
  function exportRows(rows,team,phase,sport){
    return [['รายการ','ฤดูกาล','วันที่ (ไทย)','เวลา (ไทย)','ทีม','คู่แข่ง','สนาม','อันดับทีม','ที่มาอันดับทีม','อันดับคู่แข่ง','ที่มาอันดับคู่แข่ง','แหล่งอันดับคู่แข่ง','เวลาบันทึกอันดับคู่แข่ง','นัดก่อนหน้า','วันพัก',phase+' ได้',phase+' เสีย','จบเกม ได้','จบเกม เสีย','ผล',...extra[sport].map(e=>e[1]),'รหัสนัด'],
      ...rows.map(({m,i,opp,venue,own,rank,previous,rest,period,ft,res})=>[
        m.code,m.season,m.date,time(m.utc),team,opp,venueNames[venue],own.n,rankTypes[own.type],rank.n,rankTypes[rank.type],rank.proof?.provider,rank.proof?.checkedAt,previous,rest,...(period||['','']),...ft,outcomes[res],
        ...extra[sport].map(([k])=>m.stats?.[k]?.[i]),m.id
      ].map(v=>v??''))]
  }
  function render(target,{sport,code,year,rows=[],details={},team}){
    const games=finals(rows,details)
    const teams=[...new Set(rows.flatMap(m=>[m.home,m.away]).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'th'))
    if(!games.length){
      target.innerHTML='<p class="rb-lab" role="status">ยังไม่มีผลจบเกมในรายการนี้ ลองเลือกฤดูกาลอื่น</p>'
      return
    }
    const selected=teams.includes(team)?team:teams.find(t=>games.some(m=>member(m,t)))
    target.innerHTML=`<div class="rb-lab">${form(teams,selected,sport)}
    <details><summary>วิธีนับวันพัก อันดับ และผลการแข่งขัน</summary>
      <p>นับเฉพาะนัดที่จบแล้วของทีมที่เลือกในข้อมูลที่โหลดมา หนึ่งนัดนับครั้งเดียว สนามกลางแยกจากเหย้าและเยือน</p>
      <p>วันพักคือจำนวนวันเต็มตามปฏิทินไทยที่คั่นระหว่างสองนัดในรายการนี้ คำนวณก่อนกรอง ไม่รวมรายการอื่น นัดแรกไม่ทราบวันพัก</p>
      <p>อันดับก่อนแข่งแยกตามที่มา โดย “บันทึก” มีหลักฐานจากแหล่งข้อมูล และ “ประมาณ” มาจากการคำนวณ หากระบุช่วงอันดับ ระบบจะตัดนัดที่ไม่มีอันดับคู่แข่งออก</p>
      <p>ผลเฉพาะช่วงใช้คัดนัดเท่านั้น สรุปผลจาก${{FB:'สกอร์ในเวลาปกติ',BB:'คะแนนจบเกมรวมต่อเวลา',AF:'คะแนนจบเกมรวมต่อเวลา',BS:'รันรวมทุกอินนิง',IH:'สกอร์จบเกม',BV:'จำนวนเซตที่ชนะ',TT:'จำนวนเกมที่ชนะ',VB:'จำนวนเซตที่ชนะ ส่วนสกอร์รายเซตแสดงเป็นแต้ม'}[sport]} เครื่องหมาย — หมายถึงไม่มีข้อมูล</p>
    </details><div class="rl-results"></div></div>`
    const controls=target.querySelector('.rl-filters'),out=target.querySelector('.rl-results')
    let current=[],f,phase,max
    function update(){
      f=Object.fromEntries(new FormData(controls))
      current=[]
      max=25
      const message=f.from&&f.to&&f.from>f.to?'วันเริ่มต้นต้องไม่เกินวันสิ้นสุด':
        !controls.checkValidity()?'ระบุอันดับเป็นจำนวนเต็มตั้งแต่ 1 ขึ้นไป':
        f.low&&f.high&&+f.low>+f.high?'อันดับเริ่มต้นต้องไม่เกินอันดับสุดท้าย':''
      if(message){out.innerHTML='<p role="alert">'+message+'</p>';return}
      phase=phases[sport][f.phase]
      const sample=teamSample(games,f.team)
      current=filter(sample,f,sport)
      out.innerHTML=current.length?summary(current,sample,f,sport,phase)+table(current,phase,sport,max):
        `<p role="status">${esc(f.team)} · 0 จาก ${sample.length} นัดที่จบแล้ว ลองปรับเงื่อนไขหรือล้างตัวกรอง</p>`
    }
    controls.onchange=update
    controls.oninput=e=>{if(e.target.tagName==='INPUT')update()}
    controls.onsubmit=e=>{e.preventDefault();update()}
    controls.onreset=()=>queueMicrotask(update)
    out.onclick=e=>{
      const b=e.target.closest('button')
      if(!b)return
      if(b.hasAttribute('data-rl-next')){
        max+=25
        out.querySelector('.rl-games').outerHTML=table(current,phase,sport,max)
        out.querySelectorAll('tbody a')[max-25]?.focus({preventScroll:true})
      }
      if(b.dataset.rlExport)window.saveRows(['Rallybook',sport,code,year,'research'].join('-'),exportRows(current,f.team,phase,sport),b.dataset.rlExport)
    }
    update()
  }
  window.rbLab={render}
})()
