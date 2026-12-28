"""Read-only, offline projection of the two priority dates using the production builder."""
import datetime as dt
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from zoneinfo import ZoneInfo

from tennis_daily_profiles import build, optional


def replay(today):
    public = Path('dist')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        # Stage writes bindings, receipts and career indexes. Give the builder
        # private copies, never symlinks into a checkout used for publication.
        for relative in ('tennis-net', 'moviodds-daily/tennis', 'live-tennis-daily/tennis',
                         'odds-history/tennis', 'singles-data', 'official-ranking-history',
                         'daily', 'sports-country-codes.js', 'doubles-data/index.json.gz',
                         'careers/index.json.gz', 'ranking-history.json', 'ranking-bios.json.gz'):
            source = public / relative
            target = root / relative
            if source.is_dir():
                shutil.copytree(source, target)
            elif source.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
        directory = build(root, today.isoformat(), stage=True,
                          rolling=optional(Path('data/racket-ranks/TN.json.gz')))
        (root/'profiles.json').write_text(json.dumps(directory), encoding='utf8')
        days = [(today + dt.timedelta(days=i)).isoformat() for i in (0, 1)]
        subprocess.run(['node', 'scripts/check-tennis-daily-quality.cjs', '--retained', tmp, *days],
                       check=True)


if __name__ == '__main__':
    replay(dt.datetime.now(ZoneInfo('Asia/Bangkok')).date())
