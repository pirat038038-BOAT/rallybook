'use strict';
// A confirmed starting XI in a completed regulation match is participation evidence,
// not evidence of minutes, goals, assists, cards, or bench appearances.
const {historicalSeason,boundMetadata,final}=require('../dist/football-league-center.js');
const {recoverLineup}=require('./football-lineup-stage.cjs');
const {isDeepStrictEqual:eq}=require('node:util');
function recoverStarterParticipation(row,item,now){
 const no={row,added:0,reason:'unverified'};
 const season=historicalSeason(row),m=boundMetadata(row);
 if(!season||!m||!final(row)||row.periodScoreConflict||m.regulationHalvesConflict||item?.regulationHalvesConflict)return no;
 const v=recoverLineup(row,item,now);
 if(v.status!=='unchanged')return no;
 const h=item.regulationHalves,source=item.regulationHalvesSource??item.source,checkedAt=item.regulationHalvesCheckedAt??item.checkedAt;
 const expected='https://site.api.espn.com/apis/site/v2/sports/'+season.split('|')[1]+'/summary?event='+row.id.slice('espn-football-'.length);
 const clock=Date.parse(checkedAt);
 if(source!==expected||typeof checkedAt!=='string'||!/(?:Z|[+-]\d\d:\d\d)$/.test(checkedAt)||!Number.isFinite(clock)||clock<Date.parse(row.start)||clock>now)return no;
 if(h?.basis!=='ESPN explicit period IDs, regulation final'||!eq(h.periods,[1,2])||!Array.isArray(h.scores)||h.scores.length!==2||!h.scores.every((s,i)=>Array.isArray(s)&&s.length===2&&s.every(x=>Number.isSafeInteger(x)&&x>=0)&&s[0]+s[1]===Number(row.score[i])))return no;
 if(m.regulationHalves&&!eq(m.regulationHalves,h))return no;
 const old=m.lineups,cache=item.lineups;
 if(!Array.isArray(old)||!Array.isArray(cache)||old.length!==2||cache.length!==2)return no;
 if(!m.teamIds.every(id=>[old,cache].every(gs=>gs.filter(g=>g.teamId===id&&g.elevenConfirmed===true&&g.players.filter(p=>p.starter===true).length===11).length===1)))return no;
 const next=structuredClone(m),proof=[];
 if(next.lineupRecoveryEvidence!=null&&!Array.isArray(next.lineupRecoveryEvidence))return no;
 for(const g of next.lineups){
  const cg=cache.find(x=>x.teamId===g.teamId);
  for(const p of g.players){
   if(p.starter!==true||!cg.players.some(cp=>cp.id===p.id&&cp.name===p.name&&cp.starter===true))continue;
   const stats=p.matchStats??{};
   if(stats.played!==undefined&&stats.played!==null)continue;
   p.matchStats={...stats,played:true};
   proof.push({teamId:g.teamId,playerId:p.id,field:'matchStats.played',value:true,basis:'confirmed_starter_in_completed_regulation_match',source:item.lineupSource??item.source,checkedAt:item.lineupCheckedAt??item.checkedAt,regulationFinalSource:source,regulationFinalCheckedAt:checkedAt});
  }
 }
 if(!proof.length)return {row,added:0,reason:'alreadyKnown'};
 next.lineupRecoveryEvidence=[...(next.lineupRecoveryEvidence||[]),...proof];
 return {row:{...row,matchMetadata:next},added:proof.length,reason:'recovered'};
}
module.exports={recoverStarterParticipation};
