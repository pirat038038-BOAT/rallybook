"""Check official FIVB VIS match field availability without publishing fixtures.

No network unless both explicit approval and an application identifier are set.
Local venue dates are not Bangkok dates; this probe deliberately never imports them.
"""
import collections
import datetime as dt
import json
import os
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

ENDPOINT = 'https://www.fivb.org/Vis2009/XmlRequest.asmx'
FIELDS = ('No NoTournament TournamentName TournamentTitle LocalDate LocalTime '
          'NoTeamA NoTeamB TeamAName TeamBName TeamAFederationCode TeamBFederationCode '
          'Status ResultType RoundName Court TournamentCode LastChangeDT MatchPointsA MatchPointsB PointsTeamASet1 PointsTeamBSet1 '
          'PointsTeamASet2 PointsTeamBSet2 PointsTeamASet3 PointsTeamBSet3').split()

def request_xml(first, last):
    if not isinstance(first, dt.date) or not isinstance(last, dt.date) or not 0 <= (last-first).days <= 4:
        raise ValueError('invalid bounded date window')
    root = ET.Element('Request', Type='GetBeachMatchList', Fields=' '.join(FIELDS))
    ET.SubElement(root, 'Filter', FirstDate=first.isoformat(), LastDate=last.isoformat())
    return ET.tostring(root, encoding='unicode')

def summarize(raw, first, last):
    if len(raw)>4000000 or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('unexpected response')
    root=ET.fromstring(raw)
    if root.tag!='BeachMatches' or any(x.tag!='BeachMatch' for x in root):
        raise ValueError('unexpected response schema')
    counts=dict.fromkeys(FIELDS,0)
    valid=0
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
            if min(mid,tid,ta,tb)<=0 or ta==tb or not first<=day<=last or ids[mid]!=1:
                continue
        except (KeyError,ValueError):
            continue
        valid+=1
        for k in counts:
            counts[k]+=bool(a.get(k,'').strip())
    return {'rows':len(root),'validIdentities':valid,'rejected':len(root)-valid,
            'fieldsPresent':counts,'fieldsMissing':{k:valid-v for k,v in counts.items()},
            'fieldCoveragePct':{k:round(100*v/valid,2) if valid else None for k,v in counts.items()},'dateBasis':'venue-local','publicationReady':False}

def main():
    if os.environ.get('FIVB_VIS_PROBE_APPROVED')!='true' or not os.environ.get('FIVB_VIS_APP_ID'):
        print(json.dumps({'status':'disabled','reason':'approval or application identifier missing'}))
        return
    today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date()
    first,last=today-dt.timedelta(days=2),today+dt.timedelta(days=2)
    body=urllib.parse.urlencode({'Request':request_xml(first,last)}).encode()
    req=urllib.request.Request(ENDPOINT,data=body,headers={'X-FIVB-App-ID':os.environ['FIVB_VIS_APP_ID'],'Accept':'application/xml','User-Agent':'Rallybook/1.0'})
    # No redirects: never forward the application identifier to a different URL.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):
            return None
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=8) as response:
            if response.status==204:
                print(json.dumps({'status':'no_content','publicationReady':False}))
                return
            raw=response.read(4000001)
        print(json.dumps({'status':'observed',**summarize(raw,first,last)}))
    except Exception as exc:
        # Never print request headers, response bodies or identifiers.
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
    print('PASS FIVB beach probe offline fixtures')

if __name__=='__main__':
    import sys
    if '--self-test' in sys.argv:
        self_test()
    else:
        main()
