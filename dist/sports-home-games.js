// Same-origin snapshots. runtime-data.js maps these relative paths to the data Worker.
(() => {
  'use strict';
  const sports = new Set(['football', 'tennis', 'basketball', 'volleyball', 'badminton']);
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

  async function read(sport,date,signal) {
    if (!sports.has(sport) || typeof date!=='string' || !/^\d{4}-\d{2}-\d{2}$/.test(date) ||
        !Number.isFinite(Date.parse(date)) || new Date(date).toISOString().slice(0,10)!==date)
      throw Error('กีฬา / วันที่ไม่ถูกต้อง');
    const tennis=sport==='tennis', options={cache:'no-store',redirect:'error',signal};
    signal?.throwIfAborted();
    let response=await fetch((tennis?'daily/dates/':'sports-daily/'+sport+'/')+date+'.json.gz',options);
    const supplement=tennis && response.status===404;
    if (supplement) response=await fetch('live-tennis-daily/tennis/'+date+'.json.gz',options);
    const doc=await decode(response), legacy=tennis&&!supplement;
    signal?.throwIfAborted();
    if (doc?.date!==date || ((!legacy || doc.sport!=null) && doc.sport!==sport) ||
        (supplement && doc.provider!=='LiveTennisAPI') || !Array.isArray(doc.matches))
      throw Error('ข้อมูลรายวันไม่ตรงกับกีฬาและวันที่');
    const matches=[], ids=new Map(), providers=new Set();
    let partial=!!(supplement || doc.partial || doc.errors?.length || doc.connectionStatus==='partial');
    let registry;
    if (legacy && doc.matches.some(m=>Array.isArray(m) && (!doc.players?.[m[3]]?.name || !doc.players?.[m[4]]?.name || !doc.events?.[m[2]]?.title))) {
      try {registry=await decode(await fetch('daily/upcoming-registry.json',options));}
      catch (err) {if (signal?.aborted || err.name==='AbortError') throw err;partial=true;}
    }
    signal?.throwIfAborted();
    for (const m of doc.matches) {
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
      const state=['live','completed','scheduled'].includes(status)?status:'other';
      const score=supplement?'':legacy?tennisScore(m):teamScore(m,sport);
      if (!legacy && text(m.provider)) providers.add(m.provider.trim());
      ids.set(id,{a,b,competition,time,state,score});
    }
    for (const row of ids.values()) if(row) matches.push(row);
    matches.sort((x,y)=>(x.time||'99:99').localeCompare(y.time||'99:99'));
    const provider=legacy?'Rallybook Tennis':text(doc.provider)||(providers.size===1?[...providers][0]:'Rallybook Daily');
    const checkedAt=[doc.checkedAt,doc.updatedAt,doc.generatedAt,doc.attemptedAt].find(stamp)||'';
    return {matches,provider,checkedAt,partial};
  }
  window.RallybookHomeGames={read};
})();
