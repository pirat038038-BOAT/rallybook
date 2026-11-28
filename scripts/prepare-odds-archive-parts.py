"""Offline prototype: package a gzip odds archive into bounded JSON assets.

The source is never modified. Parts carry original compressed bytes, not
re-serialized records, so reassembly preserves the exact archive checksum.
Not yet wired into live publication or browser consumers.
"""
import argparse
import base64
import gzip
import hashlib
import json
import pathlib
import re
import tempfile

PART_BYTES = 3 * 1024 * 1024 - 1024
ASSET_LIMIT = 4 * 1024 * 1024
SPORTS = {'tennis', 'football', 'basketball', 'volleyball', 'badminton'}

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def encoded(doc):
    return json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode('utf-8')

def metadata(raw):
    doc = json.loads(gzip.decompress(raw))
    if not isinstance(doc, dict) or doc.get('sport') not in SPORTS or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(doc.get('date'))) or not isinstance(doc.get('records'), list):
        raise ValueError('Not an odds-history archive')
    return {'sport': doc['sport'], 'date': doc['date'], 'recordCount': len(doc['records'])}

def package(raw, output, part_bytes=PART_BYTES):
    if type(part_bytes) is not int or not 0 < part_bytes <= PART_BYTES:
        raise ValueError('Invalid part size')
    output = pathlib.Path(output)
    if output.exists():
        raise FileExistsError(output)
    info = metadata(raw)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = pathlib.Path(tmp) / 'package'
        stage.mkdir()
        parts = []
        for index, start in enumerate(range(0, len(raw), part_bytes)):
            piece = raw[start:start+part_bytes]
            blob = encoded({'base64': base64.b64encode(piece).decode('ascii')})
            name = f'part-{index:06d}-{digest(blob)}.json'
            if len(blob) > ASSET_LIMIT:
                raise ValueError('Part exceeds publication budget')
            (stage / name).write_bytes(blob)
            parts.append({'file': name, 'bytes': len(blob), 'sha256': digest(blob), 'rawBytes': len(piece)})
        manifest = {'schema': 1, 'encoding': 'base64-gzip-byte-parts', **info,
                    'archiveBytes': len(raw), 'archiveSha256': digest(raw), 'parts': parts}
        if len(encoded(manifest)) > ASSET_LIMIT:
            raise ValueError('Manifest exceeds publication budget')
        (stage / 'manifest.json').write_bytes(encoded(manifest))
        if restore(stage) != raw:
            raise ValueError('Byte-for-byte roundtrip failed')
        stage.rename(output)
    return manifest

def restore(folder):
    folder = pathlib.Path(folder)
    manifest_path = folder / 'manifest.json'
    if manifest_path.stat().st_size > ASSET_LIMIT:
        raise ValueError('Oversize manifest')
    doc = json.loads(manifest_path.read_bytes())
    if doc.get('schema') != 1 or doc.get('encoding') != 'base64-gzip-byte-parts' or not isinstance(doc.get('parts'), list) or not doc['parts']:
        raise ValueError('Unsupported or empty parts manifest')
    chunks = []
    for index, part in enumerate(doc['parts']):
        name = part['file']
        if not isinstance(name, str) or not re.fullmatch(r'part-\d{6}-[a-f0-9]{64}\.json', name) or name != f"part-{index:06d}-{part['sha256']}.json":
            raise ValueError('Invalid part path or sequence')
        p = folder / name
        if p.is_symlink() or not p.is_file() or not 0 < p.stat().st_size <= ASSET_LIMIT:
            raise ValueError('Missing or unsafe part')
        blob = p.read_bytes()
        if len(blob) != part['bytes'] or digest(blob) != part['sha256']:
            raise ValueError('Part checksum mismatch')
        raw = base64.b64decode(json.loads(blob)['base64'], validate=True)
        if not 0 < len(raw) <= PART_BYTES or len(raw) != part['rawBytes']:
            raise ValueError('Part length mismatch')
        chunks.append(raw)
    archive = b''.join(chunks)
    if len(archive) != doc['archiveBytes'] or digest(archive) != doc['archiveSha256']:
        raise ValueError('Archive checksum mismatch')
    if any(doc.get(k) != v for k, v in metadata(archive).items()):
        raise ValueError('Archive metadata mismatch')
    return archive

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=pathlib.Path)
    parser.add_argument('output', type=pathlib.Path, help='New staging directory outside dist')
    args = parser.parse_args()
    dist = pathlib.Path(__file__).resolve().parents[1] / 'dist'
    if args.output.resolve().is_relative_to(dist.resolve()):
        parser.error('Prototype may not write production dist')
    manifest = package(args.source.read_bytes(), args.output)
    print(json.dumps({k: v for k, v in manifest.items() if k != 'parts'} | {'partCount': len(manifest['parts'])}))

if __name__ == '__main__':
    main()
