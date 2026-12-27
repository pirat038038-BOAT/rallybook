;(() => {
  'use strict'

  function blank(t) {
    return { t, p: 0, w: 0, d: 0, l: 0, gf: 0, ga: 0, gd: 0, pts: 0, pct: 0, last: [], rf: 0, ra: 0 }
  }

  function kickoff(game) {
    const time = game.utc ? Date.parse(game.utc) : NaN
    if (Number.isFinite(time)) return time
    return Date.parse(game.date + 'T00:00:00+07:00') || 0
  }

  function record(row, game, side, volleyball) {
    const scored = game.ft[side], conceded = game.ft[1 - side]
    const result = scored > conceded ? 'W' : scored < conceded ? 'L' : 'D'
    row.p++
    row[result.toLowerCase()]++
    row.gf += scored
    row.ga += conceded
    row.gd += scored - conceded
    row.pts += volleyball && scored + conceded === 5
      ? (scored > conceded ? 2 : 1)
      : (scored > conceded ? 3 : scored === conceded ? 1 : 0)
    row.pct = row.w / row.p
    if (volleyball) {
      for (const pair of game.periods || []) {
        row.rf += pair[side]
        row.ra += pair[1 - side]
      }
    }
    row.last.push(result)
  }

  // Olympic groups: only break a tie by direct meetings once the cohort
  // has completed its round robin, before using overall score difference.
  function headToHead(rows, finals) {
    const cohorts = new Map()
    for (const row of rows) {
      const key = row.w + '/' + row.p
      if (!cohorts.has(key)) cohorts.set(key, new Map())
      cohorts.get(key).set(row.t, row)
    }
    for (const tied of cohorts.values()) {
      if (tied.size < 2) continue
      const meetings = finals.filter(m => tied.has(m.home) && tied.has(m.away))
      if (meetings.length !== tied.size * (tied.size - 1) / 2) continue
      for (const row of tied.values()) row.tie = blank(row.t)
      for (const m of meetings) {
        record(tied.get(m.home).tie, m, 0, false)
        record(tied.get(m.away).tie, m, 1, false)
      }
    }
  }

  const ratio = (a, b) => b ? a / b : a ? 1e9 : 0
  const scores = (a, b) => b.gd - a.gd || b.gf - a.gf
  const compare = {
    FB: (a, b) => b.pts - a.pts || scores(a, b),
    BB: (a, b) => b.pct - a.pct || b.w - a.w ||
      (a.tie && b.tie && (b.tie.w - a.tie.w || scores(a.tie, b.tie))) || scores(a, b),
    VB: (a, b) => b.pts - a.pts || b.w - a.w ||
      ratio(b.gf, b.ga) - ratio(a.gf, a.ga) || ratio(b.rf, b.ra) - ratio(a.rf, a.ra)
  }

  window.leagueTable = function leagueTable(games, sport, venue = 'all', formCount = 5) {
    const table = new Map()
    const finals = []
    for (const m of games) {
      if (m.dailyOnly || m.knockout) continue
      for (const t of [m.home, m.away]) {
        if (!table.has(t)) table.set(t, blank(t))
      }
      if (!m.live && !m.liveScore && Array.isArray(m.ft) && m.ft.length === 2 && m.ft.every(Number.isFinite)) finals.push(m)
    }
    // Input may be ordered newest-first. Sort a fresh list, never the caller's array.
    finals.sort((a, b) => kickoff(a) - kickoff(b))
    for (const m of finals) {
      for (const side of [0, 1]) {
        const location = m.unverifiedSides ? 'unknown' : m.neutral ? 'neutral' : side ? 'away' : 'home'
        if (venue === 'all' || location === venue) {
          record(table.get(side ? m.away : m.home), m, side, sport === 'VB')
        }
      }
    }
    const rows = [...table.values()]
    if (sport === 'BB' && venue === 'all' && ['BX0264', 'BX0265'].includes(finals[0]?.code) &&
        finals.every(m => m.group)) headToHead(rows, finals)

    const additional = ['BS','AF','IH','TT','BV'].includes(sport)
    if (additional) for (const row of rows) row.pct = row.p ? (row.w + row.d / 2) / row.p : 0
    const order = additional ? (a,b) => b.pct-a.pct || scores(a,b) : compare[sport] || compare.FB
    rows.sort((a, b) => order(a, b) || a.t.localeCompare(b.t))
    // Limit only the form column. Zero keeps every result in this venue.
    return rows.map(({ rf, ra, tie, last, ...row }, i) => ({
      ...row, last: formCount > 0 ? last.slice(-formCount) : last, rank: i + 1
    }))
  }
})()

// Update pre-match estimates after new results arrive, without counting
// simultaneous matches or using a later result to rank an earlier game.
;(()=>{
 const start=m=>m.utc?Date.parse(m.utc):Date.parse(m.date+'T00:00:00+07:00')
 window.refreshRanks=(games,sport,asOf,kind)=>{
  if (['BS','AF','IH','BV','TT'].includes(sport))return
  const cutoff=Date.parse(asOf)
  const end=m=>start(m)+(m.utc?(sport==='FB'?120:150):1440)*60000
  if(!games.some(m=>m.ft&&end(m)>cutoff))return
  const groups=new Map()
  for(const m of games){
   if(m.dailyOnly||m.knockout||!m.group&&kind!=='League')continue
   const key=m.group||'all'
   if(!groups.has(key))groups.set(key,[])
   groups.get(key).push(m)
  }
  for(const fixtures of groups.values()){
   const completed=fixtures.filter(m=>m.ft).sort((a,b)=>end(a)-end(b))
   const participants=fixtures.map(({home,away})=>({home,away}))
   let until=0,previous=-1,ranks=new Map()
   for(const m of fixtures.slice().sort((a,b)=>start(a)-start(b))){
    if(start(m)<cutoff)continue
    while(until<completed.length&&end(completed[until])<=start(m))until++
    if(until!==previous){
     const table=window.leagueTable([...completed.slice(0,until),...participants],sport)
     ranks=new Map(table.filter(x=>x.p).map(x=>[x.t,x.rank]))
     previous=until
    }
    const r=[ranks.get(m.home)||null,ranks.get(m.away)||null]
    if(r.some(Boolean))m.rank=r.map((v,i)=>m.rankSource?.[i]?m.rank?.[i]:v)
   }
  }
 }
})()
