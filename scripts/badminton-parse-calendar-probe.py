"""Read-only, one-credit Parse BWF calendar diagnostic; no publication."""
import datetime as dt
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import pathlib

BASE = 'https://api.parse.bot/scraper/9b6754e3-5d0f-436a-91b8-ec4da53973b7/list_tournaments'
MAX_BYTES = 4_000_000

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def inspect(payload, year, *, include_candidates=False):
    if not isinstance(payload, dict) or payload.get('status') != 'success':
        raise ValueError('invalid_envelope')
    data = payload.get('data')
    if not isinstance(data, dict) or type(data.get('year')) is not int or data['year'] != year:
        raise ValueError('invalid_year')
    rows, total = data.get('tournaments'), data.get('total_tournaments')
    if not isinstance(rows, list) or type(total) is not int or total < 0:
        raise ValueError('invalid_board')
    rejected = 0
    candidates = []
    id_counts, code_counts = {}, {}
    for row in rows:
        try:
            if not isinstance(row, dict):
                raise ValueError()
            ident, code = row['tournament_id'], row['tournament_code']
            name = row['tournament_name']
            if type(ident) is not int or ident <= 0 or not isinstance(name, str) or not name.strip():
                raise ValueError()
            if not isinstance(code, str) or not re.fullmatch(r'[0-9a-fA-F-]{36}', code):
                raise ValueError()
            code = str(uuid.UUID(code))
            id_counts[ident] = id_counts.get(ident, 0) + 1
            code_counts[code] = code_counts.get(code, 0) + 1
            dates = []
            for key in ('date_start', 'date_end'):
                value = row.get(key)
                if value in (None, ''):
                    dates.append(None)
                else:
                    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                        raise ValueError()
                    dates.append(dt.date.fromisoformat(value))
            start, end = dates
            if start and start.year != year:
                raise ValueError()
            if end and end.year not in (year, year+1):
                raise ValueError()
            if start and end and end < start:
                raise ValueError()
            candidates.append((ident, code, not start or not end,
                               {'tournamentId':ident,'tournamentCode':code,'name':name.strip(),
                                'startDate':start.isoformat() if start else None,
                                'endDate':end.isoformat() if end else None}))
        except (ValueError, KeyError, TypeError, AttributeError):
            rejected += 1
    # Quarantine every candidate whose identity appeared more than once.
    # An invalid-date observation still conflicts with the same identity.
    unique = [r for r in candidates if id_counts[r[0]] == 1 and code_counts[r[1]] == 1]
    valid = len(unique)
    incomplete = sum(r[2] for r in unique)
    duplicates = len(candidates) - valid
    complete = total == len(rows) and not rejected and not duplicates
    summary = dict(received=len(rows), reportedTotal=total, validRows=valid,
                rejectedRows=rejected, duplicateRows=duplicates,
                rowsWithoutFullDates=incomplete, responseCountConsistent=total == len(rows),
                structurallyComplete=complete, worldwideCoveragePct=None)
    return (summary,[r[3] for r in unique]) if include_candidates else summary

def probe(key, year, opener=None, *, private_sink=None):
    report = dict(year=year, requestsAttempted=0, maximumCredits=1,
                  publicationEnabled=False, automaticRequestsEnabled=False)
    current = dt.datetime.now(dt.timezone.utc).year
    if type(year) is not int or not current-5 <= year <= current+1:
        return dict(report, status='invalid_year')
    if not isinstance(key, str) or not key.strip():
        return dict(report, status='missing_credential')
    request = urllib.request.Request(BASE+'?'+urllib.parse.urlencode({'year':year}),
                                     headers={'X-API-Key':key.strip(), 'Accept':'application/json'})
    report['requestsAttempted'] = 1
    try:
        with (opener or urllib.request.build_opener(NoRedirect()).open)(request, timeout=25) as response:
            report['httpStatus'] = response.status
            if response.status != 200:
                return dict(report, status='http_error')
            raw = response.read(MAX_BYTES+1)
            if len(raw) > MAX_BYTES:
                return dict(report, status='response_too_large')
            payload = json.loads(raw)
    except urllib.error.HTTPError as exc:
        status = {401:'authentication_failed',403:'access_denied',429:'rate_or_quota_limited'}.get(exc.code,'http_error')
        return dict(report, status=status, httpStatus=exc.code)
    except (OSError, ValueError, TypeError):
        return dict(report, status='connection_or_json_failed')
    try:
        summary = inspect(payload, year)
    except (ValueError, TypeError):
        return dict(report, status='response_validation_failed')
    status = 'preview_ok' if summary['structurallyComplete'] and summary['validRows'] else 'preview_partial_or_empty'
    report=dict(report,status=status,calendar=summary)
    if private_sink is not None and summary['validRows']:
        private_sink(payload,year,dt.datetime.now(dt.timezone.utc))
    return report

def self_test():
    year = dt.datetime.now(dt.timezone.utc).year
    row = dict(tournament_id=1,tournament_code='00000000-0000-4000-8000-000000000001',
               tournament_name='Synthetic Open',date_start=f'{year}-01-01',date_end=f'{year}-01-05')
    data = dict(status='success',data=dict(year=year,tournaments=[row],total_tournaments=1))
    class Response(io.BytesIO):
        status=200
    def mock(req, timeout):
        assert req.full_url == BASE+'?year='+str(year) and timeout == 25
        assert req.get_header('X-api-key') == 'synthetic-key'
        return Response(json.dumps(data).encode())
    result=probe('synthetic-key',year,mock)
    assert result['status']=='preview_ok' and result['calendar']['validRows']==1
    assert 'Synthetic Open' not in json.dumps(result) and 'synthetic-key' not in json.dumps(result)
    assert probe('',year,mock)['requestsAttempted']==0
    def blocked(req,timeout):
        raise urllib.error.HTTPError(req.full_url,429,'private message',{},None)
    assert probe('synthetic-key',year,blocked)['status']=='rate_or_quota_limited'
    assert not inspect(dict(data,data=dict(data['data'],total_tournaments=2)),year)['structurallyComplete']
    assert inspect(dict(data,data=dict(data['data'],tournaments=[row,row],total_tournaments=2)),year)['duplicateRows']==2
    assert inspect(dict(data,data=dict(data['data'],tournaments=[dict(row,date_end=None)])),year)['rowsWithoutFullDates']==1
    assert inspect(dict(data,data=dict(data['data'],tournaments=[dict(row,date_start='invalid')])),year)['rejectedRows']==1
    mixed = inspect(dict(data,data=dict(data['data'],tournaments=[row,dict(row,date_end='invalid')],total_tournaments=2)),year)
    assert mixed['validRows']==0 and mixed['duplicateRows']==1 and mixed['rejectedRows']==1
    assert mixed['received']==mixed['validRows']+mixed['duplicateRows']+mixed['rejectedRows']
    assert inspect(dict(data,data=dict(data['data'],tournaments=[dict(row,tournament_id=2),row],total_tournaments=2)),year)['validRows']==0
    received=[]
    result=probe('synthetic-key',year,mock,private_sink=lambda p,y,t:received.append((p,y,t)))
    assert len(received)==1 and received[0][0]==data and received[0][1]==year
    assert 'Synthetic Open' not in json.dumps(result)
    probe('',year,mock,private_sink=lambda *args:received.append(args))
    assert len(received)==1
    print('PASS: bounded calendar probe; no real network or raw data')

def main():
    if sys.argv[1:] == ['--self-test']:
        self_test()
        return 0
    trusted = {'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'pirat038038-BOAT/rallybook',
               'GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'workflow_dispatch'}
    if any(os.environ.get(k) != v for k,v in trusted.items()):
        print('Manual main workflow only')
        return 1
    try:
        year = int(os.environ.get('PARSE_CALENDAR_YEAR',''))
    except ValueError:
        print('Invalid calendar year')
        return 1
    result = probe(os.environ.get('PARSE_API_KEY',''),year)
    result['checkedAt'] = dt.datetime.now(dt.timezone.utc).isoformat()
    safe = json.dumps(result,sort_keys=True)
    print(safe)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as out:
            out.write('### Parse BWF calendar diagnostic\n\n```json\n'+safe+'\n```\n')
    if os.environ.get('PARSE_REPORT_PATH'):
        pathlib.Path(os.environ['PARSE_REPORT_PATH']).write_text(safe+'\n',encoding='utf-8')
    return 0 if result['status']=='preview_ok' else 1

if __name__ == '__main__':
    sys.exit(main())
