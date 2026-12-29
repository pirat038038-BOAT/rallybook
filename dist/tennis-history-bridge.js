/* Tennis history uses the same private, dated records as the player tables.
   The overview is independent of their per-player pagination and sort. */
(() => {
  'use strict'
  const panels = new WeakMap()
  const day = value => /^\d{4}-\d\d-\d\d$/.test(value) &&
    Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value
  const key = url => url ? String(url).split('?')[0].replace(/\/?$/, '/') : ''
  const rank = (item, date) => Number.isSafeInteger(item?.rank) && item.rank > 0 &&
    day(item.date) && item.date <= date ? item.rank : null
  const title = { 'singles-women':'หญิงเดี่ยว', 'singles-men':'ชายเดี่ยว',
    'doubles-women':'หญิงคู่', 'doubles-men':'ชายคู่', 'doubles-mixed':'คู่ผสม' }

  // Native WTA/ATP scores are winner-first. Keep their order, their actual
  // match date (never the event start), and the archive's paired market rules.
  function nativeRows(ctx, person, i) {
    const rows = []
    for (const row of ctx.data[i]?.rows || []) {
      if (!day(row[16]) || ![0, 1].includes(row[7]) || ['W/O', 'V'].includes(row[9]) ||
          !/\d+-\d+/.test(row[8]) || /walkover|w\/o/i.test(row[8])) continue
      const event = ctx.events[row[13]] || {}
      const r = {date:row[16], id:row[13]+':'+row[1], eventTitle:event.title || row[2],
        round:row[4], opponentId:row[10], score:row[8], winner:Boolean(row[7]),
        status:row[9]==='R'?'retired':'completed', gender:ctx.gender, discipline:'singles',
        surface:row[3], level:event.level, host:event.host, names:[person.name,row[5]],
        native:true, source:event.url, fixture:row[19]==='TennisExplorer'?'te-'+row[1]:row[20]?.matchId}
      const market = window.RallybookCareerMatches.nativeMarket(row, r, person)
      rows.push({...r, ...market})
    }
    return rows
  }

  function formatMatch(r, me, rival, ctx) {
    const type = window.RallybookCareerMatches.typeCode(r)
    if (!title[type] || r.warning || !day(r.date) || r.played === false ||
        !window.RallybookCareerMatches.completed(r.status, r.winner)) return null
    const own = r.side ?? 0
    if (![0, 1].includes(own)) return null
    const opp = 1-own, doubles = r.discipline === 'doubles'
    const members = r.people || [[], []]
    const locate = (side, player) => player?.url
      ? members[side]?.findIndex(m => key(m.url) === player.url) ?? -1 : -1
    const self = doubles ? locate(own, me) : 0
    if (self < 0) return null
    const opposite = locate(opp, rival)
    const shared = rival && (opposite >= 0 || (!doubles && String(r.opponentId) === rival.id))
    const ownRank = rank(r.ranks?.[own]?.[self], r.date)
    const opponents = (r.ranks?.[opp] || []).map(item => rank(item, r.date))
    const oppRank = !doubles ? opponents[0] ?? null :
      shared ? opponents[opposite] ?? null :
      opponents.length === 2 && opponents.every(n => n != null) ? (opponents[0]+opponents[1])/2 : null
    const price = r.prices
    const hasPrice = Array.isArray(price?.values) && price.values.length === 2 &&
      price.values.every(p => Number.isFinite(p) && p > 1) &&
      ['best_closing','source_display'].includes(price.kind) && /^https:\/\//.test(price.source) &&
      (!price.date || day(price.date) && price.date <= r.date)

    // Daily records are A–B, while native season logs store winner–loser.
    const ownFirst = r.scoreBasis ? own === 0 : r.winner
    const selfName = doubles ? r.names[own] : me.name
    const oppName = shared && !doubles ? rival.name : r.names?.[opp] || r.opponent
    if (!selfName || !oppName) return null
    const otherKey = shared ? rival.id : 'opponent:' + (r.opponentId || r.id)
    const tournamentUrl = me.profile && r.event ? '/career.html?' + new URLSearchParams({
      player:me.profile, year:ctx.year, event:r.event, discipline:r.discipline, gender:r.gender,
      view:'matches', scope:'tournament', category:'all'
    }) + '#career-matches' : ''
    const start = /^\d\d:\d\d$/.test(r.time) ? r.date+'T'+r.time+':00+07:00' : null
    return {
      date:r.date, start, season:String(ctx.year), category:title[type], round:r.round,
      rankScopes:[type,type], sideNames:doubles ? r.names : null,
      a:ownFirst ? selfName : oppName, b:ownFirst ? oppName : selfName,
      aKey:ownFirst ? me.id : otherKey, bKey:ownFirst ? otherKey : me.id,
      league:r.eventTitle, country:window.RallybookHistoryControls.countryLabel(r.host),
      score:(r.score || '—')+(r.status==='retired'?' (ถอนตัว)':''),
      winner:r.winner === ownFirst ? 'a' : 'b',
      prices:hasPrice ? [price.values[ownFirst ? own : opp], price.values[ownFirst ? opp : own]] : null,
      book:hasPrice && price.kind==='best_closing' ? 'minmaxxxer' : '',
      phase:hasPrice && price.kind==='best_closing' ? 'close' : '',
      provider:'Rallybook Tennis',
      rankA:ownFirst ? ownRank : oppRank, rankB:ownFirst ? oppRank : ownRank,
      rankSource:doubles ? 'Rallybook Tennis · อันดับคู่รายบุคคล' : 'Rallybook Tennis · '+(ctx.gender==='men'?'ATP':'WTA'),
      url:r.native ? '/'+window.RallybookPlayerLinks.stats(ctx.gender,ctx.year,me.id,r.id) :
        r.scoreBasis ? '/hub.html?'+new URLSearchParams({view:'match',day:r.date,match:r.id}) : tournamentUrl,
      tournamentUrl
    }
  }

  async function season(ctx, nodes, registry) {
    const [index] = await Promise.all([registry, ctx.historyReady])
    const roster = Object.values(index?.players || {})
    const teams = ctx.pair.map((person,i) => {
      const url = key(nodes[i]?.dataset.source || person.explorerUrl || person.profileUrl)
      const player = roster.find(p => p.url === url)
      return {name:person.name,id:String(person.id),url,profile:player?.id}
    })
    const opts = {surface:ctx.surface,level:ctx.level==='ไม่ระบุระดับ'?'__unknown__':ctx.level}
    const groups = new Map(), seen = new Map()
    let partial = false
    for (const [i, me] of teams.entries()) {
      const saved = await nodes[i]?.historyData?.promise?.catch(() => null)
      if (!saved || saved.missing || saved.unavailable?.length || saved.failed?.length) partial = true
      const raw = saved?.rows?.length ? saved.rows : nativeRows(ctx, me, i)
      for (const r of window.RallybookHistoryControls.apply(raw, opts)) {
        const match = formatMatch(r, me, teams[1-i], ctx)
        if (!match) continue
        const type = window.RallybookCareerMatches.typeCode(r)
        if (!groups.has(type)) groups.set(type, [])
        // A shared fixture occurs in both archives. Native indices belong to
        // the player, so compare mirrored event/date/round/score records.
        if (teams[1-i] && [match.aKey,match.bKey].includes(teams[1-i].id)) {
          const fixture = r.fixture || r.id
          const id = type+'|'+(/^te-\d+$/.test(fixture) ? fixture :
            [r.date,r.event || r.eventTitle,r.round,r.score].join('|'))
          const existing = seen.get(id)
          if (existing) {
            for (const side of ['a','b']) {
              const k = side==='a'?'rankA':'rankB'
              existing[k] ??= existing[side+'Key']===match.aKey ? match.rankA : match.rankB
            }
            continue
          }
          seen.set(id,match)
        }
        groups.get(type).push(match)
      }
    }
    return {teams:teams.map(({id,name}) => ({id,name})), groups, partial}
  }

  function mount(root, ctx) {
    const old = panels.get(root)
    old?.release?.()
    if (!window.rbHistory?.mount || !window.RallybookCareerMatches) return
    const nodes = [...root.querySelectorAll('.log .player-history')]
    // Reuse the pending index request from the original annual history.
    const registry = window.RallybookCareer?.get('careers/index.json.gz').catch(() => null)
    const panel = document.createElement('details')
    panel.className = 'box rb-tennis-history'
    panel.innerHTML = '<summary>กราฟอันดับและราคารายนัด · ประวัติส่วนตัว'+
      (ctx.pair.length>1?' และ H2H':'')+'</summary><p role="status">กำลังตรวจประวัติแมตช์ในคลัง…</p>'+
      '<label hidden>ประเภทการแข่งขัน <select style="max-width:15rem"></select></label><div></div>'
    const host = panel.lastElementChild
    const note = panel.querySelector('p'), picker = panel.querySelector('select')
    const state = {panel, release:null}
    panels.set(root,state)
    root.prepend(panel)
    const active = () => panel.isConnected && panels.get(root) === state
    panel.addEventListener('toggle',async () => {
      if (!panel.open || !active() || state.loading) return
      state.loading = true
      try {
        const {teams, groups, partial} = await season(ctx,nodes,registry)
        if (!active()) return
        for (const [id,label] of Object.entries(title)) {
          if (groups.has(id)) picker.add(new Option(label,id))
        }
        if (!picker.length) {
          note.textContent = 'ไม่พบผลที่ยืนยันวันแข่งตามตัวกรองนี้ · ดูประวัติและรายการรอยืนยันด้านล่าง'
          return
        }
        picker.parentElement.hidden = false
        picker.onchange = () => {
          state.release?.()
          const doubles = picker.value.startsWith('doubles')
          note.textContent = (partial?'โหลดคลังได้บางส่วน · ':'')+
            'ใช้ผลที่ยืนยันวันแข่งและลงเล่นจริงในฤดูกาล '+ctx.year+' · ไม่นับ W/O'+
            (doubles?' · อันดับคู่เป็นของแต่ละคน ฝั่งคู่แข่งอื่นใช้ค่าเฉลี่ยเมื่อพบทั้งสองอันดับ · H2H นับเฉพาะตอนอยู่คนละฝั่ง':'')
          host.replaceChildren()
          state.release = window.rbHistory.mount(host,{
            code:'TN',teams,rows:groups.get(picker.value),pair:false,
            limit:10,layout:teams.length===2?'split':'single',season:String(ctx.year),
            rankDescription:doubles?'อันดับคู่รายบุคคลจากคลัง Rallybook':'อันดับเดี่ยวจากคลัง Rallybook · '+(ctx.gender==='men'?'ATP':'WTA')
          })
        }
        picker.onchange()
      } catch {
        note.textContent = 'เปิดกราฟไม่ได้ในขณะนี้ · ใช้ตารางประวัติเดิมด้านล่างได้'
        state.loading = false
        picker.replaceChildren()
        picker.parentElement.hidden = true
      }
    })
    panel.open = old?.panel.open || false
  }
  window.RallybookTennisHistory = {mount}
})()
