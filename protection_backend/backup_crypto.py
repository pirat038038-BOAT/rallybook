"""Offline authenticated encryption for small, immutable backup snapshots.

Use a private administrator-controlled directory, outside web roots and Git.
Keys must come from an external secret store; never commit keys or snapshots.
"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from .backup import backup_database, restore_database

MAX_SNAPSHOT_BYTES = 64 * 1024 * 1024

def _read_bounded(path, limit):
    with Path(path).open("rb") as stream:
        data=stream.read(limit+1)
    if len(data)>limit:
        raise ValueError("Snapshot exceeds encryption size limit")
    return data

def _write_new(path, data):
    path=Path(path).resolve()
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path

def _cipher(key):
    from cryptography.fernet import Fernet
    return Fernet(key)

def encrypted_backup(source, destination, key):
    """Create a consistent SQLite snapshot, then encrypt it without overwriting."""
    cipher=_cipher(key)
    source=Path(source).resolve(strict=True)
    destination=Path(destination).resolve()
    if source==destination:
        raise ValueError("Source and destination must differ")
    with TemporaryDirectory(prefix=".snapshot-",dir=destination.parent) as directory:
        snapshot=backup_database(source,Path(directory)/"snapshot.sqlite3")
        plaintext=_read_bounded(snapshot,MAX_SNAPSHOT_BYTES)
        return _write_new(destination,cipher.encrypt(plaintext))

def restore_encrypted_backup(source, destination, key):
    """Authenticate before writing plaintext; restore only to a new validated DB."""
    cipher=_cipher(key)
    source=Path(source).resolve(strict=True)
    destination=Path(destination).resolve()
    if source==destination:
        raise ValueError("Source and destination must differ")
    if destination.exists():
        raise FileExistsError(str(destination))
    token=_read_bounded(source,2*MAX_SNAPSHOT_BYTES+1024)
    plaintext=cipher.decrypt(token)
    if len(plaintext)>MAX_SNAPSHOT_BYTES:
        raise ValueError("Snapshot exceeds encryption size limit")
    with TemporaryDirectory(prefix=".restore-",dir=destination.parent) as directory:
        snapshot=_write_new(Path(directory)/"snapshot.sqlite3",plaintext)
        return restore_database(snapshot,destination)
