"""Offline keyring adapter; callers supply secrets from a trusted secret store.

No keys are generated automatically, persisted, logged or returned by HTTP.
Keep retired keys until every required backup has expired or been migrated.
"""
import re
from cryptography.fernet import Fernet
from .backup_crypto import encrypted_backup, restore_encrypted_backup

class BackupKeyring:
    def __init__(self, keys, active_id):
        if not isinstance(keys,dict) or not 1<=len(keys)<=32:
            raise ValueError("Invalid key collection")
        if any(not isinstance(k,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",k) for k in keys):
            raise ValueError("Invalid key identifier")
        if not isinstance(active_id,str) or active_id not in keys:
            raise ValueError("Unknown active key")
        for key in keys.values():
            if not isinstance(key,bytes):
                raise ValueError("Keys must be bytes")
            Fernet(key)
        if len(set(keys.values()))!=len(keys):
            raise ValueError("Duplicate keys")
        self._keys=dict(keys)
        self._active_id=active_id

    @property
    def active_id(self):
        return self._active_id

    def create(self, source, destination):
        """Return snapshot path and non-secret key identifier for private catalog."""
        return encrypted_backup(source,destination,self._keys[self.active_id]),self.active_id

    def restore(self, source, destination, key_id):
        if not isinstance(key_id,str) or key_id not in self._keys:
            raise ValueError("Unknown backup key identifier")
        return restore_encrypted_backup(source,destination,self._keys[key_id])

    def with_active(self, key_id):
        """Select a different existing key for future backups; retain older keys."""
        return BackupKeyring(self._keys,key_id)
