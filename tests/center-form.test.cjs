const assert = require('node:assert/strict')
const {test} = require('node:test')
global.window = {}
require('../dist/center/standings.js')
require('../dist/center/compare.js')

for (const [sport, score] of Object.entries({FB:[2,1], BB:[90,80], VB:[3,1]})) {
  test(sport+' venue is relative to each team, before the form limit', () => {
    const games = Array.from({length:52}, (_,i) => ({
      date: new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10),
      home: i%2 ? 'A' : 'B', away: i%2 ? 'B' : 'A',
      ft: i%3 ? score : score.slice().reverse(),
      neutral: i===50, unverifiedSides: i===51
    })).reverse()
    games.unshift({date:'2026-03-01',home:'A',away:'B',ft:null})
    const order = games.slice()
    for (const venue of ['all','home','away']) {
      const reference = window.leagueTable(games,sport,venue)
      for (const n of [5,10,20,0]) {
        const table = window.leagueTable(games,sport,venue,n)
        for (const [index,row] of table.entries()) {
          const expected = games.filter(m => m.ft && (venue==='all' ||
            (!m.neutral && !m.unverifiedSides && m[venue]===row.t)))
          assert.equal(expected.length,venue==='all' ? 52 : 25)
          assert.deepEqual(window.rbCompare.teamGames(games,row.t,venue),expected)
          const form = expected.slice(0,n||Infinity).reverse().map(m => {
            const i = m.home===row.t ? 0 : 1
            return m.ft[i]>m.ft[1-i] ? 'W' : 'L'
          })
          assert.deepEqual(row,{...reference[index],last:form})
          assert.deepEqual(reference[index].last, form.slice(-5))
          assert.equal(row.p,expected.length)
        }
      }
    }
    assert.deepEqual(games,order)
  })
}
test('combined form includes draws and excludes unfinished games and knockout rounds', () => {
  const game = {date:'2026-02-01',home:'A',away:'B',ft:[1,1]}
  const list = [game,{...game,ft:null},{...game,live:[1,1]},{...game,knockout:true},{...game,dailyOnly:true}]
  for (const row of window.leagueTable(list,'FB','all',0)) assert.deepEqual(row.last,['D'])
  assert.deepEqual(window.rbCompare.teamGames([game],'A','away'),[])
})

test('direct meetings use an inclusive Bangkok calendar year, including a leap-day anniversary', () => {
  const period=window.rbCompare.h2hPeriod('2026-12-26')
  assert.equal(period.from,'2025-12-26')
  assert.equal(window.rbCompare.h2hPeriod('2024-02-29').from,'2023-02-28')
  assert.equal(window.rbCompare.h2hPeriod('2024-03-01').from,'2023-03-01')
  const dates=['2025-12-25','2025-12-26','2026-12-26','2026-12-27']
  assert.deepEqual(dates.filter(date=>period.contains({date})),dates.slice(1,3))
})

for (const sport of ['FB','BB','VB']) {
  test(sport+' direct encounters are capped at one year but team history spans seasons and years', () => {
    const period=window.rbCompare.h2hPeriod('2026-12-26')
    const rows=['2024-10-05','2025-01-01','2025-12-25','2025-12-26','2026-12-26'].map((date,i)=>({
      date,season:i<2?'2024':'2025',home:'A',away:'B',ft:i===4?[0,3]:[3,0]
    }))
    const {teamGames,render}=window.rbCompare
    assert.deepEqual(teamGames(rows,'B','away','season:2025'),[rows[4],rows[3],rows[2]])
    assert.deepEqual(teamGames(rows,'B','all','season:2024'),[rows[1],rows[0]])
    assert.deepEqual(teamGames(rows,'A','all'),rows.slice().reverse())
    assert.deepEqual(teamGames(rows,'B','away','2025'),[rows[3],rows[2],rows[1]])
    assert.deepEqual(teamGames(rows,'B','home','2025'),[])
    assert.equal(window.leagueTable(rows,sport,'all',0)[0].last.length,5)
    const container={querySelectorAll:()=>[]}
    render(container,rows,sport,'A','B',{n:'0',venue:'all',period})
    assert.match(container.innerHTML,/H2H ในรอบ 1 ปี · 2 นัด/)
    assert.match(container.innerHTML,/5 นัด<\/small>/)
    assert.equal((container.innerHTML.match(/<li>/g)||[]).length,10)
  })
}
