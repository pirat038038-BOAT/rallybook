"""Compact report for the football directory and daily observations of published coverage."""
from pathlib import Path
import datetime as dt
import gzip,json,re,urllib.request
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'data/football-profiles'
HISTORY='data/football-profiles/coverage-history.json.gz'
PRIORITIES='data/football-profiles/appearance-priorities.json.gz'
URL='https://rallybook-sports.pirat038038.workers.dev/api/data/center/data/athletes/football-index.json.gz'
KEYS=('profiles','playersWithPlayed','confirmed','expected','covered')
UTC=dt.timezone.utc


def observe(old,summary,day):
    row={k:summary[k] for k in KEYS}
    if not all(type(v)is int and 0<=v<100_000_000 for v in row.values()):raise ValueError('invalid counters')
    if not (0<row['playersWithPlayed']<=row['profiles'] and 0<row['covered']<=min(row['expected'],row['confirmed'])):
        raise ValueError('unverified coverage')
    return [*old,dict(day=day,**row)][-730:]


def priority_table(rows):
    # An unresolved row schedules a fresh check only. It proves no appearance.
    header,*items=rows
    state=header.index('ผลต่างเฉพาะแถวที่ต่ำกว่ายอด')
    queue=[]
    for row in items:
        feed,label,tid=row[:3]
        gap=row[state]
        if (type(gap)is int and gap>0 and re.fullmatch(r'[a-z0-9]+(?:[._-][a-z0-9]+)*',feed)
            and re.fullmatch(r'[1-9]\d{0,11}',tid) and re.fullmatch(r'\d{4}(?:/\d{2})?',label)):
            queue.append([feed,tid,int(label[:4]),gap])
    return sorted(queue,key=lambda r:(-r[3],r[:3]))


def refresh(read_committed):
    day=dt.datetime.now(UTC).date().isoformat()
    try:prior=read_committed(HISTORY)
    except (KeyError,FileNotFoundError):prior=None
    old=json.loads(gzip.decompress(prior)) if prior else []
    if old and old[-1]['day']>=day:return {}
    # Poll once per day. Keep history in Git even when a future collection fails.
    req=urllib.request.Request(URL+'?observed='+day,headers={'User-Agent':'Rallybook/1.0 coverage archive'})
    with urllib.request.urlopen(req,timeout=15) as f:
        if f.url!=req.full_url:return {}
        raw=f.read(12_000_000)
    if raw[:2]==b'\x1f\x8b':raw=gzip.decompress(raw)
    doc=json.loads(raw)
    if len(doc.get('people') or {})!=doc['coverage']['profiles']:return {}
    out={HISTORY:gzip.compress(json.dumps(observe(old,doc['coverage'],day),separators=(',',':')).encode(),mtime=0)}
    try:
        url=URL.replace('football-index','football-quality')+'?observed='+day
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Rallybook/1.0 coverage archive'}),timeout=12) as f:
            if f.url!=url:return out
            raw=f.read(4_000_000)
        report=json.loads(gzip.decompress(raw) if raw[:2]==b'\x1f\x8b' else raw)
        if all(report['history'][-1][k]==doc['coverage'][k] for k in KEYS):
            queue=priority_table(report['clubs'])
            out[PRIORITIES]=gzip.compress(json.dumps(queue,separators=(',',':')).encode(),mtime=0)
    except (OSError,ValueError,KeyError,TypeError,IndexError,EOFError):
        print('Keeping previous football recovery priorities')
    return out


def watchlist():
    path=BASE/'shortfalls-20261229.json.gz'
    if not path.exists():return {}
    with gzip.open(path) as src:rows=json.load(src)
    watch={}
    for feed,season,tid,pid,total,had in rows:
        key=((feed,season,tid),pid)
        if key in watch or not (0<=had<total):raise ValueError('Invalid shortfall baseline')
        watch[key]=(total,had)
    return watch


def recovery(watch,selected):
    # Keep original targets fixed even if a new roster or transfer revises a total.
    observed={(key,pid):(counts['confirmed'],other) for key,pid,_,_,other,counts in selected}
    return [[*key,pid,total,had,*observed.get((key,pid),(None,None))]
            for (key,pid),(total,had) in watch.items()]


def record(index,clubs,reg,audit,coverage):
    def read(name):
        p=BASE/name
        if not p.is_file():return {}
        return json.load(gzip.open(p)) if name.endswith('.gz') else json.loads(p.read_bytes())
    mark=read('games-checkpoint.json').get('last') or {}
    checked=dt.datetime.fromtimestamp(mark['time'],UTC).isoformat() if mark.get('time') else ''
    live=read('bio-status.json.gz')
    trend=read('coverage-history.json.gz') or []
    today=dt.datetime.now(UTC).date().isoformat()
    if trend and trend[-1]['day']==today:trend=trend[:-1]
    trend=observe(trend,coverage,today)
    fields=[]
    def counters(what,rows,names):
        total=len(rows)
        for key,label in names:
            fields.append([what+' · '+label,sum(bool(r.get(key)) for r in rows),total])
    counters('นักเตะ',index['people'].values(),[('dob','วันเกิด'),('nation','สัญชาติ'),('height','ส่วนสูง'),
          ('weight','น้ำหนัก'),('photo','รูปจากผู้ให้บริการ'),('played','ยืนยันลงเล่น'),('moves','ประวัติย้ายทีม')])
    counters('แมตช์',reg.games,[('xi','ตัวจริงครบอย่างน้อยหนึ่งทีม'),('formation','แผนการเล่น'),('venue','สนาม'),
             ('referee','ผู้ตัดสิน'),('price','ราคา 1X2'),('rank','อันดับก่อนแข่งจาก ESPN หรือ FIFA'),
             ('priorRank','อันดับอ้างอิงจากรอบก่อนหรือคำนวณ'),('sb','เหตุการณ์ StatsBomb'),
             ('manager','ผู้จัดการทีม'),('weather','อากาศย้อนหลัง')])
    for key,label in (('xg','xG'),('xa','xA'),('ppda','PPDA')):
        pairs=sum(len(g.get('stats') or [])==2 and all(type(t.get(key)) in (int,float)
                  for t in g['stats']) for g in reg.games)
        fields.append(['แมตช์ · '+label+' ทั้งสองทีม',pairs,len(reg.games)])
    sources=[['ESPN','https://www.espn.com/soccer/','ตารางแข่ง ใบรายชื่อ สถิติและเหตุการณ์ · รอบตรวจล่าสุด',checked[:10]],
             ['Player Scores • CC0','https://www.kaggle.com/datasets/davidcariboo/player-scores/versions/679','ข้อมูลย้อนหลังรุ่น 679 · หยุดเก็บเพิ่ม','2026-07-06'],
             ['Hudl StatsBomb','https://github.com/statsbomb/open-data','เหตุการณ์ตัวอย่างของบางฤดูกาลสำหรับงานวิเคราะห์',''],
             ['Open-Meteo','https://open-meteo.com/','ค่าประมาณอากาศย้อนหลัง • CC BY 4.0',''],
             ['Fantasy Premier League','https://fantasy.premierleague.com/','สถานะนักเตะพรีเมียร์ลีก',live.get('checked','')],
             ['American Soccer Analysis','https://www.americansocceranalysis.com/','MLS · นาทีลงเล่น xG และ xA',read('asa-check.json').get('day','')],
             ['FIFA','https://inside.fifa.com/fifa-world-ranking','อันดับโลกทีมชาติตามประกาศก่อนแข่ง',''],
             ['OpenFootball','https://github.com/openfootball/football.json','ผลแข่งสำหรับคำนวณอันดับอ้างอิง',''],
             ['Understat · Arkadiusz Karos','https://www.kaggle.com/datasets/arkadiuszkaros/soccer-data-of-teams-players-and-shots-2018-2023','สถิติย้อนหลัง 2018–23 · Apache 2.0',''],
             ['Fahrisyaifullah','https://www.kaggle.com/datasets/fahrisyaifullah/european-football-leagues-match-statistics-dataset','สถิติฟุตบอลลีกยุโรป · CC BY 4.0',''],
             ['Premier League','https://www.premierleague.com/en/latest-player-injuries','รายงานบาดเจ็บจากลีก',''],
             ['MLS','https://www.mlssoccer.com/league-reports/player-availability-report/','รายงานความพร้อมจากลีก',''],
             ['Irrazional · Transfermarkt','https://www.kaggle.com/datasets/irrazional/transfermarkt-injuries/versions/1','ช่วงพักย้อนหลัง · CC BY 4.0',''],
             ['Football-Data','https://www.football-data.co.uk/','ราคาที่บันทึกและข้อมูลผู้ตัดสินบางรายการ','']]
    return dict(clubs=list(audit['club_rows'](index,clubs)),fields=fields,history=trend,sources=sources,
                conflicts=sorted(set(reg.identity_conflicts)),checked=checked,queue=mark)
