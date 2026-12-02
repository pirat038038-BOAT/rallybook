"""Offline review of retained draw names against dated badminton snapshots.
No network, write-back, source-ID binding, or publication. A candidate is
only a name/category/event match, not evidence of a played or timed match.
"""
import argparse
import collections
import datetime as dt
import gzip
import json
import pathlib
import re
import unicodedata

ROOT=pathlib.Path(__file__).resolve().parents[1]
EVENT='5851'
FIRST=dt.date(2026,12,1)
LAST=dt.date(2026,12,6)
CATEGORIES={('men','singles'):'MS',('women','singles'):'WS',
            ('men','doubles'):'MD',('women','doubles'):'WD',
            ('mixed','doubles'):'XD'}

def key(value):
    if not isinstance(value,str):return ''
    value=unicodedata.normalize('NFKC',value).casefold()
    return ' '.join(re.findall(r'[^\W_]+',value,flags=re.UNICODE))

def full_label(value):
    # Reject initials and one-word labels; preserve original token order.
    k=key(value)
    return bool(k and len(k.split())>=2 and all(len(w)>1 for w in k.split()))

def member_ids(entry):
    return tuple(m['bwfMemberId'] for m in entry.get('members',[])) or ((entry['bwfMemberId'],) if entry.get('bwfMemberId') else ())

def build(draw,names):
    for doc in (draw,names):
        if doc.get('schema')!=1 or doc.get('bwfTournamentId')!=EVENT or doc.get('publicationEnabled') is not False:
            raise ValueError('Review-only event gate')
    slots={}
    for g in draw['groups']:
        for e in g['entries']:
            ids=member_ids(e)
            if ids:
                slot=(g['sourcePage'],e['slot'])
                if slot in slots:raise ValueError('Duplicate draw slot')
                slots[slot]=(g['category'],g['round'],ids)
    labels=collections.defaultdict(set);by_member=collections.defaultdict(set)
    observed=set()
    for r in names['rows']:
        slot=(r['sourcePage'],r['drawSlot'])
        ident=r['bwfMemberId']
        category,round_,ids=slots[slot]
        if r['category']!=category or r['round']!=round_ or ident not in ids or r.get('crossProviderBindingApproved') is not False:
            raise ValueError('Draw label identity mismatch')
        token=slot+(ident,)
        if token in observed:raise ValueError('Duplicate name observation')
        observed.add(token)
        name=key(r['displayName'])
        if not name:raise ValueError('Empty label')
        # Include abbreviated labels in ambiguity detection, but not candidates.
        labels[name].add(ident)
        if r.get('nameForm')=='as_printed_label' and full_label(r['displayName']):
            by_member[ident].add(name)
    if observed!={(page,slot,ident) for (page,slot),(_,_,ids) in slots.items() for ident in ids}:
        raise ValueError('Missing name observations')
    # No initials expansion and no name that is shared across IDs.
    unique={name:next(iter(ids)) for name,ids in labels.items()
            if len(ids)==1 and name in by_member[next(iter(ids))]}
    pairs=collections.defaultdict(list)
    for g in draw['groups']:
        entries={e['slot']:e for e in g['entries']}
        for p in g['pairings']:
            if p.get('status')!='draw_only':continue
            sides=[tuple(sorted(member_ids(entries[p[k]]))) for k in ('aSlot','bSlot')]
            expected=1 if g['category'].endswith('S') else 2
            if any(len(side)!=expected for side in sides) or len(set(sides[0]+sides[1]))!=2*expected:
                raise ValueError('Invalid drawn pair')
            pairs[(g['category'],tuple(sorted(sides)))].append(
                {'page':g['sourcePage'],'round':g['round'],'slots':[p['aSlot'],p['bSlot']]})
    return unique,pairs,{'distinctDrawMembers':len({i for _,_,ids in slots.values() for i in ids}),
                         'nameObservations':len(observed),'uniqueFullLabels':len(unique),
                         'membersWithUniqueFullLabel':len(set(unique.values())),
                         'ambiguousLabelGroups':sum(len(ids)>1 for ids in labels.values()),
                         'knownDrawPairings':sum(map(len,pairs.values()))}

def category(row):
    return CATEGORIES.get((row.get('gender'),row.get('discipline')))

def event_matches(row):
    # Exact title variants only; no International Challenge or country-only
    # inference. Optional category suffix must agree with explicit metadata.
    title=key(row.get('competition'))
    cat=category(row)
    suffixes={'MS':('men singles','mens singles','ms'),
              'WS':('women singles','womens singles','ws'),
              'MD':('men doubles','mens doubles','md'),
              'WD':('women doubles','womens doubles','wd'),
              'XD':('mixed doubles','xd')}
    roots=('felet vietnam international series','vietnam international series')
    variants={r+y for r in roots for y in ('',' 2026')}
    return title in variants or bool(cat and title in {v+' '+s for v in variants for s in suffixes[cat]})

def side_ids(label,cat,unique):
    if not isinstance(label,str):return None
    parts=re.split(r'\s*[/+]\s*',label) if cat.endswith('D') else [label]
    expected=2 if cat.endswith('D') else 1
    if len(parts)!=expected or any(not full_label(p) for p in parts):return None
    ids=[unique.get(key(p)) for p in parts]
    if None in ids or len(set(ids))!=expected:return None
    return tuple(sorted(ids))

def review(draw,names,archives):
    unique,pairs,counts=build(draw,names)
    counts.update(archiveDates=0,archiveRows=0,eventRows=0,unknownCategory=0,
                  disputedRows=0,unresolvedLabels=0,drawPairNotFound=0,
                  ambiguousDrawPair=0,matchedArchiveRows=0,uniqueReviewPairs=0,
                  ambiguousArchivePairs=0)
    candidates=collections.defaultdict(list)
    title_review=collections.Counter()
    dates=set()
    for archive in archives:
        day=dt.date.fromisoformat(archive['date'])
        if archive.get('sport')!='badminton' or not FIRST<=day<=LAST or day in dates or not isinstance(archive.get('matches'),list):
            raise ValueError('Wrong or duplicate archive')
        dates.add(day);counts['archiveDates']+=1
        for row in archive['matches']:
            counts['archiveRows']+=1
            if not isinstance(row,dict) or row.get('date')!=day.isoformat():continue
            title=key(row.get('competition'))
            if not event_matches(row):
                if re.search(r'\b(?:vietnam|viet nam|felet|hue)\b',title):
                    title_review[title[:200]]+=1
                continue
            counts['eventRows']+=1
            if row.get('sourceConflicts') or any(isinstance(p,dict) and p.get('mappingConflict') for p in row.get('alsoReportedBy',[]) or []):
                counts['disputedRows']+=1;continue
            cat=category(row)
            if cat is None:counts['unknownCategory']+=1;continue
            a,b=(side_ids(row.get(k),cat,unique) for k in ('a','b'))
            if a is None or b is None or set(a)&set(b):
                counts['unresolvedLabels']+=1;continue
            ident=(cat,tuple(sorted((a,b))))
            found=pairs.get(ident,[])
            if not found:counts['drawPairNotFound']+=1;continue
            if len(found)!=1:counts['ambiguousDrawPair']+=1;continue
            counts['matchedArchiveRows']+=1
            candidates[ident].append({'archiveDate':day.isoformat(),'archiveId':row.get('id'),
                'provider':row.get('provider'),'memberIds':[list(a),list(b)],'draw':found[0],
                'status':'review_only','sourceBindingApproved':False})
    result=[]
    for ident,rows in sorted(candidates.items()):
        if len(rows)==1 and isinstance(rows[0]['archiveId'],str) and rows[0]['archiveId']:
            counts['uniqueReviewPairs']+=1;result.append(rows[0])
        else:counts['ambiguousArchivePairs']+=1
    counts['unmatchedEventTitleReview']=[{'normalizedTitle':title,'rows':n} for title,n in sorted(title_review.items(),key=lambda item:(-item[1],item[0]))[:25]]
    return {'kind':'retained_draw_archive_name_review','eventId':EVENT,'publicationEnabled':False,
            'scope':'Exact printed full labels and category within explicit event title/date; no verified cross-provider ID, kickoff or result. Underlying PDF not independently rechecked.',
            'counts':counts,'candidates':result}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=pathlib.Path,default=ROOT)
    p.add_argument('--counts-only',action='store_true')
    a=p.parse_args()
    def read(name):return json.loads((a.root/'data'/name).read_text())
    draw=read('badminton-draw-review-5851.json')
    names=read('badminton-draw-name-review-5851.json')
    archives=[]
    for path in sorted((a.root/'dist/sports-daily/badminton').glob('2026-12-0[1-6].json.gz')):
        with gzip.open(path,'rt',encoding='utf-8') as f:archives.append(json.load(f))
    result=review(draw,names,archives)
    print(json.dumps(result['counts'] if a.counts_only else result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
