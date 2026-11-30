"""Import authorized transfer/profile exports. No network calls, no name-based joins.

Input schema: publicationApproved=true, checkedAt ISO timestamp, mappings:
[{apiFootballId,playerKey}], transferResponse (API-Football /transfers payload),
profiles: [{playerKey,provider,source,checkedAt,currentClub:{id,name,asOf},
marketValues:[{date,amount,currency}]}]. Explicit verified mappings are required.
"""
import argparse,json,pathlib,re,datetime,urllib.parse,decimal
ROOT=pathlib.Path(__file__).resolve().parents[1]
KEY=re.compile(r'ESPN\|football\|(men|women)\|\|[1-9][0-9]*')
def ident(v):
    s=str(v)
    return s if re.fullmatch(r'[1-9][0-9]*',s) else None
def date(v):
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):return None
    try:return datetime.date.fromisoformat(v).isoformat()
    except ValueError:return None
def stamp(v):
    if not isinstance(v,str):return None
    try:
        d=datetime.datetime.fromisoformat(v.replace('Z','+00:00'))
        return d.isoformat() if d.tzinfo else None
    except ValueError:return None
def source(v):
    if not isinstance(v,str):return None
    try:
        u=urllib.parse.urlsplit(v)
        return v if u.scheme=='https' and u.hostname and not u.username and not u.password else None
    except ValueError:return None
def club(v):
    if not isinstance(v,dict):return None
    i=ident(v.get('id'));n=v.get('name')
    return {'id':i,'name':n.strip()} if i and isinstance(n,str) and n.strip() else None
def fee(v):
    raw=v.strip() if isinstance(v,str) else ''
    if raw.casefold()=='free':return {'kind':'free','amount':0,'currency':None,'raw':raw}
    m=re.fullmatch(r'([€£$])\s*(\d+(?:\.\d+)?)\s*([kKmMbB])?',raw)
    if m:
        amount=decimal.Decimal(m[2])*{'':1,'K':1000,'M':1000000,'B':1000000000}[(m[3] or '').upper()]
        if amount==int(amount) and 0<amount<=9007199254740991:
            # Dollar symbol alone does not identify the currency.
            return {'kind':'fee','amount':int(amount),'currency':{'€':'EUR','£':'GBP','$':None}[m[1]],'raw':raw}
    return {'kind':'loan' if raw.casefold()=='loan' else 'unknown','amount':None,'currency':None,'raw':raw or None}
def build(doc):
    if doc.get('publicationApproved') is not True:raise ValueError('Publication approval required')
    checked=stamp(doc.get('checkedAt'))
    if not checked:raise ValueError('Invalid source timestamp')
    mapping={};reverse={}
    for m in doc.get('mappings',[]):
        i=ident(m.get('apiFootballId'));k=m.get('playerKey')
        if not i or not isinstance(k,str) or not KEY.fullmatch(k):raise ValueError('Invalid verified player mapping')
        if i in mapping and mapping[i]!=k or k in reverse and reverse[k]!=i:raise ValueError('Ambiguous player mapping')
        mapping[i]=k;reverse[k]=i
    players={}
    def rec(k):return players.setdefault(k,{'transfers':[],'marketValues':[],'currentClub':None})
    response=doc.get('transferResponse')
    if response is not None:
        if not isinstance(response,dict) or response.get('errors') or not isinstance(response.get('response'),list):raise ValueError('Transfer response failed or invalid')
        for row in response['response']:
            k=mapping.get(ident((row.get('player') or {}).get('id')))
            if not k:continue
            target=rec(k)
            for tr in row.get('transfers',[]):
                day=date(tr.get('date'));teams=tr.get('teams') or {};out=club(teams.get('out'));inc=club(teams.get('in'))
                if not day or not out or not inc or out['id']==inc['id']:continue
                item={'date':day,'from':out,'to':inc,'fee':fee(tr.get('type')),'provider':'API-Football','source':'https://www.api-football.com/documentation-v3','checkedAt':checked}
                if item not in target['transfers']:target['transfers'].append(item)
    for row in doc.get('profiles',[]):
        k=row.get('playerKey');provider=row.get('provider');url=source(row.get('source'));at=stamp(row.get('checkedAt'))
        if not isinstance(k,str) or not KEY.fullmatch(k) or not isinstance(provider,str) or not provider.strip() or not url or not at:raise ValueError('Invalid explicit profile provenance')
        target=rec(k);raw=row.get('currentClub')
        if raw is not None:
            c=club(raw);day=date(raw.get('asOf')) if isinstance(raw,dict) else None
            if not c or not day:raise ValueError('Invalid current club observation')
            c.update(asOf=day,provider=provider,source=url,checkedAt=at)
            if target['currentClub'] and target['currentClub']!=c:raise ValueError('Conflicting current club observations')
            target['currentClub']=c
        for v in row.get('marketValues',[]):
            day=date(v.get('date'));amount=v.get('amount');currency=v.get('currency')
            if not day or type(amount) is not int or not 0<=amount<=9007199254740991 or not isinstance(currency,str) or not re.fullmatch(r'[A-Z]{3}',currency):raise ValueError('Invalid dated market valuation')
            item={'date':day,'amount':amount,'currency':currency,'provider':provider,'source':url,'checkedAt':at}
            if item not in target['marketValues']:target['marketValues'].append(item)
    for p in players.values():
        p['transfers'].sort(key=lambda x:(x['date'],x['from']['id'],x['to']['id']),reverse=True)
        p['marketValues'].sort(key=lambda x:x['date'],reverse=True)
    return {'schema':1,'checkedAt':checked,'players':players}
def preserve_history(prior,new):
    # A complete replacement must retain the evidence of existing transactions
    # and dated valuations. Source check timestamps may be refreshed.
    for key,old in prior.get('players',{}).items():
        updated=new['players'].get(key)
        if not updated:raise ValueError('Export would remove a prior player record')
        def signature(item):
            return json.dumps({k:v for k,v in item.items() if k!='checkedAt'},sort_keys=True,ensure_ascii=False)
        for field in ('transfers','marketValues'):
            if not {signature(x) for x in old.get(field,[])}<={signature(x) for x in updated.get(field,[])}:
                raise ValueError('Export would remove prior '+field+' evidence')
        previous=old.get('currentClub');current=updated.get('currentClub')
        if previous and (not current or current['asOf']<previous['asOf']):
            raise ValueError('Export would remove or regress current club observation')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('input',type=pathlib.Path);ap.add_argument('--output',type=pathlib.Path,default=ROOT/'dist/football-player-market.json')
    args=ap.parse_args();out=build(json.loads(args.input.read_text(encoding='utf-8')))
    # Refuse replacing a good public cache with an empty/partial accidental export.
    if not out['players']:raise ValueError('No mapped player data; existing output retained')
    if args.output.exists():
        prior=json.loads(args.output.read_text(encoding='utf-8'))
        preserve_history(prior,out)
    tmp=args.output.with_suffix('.tmp');tmp.write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')),encoding='utf-8');tmp.replace(args.output)
    print('Imported players:',len(out['players']))
if __name__=='__main__':main()
