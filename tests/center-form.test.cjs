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
