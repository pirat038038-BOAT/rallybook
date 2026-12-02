"""Fail closed for private, credentialed basketball capability checks."""
import json
from pathlib import Path

def private_main_context(env,events):
    if (env.get('GITHUB_ACTIONS')!='true' or env.get('GITHUB_REF')!='refs/heads/main'
            or env.get('GITHUB_REPOSITORY')!='pirat038038-BOAT/rallybook'
            or env.get('GITHUB_EVENT_NAME') not in events):
        return False
    try:
        with Path(env.get('GITHUB_EVENT_PATH') or '').open('rb') as stream:
            raw=stream.read(2_000_001)
        if len(raw)>2_000_000:return False
        event=json.loads(raw)
    except (OSError,TypeError,ValueError):return False
    repo=event.get('repository') if isinstance(event,dict) else None
    return (isinstance(repo,dict) and repo.get('full_name')==env['GITHUB_REPOSITORY']
            and repo.get('private') is True and repo.get('visibility') in (None,'private'))
