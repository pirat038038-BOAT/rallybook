"""Compare successive stored boards; distinguish actual fills from row churn."""
import collections
import datetime as dt
import json
import re

CATEGORIES={('men','singles'):'MS',('women','singles'):'WS',('men','doubles'):'MD',('women','doubles'):'WD',('mixed','doubles'):'XD'}
BKK=dt.timezone(dt.timedelta(hours=7))
def category(row):
    if row.get('sourceConflicts') or row.get('supplemental') or str(row.get('categoryBasis','')).startswith('conflicting_native_'):return 'unknown'
    return CATEGORIES.get(tuple(str(row.get(k) or '').strip().lower() for k in ('gender','discipline')),'unknown')

def stamp(v):
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t if t.utcoffset() is not None else None
    except (ValueError,TypeError,AttributeError,OverflowError):return None

def compare(previous,current,day,now=None):
    now=now or dt.datetime.now(BKK)
    def index(rows):
        out={}
        for r in rows:
            if not isinstance(r,dict) or r.get('date')!=day or not isinstance(r.get('id'),str) or not r['id'] or r['id'] in out:raise ValueError('invalid_category_board')
            out[r['id']]=r
        return out
    old,new=index(previous),index(current)
    groups=collections.defaultdict(collections.Counter)
    for mid in sorted(old.keys()|new.keys()):
        a,b=old.get(mid),new.get(mid)
        r=b if b is not None else a
        provider=r.get('provider')
        provider=provider if isinstance(provider,str) and provider.strip() else 'unknown'
        g=groups[provider]
        if a is not None:g['previousRows']+=1;g['previousKnown']+=int(category(a)!='unknown')
        if b is not None:g['currentRows']+=1;g['currentKnown']+=int(category(b)!='unknown')
        if a is None:reason='added_row'
        elif b is None:reason='removed_row'
        else:
            fields=('provider','source','aId','bId','a','b','competition')
            sa,sb=stamp(a.get('start')),stamp(b.get('start'))
            same=all(isinstance(a.get(k),str) and a[k].strip() and a[k]==b.get(k) for k in fields)
            if not same or sa is None or sb is None or sa!=sb or sa.astimezone(BKK).date().isoformat()!=day:
                reason='binding_changed_or_unverified'
            else:
                x,y=category(a),category(b)
                ta,tb=stamp(a.get('checkedAt')),stamp(b.get('checkedAt'))
                newer=ta is not None and tb is not None and ta<tb<=now
                if x==y:reason='unchanged_known' if x!='unknown' else 'unchanged_unknown'
                elif x=='unknown':reason='category_filled_newer_observation' if newer else 'category_filled_without_newer_observation'
                elif y=='unknown':reason='category_lost'
                else:reason='category_changed'
        g[reason]+=1
    totals=collections.Counter()
    for g in groups.values():totals.update(g)
    keys=('previousRows','previousKnown','currentRows','currentKnown','added_row','removed_row','binding_changed_or_unverified','unchanged_known','unchanged_unknown','category_filled_newer_observation','category_filled_without_newer_observation','category_lost','category_changed')
    def report(g):return {k:g[k] for k in keys}
    return dict(profile='badminton-category-transition-v1',date=day,**report(totals),
        providers=[dict(provider=p,**report(g)) for p,g in sorted(groups.items())],
        scope='successive_stored_rows_not_worldwide_coverage',requestsAttempted=0)

def self_test():
    day='2026-12-09'
    now=dt.datetime(2026,12,9,14,tzinfo=BKK)
    row=dict(id='one',date=day,provider='Scores24',source='https://example.invalid/match',
        aId='a',bId='b',a='A',b='B',competition='Synthetic Open',start='2026-12-09T20:00:00+07:00',
        checkedAt='2026-12-09T12:00:00+07:00',gender='',discipline='singles')
    good=dict(row,gender='women',checkedAt=now.isoformat())
    r=compare([row],[good],day,now)
    assert r['category_filled_newer_observation']==1 and r['currentKnown']==1
    assert compare([row],[dict(good,checkedAt=row['checkedAt'])],day,now)['category_filled_without_newer_observation']==1
    assert compare([row],[dict(good,aId='other')],day,now)['binding_changed_or_unverified']==1
    assert compare([good],[dict(good,categoryBasis='conflicting_native_match_category')],day,now)['category_lost']==1
    assert compare([good],[dict(good,id='two')],day,now)['added_row']==1
    assert compare([good],[dict(good,id='two')],day,now)['removed_row']==1
    print('PASS: exact stored-row transitions, observation freshness and row churn isolation')

if __name__=='__main__':self_test()
