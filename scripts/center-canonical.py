"""Normalize release copies only. Identifiers in retained source files stay stable."""
from collections import defaultdict
from copy import deepcopy

LABELS = {
    'Greece':'กรีซ', 'Guam':'กวม', 'Qatar':'กาตาร์',
    'Costa Rica':'คอสตาริกา', 'Kazakhstan':'คาซัคสถาน', 'Kuwait':'คูเวต',
    'Georgia':'จอร์เจีย', 'Jordan':'จอร์แดน', 'China':'จีน',
    'Chile':'ชิลี', 'Saudi Arabia':'ซาอุดีอาระเบีย', 'Syria':'ซีเรีย',
    'Japan':'ญี่ปุ่น', 'Turkey':'ตุรกี', 'Tunisia':'ตูนิเซีย',
    'North Macedonia':'นอร์ทมาซิโดเนีย', 'Norway':'นอร์เวย์', 'Nicaragua':'นิการากัว',
    'New Zealand':'นิวซีแลนด์', 'Brazil':'บราซิล', 'Bosnia and Herzegovina':'บอสเนีย',
    'Bulgaria':'บัลแกเรีย', 'Bahrain':'บาห์เรน', 'Panama':'ปานามา',
    'Paraguay':'ปารากวัย', 'France':'ฝรั่งเศส', 'Fiji':'ฟิจิ',
    'Finland':'ฟินแลนด์', 'Philippines':'ฟิลิปปินส์', 'Mongolia':'มองโกเลีย',
    'Montenegro':'มอนเตเนโกร', 'Malaysia':'มาเลเซีย', 'Uganda':'ยูกันดา',
    'Ukraine':'ยูเครน', 'Rwanda':'รวันดา', 'Russia':'รัสเซีย',
    'Latvia':'ลัตเวีย', 'Lithuania':'ลิทัวเนีย', 'Libya':'ลิเบีย',
    'Switzerland':'สวิตเซอร์แลนด์', 'Sweden':'สวีเดน', 'USA':'สหรัฐอเมริกา',
    'United Kingdom':'สหราชอาณาจักร', 'Singapore':'สิงคโปร์', 'Spain':'สเปน',
    'Slovakia':'สโลวาเกีย', 'Slovenia':'สโลวีเนีย', 'Austria':'ออสเตรีย',
    'Australia':'ออสเตรเลีย', 'Argentina':'อาร์เจนตินา', 'Italy':'อิตาลี',
    'India':'อินเดีย', 'Indonesia':'อินโดนีเซีย', 'Iraq':'อิรัก',
    'Israel':'อิสราเอล', 'Iran':'อิหร่าน', 'Egypt':'อียิปต์',
    'Uruguay':'อุรุกวัย', 'Hungary':'ฮังการี', 'Hong Kong':'ฮ่องกง',
    'South Korea':'เกาหลีใต้', 'Kenya':'เคนยา', 'Czechia':'เช็ก',
    'Serbia':'เซอร์เบีย', 'Senegal':'เซเนกัล', 'Denmark':'เดนมาร์ก',
    'Netherlands':'เนเธอร์แลนด์', 'Belgium':'เบลเยียม', 'Peru':'เปรู',
    'Puerto Rico':'เปอร์โตริโก', 'Mexico':'เม็กซิโก', 'Germany':'เยอรมนี',
    'Lebanon':'เลบานอน', 'Vietnam':'เวียดนาม', 'Venezuela':'เวเนซุเอลา',
    'Ecuador':'เอกวาดอร์', 'Estonia':'เอสโตเนีย', 'Canada':'แคนาดา',
    'Tanzania':'แทนซาเนีย', 'Angola':'แองโกลา', 'South Africa':'แอฟริกาใต้',
    'Algeria':'แอลจีเรีย', 'Croatia':'โครเอเชีย', 'Colombia':'โคลอมเบีย',
    'Kosovo':'โคโซโว', 'Dominican Republic':'โดมินิกัน', 'Portugal':'โปรตุเกส',
    'Poland':'โปแลนด์', 'Mozambique':'โมซัมบิก', 'Morocco':'โมร็อกโก',
    'Romania':'โรมาเนีย', 'Cyprus':'ไซปรัส', 'Taiwan':'ไต้หวัน',
    'Thailand':'ไทย', 'Nigeria':'ไนจีเรีย', 'Iceland':'ไอซ์แลนด์',
    'Ivory Coast':'ไอวอรีโคสต์',
}
LABELS.update({'England':'อังกฤษ','Scotland':'สกอตแลนด์','Wales':'เวลส์','Northern Ireland':'ไอร์แลนด์เหนือ',
    'USA / Canada':'สหรัฐฯ / แคนาดา','Australia / New Zealand':'ออสเตรเลีย / นิวซีแลนด์',
    'Asia':'เอเชีย','Europe':'ยุโรป','Africa':'แอฟริกา','North America':'อเมริกาเหนือ',
    'South America':'อเมริกาใต้','Oceania':'โอเชียเนีย','World':'นานาชาติ',
    'International':'ระหว่างประเทศ','Unknown':'ไม่ระบุประเทศ','United Arab Emirates':'สหรัฐอาหรับเอมิเรตส์'})
LABELS.update({'ASEAN': 'อาเซียน',
 'Albania': 'แอลเบเนีย',
 'Americas': 'ทวีปอเมริกา',
 'Andorra': 'อันดอร์รา',
 'Antigua and Barbuda': 'แอนติกาและบาร์บูดา',
 'Armenia': 'อาร์เมเนีย',
 'Aruba': 'อารูบา',
 'Azerbaijan': 'อาเซอร์ไบจาน',
 'Baltic': 'บอลติก',
 'Bangladesh': 'บังกลาเทศ',
 'Belarus': 'เบลารุส',
 'Belgium / Netherlands': 'เบลเยียม / เนเธอร์แลนด์',
 'Benin': 'เบนิน',
 'Bolivia': 'โบลิเวีย',
 'Botswana': 'บอตสวานา',
 'Burkina Faso': 'บูร์กินาฟาโซ',
 'Cambodia': 'กัมพูชา',
 'Cameroon': 'แคเมอรูน',
 'Cuba': 'คิวบา',
 'DR Congo': 'ดีอาร์ คองโก',
 'El Salvador': 'เอลซัลวาดอร์',
 'Ethiopia': 'เอธิโอเปีย',
 'Faroe Islands': 'หมู่เกาะแฟโร',
 'Ghana': 'กานา',
 'Gibraltar': 'ยิบรอลตาร์',
 'Guatemala': 'กัวเตมาลา',
 'Haiti': 'เฮติ',
 'Honduras': 'ฮอนดูรัส',
 'Ireland': 'ไอร์แลนด์',
 'Jamaica': 'จาเมกา',
 'Kyrgyzstan': 'คีร์กีซสถาน',
 'Laos': 'ลาว',
 'Latvia / Estonia': 'ลัตเวีย / เอสโตเนีย',
 'Liberia': 'ไลบีเรีย',
 'Luxembourg': 'ลักเซมเบิร์ก',
 'Malawi': 'มาลาวี',
 'Maldives': 'มัลดีฟส์',
 'Mali': 'มาลี',
 'Malta': 'มอลตา',
 'Mauritania': 'มอริเตเนีย',
 'Mauritius': 'มอริเชียส',
 'Moldova': 'มอลโดวา',
 'Myanmar': 'เมียนมา',
 'Namibia': 'นามิเบีย',
 'Nepal': 'เนปาล',
 'New Caledonia': 'นิวแคลิโดเนีย',
 'North And Central America': 'อเมริกาเหนือและกลาง',
 'Oman': 'โอมาน',
 'Others': 'อื่น ๆ',
 'Pakistan': 'ปากีสถาน',
 'Pan America': 'แพนอเมริกา',
 'Papua New Guinea': 'ปาปัวนิวกินี',
 'Samoa': 'ซามัว',
 'Seychelles': 'เซเชลส์',
 'Sierra Leone': 'เซียร์ราลีโอน',
 'Solomon Islands': 'หมู่เกาะโซโลมอน',
 'Sri Lanka': 'ศรีลังกา',
 'Sudan': 'ซูดาน',
 'Suriname': 'ซูรินาเม',
 'Tahiti': 'ตาฮิติ',
 'Tajikistan': 'ทาจิกิสถาน',
 'Tonga': 'ตองกา',
 'Trinidad and Tobago': 'ตรินิแดดและโตเบโก',
 'Turkmenistan': 'เติร์กเมนิสถาน',
 'Uzbekistan': 'อุซเบกิสถาน',
 'Vanuatu': 'วานูอาตู',
 'Zambia': 'แซมเบีย',
 'Zimbabwe': 'ซิมบับเว'})
FEDERATIONS = {'CEV','FIVB','AVC','NORCECA','CSV','CAVB','MEVZA','BVA','WEVZA','CAVA'}
LABELS.update({'Bermuda':'เบอร์มิวดา','Burundi':'บุรุนดี','Cape Verde Islands':'กาบูเวร์ดี','Comoros Islands':'คอโมโรส',
    'Congo':'สาธารณรัฐคองโก','Eswatini':'เอสวาตินี','French Guiana':'เฟรนช์เกียนา','Gabon':'กาบอง','Gambia':'แกมเบีย',
    'Guinea':'กินี','Guinea-Bissau':'กินีบิสเซา','Lesotho':'เลโซโท','Liechtenstein':'ลิกเตนสไตน์','Niger':'ไนเจอร์',
    'San Marino':'ซานมารีโน','Sint Maarten':'ซินต์มาร์เติน','South Sudan':'ซูดานใต้','Togo':'โตโก'})
COUNTRIES = {v:k for k,v in LABELS.items()}
COUNTRIES.update({'Republic of Ireland':'Ireland','Irak':'Iraq','Congo DR':'DR Congo','Congo (Kinshasa)':'DR Congo',
                  'Congo (Brazzaville)':'Congo','Hong Kong, China':'Hong Kong'})
COUNTRIES.update({'Asian':'Asia','United States':'USA','United States of America':'USA',
    'United States / Canada':'USA / Canada','Czech':'Czechia','Czech Republic':'Czechia',
    'Bosnia & Herzegovina':'Bosnia and Herzegovina','Türkiye':'Turkey','UAE':'United Arab Emirates',
    "Côte d'Ivoire":'Ivory Coast','Myanmar (Burma)':'Myanmar','South Korea Republic':'South Korea'})

# An existing league master row and a provider competition. Retain the public
# provider code and attach it to the master instead of listing an unused copy.
LINKS = {
    'XBB48A965588':'BB0053',
    'XFB5C8B8D101':'FB0016','XFBB0167A80C':'FB0051','XVB1BCF75426':'VB0133',
    'XBB4204F5F5E':'BB0045','XBB9D735BA7F':'BB0050','XBBC6F7C9CBB':'BB0051',
    'XBB37B2D0BA9':'BB0068','XBB742069023':'BB0069','XBB8B7DC1DE0':'BB0076',
    'XBBC397B5036':'BB0082','XBB195472B02':'BB0091','XBB8ABAED339':'BB0095',
    'XBB131032A6D':'BB0097','XBB3DA7C19E5':'BB0099','XBBA9878E3A2':'BB0102',
    'XBBB155E4B32':'BB0101','XBB5D1BC0117':'BB0103','XBBDFCCFA0B4':'BB0109',
    'XBB5D3733BB3':'BB0118','XBBE48589EF8':'BB0120','XBBDA69DFB3B':'BB0233',
    'XBBE1DCC3BC1':'BB0234','XBB1CB105941':'BB0238'
}
# Each pairing is scoped to two reviewed competition IDs, never a fuzzy
# name match. Team translations are local to those two providers.
FOLDS = {
    'XBB59C9091FA':('XBB48A965588',{
        'Elitzur Kiryat Ata':'Ironi Kiryat Ata','Ironi Nes-Ziona':'Ironi Nes Ziona',
        'Ironi Ramat Gan':'Maccabi Ironi Ramat Gan'}),
    'XBBB5DE595C1':('XBB48A965588',{
        'Elitzur Kiryat Ata':'Ironi Kiryat Ata','Ironi Ness Ziona':'Ironi Nes Ziona',
        'Bnei Herzelia':'Bnei Herzliya','Hapoel Eilat':'Ironi Eilat',
        'Hapoel Tel-Aviv':'Hapoel Tel Aviv','Maccabi Tel-Aviv':'Maccabi Tel Aviv',
        'Maccabi Urban Ramat GAN':'Maccabi Ironi Ramat Gan',
        'Hapoel Jerusalem':'Hapoel Jerusalem'}),
    'XBBFED595496':('XBB0E98AC085',{}),
    'XFB6FB2C852D':('XFBB0167A80C',{}),
    'XVB9AEDB9ACB':('XVB0008',{
        'MKS Kalisz (Women)':'Energa Mks Kalisz (W)',
        'BKS Bielsko-Biala (Women)':'Aluprof Bielsko-Biala (W)',
        'LKS Commercecon Lodz (Women)':'Commercecon Lodz (W)',
        'UNI Opole (Women)':'UNI Opole (W)','Radomka Radom (Women)':'Radomka Radom (W)'}),
    'XFB8B0752E4F':('XFB0A2EA10EF',{
        'AD Cariari Pococí':'AD Cariari Pococi','Asociacion Deportiva y Recreativa Jicaral':'ADR Jicaral',
        'Guadalupe':'Guadalupe FC'}),
}

def normalize(row):
    c = COUNTRIES.get(row['country'],row['country'])
    region = row.get('continent')
    if region and region!='Unknown':
        if c in FEDERATIONS:
            row['federation'] = c
            c = region
        elif c in {'Multi-country','International','Regional'}:
            c = region
    if row.get('code') in {'XFB9895186EE','XFBCE854850B'}:
        c = 'Africa'
        row['continent']='Africa'
        row['kind']='Tournament'
    row['country'] = c

def equivalent(a,b):
    return (a['utc'],a['home'],a['away'])==(b['utc'],b['home'],b['away'])

def season_meta(rows,label):
    return dict(label=label,first=rows[0]['date'],last=rows[-1]['date'],total=len(rows),
                played=sum(r['ft'] is not None for r in rows),
                teams=sorted({r[k] for r in rows for k in ('home','away')}),partial=True,
                provider=' / '.join(sorted({r['provider'] for r in rows})))

def fold(new,old,code,teams):
    """Plan an entire alias transaction in memory. On ambiguity, retain both."""
    src,dest = new['leagues'][old],deepcopy(new['leagues'][code])
    docs = {y:deepcopy(new['seasons'][code+'/'+y]) for y in dest['seasons']}
    remap,ids,alternates = {},{},defaultdict(list)
    if any(src[k]!=dest[k] for k in ('country','sport','gender','kind')): return
    for y in src['seasons']:
        for source in new['seasons'][old+'/'+y]['rows']:
            m = deepcopy(source)
            year = y
            if code=='XVB0008':
                first = int(m['date'][:4])-int(m['date'][5:7]<'07')
                year = f'{first%100:02d}{(first+1)%100:02d}'
            if y in remap and remap[y]!=year: return
            remap[y] = year
            if year not in docs:
                if teams or code=='XVB0008': return
                docs[year] = dict(new['seasons'][old+'/'+y],code=code,rows=[])
            rows = docs[year]['rows']
            for side in ('home','away'):
                m[side] = teams.get(m[side],m[side])
                if teams and m[side] not in dest['seasons'][year]['teams'] and m[side] not in teams.values(): return
            m.update(code=code,season=year,id=code+'/'+year+'/'+m['id'].split('/')[-1])
            if old=='XFB8B0752E4F':
                m.update(knockout=True,stage='Apertura · Play-off')
            hits=[x for x in rows if x['date']==m['date'] and {x['home'],x['away']}=={m['home'],m['away']}]
            if hits:
                target=hits[0]
                if len(hits)!=1 or not equivalent(target,m) or target['ft']!=m['ft']: return
                for k in ('periods','ht','rank','rankSource','knockout','stage','neutral'):
                    if k in m:
                        if k in target and target[k]!=m[k]: return
                        target[k]=m[k]
                ids[source['id']]=target['id']
                alternates[target['id']].append(m['nativeId'])
            else:
                rows.append(m)
                ids[source['id']]=m['id']
    for y,doc in docs.items():
        doc['rows'].sort(key=lambda r:(r['utc'],r['id']))
        dest['seasons'][y]=season_meta(doc['rows'],doc['label'])
    return dest,docs,remap,ids,alternates

def canonicalize(cat,new,prices,stats):
    cat.update(countryAliases=COUNTRIES,countryLabels=LABELS,leagueAliases={},matchAliases={})
    stats.update(linkedRegistry=0,mergedLeagues=0,mergedMatches=0)
    registry={r['id']:r for r in cat['registry']}
    for r in list(registry.values())+new['registry']:
        normalize(r)
        if r['code']:
            league=(new['leagues'] if r['code'] in new['leagues'] else cat['leagues'])[r['code']]
            league.update({k:r[k] for k in ('country','continent','kind') if k in r})
            if 'federation' in r:
                league['federation']=r['federation']
    for old,(code,teams) in FOLDS.items():
        if not {old,code}<=new['leagues'].keys(): continue
        result=fold(new,old,code,teams)
        if not result: continue
        dest,docs,seasons,ids,alternates=result
        cat['leagueAliases'][old]=dict(code=code,seasons=seasons,teams=teams)
        cat['matchAliases'].update(ids)
        new['leagues'][code]=dest
        for y in new['leagues'].pop(old)['seasons']:
            del new['seasons'][old+'/'+y]
        for y,doc in docs.items():
            new['seasons'][code+'/'+y]=doc
            for m in doc['rows']:
                for native in alternates.get(m['id'],[]):
                    src=prices['rows'].get(native)
                    if not src or src.get('date')!=m['date']: continue
                    target=prices['rows'].setdefault(m['nativeId'],dict(date=m['date'],quotes=[]))
                    if target.get('date')==m['date']:
                        target.setdefault('quotes',[]).extend(src.get('quotes') or [])
        stats['mergedLeagues']+=1
        stats['mergedMatches']+=sum(map(len,alternates.values()))
    new['registry']=[r for r in new['registry'] if r['code'] in new['leagues']]
    for row in new['registry']:
        code=row['code']
        target=registry.get(LINKS.get(code))
        if not target or target.get('code') or row['id']!=code: continue
        if any(target[k]!=row[k] for k in ('sport','country','kind')): continue
        if row['gender'] not in ('Unknown',target['gender']): continue
        if any(r['id']==target['id'] for r in new['registry']): continue
        alias=row['name']
        row.update(target,code=code)
        league=new['leagues'][code]
        league.update({k:v for k,v in row.items() if k!='code'})
        league['sourceName']=alias
        stats['linkedRegistry']+=1
