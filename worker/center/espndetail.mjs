// Single public ESPN summary, bound to a known fixture. Only normalized
// sports facts and validated team badges are returned. No scoresheet URLs, IDs or prices.
import {publicText} from './observation.mjs'

// ESPN public scoreboard league IDs mapped to the Rallybook competition registry.
const soccer = {
  20956:"G0004",20955:"G0010",19945:"G0014",3939:"G0021",3907:"G0025",3913:"G0027",3945:"G0029",
  3960:"G0031",750:"G0103",8376:"G0112",21231:"G0116",8316:"G0137",18505:"G0139",770:"G0185",
  8301:"G0186",4002:"G0187",23633:"G0188",19915:"G0189",760:"G0193",23541:"G0194",3932:"G0195",
  23286:"G0198",4005:"G0199",3929:"G0201",3928:"G0203",3943:"G0205",630:"G0221",4007:"G0223",
  745:"G0228",3903:"G0230",3904:"G0232",650:"G0234",640:"G0237",680:"G0241",3934:"G0243",
  660:"G0245",670:"G0248",620:"G0250",3949:"G0252",3906:"G0254",18992:"G0255",3937:"G0297",
  3933:"G0371",8207:"G0396",2265:"G0398",10872:"G0400",2272:"G0402",775:"G0416",776:"G0417",
  20296:"G0418",5462:"G0419",19483:"G0420",24079:"G0421",3902:"G0423",2466:"G0424",783:"G0428",
  5454:"G0429",8333:"G0430",5699:"G0432",22946:"G0433",22947:"G0434",19425:"G0436",2391:"G0437",
  18000:"G0438",5501:"G0443",22902:"G0444",24081:"G0445",3920:"G0448",5329:"G0449",23390:"G0451",
  3951:"G0452",8102:"G0453",20381:"G0454",3954:"G0456",8101:"G0457",3956:"G0460",8103:"G0461",
  3952:"G0464",8357:"G0465",20922:"G0467",3957:"G0471",20115:"G0472",22057:"G0484",8306:"G0488",
  8107:"G0490",5337:"G0492",19868:"G0493",3924:"G0505",3925:"G0506",2395:"G0509",23088:"G0510",
  20219:"G0511",23537:"G0512",780:"G0513",20703:"G0514",4004:"G0515",22060:"G0516",19267:"G0517",
  3908:"G0518",23523:"G0519",5672:"G0522",3922:"G0530",3923:"G0531",5694:"G0532",5697:"G0534",
  20865:"G0535",5693:"G0536",5698:"G0537",700:"E0",740:"SP1",730:"I1",720:"D1",
  710:"F1",3914:"E1",715:"P1",725:"N1",3901:"B1",3946:"T1",735:"SC0",
  3955:"G1",3915:"E2",3916:"E3",3917:"EC",3921:"SP2",3927:"D2",3931:"I2",
  3926:"F2",3940:"SC1",8097:"WSL",8344:"THA",3918:"FAC",20226:"WFAC",781:"EURO",
  17915:"WEURO",606:"WC",795:"WWC"
};
// ESPN team IDs with established Football-Data spellings.
const aliases = {
  349:"Bournemouth",331:"Brighton",388:"Coventry",306:"Hull",373:"Ipswich",357:"Leeds",382:"Man City",
  360:"Man United",361:"Newcastle",393:"Nott'm Forest",367:"Tottenham",96:"Alaves",93:"Ath Bilbao",1068:"Ath Madrid",
  244:"Betis",85:"Celta",88:"Espanol",90:"La Coruna",99:"Malaga",87:"Santander",89:"Sociedad",
  101:"Vallecano",110:"Inter",103:"Milan",104:"Roma",3841:"Augsburg",124:"Dortmund",125:"Ein Frankfurt",
  10388:"Elversberg",122:"FC Koln",126:"Freiburg",127:"Hamburg",7911:"Hoffenheim",131:"Leverkusen",268:"M'gladbach",
  3307:"Paderborn",134:"Stuttgart",598:"Union Berlin",172:"Auxerre",3236:"Le Havre",174:"Monaco",160:"Paris SG",
  169:"Rennes",392:"Birmingham",365:"Blackburn",358:"Bolton",347:"Cardiff",372:"Charlton",374:"Derby",
  314:"Lincoln",381:"Norwich",394:"Preston",334:"QPR",336:"Stoke",318:"Swansea",383:"West Brom",
  371:"West Ham",380:"Wolves",21607:"Academico Viseu",12698:"Famalicao",5309:"Guimaraes",3472:"Nacional",437:"Porto",
  2994:"Sp Braga",2250:"Sp Lisbon",139:"Ajax",3736:"Cambuur",2726:"Den Haag",142:"Feyenoord",143:"For Sittard",
  145:"Groningen",147:"Nijmegen",152:"Twente",153:"Utrecht",2565:"Zwolle",13450:"Beveren",3610:"Cercle Brugge",
  3616:"Charleroi",938:"Genk",3611:"Gent",5786:"Kortrijk",7879:"Mechelen",5579:"Oud-Heverlee Leuven",131235:"RAAL La Louviere",
  936:"St Truiden",5807:"St. Gilloise",559:"Standard",4691:"Waregem",606:"Westerlo",132335:"Amedspor",7914:"Buyuksehyr",
  132334:"Corum",19267:"Erzurumspor",20070:"Gaziantep",789:"Goztep",7656:"Rizespor",262:"Hearts",887:"AEK",
  8354:"Asteras Tripolis",5276:"Levadeiakos",435:"Olympiakos",387:"Bradford",2567:"Burton",351:"Cambridge",279:"Doncaster",
  335:"Huddersfield",375:"Leicester",301:"Luton",304:"Mansfield",311:"Oxford",342:"Peterboro",307:"Plymouth",
  399:"Sheffield Weds",400:"Stockport",350:"Wigan",344:"Wycombe",2731:"Accrington",308:"Bristol Rvs",320:"Cheltenham",
  339:"Colchester",396:"Crewe",324:"Exeter",386:"Grimsby",353:"Northampton",332:"Oldham",402:"Rotherham",
  4703:"Salford",302:"Shrewsbury",341:"Swindon",345:"Tranmere",315:"York",632:"Aldershot",3256:"Boston Utd",
  322:"Carlisle",282:"Forest Green",13884:"Fylde",312:"Halifax",19262:"Harrogate",323:"Hartlepool",10167:"Hornchurch",
  319:"Kidderminster",313:"Scunthorpe",13061:"Solihull",310:"Southend",3231:"Sutton",284:"Yeovil",6832:"Almeria",
  20179:"Andorra",3842:"Cadiz",4438:"Castellon",131858:"Celta B",8447:"Cordoba",17534:"Leganes",92:"Oviedo",
  11487:"Sabadell",20983:"Sociedad B",3788:"Sp Gijon",95:"Valladolid",2506:"Bielefeld",121:"Bochum",3067:"Braunschweig",
  123:"Cottbus",3812:"Darmstadt",7017:"Dresden",3070:"Greuther Furth",2428:"Hannover",6418:"Heidenheim",129:"Hertha",
  4471:"Karlsruhe",10382:"Magdeburg",269:"Nurnberg",7013:"Osnabruck",270:"St Pauli",138:"Wolfsburg",4055:"Avellino",
  119:"Verona",3171:"Clermont",3170:"Dijon",3266:"Laval",3267:"Nancy",10678:"Pau FC",11884:"Red Star",
  3243:"Reims",7719:"Rodez",178:"St Etienne",248:"Ayr",265:"Dunfermline",253:"Inverness C",411:"Morton",
  247:"Partick",422:"Queens Park",249:"Raith Rvs"
};
const basketball={NBA:['nba',46],WNBA:['wnba',59],BX0005:['nba-development',69],BX0166:['nbl',55]}
const competitions=new Set(Object.values(soccer))
const numericId=x=>/^[1-9]\d{0,14}$/.test(String(x))
const list=(a,limit)=>Array.isArray(a)&&a.length<=limit?a:[]
const text=(v,max=120)=>{
 const s=publicText(v)
 return s&&s.length<=max&&!/^(?:unknown|TBD|TBA|N\/A|undefined|null)$/i.test(s)?s:''
}
const name=a=>text(a?.displayName)||text(a?.fullName)
const count=(n,limit=999)=>/^\d{1,6}$/.test(String(n))&&+n<=limit?+n:null
const same=(a,b)=>Array.isArray(a)&&a.length===2&&a.every((n,i)=>n===b[i])
const bkk=t=>new Date(t+25200000).toISOString().slice(0,10)
const time=s=>typeof s==='string'&&/T\d\d:\d\d.*(?:Z|[+-]\d\d:\d\d)$/.test(s)?Date.parse(s):NaN
const normalize=s=>s.normalize('NFC').trim().replace(/\s+/g,' ').toLowerCase()

// Match each feed grouping by team ID, never by its array index.
function align(groups,ids){
 if(!Array.isArray(groups)||groups.length!==2)return
 const ordered=ids.map(id=>groups.find(x=>String(x?.team?.id)===id))
 if(ordered.every((x,i)=>x&&(!x.homeAway||x.homeAway===(i?'away':'home'))))return ordered
}
// Only the verified team's own fields can identify its home ground. ESPN's
// gameInfo.venue is a match venue and team.location may be a franchise name.
const safeBadge=url=>typeof url==='string'&&url.length<=200&&
 /^https:\/\/a\.espncdn\.com\/i\/teamlogos\/(?:[A-Za-z0-9_-]+\/){1,6}[A-Za-z0-9_-]+\.(?:png|webp|jpg|jpeg|gif)$/.test(url)
function badge(team){
 const logos=list(team.logos,20)
 const candidates=[...logos.filter(x=>list(x?.rel,10).includes('default')).map(x=>x.href),
  team.logo,...logos.map(x=>x?.href)]
 return candidates.find(safeBadge)
}
function address(value){
 if(typeof value==='string')return text(value,230)
 if(!value||typeof value!=='object')return ''
 const fields=[value.streetAddress||value.line1,value.line2,value.city,value.state,value.postalCode,value.country]
 if(!fields[0])return ''
 return text(fields.map(x=>text(x,110)).filter(Boolean).join(', '),230)
}
function clubInfo(teams,data,ids){
 const extras=[data.boxscore?.teams,data.boxscore?.players,data.rosters].map(x=>align(x,ids)).filter(Boolean)
 return teams.map(({team},i)=>{
  const info={},fullName=text(team.fullName,160)||text(team.displayName,160)
  if(fullName)info.fullName=fullName
  const candidates=[team,...extras.map(x=>x[i].team).filter(x=>x.displayName===team.displayName)]
  const logo=candidates.map(badge).find(Boolean)
  if(logo)info.logo=logo
  const city=text(team.city,95)||text(team.address?.city,95)
  if(city)info.city=city
  const year=count(team.foundedYear??team.yearFounded??team.founded,new Date().getUTCFullYear())
  if(year>=1700)info.founded=year
  const clubAddress=address(team.clubAddress||team.address)
  if(clubAddress)info.clubAddress=clubAddress
  const home=team.homeVenue||team.homeStadium||team.venue||team.stadium
  const stadium=text(home?.fullName,160)||text(home?.name,160)||text(home,160)
  if(stadium){
   info.stadium=stadium
   const capacity=count(home?.capacity??team.stadiumCapacity,300000),location=address(home?.address||team.venueAddress)
   if(capacity)info.capacity=capacity
   if(location)info.venueAddress=location
  }
  return Object.keys(info).length?info:null
 })
}
function venue(out,info,comp,bb,started){
 const site=info?.venue||comp.venue
 const title=text(site?.fullName,160),capacity=count(site?.capacity,300000)
 if(title){
  out.stadium=title
  if(capacity)out.capacity=capacity
 }
 const attendance=count(info?.attendance??comp.attendance,300000)
 if(started&&attendance)out.attendance=attendance
 if(comp.neutralSite===true)out.neutral=true
 const officials=list(info?.officials||comp.officials,12)
 const primary=officials.find(r=>r?.order===1)||officials.find(r=>r?.position?.name==='Referee')||
  (officials.length===1&&!officials[0]?.position?officials[0]:null)
 const refs=(bb?officials:[primary]).map(name).filter(Boolean)
 const ref=text([...new Set(refs)].join(', '),240)
 if(ref)out.ref=ref
}
const footballStats={totalShots:'shots',shotsOnTarget:'sot',possessionPct:'possession',wonCorners:'corners',
 foulsCommitted:'fouls',yellowCards:'yellow',redCards:'red',expectedGoals:'xg',offsides:'offsides',saves:'saves',
 totalPasses:'passes',accuratePasses:'accuratePasses',blockedShots:'blockedShots',totalTackles:'tackles',interceptions:'interceptions'}
const basketStats={totalRebounds:'rebounds',threePointFieldGoalPct:'threePointPct',
 'fieldGoalsMade-fieldGoalsAttempted':'fieldGoalsMade','freeThrowsMade-freeThrowsAttempted':'freeThrowsMade',
 'threePointFieldGoalsMade-threePointFieldGoalsAttempted':'threePointFieldGoalsMade'}
for(const k of 'rebounds assists fieldGoalPct freeThrowPct threePointPct freeThrowsMade threePointFieldGoalsMade fieldGoalsMade steals turnovers blocks fouls offensiveRebounds defensiveRebounds fastBreakPoints pointsInPaint largestLead'.split(' '))basketStats[k]=k
function stats(box,ids,bb){
 const teams=align(box?.teams,ids),fields=bb?basketStats:footballStats
 if(!teams)return
 const sides=teams.map(row=>{
  const side={}
  for(const stat of list(row.statistics,150)){
   if(!Object.hasOwn(fields,stat?.name))continue
   const key=fields[stat.name],pct=key==='possession'||key.endsWith('Pct')
   let v=String(stat.displayValue??stat.value??'').trim()
   if(stat.name.includes('-')){
    if(!/^\d{1,3}-\d{1,3}$/.test(v))continue
    const [made,attempts]=v.split('-')
    if(+made>+attempts)continue
    v=made
   }
   if(pct)v=v.replace(/%$/,'')
   if(!/^\d{1,4}(?:\.\d{1,5})?$/.test(v)||+v>(pct?100:3000)||!pct&&key!=='xg'&&!Number.isInteger(+v))continue
   side[key]=+v
  }
  return side
 })
 const out={}
 for(const [k,v] of Object.entries(sides[0]))if(sides[1][k]!=null)out[k]=[v,sides[1][k]]
 if(out.possession&&Math.abs(out.possession[0]+out.possession[1]-100)>1){
  if(out.possession.every(n=>!n)&&out.shots?.every(n=>!n)){
   for(const k in out)if(!['yellow','red'].includes(k))delete out[k]
  }
  delete out.possession
 }
 if(Object.values(out).some(pair=>pair.some(Boolean)))return out
}
function athlete(row,bb){
 const a=row?.athlete,n=name(a)
 if(!n||typeof row.starter!=='boolean')return
 const p={name:n,starter:row.starter},number=String(row.jersey??a.jersey??'')
 if(/^\d{1,3}$/.test(number))p.number=number
 const pos=text((row.position||a.position)?.abbreviation,12)
 if(pos)p.pos=pos
 if(bb){
  if(typeof row.didNotPlay==='boolean')p.dnp=row.didNotPlay
 }else{
  if(row.subbedIn===true)p.subIn=true
  if(row.subbedOut===true)p.subOut=true
 }
 return p
}
function basketballLineups(box,ids){
 const teams=align(box?.players,ids)
 if(!teams)return
 const lineups=teams.map(team=>{
  const players=new Map()
  for(const group of list(team.statistics,6)){
   const keys=list(group?.names,50)
   for(const row of list(group?.athletes,40)){
    const p=athlete(row,true)
    if(!p)continue
    const id=row.athlete.id||p.name
    if(players.has(id))continue
    if(!p.dnp&&keys.length&&keys.length===row.stats?.length){
     for(const [short,key] of [['MIN','minutes'],['PTS','points'],['REB','rebounds'],['AST','assists']]){
      const i=keys.indexOf(short),v=row.stats[i]
      if(i>=0&&count(v,300)!=null)p[key]=String(v)
     }
    }
    players.set(id,p)
   }
  }
  return [...players.values()]
 })
 if(lineups.every(team=>team.length<=40&&team.filter(p=>p.starter&&!p.dnp).length===5))return lineups
}
const kinds={'yellow-card':'yellow','red-card':'red','second-yellow-card':'red','own-goal':'own',
 substitution:'sub','penalty---scored':'penalty'}
function football(out,data,ids,started){
 const rosters=align(data.rosters,ids)
 const athletes=new Map()
 if(rosters){
  const lineups=rosters.map((team,i)=>{
   const players=[]
   for(const row of list(team.roster,45)){
    const p=athlete(row,false)
    if(!p)continue
    if(numericId(row.athlete.id)){
     const id=i+':'+row.athlete.id
     if(athletes.has(id))continue
     athletes.set(id,p)
    }
    players.push(p)
   }
   return players
  })
  if(lineups.every(team=>team.filter(p=>p.starter).length===11)){
   out.lineups=lineups
   const shapes=rosters.map(r=>typeof r.formation==='string'&&/^\d(?:-\d){2,5}$/.test(r.formation)?r.formation:null)
   if(shapes.some(Boolean))out.formation=shapes
  }
 }
 if(!started)return
 const events=[],seen=new Set()
 for(const event of list(data.keyEvents,450)){
  if(!event||event.shootout||event.period?.number>4)continue
  const code=event.type?.type
  const type=Object.hasOwn(kinds,code)?kinds[code]:event.scoringPlay===true?'goal':''
  const side=ids.indexOf(String(event.team?.id))
  const stamp=text(event.clock?.displayValue,24).replace(/['’′\s]/g,'')
  if(!type||side<0||!/^\d{1,3}(?:\+\d{1,2})?$/.test(stamp))continue
  const minute=+stamp.split('+')[0]
  if(minute>120||event.id!=null&&seen.has(event.id))continue
  if(event.id!=null)seen.add(event.id)
  const people=list(event.participants,8).map(x=>x?.athlete)
  const item={type,side,minute,time:stamp,name:name(people[0])}
  const other=name(people[1])
  if(other&&['sub','goal'].includes(type))item.other=other
  if(type==='sub')for(const [i,key] of ['in','out'].entries()){
   const p=athletes.get(side+':'+people[i]?.id)
   if(p)p[key]=minute
  }
  events.push(item)
 }
 if(events.length)out.events=events
}

// In soccer, the last linescore in a shootout is NOT part of the match.
// Reconcile both regulation and full scores before attaching extra-time totals.
function verifyScore(out,game,teams,bb,final,extra,shootout){
 const totals=teams.map(t=>count(t.score))
 if(totals.includes(null))return false
 const lines=teams.map(t=>list(t.linescores,16).map(x=>count(x?.displayValue??x?.value)))
 const complete=lines[0].length===lines[1].length&&!lines.some(row=>row.includes(null))
 const sum=(a,n)=>a.slice(0,n).reduce((x,y)=>x+y,0)
 const matches=at=>lines.every((a,i)=>sum(a,at)===totals[i])
 let regulation=totals
 if(bb){
  if(final&&totals[0]===totals[1])return false
  if(complete&&lines[0].length>=(final?4:1)&&matches(lines[0].length)){
   out.periods=lines[0].map((n,i)=>[n,lines[1][i]])
   if(final||out.periods.length>=3)out.ht=lines.map(a=>sum(a,2))
  }
 }else{
  if(extra){
   if(!complete||lines[0].length<2)return false
   const n=lines[0].length
   // Straight-to-penalties competitions may omit both periods of extra time.
   const played=shootout&&[3,5].includes(n)?n-1:n
   if(played>4||!matches(played))return false
   regulation=lines.map(a=>sum(a,2))
   if(final&&played>2)out.et=totals
   if(shootout&&final){
    const kicks=teams.map(t=>count(t.shootoutScore,99))
    if(!kicks.includes(null)&&kicks[0]!==kicks[1])out.pen=kicks
   }
  }
  if(complete&&lines[0].length>=2&&lines.every((a,i)=>sum(a,2)===regulation[i]))out.ht=lines.map(a=>a[0])
 }
 if(game.ft&&(!final||!same(game.ft,regulation)))return false
 if(!final&&game.live&&!same(game.live,totals))return false
 if(game.ht&&out.ht&&!same(game.ht,out.ht))return false
 if(game.et&&out.et&&!same(game.et,out.et))return false
 if(game.pen&&out.pen&&!same(game.pen,out.pen))return false
 return true
}

export async function espnDetail(game,sport,request){
 try{
  const bb=sport==='BB',code=game?.code
  if(typeof code!=='string'||(bb?!Object.hasOwn(basketball,code):sport!=='FB'||!competitions.has(code)))return null
  const ref=game.eventRef
  if(typeof ref!=='string'||!ref.startsWith(code+':'))return null
  const id=ref.slice(code.length+1)
  if(!numericId(id)||game.sourceId&&String(game.sourceId)!==id||game.sport&&game.sport!==sport)return null
  if(!/^20\d\d-\d\d-\d\d$/.test(game.date)||!text(game.home,160)||!text(game.away,160)||game.home===game.away)return null
  const kickoff=time(game.utc)
  if(game.utc!=null&&(!Number.isFinite(kickoff)||bkk(kickoff)!==game.date))return null
  // The all-soccer endpoint accepts every public soccer event. Verify league
  // against the returned UID, not against the requested URL.
  const path=bb?'basketball/'+basketball[code][0]:'soccer/all'
  const body=await request('https://site.api.espn.com/apis/site/v2/sports/'+path+'/summary?event='+id,2_500_000,'application/json')
  if(typeof body!=='string'||!body||body.length>2_500_000)return null
  const data=JSON.parse(body),header=data?.header
  if(String(header?.id)!==id||!Array.isArray(header.competitions)||header.competitions.length!==1)return null
  const league=String(header.league?.id)
  if(!numericId(league)||(bb?league!==String(basketball[code][1]):soccer[league]!==code))return null
  if(header.uid&&header.uid!=='s:'+(bb?'40':'600')+'~l:'+league+'~e:'+id)return null
  const comp=header.competitions[0],kick=time(comp?.date)
  if(String(comp?.id)!==id||!Number.isFinite(kick)||bkk(kick)!==game.date||
     Number.isFinite(kickoff)&&kick!==kickoff||!Array.isArray(comp.competitors)||comp.competitors.length!==2)return null
  const teams=['home','away'].map(side=>comp.competitors.find(t=>t?.homeAway===side))
  const ids=teams.map(t=>String(t?.team?.id))
  if(ids[0]===ids[1]||!ids.every(numericId))return null
  for(const [i,side] of ['home','away'].entries()){
   const team=teams[i].team
   const known=[text(team.displayName,160),text(team.shortDisplayName,160),bb?'':aliases[ids[i]]]
   if(!known.some(n=>n&&normalize(n)===normalize(game[side])))return null
  }
  const type=comp.status?.type,status=text(type?.name,80)
  const final=type?.completed===true&&['STATUS_FINAL','STATUS_FULL_TIME','STATUS_FINAL_AET','STATUS_FINAL_PEN'].includes(status)
  const active=type?.state==='in'&&!type.completed&&!/DELAY|POSTPON|CANCEL|ABANDON|SUSPEND/.test(status)
  const scheduled=status==='STATUS_SCHEDULED'&&type.state==='pre'&&!type.completed&&!game.ft&&!game.live
  if(!final&&!active&&!scheduled||!scheduled&&kick>Date.now()+60000)return null
  if(active&&kick<Date.now()-6*3600000||scheduled&&kick<Date.now()-3*3600000)return null
  const shootout=!bb&&(/_PEN|SHOOTOUT/.test(status)||teams.some(t=>t.shootoutScore!=null))
  const extra=!bb&&(shootout||/_AET|EXTRA_TIME/.test(status)||comp.status?.period>2||
   teams.some(t=>t.linescores?.length>2)||list(data.keyEvents,450).some(e=>e?.period?.number>2))
  const out={}
  if(!scheduled&&!verifyScore(out,game,teams,bb,final,extra,shootout))return null
  if(active&&!bb&&out.ht&&!game.ht&&!/HALFTIME|SECOND_HALF/.test(status)&&
     !extra&&!(comp.status?.period>=2)&&!list(data.keyEvents,450).some(e=>e?.period?.number===2))delete out.ht
  venue(out,data.gameInfo,comp,bb,!scheduled)
  const profiles=clubInfo(teams,data,ids)
  if(profiles.some(Boolean))out.teamInfo=profiles
  if(!scheduled){
   const totals=stats(data.boxscore,ids,bb)
   if(totals)out[extra?'extraStats':'stats']=totals
  }
  if(bb){
   const players=basketballLineups(data.boxscore,ids)
   if(players)out.lineups=players
  }else football(out,data,ids,!scheduled)
  return Object.keys(out).length?out:null
 }catch{
  // Transport failures, incomplete summaries and invalid fields never erase
  // the archived match or cause a provider object to be published.
  return null
 }
}
