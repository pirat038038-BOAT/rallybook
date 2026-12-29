"""Refresh club-bound stadium evidence. Links to Commons descriptions only.

Manual collector. Provide --cache DIR to reuse the existing Wikipedia response
cache (SHA-1 of article URL, plain or .gz). Use --network for missing articles
and a bounded Wikidata P18 lookup. No stadium or club names are joined by text.
"""
import argparse
from collections import Counter
import gzip
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
from urllib.parse import quote, unquote, urlsplit, urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/football-profiles'
WIKI = re.compile(r'https://en\.wikipedia\.org/wiki/(?!20\d\d|File:|Category:)[^#?\s/]+$')
ITEM = re.compile(r'https://www\.wikidata\.org/wiki/(Q[1-9]\d+)$')
LIMIT = 6_000_000


def file_page(raw):
    name = unquote(raw, errors='replace').replace(' ', '_')
    if not re.fullmatch(r'[^/\\#?:<>\[\]|\x00-\x1f\ufffd]{1,240}\.(?:jpe?g|webp|png)', name, re.I):
        return
    if re.search(r'\b(?:logo|map|locator|flag|badge|seal|crest|wordmark|emblem|diagram|icon)\b',
                 name.replace('_', ' '), re.I):
        return
    return 'https://commons.wikimedia.org/wiki/File:' + quote(name, safe='-()._')


def commons_image(src):
    # Local non-free Wikipedia images and logos must not become venue photos.
    match = re.fullmatch(r'(?:https:)?//(?:thumb|upload)\.wikimedia\.org/wikipedia/commons/'
                         r'(?:thumb/)?[a-f\d]/[a-f\d]{2}/([^/?#]+)(?:/[^?#]+)?(?:\?.*)?', src, re.I)
    if match:
        return file_page(match[1])


class EndInfobox(Exception):
    pass


class Infobox(HTMLParser):
    """Restrict the extraction to the top-level, venue-specific information box."""
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.photos = []
        self.surface = []
        self.label = ''
        self.kind = ''
        self.text = []
        self.evidence = set()
        self.skip = 0

    def handle_starttag(self, name, attrs):
        attr = dict(attrs)
        classes = (attr.get('class') or '').split()
        if name == 'table':
            if self.depth or 'infobox' in classes:
                self.depth += 1
            return
        if self.depth != 1:
            return
        if name in ('sup', 'style', 'script'):
            self.skip += 1
        if name == 'tr':
            self.label = ''
        if name in ('td', 'th'):
            self.kind = 'image' if 'infobox-image' in classes else name
            self.text = []
        elif name == 'br':
            self.text.append(' / ')
        elif name == 'img' and self.kind == 'image' and not self.skip:
            width = attr.get('width') or ''
            if width.isdigit() and int(width) < 120:
                return
            photo = commons_image(attr.get('src') or '')
            if photo:
                self.photos.append(photo)

    def handle_data(self, text):
        if self.depth == 1 and self.kind and not self.skip:
            self.text.append(text)

    def handle_endtag(self, name):
        if not self.depth:
            return
        if name == 'table':
            self.depth -= 1
            if not self.depth:
                raise EndInfobox
            return
        if self.depth != 1:
            return
        if name in ('sup', 'style', 'script'):
            self.skip = max(0,self.skip-1)
        if name in ('th','td'):
            text = ' '.join(''.join(self.text).split())
            if self.kind == 'th':
                self.label = text.lower().rstrip(':')
                self.evidence.add(self.label)
            elif self.kind == 'td' and self.label in ('surface','playing surface'):
                if (re.search('[a-zA-Z]',text) and len(text) <= 115 and
                        not re.search(r'unknown|tbc|tbd|n/a|^not |[<>]|(?:19|20)\d\d', text, re.I)):
                    self.surface.append(text)
            self.kind = ''


def parse(raw):
    infobox = Infobox()
    try:
        infobox.feed(raw.decode('utf-8','replace'))
    except EndInfobox:
        pass
    fields = {}
    if not infobox.evidence.intersection({'capacity','pitch size','field size','record attendance','surface'}):
        return fields
    if infobox.photos:
        fields['photo'] = infobox.photos[0]
    if len(infobox.surface) == 1:
        fields['surface'] = infobox.surface[0]
    return fields


def cached(folder, url):
    if not folder:
        return
    key = folder / hashlib.sha1(url.encode()).hexdigest()
    for path in (key, key.with_suffix('.gz')):
        if path.is_file():
            with (gzip.open(path) if path.suffix else path.open('rb')) as f:
                raw = f.read(LIMIT+1)
                if 0 < len(raw) <= LIMIT:
                    return raw


class Client:
    def __init__(self, budget):
        self.remaining = budget
        self.requests = 0

    def get(self, url):
        if self.remaining <= 0:
            return
        if self.requests:
            time.sleep(1.15)
        self.remaining -= 1
        self.requests += 1
        try:
            req = Request(url, headers={'User-Agent':'Rallybook stadium research/1.0 (https://rallybook-sports.pirat038038.workers.dev/)'})
            with urlopen(req, timeout=15) as stream:
                if urlsplit(stream.url).netloc != urlsplit(url).netloc:
                    return
                raw = stream.read(LIMIT+1)
                if 0 < len(raw) <= LIMIT:
                    return raw
        except HTTPError as error:
            if error.code in (401,403,429,503):
                self.remaining = 0
            print('Skipped', urlsplit(url).hostname, error.code)
        except OSError:
            print('Unavailable', urlsplit(url).hostname)


def wikidata(items, client):
    # Attach only one unambiguous image to an existing, exact Wikidata item.
    candidates = {k:set() for k in items}
    for n in range(0, len(items), 24):
        qids = items[n:n+24]
        query = 'SELECT ?s ?photo WHERE { VALUES ?s { '+ ' '.join('wd:'+x for x in qids) +' } ?s wdt:P18 ?photo . }'
        raw = client.get('https://query.wikidata.org/sparql?' + urlencode({'query':query, 'format':'json'}))
        if not raw:
            continue
        for row in json.loads(raw)['results']['bindings']:
            q = re.fullmatch(r'https?://www\.wikidata\.org/entity/(Q[1-9]\d+)', row['s']['value'])
            photo = re.fullmatch(r'https?://commons\.wikimedia\.org/wiki/Special:FilePath/([^/?#]+)', row['photo']['value'])
            if q and q[1] in qids and photo:
                page = file_page(photo[1])
                if page:
                    candidates[q[1]].add(page)
    return {k:next(iter(v)) for k,v in candidates.items() if len(v) == 1}


def build(clubs, cache, client, old, missing_only=False):
    output = {}
    found = {}
    items = sorted({m[1] for v in clubs.values() if (m:=ITEM.fullmatch(v['stadium']['source']))})
    if missing_only:
        indexed = {m[1] for v in old.values() if v.get('photo') and (m:=ITEM.fullmatch(v['source']))}
        items = [q for q in items if q not in indexed]
    photos = wikidata(items, client) if client.remaining else {}
    for tid, club in clubs.items():
        st = club['stadium']
        name, src = st['name'], st['source']
        if not (WIKI.fullmatch(src) or ITEM.fullmatch(src)):
            continue
        if src not in found:
            item = ITEM.fullmatch(src)
            if item:
                found[src] = {'photo':photos[item[1]]} if item[1] in photos else {}
            else:
                raw = cached(cache, src) or client.get(src)
                found[src] = parse(raw) if raw else {}
        previous = old.get(tid, {})
        if previous.get('source') != src or previous.get('name') != name:
            previous = {}
        if found[src] or previous:
            output[tid] = {**previous,'name':name,'source':src,**found[src]}
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--network',action='store_true')
    p.add_argument('--cache',type=Path)
    p.add_argument('--missing-only', action='store_true', help='Skip already-linked Wikidata items')
    p.add_argument('--limit',type=int,default=12)
    a = p.parse_args()
    dest = DATA/'grounds.json.gz'
    clubs = json.loads(gzip.decompress((DATA/'clubs.json.gz').read_bytes()))
    old = json.loads(gzip.decompress(dest.read_bytes())) if dest.exists() else {}
    client = Client(min(30,max(0,a.limit)) if a.network else 0)
    output = build(clubs,a.cache,client,old,a.missing_only)
    if not output:
        raise ValueError('No verified grounds')
    raw = json.dumps(output,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
    tmp = dest.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(raw,mtime=0))
    tmp.replace(dest)
    print(len(output),Counter(key for v in output.values() for key in v), 'requests',client.requests)


if __name__=='__main__':
    main()
