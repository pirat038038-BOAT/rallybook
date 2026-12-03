"""Offline review checks using the retained review files and synthetic archives."""
import copy
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
S=runpy.run_path(str(ROOT/'scripts/badminton-draw-archive-review.py'))
def load(name):return json.loads((ROOT/'data'/name).read_text())
draw=load('badminton-draw-review-5851.json')
names=load('badminton-draw-name-review-5851.json')
unique,pairs,counts=S['build'](draw,names)
assert counts['distinctDrawMembers']==214
assert counts['nameObservations']==300
assert counts['knownDrawPairings']==74
assert len(set(unique.values()))<=214
assert 'k teoh' not in unique
# A real draw pair with full labels, but a purely synthetic archive fixture.
a='Radithya Bayu WARDHANA';b='PHAM Tan Tien'
assert unique[S['key'](a)]=='96593' and unique[S['key'](b)]=='38797'
row={'id':'synthetic-1','date':'2026-12-02','provider':'Synthetic',
     'a':a,'b':b,'competition':'FELET Vietnam International Series 2026',
     'gender':'men','discipline':'singles'}
archive={'sport':'badminton','date':row['date'],'matches':[row]}
original=copy.deepcopy(archive)
r=S['review'](draw,names,[archive])
assert r['counts']['uniqueReviewPairs']==1
assert r['candidates'][0]['memberIds']==[['96593'],['38797']]
assert r['publicationEnabled'] is False and r['candidates'][0]['sourceBindingApproved'] is False
assert archive==original
reverse=dict(row,a=b,b=a)
r=S['review'](draw,names,[dict(archive,matches=[reverse])])
assert r['candidates'][0]['memberIds']==[['38797'],['96593']]
for bad in (dict(row,a='R. WARDHANA'),dict(row,competition='Vietnam International Challenge'),
            dict(row,gender='women'),dict(row,sourceConflicts=[{}]),
            dict(row,alsoReportedBy=[{'mappingConflict':True}]),
            dict(row,b=a),dict(row,date='2026-12-03')):
    r=S['review'](draw,names,[dict(archive,matches=[bad])])
    assert not r['candidates'],bad
r=S['review'](draw,names,[dict(archive,matches=[row,dict(row,id='synthetic-2')])])
assert r['counts']['ambiguousArchivePairs']==1 and not r['candidates']
# Pair members can reverse order only when both full labels match exact
# member IDs; no initials expansion or unknown separators.
assert S['side_ids'](a+' / '+b,'MD',unique)==('38797','96593')
assert S['side_ids'](b+' + '+a,'MD',unique)==('38797','96593')
assert S['side_ids'](a+' & '+b,'MD',unique) is None
assert S['side_ids'](a+' / '+a,'MD',unique) is None
for corrupt in (dict(names,publicationEnabled=True),dict(names,rows=names['rows'][:-1]),
                dict(names,rows=names['rows']+[names['rows'][0]])):
    try:S['build'](draw,corrupt)
    except ValueError:pass
    else:raise AssertionError('Invalid review input accepted')
print('PASS: retained 214-member/300-label review catalog, exact category and draw pair, ambiguity and no-publication guards')
