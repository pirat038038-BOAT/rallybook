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
const basketball = {NBA:'nba',WNBA:'wnba',BX0005:'nba-development',BX0166:'nbl'};
const major = {E0:'eng.1',SP1:'esp.1',I1:'ita.1',D1:'ger.1',F1:'fra.1',G0416:'uefa.champions',WSL:'eng.w.1',THA:'tha.1'};
const hour=3600000;
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const score=n=>/^\d{1,3}$/.test(String(n)) ? Number(n) : null;
const key=(code,id)=>code+':'+id;
const eventId=m=>m.sourceId||'';
const dateKey=(start,offset)=>new Date(start+offset*hour).toISOString().slice(0,10).replaceAll('-','');

async function board(path,date,request) {
  // Paths are built exclusively from the league constants above.
  const url='https://site.api.espn.com/apis/site/v2/sports/'+path+'/scoreboard?dates='+date+(path==='soccer/all'?'&limit=500':'');
  try {
    const body=await request(url,path==='soccer/all'?10_000_000:2_000_000,'application/json');
    if (!body) return [];
    return limited(JSON.parse(body)?.events,500);
  } catch { return []; }
}

// Use only verified splits. A shootout does not change the 90-minute score.
function splits(bb,game,teams,total,final) {
  if (bb) {
    const [a,b]=teams.map(t=>t.linescores||[]);
    if (!Array.isArray(a)||!Array.isArray(b)||a.length>16||a.length!==b.length || (final && a.length<4)) return [];
    const q=a.map((v,i)=>[score(v.value),score(b[i]?.value)]);
    return !q.flat().includes(null) && total.every((n,i)=>q.reduce((s,p)=>s+p[i],0)===n) ? q : [];
  }
  const halves=[[0,0],[0,0],[0,0]];
  for (const d of limited(game.details,200)) {
    if (!d.scoringPlay||d.shootout) continue;
    const t=teams.findIndex(v=>v.team.id===d.team?.id);
    const minute=Number(d.clock?.displayValue?.match(/^\s*(\d+)/)?.[1]);
    if (t<0 || !minute || minute>120) return [];
    halves[minute<=45?0:minute<=90?1:2][t]++;
  }
  if (!total.every((n,i)=>halves.reduce((s,p)=>s+p[i],0)===n)) return [];
  return halves.slice(0,final||game.status.period>=2 ? 2 : 1);
}

// Public match-day extras. Read only fields on the already fetched board.
// Never forward provider objects, IDs, links, implied prices or stale closing odds.
const footballStats = {
  totalShots:'shots',shotsOnTarget:'sot',possessionPct:'possession',wonCorners:'corners',
  foulsCommitted:'fouls',yellowCards:'yellow',redCards:'red',expectedGoals:'xg',
  offsides:'offsides',saves:'saves',totalPasses:'passes',accuratePasses:'accuratePasses',
  blockedShots:'blockedShots',totalTackles:'tackles',interceptions:'interceptions'
};
const basketStats=Object.fromEntries(('rebounds assists fieldGoalPct freeThrowPct threePointPct '+
  'threePointFieldGoalsMade fieldGoalsMade freeThrowsMade steals turnovers blocks fouls offensiveRebounds '+
  'defensiveRebounds fastBreakPoints pointsInPaint largestLead').split(' ').map(k=>[k,k]));
const limited=(items,count)=>Array.isArray(items)?items.slice(0,count):[];
function teamStats(teams,bb) {
  const fields=bb?basketStats:footballStats, stats={};
  const pairs=teams.map(t=>{
    const side={};
    for(const st of limited(t.statistics,128)){
      if(!st||!Object.hasOwn(fields,st.name))continue;
      const key=fields[st.name], percent=key==='possession'||key.endsWith('Pct');
      const text=String(st.displayValue??st.value??'').trim();
      if(!/^\d{1,4}(?:\.\d{1,4})?%?$/.test(text)||(!percent&&text.endsWith('%')))continue;
      const n=Number(text.replace(/%$/,''));
      if(n>(percent?100:3000)||(!percent&&key!=='xg'&&!Number.isInteger(n)))continue;
      side[key]=n;
    }
    return side;
  });
  for(const k of Object.keys(pairs[0])){
    if(pairs[1][k]!=null)stats[k]=[pairs[0][k],pairs[1][k]];
  }
  // Low-coverage feeds may expose placeholder zeroes instead of official data.
  if(!Object.values(stats).some(a=>a[0]||a[1]))return;
  if(stats.possession&&Math.abs(stats.possession[0]+stats.possession[1]-100)>1){
    if(stats.possession.every(x=>!x)&&stats.shots?.every(x=>!x)){
      for(const k of Object.keys(stats))if(!['yellow','red'].includes(k))delete stats[k];
    }
    delete stats.possession;
  }
  if(Object.keys(stats).length)return stats;
}
const cleanLabel=(x,n)=>typeof x==='string'&&x.length<=n&&!/[<>@\u0000-\u001f]|https?:|www\.|\b(?:unknown|TBD|TBA)\b/i.test(x)?x.trim():'';
function siteFacts(game,e,started){
  const out={},venue=game.venue||e.venue;
  const name=cleanLabel(venue?.fullName,160);
  if(name){
    out.stadium=name;
    const n=Number(venue.capacity);
    if(Number.isInteger(n)&&n>0&&n<=300000)out.capacity=n;
  }
  const attendance=Number(game.attendance);
  if(started&&Number.isInteger(attendance)&&attendance>0&&attendance<=300000)out.attendance=attendance;
  const officials=limited(game.officials||e.officials,6).map(x=>cleanLabel(x?.displayName||x?.fullName,72)).filter(Boolean);
  const refs=[...new Set(officials)].join(', ');
  if(refs&&refs.length<=240)out.ref=refs;
  return out;
}
const blocked=x=>!!x&&(x.suspended||x.isSuspended||x.disabled||x.active===false||x.isActive===false||x.available===false||x.isAvailable===false||x.isOffTheBoard||x.offTheBoard||/suspend|closed|offline|unavailable|inactiv|disabled|halt|^off$|void/i.test(String(x.status?.name??x.status??x.state??'')));
function american(value){
  const s=String(value??'').trim();
  if(/^(EVEN|EVS|EVENS)$/i.test(s))return 2;
  if(!/^[+-]?\d{3,7}$/.test(s))return null;
  const n=Number(s);
  if(Math.abs(n)<100)return null;
  const decimal=Number((1+(n>0?n/100:-100/n)).toFixed(6));
  return decimal>1&&decimal<=10001?decimal:null;
}
function fractional(value){
  if(typeof value!=='string')return null;
  if(/^(EVEN|EVS|EVENS)$/i.test(value))return 2;
  const p=value.match(/^([1-9]\d{0,6})\/([1-9]\d{0,6})$/);
  if(!p)return null;
  const v=Number((1+Number(p[1])/Number(p[2])).toFixed(6));
  return v>1&&v<=10001?v:null;
}
function dkLine(book,phase,bb){
  const side=(market,key)=>{
    const part=book[market],team=part?.[key],snap=team?.[phase];
    if(!snap||blocked(part)||blocked(team)||blocked(snap))return {};
    return snap;
  };
  const line=(x,prefix='')=>{
    const text=String(x??'').trim().toLowerCase();
    if(!/^[ou]?[+-]?\d{1,3}(?:\.[0257]5?)?$/.test(text)||(/^[ou]/.test(text)&&text[0]!==prefix))return null;
    const n=Number(text.replace(/^[ou]/,''));
    return Number.isInteger(n*4)&&Math.abs(n)<500?n:null;
  };
  const money=k=>american(side('moneyline',k).odds);
  const h=side('pointSpread','home'),a=side('pointSpread','away');
  const o=side('total','over'),u=side('total','under');
  const handicap=line(h.line),total=line(o.line,'o');
  const spreadOK=handicap!=null&&line(a.line)===-handicap&&american(h.odds)&&american(a.odds);
  const totalOK=total>0&&total===line(u.line,'u')&&american(o.odds)&&american(u.odds);
  const row=[money('home'),bb?null:money('draw'),money('away'),
    ...(spreadOK?[handicap,american(h.odds),american(a.odds)]:[null,null,null]),
    ...(totalOK?[american(o.odds),american(u.odds),total]:[null,null,null])];
  return row.some(v=>v!=null)?row:null;
}
function boardPrices(game,bb,active,scheduled){
  const out={},pre={},live={},current={};
  for(const book of limited(game.odds,8)){
    if(!book||blocked(book)||blocked(book.provider))continue;
    if(book.provider?.name==='DraftKings'){
      const opening=dkLine(book,'open',bb);
      if(opening)pre.DK=opening;
      const inPlay=book.live===true||book.isLive===true||book.inPlay===true;
      if(scheduled&&!inPlay){
        const q=dkLine(book,'current',bb);
        if(q)current.DK=q;
      }else if(active){
        const q=dkLine(book,'live',bb)||(inPlay?dkLine(book,'current',bb):null);
        if(q)live.DK=q;
      }
    }else if(!bb&&/^bet\s?365$/i.test(book.provider?.name||'')){
      const quotes=book.bettingOdds?.teamOdds;
      if(!quotes||blocked(book.bettingOdds)||blocked(quotes))continue;
      for(const prefix of active?['preMatch','live']:['preMatch']){
        const dc=['HomeOrDraw','HomeOrAway','DrawOrAway'].map(k=>{
          const item=quotes[prefix+'DoubleChance'+k];
          return blocked(item)?null:fractional(item?.value);
        });
        if(dc.every(v=>v>1))(prefix==='live'?live:pre).B365={dc};
      }
    }
  }
  if(Object.keys(current).length)out.currentOdds=current;
  if(Object.keys(pre).length)out.markets={pre};
  if(Object.keys(live).length)out.markets={...out.markets,live};
  return out;
}

// day is the Bangkok kick-off date. Each day intersects two ESPN Eastern dates.
export async function espnLive(rows,day,sport,request) {
  if (!['BB','FB'].includes(sport)||!Array.isArray(rows)||!/^\d{4}-\d{2}-\d{2}$/.test(day)) return [];
  const start=Date.parse(day+'T00:00:00+07:00');
  if (!Number.isFinite(start) || new Date(start+7*hour).toISOString().slice(0,10)!==day) return [];
  const bb=sport==='BB', dates=[dateKey(start,0),dateKey(start,24)], now=Date.now();
  const known=new Map(), groups=new Map(), events=new Map(), changes=[];
  for (const m of rows) {
    if (!m || m.id==null) continue;
    if (eventId(m)) known.set(key(m.code,eventId(m)),m);
    const utc=Date.parse(m.utc);
    if (Number.isFinite(utc) ? utc<start || utc>=start+24*hour : m.date && m.date!==day) continue;
    if (!groups.has(m.code)) groups.set(m.code,[]);
    groups.get(m.code).push(m);
  }
  const read=async(path,date,code)=>{
    let accepted=false
    for (const e of await board(path,date,request)) {
      const time=Date.parse(e?.date);
      if (!(time>=start && time<start+24*hour) || !/^\d{1,15}$/.test(e.id)) continue;
      const mapped=bb?null:soccer[String(e.uid).match(/~l:(\d+)~/)?.[1]];
      if(code&&mapped&&mapped!==code)continue;
      const league=code||mapped;
      if (!league) continue;
      // A 200, arbitrary JSON, or a valid board for another Bangkok day
      // must never renew freshness. Unchanged verified results still count.
      const game=e.competitions?.[0],type=game?.status?.type,teams=game?.competitors;
      if(!Array.isArray(e.competitions)||e.competitions.length!==1||
         game?.id!=null&&String(game.id)!==String(e.id)||
         !Array.isArray(teams)||teams.length!==2||
         !['home','away'].every(side=>teams.some(t=>t?.homeAway===side&&cleanLabel(t.team?.displayName,160)))||
         teams[0].team.displayName===teams[1].team.displayName||
         teams[0].team.id!=null&&teams[0].team.id===teams[1].team.id||
         !(type?.state==='in'||/^STATUS_(?:FINAL(?:_AET|_PEN)?|FULL_TIME|SCHEDULED|CANCELED|CANCELLED|POSTPONED|DELAYED|SUSPENDED|ABANDONED)$/.test(type?.name||''))||
         (type.completed||type.state==='in'||/^STATUS_(FINAL|FULL_TIME)/.test(type.name))&&
           (time>now+60000||teams.some(t=>score(t.score)===null)))continue;
      if(!accepted){request.accept?.();accepted=true}
      const k=key(league,e.id);
      // Distinct transient snapshots may disagree. Do not choose a score by arrival order.
      if (events.has(k)) {
        const prev=events.get(k);
        const signature=event=>[event.date,event.competitions?.[0]?.status?.type?.name,
          limited(event.competitions?.[0]?.competitors,2).map(t=>[t?.team?.id,t?.homeAway,t?.score])];
        if (!prev||!same(signature(prev[1]),signature(e))) events.set(k,null);
      } else events.set(k,[league,e,time]);
    }
  };
  if (bb) {
    const month=Number(day.slice(5,7));
    const jobs=Object.entries(basketball).filter(([c])=>groups.has(c) ||
      (c==='WNBA'? month>=4 && month<=11 : c==='NBA'?month>=9||month<=6:month>=9||month<=4));
    await Promise.all(jobs.flatMap(([code,slug])=>dates.map(d=>read('basketball/'+slug,d,code))));
  } else {
    await Promise.all(dates.map(d=>read('soccer/all',d)));
    // Fill gaps in the aggregate feed, capped at six additional reads.
    const gaps=[];
    for (const [code,slug] of Object.entries(major)) {
      for (const m of groups.get(code)||[]) {
        if (m.ft||events.has(key(code,eventId(m)))) continue;
        const utc=Date.parse(m.utc);
        const targets=Number.isFinite(utc)?[dates[Number(utc>=start+12*hour)]]:dates;
        for (const d of targets) if (!gaps.some(g=>g[0]===code && g[1]===d)) gaps.push([code,d,slug]);
      }
    }
    if (!events.size && !gaps.length) for (const d of dates) gaps.push(['E0',d,'eng.1']);
    await Promise.all(gaps.slice(0,6).map(([code,d,slug])=>read('soccer/'+slug,d,code)));
  }
  for (const [k,item] of events) {
    if (!item) continue;
    const [code,e,time]=item;
    try {
      if(!Array.isArray(e.competitions)||e.competitions.length!==1)continue;
      const game=e.competitions[0], type=game.status.type, id=String(e.id);
      if(game.id!=null&&String(game.id)!==id)continue;
      if (bb && (e.season?.type!==2 || /all-star|cup championship|winter showcase - championship/i.test(JSON.stringify(game.notes)))) continue;
      if(!Array.isArray(game.competitors)||game.competitors.length!==2)continue;
      const teams=['home','away'].map(x=>game.competitors.find(t=>t.homeAway===x));
      if (teams[0].team.id && teams[0].team.id===teams[1].team.id) continue;
      const raw=teams.map(t=>cleanLabel(t.team.displayName,160));
      if(!raw[0]||!raw[1]) continue;
      const [home,away]=teams.map((t,i)=>bb ? raw[i] : aliases[t.team.id]||raw[i]);
      if (!home || !away || home===away || [home,away].some(n=>/^(TBD|TBA|Unknown|Group |Round of |3rd Place Group )/i.test(n))) continue;
      const list=groups.get(code)||[];
      let prior=known.get(k);
      if (prior?.ft||prior&&([home,raw[0]].includes(prior.away)||[away,raw[1]].includes(prior.home)))continue;
      if (prior&&list.some(other=>other!==prior&&
          ([home,raw[0]].includes(other.home)||[away,raw[1]].includes(other.away))))continue;
      if (!prior) {
        const pairs=list.filter(m=>[home,raw[0]].includes(m.home) && [away,raw[1]].includes(m.away));
        if (pairs.length>1 || pairs.length && eventId(pairs[0])) continue;
        prior=pairs[0];
        if (!prior && list.some(m=>!eventId(m) && m.utc && Date.parse(m.utc)===time)) continue;
      }

      const final=type.completed===true && ['STATUS_FULL_TIME','STATUS_FINAL','STATUS_FINAL_AET','STATUS_FINAL_PEN'].includes(type.name);
      const active=type.state==='in' && !type.completed && !/DELAY|CANCEL|POSTPON|ABANDON|SUSPEND/.test(type.name);
      let ft=null,live=null,periods=[],clock='';
      if (final||active) {
        if(time>now+60000)continue;
        if (active && (time<now-6*hour || time>now+hour)) continue;
        const points=teams.map(t=>score(t.score));
        if (points.includes(null) || (bb && final && points[0]===points[1])) continue;
        periods=splits(bb,game,teams,points,final);
        if (final) {
          if (!bb && /_AET|_PEN/.test(type.name)) {
            if (periods.length!==2) continue;
            ft=points.map((_,i)=>periods[0][i]+periods[1][i]);
          } else ft=points;
        } else {
          live=points;
          clock=type.name==='STATUS_HALFTIME'?'HT':(bb?type.shortDetail:game.status.displayClock)||type.shortDetail||'';
        }
      } else if (type.name!=='STATUS_SCHEDULED' || game.timeValid===false || time<now-3*hour) continue;
      if (prior?.ft)continue;
      if(prior?.live&&!active&&!final)continue;
      const extras=siteFacts(game,e,final||active);
      // Football extra-time totals are not regulation stats.
      if((active||final)&&(bb||(!/_AET|_PEN|EXTRA_TIME/.test(type.name)&&!(game.status.period>2)))){
        const stats=teamStats(teams,bb);
        if(stats)extras.stats=stats;
      }
      if(!final&&!blocked(game))Object.assign(extras,boardPrices(game,bb,active,!active&&time>now));
      const utc=new Date(time).toISOString();
      const changed=Object.keys(extras).length>0 || prior && game.timeValid!==false && Date.parse(prior.utc)!==time;
      const stable=prior&&!final&&(!active||
        (same(prior.live??null,live)&&same(prior.periods||[],periods)&&(prior.clock||'')===clock));
      if(stable&&!changed&&prior.sourceId&&(!game.neutralSite||prior.neutral))continue;
      const update={id:prior?.id??code+'/espn/'+id,...extras};
      if (game.timeValid!==false)update.utc=utc;
      if (game.neutralSite===true)update.neutral=true;
      if (prior&&!prior.sourceId)update.sourceId=id;
      if(!stable)Object.assign(update,{ft,live,periods,clock});
      if (!prior) {
        Object.assign(update,{new:true,code,home,away,date:day,utc,sourceId:id});
      }
      changes.push(update);
    } catch { /* Malformed event. Keep its last verified snapshot. */ }
  }
  return changes;
}
