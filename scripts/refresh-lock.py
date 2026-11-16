"""Prevent simultaneous local writers; process termination releases the OS lock."""
import contextlib,fcntl,pathlib,tempfile
@contextlib.contextmanager
def exclusive(name):
 path=pathlib.Path(tempfile.gettempdir())/('rallybook-'+name+'.lock')
 with path.open('a')as handle:
  try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:yield False;return
  try:yield True
  finally:fcntl.flock(handle,fcntl.LOCK_UN)
