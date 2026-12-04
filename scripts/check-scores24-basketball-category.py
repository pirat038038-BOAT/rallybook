"""RC21 source normalization and retained replay, no network or archive writes."""
import copy, gzip, json, pathlib, runpy, unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
S=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'))
STAMP='2026-12-01T13:00:00+07:00'
def fixture(category='NBA',slug='nba'):
    return S['normalize']({'id':'123','slug':'alpha-beta','teams':[{'id':'10','name':'Alpha'},{'id':'20','name':'Beta'}],
        'matchDate':'2026-12-01T10:00:00+07:00','status':{'name':'ended'},'isFinished':True,'resultScore':'90:80','winner':1},
        {'name':category,'slug':slug,'country':{'name':'USA'}},'basketball',STAMP)
def retained():
    r=fixture();r['gender']='';r.pop('fieldEvidence',None);return r
class CategoryTest(unittest.TestCase):
    def test_normalization(self):
        for label,slug,g in [('NBA','nba','men'),('WNBA','wnba','women')]:
            r=fixture(label,slug);self.assertEqual(r['gender'],g);self.assertEqual(r['score'],['90','80']);self.assertEqual(r['winner'],1)
            p=r['fieldEvidence']['gender'];self.assertEqual(p['basis'],'exact_scores24_basketball_category');self.assertEqual(p['sourceMatchId'],r['id']);self.assertEqual(p['tableKey'],'Scores24|basketball|'+slug)
    def test_retained(self):
        r=retained();old=copy.deepcopy(r);self.assertTrue(S['recover_basketball_category'](r));self.assertFalse(S['recover_basketball_category'](r))
        self.assertEqual({k:v for k,v in r.items() if k not in ('gender','fieldEvidence')},{k:v for k,v in old.items() if k!='gender'})
    def test_no_guess(self):
        for name in ['NBA G League','National Collegiate Athletic Association','Euroleague','NBA / WNBA','Cup']:
            self.assertEqual(fixture(name,'unknown')['gender'],'',name)
    def test_invalid_or_conflicting(self):
        cases=[{'provider':'AiScore'},{'gender':'women'},{'gender':'unknown'},{'sourceConflicts':True},{'periodScoreConflict':True},{'checkedAt':'bad'},{'start':'2026-12-01T10:00:00'},{'source':'https://scores24.live.evil.test/en/basketball/m-alpha-beta'},{'bId':'10'},{'fieldEvidence':{'gender':{'provider':'Other'}}},{'sourceContexts':[]}]
        for patch in cases:
            r=retained();r.update(patch);old=copy.deepcopy(r)
            self.assertFalse(S['recover_basketball_category'](r),patch);self.assertEqual(r,old)
    def test_context_conflict(self):
        for patch in [{'providerMatchId':'999'},{'teamIds':['20','10']},{'sourceTeamIds':['10','99']},{'leagueName':'WNBA'},{'gender':'women'},{'tableEligible':False},{'tableKey':'Scores24|basketball|other'},{'leagueSlug':'none?'},{'source':'https://scores24.live/en/basketball/m-other'}]:
            r=retained();r['sourceContexts'][0].update(patch)
            self.assertFalse(S['recover_basketball_category'](r),patch)
        r=retained();r['sourceContexts'].append(dict(r['sourceContexts'][0],leagueSlug='other',tableKey='Scores24|basketball|other'))
        self.assertFalse(S['recover_basketball_category'](r))
    def test_conflicting_slug_and_synthetic_id(self):
        self.assertEqual(fixture('NBA','wnba')['gender'],'')
        self.assertEqual(fixture('WNBA','nba')['gender'],'')
        r=retained();r['id']='scores24-basketball-history-alpha-beta';r['sourceContexts'][0]['providerMatchId']='history-alpha-beta'
        self.assertFalse(S['recover_basketball_category'](r))
    def test_nonbasketball_not_modified(self):
        r=retained();r['id']='scores24-football-123';self.assertFalse(S['recover_basketball_category'](r))
    def test_replay_existing_local(self):
        # Count proposed normalization only, not unique new matches or accepted research rows.
        total=changed=0
        for f in sorted((ROOT/'dist/sports-daily/basketball').glob('*.json.gz')):
            doc=json.loads(gzip.decompress(f.read_bytes()))
            for r in doc['matches']:
                total+=1;changed+=int(S['recover_basketball_category'](r))
        extra=ROOT/'data/sports-history.json.gz';history_total=history_changed=0
        if extra.exists():
            doc=json.loads(gzip.decompress(extra.read_bytes()))
            for r in doc.get('matches',{}).get('basketball',{}).values():
                history_total+=1;history_changed+=int(S['recover_basketball_category'](r))
        print('RC21 local source category replay',json.dumps({'dailyRows':total,'dailyRecovered':changed,'retainedRows':history_total,'retainedRecovered':history_changed,'retainedFileAvailable':extra.exists()}))
        self.assertLessEqual(changed,total);self.assertLessEqual(history_changed,history_total)
if __name__=='__main__':unittest.main(verbosity=2)
