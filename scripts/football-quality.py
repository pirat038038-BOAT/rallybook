"""Compact report for the football directory and daily observations of published coverage."""
from pathlib import Path
import datetime as dt
import gzip,json,runpy,time,urllib.request
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'data/football-profiles'
HISTORY='data/football-profiles/coverage-history.json.gz'
URL='https://rallybook-sports.pirat038038.workers.dev/api/data/center/data/athletes/football-index.json.gz'
KEYS=('profiles','playersWithPlayed','confirmed','expected','covered')
UTC=dt.timezone.utc


def observe(old,summary,day):
    row={k:summary[k] for k in KEYS}
    if not all(type(v)is int and 0<=v<100_000_000 for v in row.values()):raise ValueError('invalid counters')
    if not (0<row['playersWithPlayed']<=row['profiles'] and 0<row['covered']<=min(row['expected'],row['confirmed'])):
        raise ValueError('unverified coverage')
    return [*old,dict(day=day,**row)][-730:]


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
    return {HISTORY:gzip.compress(json.dumps(observe(old,doc['coverage'],day),separators=(',',':')).encode(),mtime=0)}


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
             ('referee','ผู้ตัดสิน'),('price','ราคา 1X2'),('rank','อันดับก่อนแข่ง'),('sb','สถิติเชิงลึก'),
             ('manager','ผู้จัดการทีม'),('weather','อากาศย้อนหลัง')])
    sources=[['ESPN','https://www.espn.com/soccer/','ตารางแข่ง ใบรายชื่อ สถิติและเหตุการณ์ · รอบตรวจล่าสุด',checked[:10]],
             ['Player Scores • CC0','https://www.kaggle.com/datasets/davidcariboo/player-scores/versions/679','ข้อมูลย้อนหลังรุ่น 679 · หยุดเก็บเพิ่ม','2026-07-06'],
             ['Hudl StatsBomb','https://github.com/statsbomb/open-data','เหตุการณ์ตัวอย่างของบางฤดูกาลสำหรับงานวิเคราะห์',''],
             ['Open-Meteo','https://open-meteo.com/','ค่าประมาณอากาศย้อนหลัง • CC BY 4.0',''],
             ['Fantasy Premier League','https://fantasy.premierleague.com/','สถานะนักเตะพรีเมียร์ลีก',live.get('checked','')],
             ['Football-Data','https://www.football-data.co.uk/','ราคาที่บันทึกและข้อมูลผู้ตัดสินบางรายการ','']]
    return dict(clubs=list(audit['club_rows'](index,clubs)),fields=fields,history=trend,sources=sources,
                conflicts=sorted(set(reg.identity_conflicts)),checked=checked,queue=mark)
