"""Build derived event feeds from local public source releases. See SPORT-RESEARCH-EVENTS-TH.md."""
import csv
import datetime as dt
import gzip
import io
import json
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ['sport','matchId','date','competition','subject','opponent','unitId']
BY = 'https://creativecommons.org/licenses/by/4.0/'
SA = 'https://creativecommons.org/licenses/by-sa/4.0/'


def pack(sport,fields,rows,name,url,license_url,note):
    rows = sorted(rows,key=lambda x:x[1],reverse=True)
    cols = BASE + fields.split()
    seen,body = set(),[]
    for row in rows:
        assert len(row) == len(cols)-1 and dt.date.fromisoformat(row[1]) <= dt.date.today()
        key = (row[0],row[3],row[5])
        if key in seen:
            raise ValueError(key)
        seen.add(key)
        body.append([sport,*row])
    assert 0<len(body)<=30000
    data = dict(sport=sport,columns=cols,data=body,name=name,url=url,license=license_url,note=note)
    out = ROOT/'dist/research-data'/('events-'+sport+'.json.gz')
    out.write_bytes(gzip.compress(json.dumps(data,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
    print(sport,len(body),len(set(r[1]for r in body)),out.stat().st_size,flush=True)


def football(cache):
    goals,cards = defaultdict(list),defaultdict(list)
    editions=set()
    for file in ['goals','bookings']:
        for r in csv.DictReader((cache/(file+'.csv')).open(encoding='utf-8-sig')):
            if file=='goals':
                goals[r['match_id']].append(r)
            else:
                editions.add(r['tournament_id'])
                if r['sending_off']=='1' and not r['match_period'].startswith('extra'):
                    cards[r['match_id']].append(r)
    for m in csv.DictReader((cache/'matches.csv').open(encoding='utf-8-sig')):
        if m['tournament_id'] not in editions:
            continue
        mid=m['match_id']
        side=['home','away']
        teams=[m[x+'_team_id']for x in side]
        score=[[sum(r['team_id']==t and r['match_period'].startswith(period)for r in goals[mid])
                for t in teams]for period in ('first half','second half','extra time')]
        if any(sum(x[i] for x in score)!=int(m[k+'_team_score'])for i,k in enumerate(side)):
            continue
        if score[0][0]==score[0][1]:
            continue
        i=int(score[0][0]<score[0][1])
        name=[m[side[k]+'_team_name']for k in (i,1-i)]
        h=[score[0][k]for k in (i,1-i)]
        f=[score[0][k]+score[1][k]for k in (i,1-i)]
        counts=[sum(r['team_id']==teams[k]for r in cards[mid])for k in (i,1-i)]
        minute=min((int(r['minute_regulation'])for r in cards[mid]),default=0)
        if (not minute and sum(counts)) or max(counts)>4:
            continue
        yield [mid,m['match_date'],m['tournament_name'],*name,'FT',*h,*f,*counts,minute]


def tennis(cache):
    def csv_rows(n):
        return csv.reader((cache/(n+'.csv')).open(encoding='utf-8-sig'))
    tour={r[0]:r for r in csv_rows('tournaments') if r[0].startswith('2022-')}
    matches={}
    for x in csv_rows('scores'):
        if x[0] in tour and x[35] and not re.search('RET|W/O|DEF',x[27]):
            matches[(x[0],x[35].split('/')[-1],x[20],x[23])]=x
    for r in csv_rows('serves'):
        if len(r)!=59:
            continue
        key='-'.join(r[0].split('-')[:2])
        m=matches.get((key,r[2].split('/')[-1],r[5],r[32]))
        if not m or m[5]!=tour[key][7] or tour[key][14]not in ('Hard','Clay','Grass','Carpet'):
            continue
        try:
            a,b,c,d=map(int,(r[15],r[16],r[42],r[43]))
            if not (0<=a<=b and 0<=c<=d and b-a==int(r[50]) and d-c==int(r[23])):
                continue
        except ValueError:
            continue
        for i,(name,other)in enumerate([(m[19],m[22]),(m[22],m[19])]):
            yield [r[0],m[5].replace('.','-'),m[2],name,other,'FT',tour[key][14],tour[key][2],0,*([a,b] if not i else [c,d])]


def chess(cache):
    import zstandard
    def clock(block):
        z=re.findall(r'\[%clk (\d+):(\d\d):(\d\d)\]',block)
        if len(z)==1:
            h,m,s=map(int,z[0])
            if h<24 and max(m,s)<60:
                return h*3600+m*60+s
    h={}
    with (cache/'chess202412.zst').open('rb')as f,zstandard.ZstdDecompressor().stream_reader(f)as stream:
        for line in io.TextIOWrapper(stream,encoding='utf-8'):
            tag=re.fullmatch(r'\[(\w+) "([^"]*)"\]',line.strip())
            if tag:
                if tag[1]=='Event':
                    h={}
                h[tag[1]]=tag[2]
                continue
            if not line.startswith('1. ') or h.get('Variant')!='Standard':
                continue
            try:
                outcome={'1-0':'WL','0-1':'LW','1/2-1/2':'DD'}[h['Result']]
                if line.split()[-1]!=h['Result'] or h['TimeControl'] in ('?','-',''):
                    continue
                pair=re.search(r' 30\. (.+?) 30\.\.\. (.+?) 31\. ',line)
                if not pair:
                    continue
                a,b=clock(pair[1]),clock(pair[2])
                if a is None or b is None:
                    continue
                when=dt.datetime.strptime(h['Date'].replace('-','.'),'%Y.%m.%d').date().isoformat()
                if not '2024-11-01'<=when<='2025-01-05':
                    continue
                names=[h['White'],h['Black']]
                ratings=[int(h[k+'Elo'])for k in ('White','Black')]
                if not all(100<=e<=4000 for e in ratings) or names[0]==names[1]:
                    continue
                game='/'.join(h['GameURL'].split('/')[-2:])
                if not re.fullmatch('[a-zA-Z0-9]{8}/[a-zA-Z0-9]{8}',game):
                    continue
                for i,side in enumerate(['white','black']):
                    yield [game,when,h['BroadcastName'],names[i],names[1-i],'30',side,h['TimeControl'],ratings[i],[a,b][i],[b,a][i],outcome[i]]
            except (ValueError,KeyError):
                continue


def american(cache):
    drives={}
    for year in [2023,2024,2025]:
        with gzip.open(cache/('pbp'+str(year)),'rt')as source:
            for r in csv.DictReader(source):
                if r['play_type']not in ('pass','run','qb_kneel','qb_spike','field_goal') or not r['posteam'] or not r['fixed_drive'] or not r['yardline_100']:
                    continue
                if not 0<float(r['yardline_100'])<=20:
                    continue
                teams=[r['home_team'],r['away_team']]
                if r['posteam']not in teams or not r['fixed_drive_result']:
                    continue
                i=teams.index(r['posteam'])
                key=r['game_id'],r['fixed_drive']
                row=[key[0],r['game_date'],'NFL '+str(year),teams[i],teams[1-i],key[1],['home','away'][i],int(r['fixed_drive_result']=='Touchdown')]
                drives[key]=row if drives.get(key,row)==row else None
    yield from filter(None,drives.values())


def cricket(cache):
    for archive in ('odis','t20s'):
        with zipfile.ZipFile(cache/(archive+'.zip'))as z:
            assert b'ODC-By' in z.read('LICENSE.txt')
            for path in z.namelist():
                if not path.endswith('.json'):
                    continue
                data=json.loads(z.read(path))
                info=data['info']
                fmt=info['match_type']
                when=info['dates'][0]
                if when<'2023-01-01' or fmt not in ('T20','ODI') or info['team_type']!='international' or info.get('balls_per_over')!=6:
                    continue
                if 'winner'not in info['outcome'] or 'method'in info['outcome'] or info.get('miscounted_overs'):
                    continue
                innings=[x for x in data['innings']if not x.get('super_over')]
                full=50 if fmt=='ODI' else 20
                if info['overs']!=full or len(innings)!=2 or any(t.get('target',{}).get('overs',full)!=full or t.get('penalty_runs')for t in innings):
                    continue
                # Refuse ambiguous over lengths for both innings, including unflagged umpire miscounts.
                if any(sum(not any(k in b.get('extras',{}) for k in ('noballs','wides')) for b in over['deliveries'])>6
                       for inn in innings for over in inn.get('overs',[])):
                    continue
                for i,inn in enumerate(innings):
                    if not inn.get('overs'):
                        continue
                    a=inn['team']
                    b=next(team for team in info['teams']if team!=a)
                    competition=fmt+' · '+info['gender']
                    for phase in ['early','late']:
                        runs=balls=wickets=0
                        for over in inn['overs']:
                            if (over['over']>=(40 if fmt=='ODI' else 15))!=(phase=='late'):
                                continue
                            for ball in over['deliveries']:
                                balls+=not any(k in ball.get('extras',{})for k in ('noballs','wides'))
                                runs+=ball['runs']['total']
                                wickets+=sum(w['kind']not in ('retired hurt','absent hurt')for w in ball.get('wickets',[]))
                        if balls or runs:
                            yield [path[:-5],when,competition,a,b,phase,fmt,0,i+1,phase,runs,balls,wickets]



def baseball(cache):
    with zipfile.ZipFile(cache/'2025csvs.zip')as z:
        def read(file):
            return csv.DictReader(io.TextIOWrapper(z.open('2025'+file+'.csv'),encoding='latin1'))
        names={p['id']:p['first']+' '+p['last'] for p in read('allplayers')}
        games={r['gid']:r for r in read('gameinfo') if r['gametype']=='regular' and r['box']=='y'}
        groups=defaultdict(list)
        for p in read('pitching'):
            if p['gid'] in games and p['stattype']=='value':
                groups[p['gid']].append(p)
        for gid,rows in groups.items():
            g=games[gid]
            if len({p['id']for p in rows})!=len(rows):
                continue
            try:
                for side,other,against in [('visteam','hometeam','hruns'),('hometeam','visteam','vruns')]:
                    team=[p for p in rows if p['team']==g[side]]
                    assert sum(p['p_gs']=='1' for p in team)==1
                    assert all(p['opp']==g[other] and p['date']==g['date'] and p['id'] in names and p['p_ipouts'].isdigit() for p in team)
                    assert sum(int(p['p_r']) for p in team)==int(g[against])
            except (ValueError,AssertionError):
                continue
            for p in rows:
                date=dt.datetime.strptime(p['date'],'%Y%m%d').date().isoformat()
                yield [gid,date,'MLB 2025',names[p['id']]+' · '+p['id'],p['opp'],'game',
                       'starter' if p['p_gs']=='1' else 'reliever',p['team'],int(p['p_r']),int(p['p_ipouts'])]


def basketball(cache):
    import duckdb
    conn=duckdb.connect(config={'threads':2})
    conn.read_parquet(str(cache/'espn_nba.parquet')).create_view('plays')
    # Use the archive's observed possession identifiers, not a box-score estimate.
    rows=conn.execute("""
        select game_id,game_date,period_number,home_team_abbrev,away_team_abbrev,
          count(distinct possession_number) filter(offense_team_id=home_team_id),
          count(distinct possession_number) filter(offense_team_id=away_team_id),
          count(distinct possession_number),
          max_by(home_score,game_play_number),max_by(away_score,game_play_number),
          sum(score_value) filter(scoring_play and team_id=home_team_id),
          sum(score_value) filter(scoring_play and team_id=away_team_id),
          bool_or(type_text='End Period'),bool_or(type_text='End Game')
        from plays
        group by all order by game_id,period_number
    """).fetchall()
    games=defaultdict(list)
    for row in rows:
        games[row[0]].append(row)
    for game,periods in games.items():
        if len(periods)<4 or not periods[-1][-1] or periods[-1][8]==periods[-1][9]:
            continue
        prev=[0,0]
        out=[]
        for j,(_,date,period,home,away,h,a,n,x,y,hs,aws,complete,_) in enumerate(periods,1):
            if j!=period or h+a!=n or not complete or min(h,a)<1 or [x-prev[0],y-prev[1]]!=[hs,aws]:
                break
            label='Q'+str(j) if j<5 else 'OT'+str(j-4)
            for team,other,f,c,u,v in [(home,away,hs,aws,h,a),(away,home,aws,hs,a,h)]:
                out.append([str(game),date.isoformat(),'NBA 2023–24',team,other,label,'รวมทุกชุด',label,f,c,u,v])
            prev=[x,y]
        else:
            yield from out
    conn.close()


def hockey(cache):
    import duckdb
    conn=duckdb.connect(config={'threads':2})
    conn.read_parquet(str(cache/'pwhl.parquet')).create_view('plays')
    rows=conn.execute("""
        select game_id,game_date,home_team_id,away_team_id,home_team,away_team,event,
               team_id,sec_from_start,penalty_length,empty_net
        from plays where period_of_game in ('1','2','3')
        order by game_id,sec_from_start
    """).fetchall()
    games=defaultdict(list)
    for r in rows:
        games[r[0]].append(r)
    for gid,events in games.items():
        _,date,h,a,home,away,*_=events[0]
        if not all([date,h,a,home,away]) or max(r[8] for r in events)<2400:
            continue
        # Keep only unobstructed 2-minute penalties in the first two regulation periods.
        # The 2024 PWHL jailbreak rule ends a minor on a goal by either side.
        if any(r[6]=='penaltyshot' or r[6]=='penalty' and r[9]!='2.00' for r in events):
            continue
        penalties=[r for r in events if r[6]=='penalty']
        goalies=[r[8] for r in events if r[6]=='goalie_change' and r[8]>0]
        if len({r[7] for r in events if r[6]=='goalie_change' and r[8]==0})!=2:
            continue
        goals=[r for r in events if r[6]=='goal' and r[8]<2400]
        for i in range(2):
            start,end=i*1200,(i+1)*1200
            if any(t<=end for t in goalies) or any(r[10]=='1' or r[7] not in [a,h] for r in goals if start<=r[8]<=end):
                continue
            positions=[r for r in penalties if start-120<r[8]<=end]
            if any(not start<=r[8]<end-120 or r[7] not in [a,h] for r in positions):
                continue
            if any(y[8]-x[8]<=120 for x,y in zip(positions,positions[1:])):
                continue
            scores=[r for r in goals if start<r[8]<end]
            if any(abs(r[8]-p[8]) in [0,120] for r in scores for p in positions):
                continue
            if any(r[8] in [start,end] for r in goals):
                continue
            times={h:0,a:0,None:1200}
            counts={k:{h:0,a:0} for k in times}
            for p in positions:
                hits=[r for r in scores if p[8]<r[8]<p[8]+120]
                duration=hits[0][8]-p[8] if hits else 120
                times[p[7]]+=duration
                times[None]-=duration
                if hits:
                    counts[p[7]][hits[0][7]]+=1
                    scores.remove(hits[0])
            for r in scores:
                counts[None][r[7]]+=1
            for t,other,name,rival in [(h,a,home,away),(a,h,away,home)]:
                for k,mode in [(t,'shortHanded'),(other,'powerPlay'),(None,'5v5')]:
                    if times[k]:
                        label='P'+str(i+1)
                        yield [str(gid),date,'PWHL 2024',name,rival,label+'-'+mode,
                               mode,label,times[k],counts[k][t],counts[k][other]]
    conn.close()


def mma(cache):
    """Only card/round totals from at least three matched bouts. No individual UFCStats rows."""
    def read(file):
        for row in csv.DictReader((cache/(file+'.csv')).open(encoding='utf-8-sig')):
            yield {k:' '.join(v.split()) for k,v in row.items()}
    def seconds(v):
        m,s=v.split(':')
        if not m.isdigit() or not s.isdigit() or int(s)>59:
            raise ValueError
        return int(m)*60+int(s)
    cards={}
    for event in read('ufc_event_details'):
        k=event['EVENT']
        if k in cards:
            cards[k]=None
        else:
            stamp=dt.datetime.strptime(event['DATE'],'%B %d, %Y').date().isoformat()
            cards[k]=(stamp,event['URL'].split('/')[-1])
    pairs=defaultdict(list)
    ids=defaultdict(int)
    stats=defaultdict(list)
    for f in read('ufc_fight_results'):
        pairs[f['EVENT'],f['BOUT']].append(f)
        ids[f['URL']]+=1
    for r in read('mma'):
        stats[r['EVENT'],r['BOUT']].append(r)
    totals=defaultdict(list)
    for key,results in pairs.items():
        event,bout=key
        if not cards.get(event) or len(results)!=1:
            continue
        item=results[0]
        when,card=cards[event]
        if when<'2020-01-01' or ids[item['URL']]!=1 or item['OUTCOME']not in ('W/L','L/W'):
            continue
        if item['TIME FORMAT']not in ('3 Rnd (5-5-5)','5 Rnd (5-5-5-5-5)'):
            continue
        fighters=bout.split(' vs. ')
        if len(set(fighters))!=2:
            continue
        try:
            end=int(item['ROUND'])
            elapsed=seconds(item['TIME'])
            if not 1<=end<=int(item['TIME FORMAT'][0]) or not 1<=elapsed<=300:
                continue
            numbers={}
            for r in stats[key]:
                rd=int(r['ROUND'].removeprefix('Round '))
                outcome=item['OUTCOME'].split('/')[fighters.index(r['FIGHTER'])]
                td,attempt=map(int,r['TD'].split(' of '))
                control=seconds(r['CTRL'])
                if (rd,outcome)in numbers or not 0<=td<=attempt:
                    raise ValueError
                numbers[rd,outcome]=(td,attempt,control)
            if len(numbers)!=end*2:
                continue
            checked=[]
            for rd in range(1,end+1):
                duration=elapsed if rd==end else 300
                if sum(numbers[rd,o][2] for o in ('W','L'))>duration:
                    raise ValueError
                for o in ('W','L'):
                    checked.append(((when,card,rd,o),(*numbers[rd,o],duration)))
            for group,data in checked:
                totals[group].append(data)
        except (ValueError,KeyError):
            continue
    for (when,card,rd,o),data in totals.items():
        if len(data)<3:
            continue
        sides=['ผู้ชนะรวม','ผู้แพ้รวม']
        if o=='L':
            sides.reverse()
        yield [card,when,'UFC '+when[:4],*sides,'R'+str(rd)+' · '+str(len(data))+' ไฟต์',
               rd,'รวมรุ่น',*(sum(v) for v in zip(*data))]


def extra(folder):
    sd='https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/'
    cite='Data: SportsDataverse (sportsdataverse.org) · CC BY 4.0 เฉพาะสิทธิ์ของผู้รวบรวม ไม่ครอบคลุมสิทธิ์ต้นทาง · '
    pack('basketball','lineup period scored allowed possessions otherPossessions',basketball(folder),
         'SportsDataverse · NBA 2023–24',sd+'espn_nba_pbp',BY,
         cite+'คำนวณรายควอเตอร์จากรหัสการครองบอลและฝั่งบุกในข้อมูล ESPN เฉพาะเกมที่ผลรวมแต้มรายเพลย์ตรงกับผลจบทุกช่วง ตัวอย่างรวมทุกชุดผู้เล่น')
    pack('hockey','strength period duration scored allowed',hockey(folder),
         'SportsDataverse · PWHL 2024',sd+'pwhl_pbp',BY,
         cite+'คำนวณเวลาจากโทษ 2 นาทีที่ไม่ซ้อนกันในสองพีเรียดแรก เฉพาะช่วงไม่มีการเปลี่ยนผู้รักษาประตู จบโทษเมื่อฝ่ายใดก็ได้ทำประตูตามกติกา PWHL 2024 เวลาที่เหลือนับเป็น 5 ต่อ 5 ตามบันทึกโทษ')
    pack('baseball','role team runs outs',baseball(folder),'Retrosheet · MLB 2025',
         'https://www.retrosheet.org/downloads/csvdownloads.html','https://www.retrosheet.org/notice.txt',
         'The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org". คัดฤดูกาลปกติที่รันรวมตรงผลจริง แยกผู้ขว้างตามสถานะออกสตาร์ต')
    pack('mma','round weight success attempts control duration',mma(folder),'UFC · ยอดรวมต่อรายการตั้งแต่ 2020',
         'https://github.com/Greco1899/scrape_ufc_stats','',
         'คำนวณจาก Greco1899 / UFCStats · ใช้เฉพาะยอดรวมต่อรายการและยกที่มีอย่างน้อย 3 ไฟต์ซึ่งตรวจข้อมูลครบฝ่ายชนะและแพ้ คิดเวลาชกจากผลจริงในรูปแบบยกละ 5 นาที รวมรุ่นน้ำหนักในตัวอย่าง แต่ละรหัสนับเป็นหนึ่งรายการ UFC ใช้ CSV ส่วนตัวเพื่อแยกรุ่นและผู้แข่งขัน')



if __name__=='__main__':
    folder=Path(sys.argv[1])
    pack('football','htFor htAgainst ftFor ftAgainst redFor redAgainst firstRed',football(folder),'Fjelstul · World Cup','https://github.com/jfjelstul/worldcup',SA,'© 2023 Joshua C. Fjelstul, Ph.D. · CC BY-SA 4.0 · คำนวณผล 90 นาทีจากประตูและการไล่ออกในรุ่นที่มีข้อมูลใบเหลืองแดง นับนาทีทดเวลาตามนาทีหลัก ข้อมูลการไล่ออกไม่ได้บอกว่าผู้เล่นอยู่ในสนามเสมอไป')
    pack('tennis','surface level setNo saved faced',tennis(folder),'serve-and-volley · ATP 2022','https://github.com/serve-and-volley/atp-world-tour-tennis-data',BY,'serve-and-volley · CC BY 4.0 · จับคู่สถิติทั้งแมตช์กับรายการและผู้เล่น ใช้วันเริ่มรายการแทนวันแข่งขันที่ไม่มีในต้นทาง')
    pack('chess','side clock elo seconds otherSeconds result',chess(folder),'Lichess · Broadcast ธ.ค. 2024','https://database.lichess.org/#broadcasts',SA,'Lichess broadcasts · CC BY-SA 4.0 · คัดเกมมาตรฐานที่มีเวลาในบันทึก PGN รอบเดินที่ 30 ทั้งสองสีและมีเรตติ้งครบ')
    pack('americanfootball','venue touchdown',american(folder),'nflverse · NFL 2023–2025','https://github.com/nflverse/nflverse-data/releases/tag/pbp',BY,'nflverse · CC BY 4.0 · นับชุดบุกจาก fixed_drive และ fixed_drive_result เฉพาะเพลย์บุกที่เริ่มในเขต 20 หลา ทีมเหย้าอ้างตามทะเบียนแม้แข่งในสนามกลาง')
    pack('cricket','format shortened innings phase runs balls wickets',cricket(folder),'Cricsheet · ODI และ T20I','https://cricsheet.org/downloads/','https://opendatacommons.org/licenses/by/1-0/','Cricsheet · ODC-By 1.0 · คัดเกมทีมชาติปี 2023 เป็นต้นไป เฉพาะผลชนะที่ไม่มีวิธีตัดสินพิเศษหรือการปรับโอเวอร์ในไฟล์ ไม่นับซูเปอร์โอเวอร์')

    extra(folder)
