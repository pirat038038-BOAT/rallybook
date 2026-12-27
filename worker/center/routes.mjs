// Legacy bookmarks share the same sport/season catalogue as the score API.
// Unknown or ambiguous identities open a filtered directory; never guess a club.
import {catalog} from './database.mjs'
const sports=new Map([['football','FB'],['basketball','BB'],['volleyball','VB'],['fb','FB'],['bb','BB'],['vb','VB']])
for(const [id,code] of Object.entries({beachvolleyball:'BV',baseball:'BS',hockey:'IH',icehockey:'IH',americanfootball:'AF',tabletennis:'TT'})){
 sports.set(id,code);sports.set(code.toLowerCase(),code)
}
export const extraSports=new Map(Object.entries({"futsal": "FS", "snooker": "SN", "chess": "CH", "mma": "MMA", "boxing": "BOX", "muaythai": "MT", "handball": "HB", "rugby": "RG", "cricket": "CR"}))
for(const [name,code] of [...extraSports]){
 extraSports.set(code.toLowerCase(),code)
 sports.set(name,code);sports.set(code.toLowerCase(),code)
}
export function supplementalPage(url){
 return url.pathname==='/sports-center.html'&&extraSports.has(norm(url.searchParams.get('sport')))
}
const fixed=new Map([['football-leagues','FB'],['football-league-center','FB'],['football-standings','FB'],['football','FB'],['basketball-center','BB'],['volleyball-league-center','VB']])
const shared=new Set(['sports','sports-match','sport-center'])
const topics=new Map()
for(const [route,views] of Object.entries({
 league:'standings', 'league?view=past':'results history archive', 'league?view=next':'fixtures upcoming',
 team:'team teams profile form formtable ranks rankhistory', h2h:'h2h compare',
 players:'players playerprofile playerdirectory playercareer analytics career lineups lineuphistory',
 research:'analysis historical teamstats research sets performance', odds:'odds',
 quality:'coverage leaguequality integrity recovery upcomingcoverage historyavailability'
}))for(const view of views.split(' '))topics.set(view,route)
const norm=v=>String(v||'').trim().toLowerCase().normalize('NFKC')
const validDay=d=>/^(?:19|20)\d\d-\d\d-\d\d$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d).toISOString().slice(0,10)===d
const today=()=>new Date(Date.now()+25200000).toISOString().slice(0,10)
function tuple(s){
 if(s?.startsWith('['))try{
  const a=JSON.parse(s)
  if(Array.isArray(a)&&a.length===3&&a.every(v=>typeof v==='string'))return a
 }catch{}
}
// Only the former VB page owns these older VB_XXX_M_01 identifiers.
async function volleyballTarget(env,u,key){
 const res=await env.ASSETS.fetch(new Request(new URL('/volleyball-league-center.html',u)))
 if(!res.ok)return
 const text=await res.text()
 const raw=/<script type="application\/json" id="snapshot">([\s\S]+?)<\/script>/.exec(text)?.[1]
 if(raw)return JSON.parse(raw).targets?.find(r=>r.key===key)
}
function seasonKey(league,requested,day){
 const list=Object.entries(league.seasons||{}).sort((a,b)=>b[1].first.localeCompare(a[1].first))
 const label=requested?.replace('-','/').replace(/^(\d{4})\/\d\d(\d\d)$/,'$1/$2')
 // V13 season 2021 means 2021/22, not football-data's 2020/21 key.
 if(label){
  const chosen=list.find(([,v])=>v.label===label||v.label?.startsWith(label+'/'))||list.find(([y])=>y===label)
  if(chosen)return chosen[0]
 }
 return (list.find(([,v])=>v.first<=day&&day<=v.last)||list.find(([,v])=>v.first<=day)||list[0])?.[0]
}
function teamName(value,teams){
 const parts=tuple(value)
 if(parts)value=parts[1]==='name'?parts[2]:''
 if(!value)return
 const choices=teams.filter(t=>norm(t)===norm(value))
 if(choices.length===1)return choices[0]
}
async function leaguePage(env,u,sport,file,day){
 const p=u.searchParams,view=p.get('tab')||p.get('view')||(file==='football-standings'?'standings':'')
 let country=p.get('country'),key=p.get('league')||p.get('code'),gender=norm(p.get('gender'))
 const directory=new URLSearchParams({sport})
 const fallback=()=>'catalog?'+directory
 if((file==='football'||file==='sport-center')&&!key&&!country)return 'overview'
 if(!key&&!country){
  if(file==='football-standings')directory.set('has','ranked')
  if(file==='basketball-center'&&view)key='BB0001'
  else return fallback()
 }
 const v13=sport==='FB'&&tuple(key)
 if(v13){
  const [nation,category,name]=v13
  country=nation;key=name
  if(category==='women'||category==='womenYouth')gender='women'
 }
 if(sport==='VB'&&/^VB_\w+$/.test(key)){
  const old=await volleyballTarget(env,u,key)
  if(old){key=old.league;country=old.country;gender=old.gender==='W'?'women':'men'}
 }
 const cat=await catalog(env,sport)
 if(country)country=Object.hasOwn(cat.countryAliases||{},country)?cat.countryAliases[country]:country
 if(country)directory.set('nation',country)
 if(['men','women'].includes(gender))directory.set('gender',gender==='men'?'Men':'Women')
 if(!key)return fallback()
 if(Object.hasOwn(cat.leagueAliases||{},key))key=cat.leagueAliases[key].code
 const rows=cat.registry.filter(r=>(!country||norm(r.country)===norm(country))&&(!directory.has('gender')||gender===norm(r.gender)))
 let matches=rows.filter(r=>r.id===key||r.code===key)
 if(!matches.length)matches=rows.filter(r=>norm(r.name)===norm(key)||norm(r.sourceName)===norm(key))
 if(!matches.length&&sport==='VB'&&country&&gender){
  const strip=v=>norm(v).replace(/ (women|femminile|men)$/,'').replace(/^(coppa italia) a1$/,'$1')
  matches=rows.filter(r=>strip(r.name)===strip(key))
 }
 if(matches.length!==1){
  if(!/^VB_\w+$/.test(key))directory.set('q',key)
  return fallback()
 }
 const row=matches[0],league=cat.leagues[row.code]
 if(!league){directory.set('ref',sport+'-'+row.id);return fallback()}
 const year=seasonKey(league,p.get('season'),day)
 if(!year)return fallback()
 const teams=league.seasons[year].teams||[]
 const requested=p.get('h2hA')||p.get('formTeam')||p.get('team')
 const team=teamName(requested,teams)
 const rival=teamName(p.get('h2hB'),teams)
 const [topic,query]=(topics.get(view)||(team?'team':'competition')).split('?')
 // Do not send an unrecognised team identifier to a route that
 // automatically selects the first club or rival.
 if((requested&&!team&&['team','h2h','research','players'].includes(topic))||
    (topic==='h2h'&&p.get('h2hB')&&(!rival||!team||rival===team))){
  return ['competition',row.code,year].map(encodeURIComponent).join('/')
 }
 const options=new URLSearchParams(query)
 const venue=p.get('standingScope')||p.get('venue')
 if(venue==='home'||venue==='away')options.set('venue',venue)
 const path=[topic,row.code,year]
 if(team&&['team','h2h','research','players'].includes(topic))path.push(team)
 if(team&&rival&&topic==='h2h')path.push(rival)
 return path.map(encodeURIComponent).join('/')+(options.size?'?'+options:'')
}
export async function legacyRedirect(u,env){
 const page=/^\/([a-z-]+)(?:\.html)?$/.exec(u.pathname)?.[1]
 if(!fixed.has(page)&&!shared.has(page))return
 const p=u.searchParams,sport=fixed.get(page)||sports.get(norm(p.get('sport')??(page==='sports'?'football':'')))
 if(!sport)return
 // Keep the original, exportable football grid at its own bookmark.
 if(page==='sports'&&p.get('sport')==='football'&&p.get('layout')==='table')return
 const target=new URL('/sports-center.html',u)
 target.searchParams.set('sport',sport)
 const day=[p.get('date'),p.get('day')].find(validDay)
 if(day)target.searchParams.set('day',day)
 if(page==='sports'||page==='sports-match'){
  for(const k of ['q','status'])if(p.get(k))target.searchParams.set(k,p.get(k).slice(0,220))
  const id=p.get('game')||p.get('id')||p.get('match')
  if(id&&id.length<512){
   target.searchParams.set('game',id)
   if(['a','b'].includes(p.get('side')))target.searchParams.set('side',p.get('side'))
  }
  target.hash='day'
 }else if(extraSports.has(sport.toLowerCase())){
  target.hash='overview'
 }else{
  try{target.hash=await leaguePage(env,u,sport,page,day||today())}
  catch{target.hash='catalog?sport='+sport}
 }
 return new Response(null,{status:302,headers:{location:target.href,'cache-control':'no-store'}})
}
