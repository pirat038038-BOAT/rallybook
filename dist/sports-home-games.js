// Same-origin snapshots. runtime-data.js maps these relative paths to the data Worker.
(() => {
  'use strict';
  const centers={football:'FB',basketball:'BB',volleyball:'VB',beachvolleyball:'BV',baseball:'BS',hockey:'IH',americanfootball:'AF',tabletennis:'TT'};
  const sports = new Set(['tennis','badminton',...Object.keys(centers)]);
  const text = v => typeof v === 'string' ? v.trim() : '';
  const stamp = v => /(?:Z|[+-]\d{2}:\d{2})$/i.test(text(v)) && Number.isFinite(Date.parse(v));
  const conflict = v => Array.isArray(v) ? !!v.length : !!v;
  const timeOf = v => /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(text(v)) ? v.trim() : '';
  const unsafe = /retir|walk.?over|withdraw|abandon|cancel|forfeit|penalt|awarded|default/i;
  const number = n => ['number','string'].includes(typeof n) && /^\d{1,3}$/.test(String(n));

  async function decode(res) {
    if (!res.ok) throw Error('HTTP '+res.status);
    const bytes = new Uint8Array(await res.arrayBuffer());
    if (bytes[0]===31 && bytes[1]===139)
      return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
    return JSON.parse(new TextDecoder().decode(bytes));
  }

  function teamScore(m,sport) {
    if (!['completed','live'].includes(m.status) || conflict(m.sourceConflicts) || m.periodScoreConflict ||
        m.halfScoreConflict || unsafe.test(m.statusDetail) || !Array.isArray(m.score) ||
        m.score.length!==2 || !m.score.every(number)) return '';
    const [a,b] = m.score.map(Number);
    if (m.status==='completed' && ((a===b && sport!=='football') || m.winner!==(a>b?1:a<b?2:'draw'))) return '';
    return a+' – '+b;
  }

  function tennisScore(m) {
    const info=m[16], raw=text(m[7]);
    if (m[5]!=='completed' || ![1,2].includes(m[6]) || conflict(info?.conflict) ||
        conflict(info?.sourceConflicts) || unsafe.test(info?.statusCode)) return '';
    const sets=raw.split(/\s+/);
    if (sets.length<2 || sets.length>5) return '';
    const wins=[0,0];
    for (const [i,set] of sets.entries()) {
      const parts=/^(\d{1,2})[-:](\d{1,2})(?:\(\d{1,2}\))?$/.exec(set);
      if (!parts) return '';
      const a=Number(parts[1]), b=Number(parts[2]), hi=Math.max(a,b), lo=Math.min(a,b);
      if (!(hi===6 && lo<=4 || hi===7 && [5,6].includes(lo) || hi>=8 && hi-lo===2 ||
            m[10]==='doubles' && i===sets.length-1 && hi>=10 && hi-lo>=2)) return '';
      wins[a>b?0:1]++;
      if (i===sets.length-1 && (a>b?1:2)!==m[6]) return '';
    }
    const summary=info?.resultSummary;
    if (Array.isArray(summary) && summary.some(number) && (summary.length!==2 || summary.some((v,i)=>!number(v)||Number(v)!==wins[i]))) return '';
    const n=wins[m[6]-1];
    return (n===2||n===3) && wins[2-m[6]]<n ? raw : '';
  }

  // Load the same projection as sports.html only when this tab is opened.
  // Its page initializers require #sports-date, absent on the home page.
  let dailyScript;
  function badmintonEngine() {
    if (window.RallybookSports?.badmintonDailyBoard) return window.RallybookSports;
    if (!dailyScript) dailyScript=new Promise((resolve,reject)=>{
      const script=document.createElement('script');
      script.src='/api/data/sports-daily.js?v=20261226-club-finals';
      script.onload=()=>window.RallybookSports?.badmintonDailyBoard ? resolve(window.RallybookSports) : reject(Error('Daily unavailable'));
      script.onerror=()=>reject(Error('Daily unavailable'));
      document.head.append(script);
    }).catch(error=>{dailyScript=null;throw error;});
    return dailyScript;
  }

  async function badmintonDay(board,date,options,missing) {
    let partial=missing;
    async function optional(path) {
      try {
        const response=await fetch(path,options);
        if (response.status===404) return null;
        return await decode(response);
      } catch (error) {
        if (options.signal?.aborted || error.name==='AbortError') throw error;
        partial=true;
        return null;
      }
    }
    const file=date+'.json.gz';
    const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
    const [api,overlay,backup,ranks,archive,receipts]=await Promise.all([
      badmintonEngine(),optional('moviodds-daily/badminton/'+file),optional('badminton-fixtures/oddspapi.json'),
      optional('sports-detail/badminton/ranks/'+file),
      date<today && board.matches.length ? optional('odds-history/badminton/'+file) : null,
      optional('badminton-fixtures/sources.json')
    ]);
    options.signal?.throwIfAborted();
    const now=Date.now();
    const view=api.badmintonDailyBoard({board,date,overlay,backup,ranks,archive,now});
    // The index is for date links only. Never import rows from a different day.
    const [index,watch]=await Promise.all([
      view.rows.length?null:optional('sports-daily/index.json'),optional('badminton-event-watch.json')
    ]);
    options.signal?.throwIfAborted();
    const meta=index?.sports?.badminton;
    if (missing && !view.rows.length && !Object.keys(meta?.dates||{}).some(day=>day<=date)) throw Error('HTTP 404');
    const notice=api.badmintonDayNotice({date,meta,watch,rows:view.rows,
      board:missing?{...board,connectionStatus:'unavailable'}:board});
    return {api,now,today,view,notice,partial:partial||view.review.length>0||view.rows.length<board.matches.length,
      sources:api.badmintonSourcePanel(board,receipts,date,view,now)};
  }

  function badmintonInfo(row,{api,now,today}) {
    const history=row.badmintonArchivePair;
    const quote=history||row.priceInfo;
    const prices=history?.prices||row.prices;
    const eligible=row.date>=today&&['scheduled','live'].includes(row.status)&&!row.sourceConflicts;
    const fresh=eligible&&!history&&api.badmintonFreshPair(row,now);
    const price=quote ? {
      label:history?'ราคาย้อนหลัง':fresh?'ราคาภายใน 60 นาที':'ราคารายวัน',
      values:prices.map(n=>n.toFixed(2)).join(' / '),book:history?.bookmaker||quote.sides[0].bookmaker,
      provider:quote.provider,checkedAt:quote.checkedAt,archived:!!history,fresh
    } : null;
    return {price,eligible,checkedAt:stamp(row.checkedAt)?row.checkedAt:'',
      walkover:row.status==='completed'&&row.statusDetail==='walkover'?api.result(row,'badminton'):'',
      sides:[0,1].map(i=>({rank:row.bwfRanks[i]?.rank,links:api.badmintonProfileLinks(row,i)}))};
  }

  function validateDay(sport,date) {
    if (!sports.has(sport) || typeof date!=='string' || !/^\d{4}-\d{2}-\d{2}$/.test(date) ||
        !Number.isFinite(Date.parse(date)) || new Date(date).toISOString().slice(0,10)!==date)
      throw Error('กีฬา / วันที่ไม่ถูกต้อง');
  }

  // Dashboard coverage is intentionally measured against the stored index.
  // Apply Daily's status and quote checks without adding the archives or extra rows.
  async function badmintonPrimary(date) {
    validateDay('badminton',date);
    const board=await decode(await fetch('sports-daily/badminton/'+date+'.json.gz',{cache:'no-store',redirect:'error'}));
    if (board?.date!==date || board.sport!=='badminton' || !Array.isArray(board.matches) ||
        board.matches.some(m=>m?.date!==date || m.sport!=null && m.sport!=='badminton'))
      throw Error('ข้อมูลรายวันไม่ตรงกับกีฬาและวันที่');
    const api=await badmintonEngine();
    return {...board,matches:api.badmintonDailyBoard({board,date}).rows};
  }

  const pending=new Map();
  function invalidate(){
    pending.clear();
    window.rbArchive?.invalidate?.();
    window.hourly?.invalidate?.();
  }
  async function readCenter(sport,date) {
    const code=centers[sport];
    const [data,catalog]=await Promise.all([
      window.rbArchive.daily(code,date),window.rbArchive.catalog(code).catch(()=>null)
    ]);
    const matches=[];
    let partial=!!data.partial;
    for(const m of data.rows){
      if(!m.id||!m.home||!m.away||m.date&&m.date!==date){partial=true;continue;}
      const y=String(m.season||m.id.split('/')[1]||'');
      const league=data.leagues?.[m.code]||catalog?.leagues[m.code];
      const season=catalog?.leagues[m.code]?.seasons?.[y];
      const seasonRoute=season?[m.code,y].map(encodeURIComponent).join('/'):'';
      const time=stamp(m.utc)?new Date(Date.parse(m.utc)+7*3600000).toISOString().slice(11,16):'';
      const score=m.ft||m.live;
      const state=m.ft?'completed':m.live?'live':['postponed','cancelled','unconfirmed','abandoned'].includes(m.sourceStatus)?m.sourceStatus:
        m.utc?(Date.parse(m.utc)<Date.now()?'unconfirmed':'scheduled'):'other';
      matches.push({id:m.id,a:m.home,b:m.away,time,state,competition:league?.name||m.competition||'',
        score:score?score.join(' – '):'',seasonRoute,code:m.code,unverifiedSides:!!m.unverifiedSides});
    }
    matches.sort((x,y)=>(x.time||'99:99').localeCompare(y.time||'99:99'));
    const nearest=matches.length?null:Object.keys(data.availableDays||catalog?.days||{})
      .filter(day=>/^\d{4}-\d{2}-\d{2}$/.test(day)&&Number.isFinite(Date.parse(day))&&(data.availableDays||catalog.days)[day]?.total>0)
      .sort((a,b)=>Math.abs(Date.parse(a)-Date.parse(date))-Math.abs(Date.parse(b)-Date.parse(date)))[0];
    return {matches,provider:'Rallybook Sports',checkedAt:data.checked||data.asOf||'',partial,nearest};
  }

  async function read(sport,date,signal) {
    validateDay(sport,date);
    const tennis=sport==='tennis', options={cache:'no-store',redirect:'error',signal};
    signal?.throwIfAborted();
    if(centers[sport]&&window.rbArchive?.daily){
      const key=sport+'/'+date;
      if(!pending.has(key)){
        const job=readCenter(sport,date).finally(()=>{
          if(pending.get(key)===job)pending.delete(key);
        });
        pending.set(key,job);
      }
      const board=await pending.get(key);
      signal?.throwIfAborted();
      return board;
    }
    const folder=['football','basketball','volleyball','badminton'].includes(sport)?'sports-daily/':'sports-extra/';
    let response=await fetch((tennis?'daily/dates/':folder+sport+'/')+date+'.json.gz',options);
    const supplement=tennis && response.status===404;
    if (supplement) response=await fetch('live-tennis-daily/tennis/'+date+'.json.gz',options);
    const missing=sport==='badminton' && response.status===404;
    const doc=missing?{date,sport,matches:[]}:await decode(response), legacy=tennis&&!supplement;
    signal?.throwIfAborted();
    if (doc?.date!==date || ((!legacy || doc.sport!=null) && doc.sport!==sport) ||
        (supplement && doc.provider!=='LiveTennisAPI') || !Array.isArray(doc.matches))
      throw Error('ข้อมูลรายวันไม่ตรงกับกีฬาและวันที่');
    const matches=[], ids=new Map(), providers=new Set();
    let partial=!!(supplement || doc.partial || doc.errors?.length || doc.connectionStatus==='partial');
    const daily=sport==='badminton' ? await badmintonDay(doc,date,options,missing) : null;
    if (daily?.partial) partial=true;
    let registry;
    if (legacy && doc.matches.some(m=>Array.isArray(m) && (!doc.players?.[m[3]]?.name || !doc.players?.[m[4]]?.name || !doc.events?.[m[2]]?.title))) {
      try {registry=await decode(await fetch('daily/upcoming-registry.json',options));}
      catch (err) {if (signal?.aborted || err.name==='AbortError') throw err;partial=true;}
    }
    signal?.throwIfAborted();
    for (const m of daily?.view.rows || doc.matches) {
      if (legacy ? !Array.isArray(m)||m.length<6 : !m||typeof m!=='object'||Array.isArray(m) ||
          (m.date!=null && m.date!==date) || (m.sport!=null && m.sport!==sport) ||
          (supplement && (m.provider!=='LiveTennisAPI' || m.date!==date))) {partial=true;continue;}
      const id=String((legacy?m[0]:m.id)??'').trim();
      if (!id) {partial=true;continue;}
      if (ids.has(id)) {partial=true;ids.set(id,null);continue;}
      const player=k=>text(doc.players?.[k]?.name)||text(registry?.players?.[k]?.name);
      const a=legacy?player(m[3]):text(m.a), b=legacy?player(m[4]):text(m.b);
      const competition=legacy?text(doc.events?.[m[2]]?.title)||text(registry?.events?.[m[2]]?.title):text(m.competition);
      if (!a || !b || a===b) {partial=true;continue;}
      let time=timeOf(legacy?m[1]:m.time);
      if (!legacy && m.start!=null) {
        if (!stamp(m.start)) {partial=true;continue;}
        const thai=new Date(Date.parse(m.start)+7*3600000).toISOString();
        if (thai.slice(0,10)!==date) {partial=true;continue;}
        time=thai.slice(11,16);
      }
      // The source can use a placeholder instant to file a game on a date.
      if (sport==='basketball' && m.kickoffConfirmed===false) time='';
      if (!time || !competition) partial=true;
      const status=legacy?m[5]:m.status;
      const state=daily && ['unconfirmed','cancelled','postponed','abandoned'].includes(status)?status:
        ['live','completed','scheduled'].includes(status)?status:'other';
      const score=supplement?'':legacy?tennisScore(m):teamScore(m,sport);
      if (!legacy && text(m.provider)) providers.add(m.provider.trim());
      const item={id,a,b,competition,time,state,score};
      if (daily) item.badminton=badmintonInfo(m,daily);
      ids.set(id,item);
    }
    for (const row of ids.values()) if(row) matches.push(row);
    matches.sort((x,y)=>(x.time||'99:99').localeCompare(y.time||'99:99'));
    const provider=legacy?'Rallybook Tennis':text(doc.provider)||(providers.size===1?[...providers][0]:'Rallybook Daily');
    const checkedAt=[doc.checkedAt,doc.updatedAt,doc.generatedAt,doc.attemptedAt].find(stamp)||'';
    const result={matches,provider,checkedAt,partial};
    if (daily) result.badminton={hasPrimary:daily.view.hasPrimary,notice:daily.notice,sources:daily.sources,review:daily.view.review.length};
    return result;
  }
  window.RallybookHomeGames={read,badmintonPrimary,invalidate};
})();
