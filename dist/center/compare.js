;(() => {
  'use strict'
  const esc = x => String(x ?? '').replace(/[&<>"']/g, c => ({
    '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
  })[c])
  const venues = {all:'รวมทุกสนาม',home:'เหย้า',away:'เยือน',neutral:'สนามกลาง',unknown:'ไม่ระบุเหย้าเยือน'}
  const results = {W:'ชนะ',D:'เสมอ',L:'แพ้'}
  const units = {FB:'ประตู',BB:'แต้ม',VB:'เซต',BV:'เซต',TT:'เกม',IH:'ประตู',BS:'รัน',AF:'แต้ม'}
  const dates = new Intl.DateTimeFormat('th-TH-u-ca-gregory',{
    day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Bangkok'
  })
  const day = m => {
    const time = Date.parse(m.utc || m.date)
    return Number.isFinite(time) ? dates.format(time) : 'ไม่ระบุวัน'
  }
  const pair = p => Array.isArray(p) && p.length === 2 && p.every(n => Number.isInteger(n) && n >= 0)
  const has = (m,t) => m.home === t || m.away === t
  const place = (m,t) => m.unverifiedSides ? 'unknown' : m.neutral ? 'neutral' : m.home === t ? 'home' : 'away'
  const won = m => Number(m.diff > 0)
  const tied = m => Number(m.diff === 0)
  const sum = (list, fn) => list.reduce((total,m) => total + fn(m), 0)
  const points = p => p[0] + p[1]
  const complete = m => !!(pair(m?.ft) && !m.live && !m.liveScore && m.home && m.away && m.home !== m.away &&
    !/^(?:pre|live|scheduled|postponed|cancell?ed|suspended|abandoned|in[_ -]?progress)$/i.test(m.status || ''))
  const newest = (a,b) => String(b.date).localeCompare(String(a.date)) ||
    (Date.parse(b.utc) || 0) - (Date.parse(a.utc) || 0)

  function perspective(game, team) {
    const i = game.home === team ? 0 : 1
    const scored = game.ft[i], allowed = game.ft[1-i], diff = scored - allowed
    return {game, i, scored, allowed, diff, result:diff > 0 ? 'W' : diff === 0 ? 'D' : 'L',
      opponent:i ? game.home : game.away, venue:place(game,team)}
  }

  // Only direct meetings have a rolling cutoff. Match dates are Bangkok
  // calendar dates; include today and the anniversary (Feb 28 for Feb 29).
  function h2hPeriod(through=now()) {
    const start = new Date(through+'T00:00:00Z')
    const month = start.getUTCMonth()
    start.setUTCFullYear(start.getUTCFullYear()-1)
    if (start.getUTCMonth() !== month) start.setUTCDate(0)
    const from = start.toISOString().slice(0,10)
    return {from, through, contains: m => m.date>=from && m.date<=through}
  }

  // A season ID may look exactly like a calendar year (e.g. NBA 2025).
  function inPeriod(m, key) {
    if (key==='all') return true
    return key.startsWith('season:') ? String(m.season)===key.slice(7) : m.date?.slice(0,4)===key
  }

  function teamGames(games, team, venue, period='all') {
    return games.filter(m => complete(m) && has(m,team) && inPeriod(m,period) &&
      (venue === 'all' || place(m,team) === venue)).sort(newest)
  }

  function select(allGames, teams, opts) {
    const venue = Object.hasOwn(venues,opts.venue) ? opts.venue : 'all'
    const n = String(opts.n ?? '10')
    const cap = n === '0' || n === 'all' ? Infinity : [5,10,15,20,25].includes(+n) ? +n : 10
    const [a,b] = teams
    const played = teams.map(t => teamGames(allGames,t,venue))
    const samples = played.map((list,i) => list.slice(0,cap).map(m => perspective(m,teams[i])))
    const period = opts.period || h2hPeriod()
    const meetings = played[0].filter(m => has(m,b) && period.contains(m)).slice(0,cap).map(m => perspective(m,a))
    // H2H uses team A's venue, just like the match list. Independent form
    // samples apply the same choice from each team's own perspective.
    const seasons = [...new Set(allGames.map(m => m?.season).filter(Boolean))].sort().join(', ')
    return {samples, meetings, venue, cap, seasons, period}
  }

  const average = (matches, measure) => {
    const values = matches.map(measure).filter(Number.isFinite)
    return {n:values.length, value:values.length ? sum(values,x => x) / values.length : null}
  }
  const share = (label,test) => [label,'%',m => {
    const v = test(m)
    return v == null ? null : v ? 100 : 0
  }]
  const period = (m,idx) => {
    const p = m.game.periods?.[idx]
    return pair(p) ? p : null
  }
  const tookFirst = m => {
    const p = period(m,0)
    return p && p[m.i] > p[1-m.i]
  }

  function measures(sport) {
    const unit = units[sport]
    const items = [
      share('อัตราชนะ',won),
      share('อัตราเสมอ',tied),
      share('อัตราแพ้',m => m.diff < 0),
      [unit+'ได้ต่อนัด','avg',m => m.scored],
      [unit+'เสียต่อนัด','avg',m => m.allowed],
      ['ผลต่างเฉลี่ย','signed',m => m.diff]
    ]
    if (sport === 'FB') return items.concat([
      share('ไม่เสียประตู',m => m.allowed === 0),
      share('ทั้งสองทีมทำประตู',m => m.scored > 0 && m.allowed > 0),
      share('นำเมื่อจบครึ่งแรก',m => {
        const {ht,ft} = m.game
        return pair(ht) && ht.every((v,i) => v <= ft[i]) ? ht[m.i] > ht[1-m.i] : null
      })
    ])
    if (sport === 'BB'||sport==='AF') return items.concat([
      share('ชนะควอเตอร์แรก',tookFirst),
      ['แต้มเฉลี่ยควอเตอร์ 4','avg',m => period(m,3)?.[m.i]],
      share('ชนะห่าง 1–5 แต้ม',m => m.diff > 0 && m.diff <= 5)
    ])
    if (sport==='BS'||sport==='IH') return items.concat([
      share(sport==='BS'?'นำเมื่อจบอินนิงแรก':'นำเมื่อจบช่วงแรก',tookFirst),
      share('ชนะโดยไม่เสีย'+unit,m=>m.diff>0&&m.allowed===0),
      share('ชนะห่าง 1 '+unit,m=>m.diff===1)
    ])
    if (sport==='TT'||sport==='BV') return items.concat([
      share('ชนะ'+unit+'แรก',tookFirst),
      share('ชนะโดยไม่เสีย'+unit,m=>m.diff>0&&m.allowed===0),
      share('ชนะห่าง 1 '+unit,m=>m.diff===1)
    ])
    return items.concat([
      share('ชนะเซตแรก',tookFirst),
      share('ชนะโดยไม่เสียเซต',m => m.diff > 0 && m.allowed === 0),
      share('เล่นถึงเซตที่ 5',m => points(m.game.ft) === 5)
    ])
  }

  function number(value,format) {
    if (value == null) return '—'
    if (format === '%') return value.toFixed(1).replace(/\.0$/,'')+'%'
    return (format === 'signed' && value > 0 ? '+' : '') + value.toFixed(2)
  }

  function metric([label,format,measure],samples) {
    const both = samples.map(list => average(list,measure))
    const max = format === '%' ? 100 : Math.max(1,...both.map(x => x.value || 0))
    const showN = both.some((x,i) => x.n < samples[i].length)
    const cells = both.map(({value,n}) => {
      const bar = format !== 'signed' && value != null
        ? `<progress aria-hidden="true" max="${max}" value="${value}"></progress>` : ''
      return `<td><div class="rc-value"><b>${number(value,format)}</b>${bar}</div>${
        showN ? '<small>จาก '+n+' นัด</small>' : ''
      }</td>`
    })
    return {label,format,both,html:`<tr>${cells[0]}<th scope="row">${label}</th>${cells[1]}</tr>`}
  }

  function tally(list) {
    const wins = sum(list,won), draws = sum(list,tied)
    return [wins,draws,list.length-wins-draws]
  }

  function matchLabel(m) {
    return [day(m.game),venues[m.venue],'พบ '+m.opponent,results[m.result],m.scored+'–'+m.allowed].join(' · ')
  }
  function form(list) {
    if (!list.length) return '<span class="rc-none">ไม่มีผล</span>'
    return '<div class="rc-run">'+list.slice().reverse().map(m =>
      `<span class="rc-${m.result}" title="${esc(matchLabel(m))}" aria-label="${esc(matchLabel(m))}" role="img">${m.result}</span>`
    ).join('')+'</div>'
  }
  function teamHead(t,list,code) {
    const logo = code && window.center?.badge ? window.center.badge(t,code) : ''
    return `<th scope="col"><span class="rc-name">${logo}${esc(t)}</span><small>${list.length} นัด</small></th>`
  }

  function headToHead(teams,meetings,venue) {
    const [a,b] = teams.map(esc)
    const scope = venue === 'all' || venue === 'neutral' ? venues[venue] : a+' เล่น'+venues[venue]
    if (!meetings.length) return `<div class="rc-h2h"><strong>H2H</strong> ไม่พบผลการพบกันในรอบ 1 ปี · ${scope}</div>`
    const [w,d,l] = tally(meetings).map(n => n+' ('+number(100*n/meetings.length,'%')+')')
    return `<section class="rc-h2h" aria-label="ผลการพบกันโดยตรง">
      <div><strong>H2H ในรอบ 1 ปี · ${meetings.length} นัด</strong><small>${scope}</small></div>
      <div class="rc-duel"><span>${a} <b>ชนะ ${w}</b></span><span>เสมอ <b>${d}</b></span><span>${b} <b>ชนะ ${l}</b></span></div>
    </section>`
  }

  function review(team,list,sport) {
    return `<div><h4>${esc(team)} · ${list.length} นัด</h4><ol>${list.map(m => {
      const g=m.game, name=esc(matchLabel(m))
      const inner=`<span>${day(g)}<small>${venues[m.venue]}</small></span><span>${esc(m.opponent)}</span>
        <b class="rc-${m.result}">${m.scored} – ${m.allowed}</b>`
      if (!g.id || !g.date) return '<li><span>'+inner+'</span></li>'
      const url = '/sports-center.html?'+new URLSearchParams({sport,day:g.date,game:g.id})
      return `<li><a href="${esc(url)}" aria-label="${name}">${inner}</a></li>`
    }).join('')}</ol></div>`
  }

  function report(sport,teams,data,metrics) {
    const {samples,meetings,venue,cap} = data
    const columns=['กีฬา','ทีม','ตัวกรองสนาม','ขอบเขต','ประเภท','สถิติ','ค่า','จำนวนนัดที่มีข้อมูล']
    const rows=[columns]
    teams.forEach((t,i) => {
      const prefix=[sport,t,venues[venue],cap===Infinity?'ทั้งหมด':cap+' นัดล่าสุด','ทุกคู่แข่ง']
      const n=samples[i].length
      tally(samples[i]).forEach((v,j) => rows.push([...prefix,['ชนะ','เสมอ','แพ้'][j],v,n]))
      for (const {label,format,both} of metrics) {
        const {n,value}=both[i]
        rows.push([...prefix,label+(format==='%'?' (%)':''),value==null?null:+value.toFixed(3),n])
      }
    })
    const pair=teams.join(' vs ')
    const n=meetings.length
    tally(meetings).forEach((count,i) => {
      const prefix=[sport,pair,teams[0]+' · '+venues[venue],cap===Infinity?'ทั้งหมด':cap+' นัดล่าสุด',
        `H2H · ${data.period.from} – ${data.period.through}`]
      const label=[teams[0]+' ชนะ','เสมอ',teams[1]+' ชนะ'][i]
      rows.push([...prefix,label,count,n],[...prefix,label+' (%)',n?+(100*count/n).toFixed(3):null,n])
    })
    rows[0].push('ฤดูกาลในขอบเขต')
    for (const row of rows.slice(1)) row.push(data.seasons)
    return rows
  }

  function render(container,allGames,sport,teamA,teamB,opts={}) {
    if (!container) return
    if (!teamA || !teamB || teamA===teamB || !Object.hasOwn(units,sport)) {
      container.replaceChildren()
      return
    }
    const teams=[teamA,teamB]
    const data=select(allGames,teams,opts)
    const {samples,meetings,venue,cap}=data
    const [left,right]=samples
    const code=allGames[0]?.code
    const metrics=measures(sport).map(m => metric(m,samples))
    const count=cap===Infinity?'ทุกนัด':'ไม่เกิน '+cap+' นัดล่าสุด'
    const scope={FB:'ผล 90 นาทีรวมทดเวลา',BB:'ผลรวมช่วงต่อเวลา',VB:'ผลรวมเป็นเซต',BV:'ผลรวมเป็นเซต',TT:'จำนวนเกมที่ชนะ',BS:'รันรวมทุกอินนิง',IH:'สกอร์จบเกม',AF:'ผลรวมช่วงต่อเวลา'}[sport]
    const files=typeof window.saveRows==='function' && (left.length || right.length)
      ? '<div class="rc-files"><button type="button" data-rc-file="csv" aria-label="ส่งออกสถิติเปรียบเทียบ CSV">CSV</button><button type="button" data-rc-file="xlsx" aria-label="ส่งออกสถิติเปรียบเทียบ Excel">Excel</button></div>' : ''
    const counts=list=>list.length?tally(list).join(' / '):'—'
    container.innerHTML=`<section class="rb-compare" aria-label="เปรียบเทียบผลงานของสองทีม">
      <div class="rc-top"><div><h3>เปรียบเทียบฟอร์มรายทีม</h3>
        <p>ทุกคู่แข่ง · ${count}ของแต่ละทีม · ${venues[venue]}</p></div>
        <label>จำนวนแมตช์ <select data-rc-limit aria-label="จำนวนนัดเปรียบเทียบฟอร์มรายทีม">
          ${[5,10,15,20,25,0].map(n=>`<option value="${n}" ${(n||Infinity)===cap?'selected':''}>${n?n+' นัด':'ทั้งหมด'}</option>`).join('')}
        </select></label>${files}</div>
      <table aria-label="ผลงานแยกรายทีมกับทุกคู่แข่ง">
        <thead><tr>${teamHead(teamA,left,code)}<th scope="col">ผลงาน</th>${teamHead(teamB,right,code)}</tr></thead>
        <tbody>
          <tr><td>${form(left)}</td><th scope="row">ฟอร์ม ${cap===Infinity?'ทุกนัด':cap+' นัดล่าสุด'}<small>เก่า → ใหม่</small></th><td>${form(right)}</td></tr>
          <tr><td>${counts(left)}</td><th scope="row">ชนะ / เสมอ / แพ้</th><td>${counts(right)}</td></tr>
          ${metrics.map(m=>m.html).join('')}
        </tbody>
      </table>
      <p class="rc-note">${scope} · นับเฉพาะนัดที่จบแล้ว · เครื่องหมาย — หมายถึงไม่มีข้อมูล</p>
      <details class="rc-review"><summary>ตรวจสอบนัดที่ใช้คำนวณ</summary>
        <p>เรียงจากใหม่ไปเก่า · สกอร์ของทีมที่เลือกอยู่ด้านหน้า</p>
        <div>${teams.map((t,i)=>review(t,samples[i],sport)).join('')}</div>
      </details>
      ${headToHead(teams,meetings,venue)}
      <p role="status" class="rc-message"></p>
    </section>`
    container.querySelector?.('[data-rc-limit]')?.addEventListener('change',e=>{
      const n=e.target.value
      if(opts.onLimit) opts.onLimit(n)
      else render(container,allGames,sport,teamA,teamB,{...opts,n})
      container.querySelector('[data-rc-limit]')?.focus({preventScroll:true})
    })
    for(const btn of container.querySelectorAll('[data-rc-file]')) {
      btn.addEventListener('click',()=>{
        try{
          window.saveRows(['Rallybook',sport,code,'compare',teamA,teamB].join('-'),report(sport,teams,data,metrics),btn.dataset.rcFile)
        }catch{
          container.querySelector('.rc-message').textContent='ส่งออกไม่ได้ กรุณาลองอีกครั้ง'
        }
      })
    }
  }

  window.rbCompare={render,complete,newest,teamGames,inPeriod,h2hPeriod}
})()
