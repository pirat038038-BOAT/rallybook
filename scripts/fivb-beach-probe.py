"""Check official FIVB VIS match field availability without publishing fixtures.

No network unless both explicit approval and an application identifier are set.
Local venue dates are not Bangkok dates; this probe deliberately never imports them.
"""
import collections
import datetime as dt
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

ENDPOINT = 'https://www.fivb.org/Vis2009/XmlRequest.asmx'
FIELDS = ('No NoTournament TournamentName TournamentTitle LocalDate LocalTime '
          'NoTeamA NoTeamB TeamAName TeamBName TeamAFederationCode TeamBFederationCode '
          'Status ResultType Format DeletedDT RoundName Court TournamentCode LastChangeDT MatchPointsA MatchPointsB PointsTeamASet1 PointsTeamBSet1 '
          'PointsTeamASet2 PointsTeamBSet2 PointsTeamASet3 PointsTeamBSet3 '
          'PointsTeamASet4 PointsTeamBSet4 PointsTeamASet5 PointsTeamBSet5').split()

def request_xml(first, last):
    if not isinstance(first, dt.date) or not isinstance(last, dt.date) or not 0 <= (last-first).days <= 4:
        raise ValueError('invalid bounded date window')
    root = ET.Element('Request', Type='GetBeachMatchList', Fields=' '.join(FIELDS))
    ET.SubElement(root, 'Filter', FirstDate=first.isoformat(), LastDate=last.isoformat())
    return ET.tostring(root, encoding='unicode')

# Status 13-15 = official/corrected/closed; ResultType 0 = normal.
# Reference: FIVB VIS Model BeachMatchStatus and BeachMatchResultType.
# Documented format codes, not inferred from possibly incomplete score totals.
# Format 1 uses a fixed 12-point target in sets 1/2; those sets are not
# subjected to a win-by-two validation here.
FORMATS={'1':(2,(12,12,12)), '2':(2,(21,21,21)),
         '3':(2,(25,25,15)), '4':(2,(21,21,15)), '5':(1,(15,)),
         '6':(3,(11,11,11,11,11)), '14':(3,(15,15,15,15,7)),
         '72':(2,(15,15,15)), '75':(2,(11,11,11))}

def final_score_gaps(rows):
    final=missing=eligible_sets=missing_sets=unresolved_format=conflicts=0
    for a in rows:
        if a.get('DeletedDT') or a.get('Status') not in ('13','14','15') or a.get('ResultType')!='0':
            continue
        final+=1
        spec=FORMATS.get(a.get('Format'))
        if not spec:
            unresolved_format+=1
            continue
        need,targets=spec
        try:
            x,y=(int(a[k]) for k in ('MatchPointsA','MatchPointsB'))
            if min(x,y)<0 or x==y or max(x,y)!=need:
                raise ValueError('invalid final totals')
        except (KeyError,ValueError,TypeError):
            missing+=1
            continue
        won=[0,0];complete=True;sequence_conflict=False
        for i in range(1,x+y+1):
            eligible_sets+=1
            try:
                scores=[int(a[k+str(i)]) for k in ('PointsTeamASet','PointsTeamBSet')]
                high,low=max(scores),min(scores)
                if low<0 or high==low:
                    raise ValueError('invalid set')
                if a['Format']=='1' and i<=2:
                    if high!=12:raise ValueError('invalid fixed-point set')
                elif high<targets[i-1] or high-low<2 or (high>targets[i-1] and high-low!=2):
                    raise ValueError('invalid set target')
                if max(won)==need:sequence_conflict=True
                won[0 if scores[0]>scores[1] else 1]+=1
            except (KeyError,ValueError,TypeError):
                missing_sets+=1
                complete=False
        if complete and (won!=[x,y] or sequence_conflict):conflicts+=1
    return {'officialNormalMatches':final,'missingOrInvalidFinalTotals':missing,
            'eligiblePlayedSets':eligible_sets,'missingOrInvalidPlayedSets':missing_sets,
            'otherFormatsNotAssessed':unresolved_format,'setTotalConflicts':conflicts}

def summarize(raw, first, last, tournament_ids=None):
    if len(raw)>4000000 or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('unexpected response')
    root=ET.fromstring(raw)
    if root.tag!='BeachMatches' or any(x.tag!='BeachMatch' for x in root):
        raise ValueError('unexpected response schema')
    counts=dict.fromkeys(FIELDS,0)
    valid=0
    accepted=[]
    # A duplicate provider ID is ambiguous even when one copy looks valid.
    ids=collections.Counter()
    for node in root:
        try:
            ids[int(node.get('No',''))]+=1
        except ValueError:
            pass
    for node in root:
        a=node.attrib
        try:
            day=dt.date.fromisoformat(a['LocalDate'])
            mid,tid,ta,tb=(int(a[k]) for k in ('No','NoTournament','NoTeamA','NoTeamB'))
            if a.get('DeletedDT') or min(mid,tid,ta,tb)<=0 or ta==tb or not first<=day<=last or ids[mid]!=1:
                continue
        except (KeyError,ValueError):
            continue
        valid+=1
        accepted.append(a)
        if tournament_ids is not None:tournament_ids[tid]+=1
        for k in counts:
            counts[k]+=bool(a.get(k,'').strip())
    return {'rows':len(root),'validIdentities':valid,'rejected':len(root)-valid,
            'fieldsPresent':counts,'fieldsMissing':{k:valid-v for k,v in counts.items()},
            'fieldCoveragePct':{k:round(100*v/valid,2) if valid else None for k,v in counts.items()},
            'rawPresenceOnly':True,'resultGaps':final_score_gaps(accepted),'dateBasis':'venue-local','publicationReady':False}

# Official GetBeachTournament documentation:
# https://www.fivb.org/VisSDK/VisWebService/GetBeachTournament.html
TOURNAMENT_FIELDS=('No','CountryCode','Gender','Name','Title','Code','Type','DeletedDT')
def tournament_request(tid):
    if type(tid) is not int or not 0<tid<=2147483647:
        raise ValueError('invalid tournament ID')
    return ET.tostring(ET.Element('Request',Type='GetBeachTournament',No=str(tid),
        Fields=' '.join(TOURNAMENT_FIELDS)),encoding='unicode')

def tournament_metadata(raw,tid):
    if len(raw)>4000000 or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('unexpected tournament response')
    node=ET.fromstring(raw)
    if node.tag!='BeachTournament' or node.get('No')!=str(tid) or node.get('DeletedDT'):
        raise ValueError('unverified tournament identity')
    country=node.get('CountryCode','').strip()
    gender={'0':'men','1':'women','3':'mixed'}.get(node.get('Gender'))
    # Gender 2 indicates an event for men and women, not a mixed-team match.
    return {'country':country if re.fullmatch('[A-Z]{2}',country) else None,
            'gender':gender,'competition':node.get('Title','').strip() or node.get('Name','').strip() or None}

def metadata_coverage(ids,metadata):
    total=sum(ids.values())
    fields=('country','gender','competition')
    present={k:sum(n for tid,n in ids.items() if metadata.get(tid,{}).get(k)) for k in fields}
    return {'eligibleMatches':total,'tournamentsObserved':len(ids),
            'tournamentsVerified':len(metadata),
            'fieldsPresent':present,'fieldsMissing':{k:total-v for k,v in present.items()},
            'fieldCoveragePct':{k:round(100*v/total,2) if total else None for k,v in present.items()}}

def fetch_xml(xml,app_id):
    body=urllib.parse.urlencode({'Request':xml}).encode()
    req=urllib.request.Request(ENDPOINT,data=body,headers={'X-FIVB-App-ID':app_id,'Accept':'application/xml','User-Agent':'Rallybook/1.0'})
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):
            return None
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=8) as response:
        return None if response.status==204 else response.read(4000001)

def main():
    app_id=os.environ.get('FIVB_VIS_APP_ID')
    if os.environ.get('FIVB_VIS_PROBE_APPROVED')!='true' or not app_id:
        print(json.dumps({'status':'disabled','reason':'approval or application identifier missing'}))
        return
    today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date()
    first,last=today-dt.timedelta(days=2),today+dt.timedelta(days=2)
    try:
        raw=fetch_xml(request_xml(first,last),app_id)
        if raw is None:
            print(json.dumps({'status':'no_content','publicationReady':False}))
            return
        ids=collections.Counter()
        report=summarize(raw,first,last,ids)
        # At most two additional requests, only when separately approved.
        # Stop on any error, including rate limits; do not retry.
        metadata={};attempted=0;error=None
        enabled=os.environ.get('FIVB_VIS_TOURNAMENT_PROBE_APPROVED')=='true'
        if enabled:
            for tid,_ in ids.most_common(2):
                attempted+=1
                try:
                    data=fetch_xml(tournament_request(tid),app_id)
                    if data is None:continue
                    metadata[tid]=tournament_metadata(data,tid)
                except Exception as exc:
                    error=type(exc).__name__
                    break
        report['tournamentMetadata']={**metadata_coverage(ids,metadata),
            'enabled':enabled,'attempted':attempted,'requestLimit':2,'error':error}
        print(json.dumps({'status':'observed',**report}))
    except Exception as exc:
        print(json.dumps({'status':'failed','error':type(exc).__name__}))

def self_test():
    day=dt.date(2026,11,30)
    assert ET.fromstring(request_xml(day,day)).find('Filter').get('FirstDate')==day.isoformat()
    row='<BeachMatch No="1" NoTournament="2" NoTeamA="3" NoTeamB="4" LocalDate="2026-11-30" TeamAName="A"/>'
    duplicates=summarize(('<BeachMatches>'+row+row+'</BeachMatches>').encode(),day,day)
    assert duplicates['validIdentities']==0 and duplicates['rejected']==2
    assert duplicates['fieldCoveragePct']['TeamAName'] is None
    result=summarize(('<BeachMatches>'+row+'</BeachMatches>').encode(),day,day)
    assert result['validIdentities']==1 and result['rejected']==0
    assert result['fieldsPresent']['TeamAName']==1 and result['fieldsPresent']['TeamBName']==0
    assert result['fieldsMissing']['TeamBName']==1 and result['fieldCoveragePct']['TeamBName']==0
    assert result['fieldCoveragePct']['TeamAName']==100
    assert not result['publicationReady']
    for bad in (b'<Error/>',b'<!DOCTYPE x><BeachMatches/>'):
        try:
            summarize(bad,day,day)
        except ValueError:
            pass
        else:
            raise AssertionError('rejected invalid response expected')
    assert summarize(b'<BeachMatches/>',day,day)['validIdentities']==0
    finished={'Status':'13','ResultType':'0','Format':'4','MatchPointsA':'2','MatchPointsB':'0',
              'PointsTeamASet1':'21','PointsTeamBSet1':'18','PointsTeamASet2':'21','PointsTeamBSet2':'15'}
    assert final_score_gaps([finished])=={'officialNormalMatches':1,'missingOrInvalidFinalTotals':0,
        'eligiblePlayedSets':2,'missingOrInvalidPlayedSets':0,'otherFormatsNotAssessed':0,'setTotalConflicts':0}
    assert final_score_gaps([{**finished,'Status':'1'}])['officialNormalMatches']==0
    assert final_score_gaps([{**finished,'ResultType':'1'}])['officialNormalMatches']==0
    assert final_score_gaps([{**finished,'MatchPointsB':'1'}])['missingOrInvalidPlayedSets']==1
    assert final_score_gaps([{**finished,'MatchPointsA':''}])['missingOrInvalidFinalTotals']==1
    assert final_score_gaps([{**finished,'Format':'unknown'}])['otherFormatsNotAssessed']==1
    assert final_score_gaps([{**finished,'MatchPointsA':'3'}])['missingOrInvalidFinalTotals']==1
    assert final_score_gaps([{**finished,'DeletedDT':'2026-11-30'}])['officialNormalMatches']==0
    assert final_score_gaps([{**finished,'PointsTeamBSet2':'23'}])['setTotalConflicts']==1
    assert final_score_gaps([{**finished,'PointsTeamASet2':'19'}])['missingOrInvalidPlayedSets']==1
    five={'Status':'15','ResultType':'0','Format':'6','MatchPointsA':'3','MatchPointsB':'2'}
    for i,(x,y) in enumerate(((11,5),(5,11),(11,5),(5,11),(11,5)),1):
        five.update({'PointsTeamASet'+str(i):str(x),'PointsTeamBSet'+str(i):str(y)})
    assert final_score_gaps([five])['eligiblePlayedSets']==5
    assert final_score_gaps([five])['missingOrInvalidPlayedSets']==0
    assert final_score_gaps([five])['setTotalConflicts']==0
    assert final_score_gaps([{**five,'PointsTeamASet5':''}])['missingOrInvalidPlayedSets']==1
    ids=collections.Counter()
    summarize(('<BeachMatches>'+row+'</BeachMatches>').encode(),day,day,ids)
    assert ids=={2:1}
    assert ET.fromstring(tournament_request(2)).get('No')=='2'
    t=b'<BeachTournament No="2" CountryCode="TH" Gender="1" Title="Open"/>'
    md=tournament_metadata(t,2)
    assert md=={'country':'TH','gender':'women','competition':'Open'}
    assert metadata_coverage(ids,{2:md})['fieldsMissing']=={'country':0,'gender':0,'competition':0}
    assert metadata_coverage(ids,{})['fieldsMissing']['country']==1
    assert tournament_metadata(t.replace(b'Gender="1"',b'Gender="2"'),2)['gender'] is None
    for bad in (t.replace(b'No="2"',b'No="3"'),t.replace(b'/>',b' DeletedDT="2026-11-30"/>')):
        try:
            tournament_metadata(bad,2)
        except ValueError:
            pass
        else:
            raise AssertionError('invalid tournament identity accepted')
    print('PASS FIVB beach probe offline fixtures')

if __name__=='__main__':
    import sys
    if '--self-test' in sys.argv:
        self_test()
    else:
        main()
