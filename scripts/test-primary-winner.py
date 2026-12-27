"""Offline checks for 2-way winner markets, source identity and time handling."""
import runpy,json,tempfile
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
API=runpy.run_path(str(ROOT/'scripts/stage-primary.py'))
ADD=runpy.run_path(str(ROOT/'scripts/primary-winner.py'))['supplement']

def test_verification():
    now=datetime.now(timezone.utc)
    good=API['read'](ROOT/'data/primary-winner/ih.json.gz')[0]
    with tempfile.TemporaryDirectory() as tmp:
        origin=ADD.__globals__['DATA']
        try:
            ADD.__globals__['DATA']=Path(tmp)
            def stage(q):
                p=Path(tmp)/'ih.json'
                p.write_text(json.dumps([q]))
                raw={}
                game=dict(nativeId=good['id'],home=good['a'],away=good['b'],utc=good['start'],ft=good['score'])
                ADD('IH',[({},game,raw)],now,API)
                return raw
            ok=stage(good)
            v=ok['odds'][0]['DraftKings']
            assert [v[0],v[2]]==good['prices'] and v[1] is None
            assert not ok.get('priceTimes') and not ok.get('priceTrail')
            assert not stage(dict(good,score=[0,0]))
            assert not stage(dict(good,id='other'))
            assert not stage(dict(good,a=good['b']))
            assert not stage(dict(good,start='2015-03-28T12:13:00Z'))
            assert not stage(dict(good,prices=[2,3,4]))
            assert not stage(dict(good,prices=[2,None]))
            assert not stage(dict(good,phase='pre'))
        finally:
            ADD.__globals__['DATA']=origin
def test_archives():
    for s in ('AF','BS','TT','IH'):
        info,events,_=API['collect'](ROOT/'dist',s,datetime.now(timezone.utc))
        count=0
        for _,game,raw in events:
            if 'priceSources' not in raw:continue
            d=API['details'](game,raw)
            for book,q in d['priceSources'].items():
                v=d['odds'][int(q['phase'])][book]
                assert len(v)==9 and v[0]>1 and v[2]>1 and v[1] is None
                assert q['source'].startswith('https://') and q['provider'] and q['at'] is None
                assert game['ft']
                if s=='TT':assert len(game['periods'])==sum(game['ft'])
                count+=1
        assert count>0
        print(s,count,flush=True)
if __name__=='__main__':
    test_verification()
    test_archives()
