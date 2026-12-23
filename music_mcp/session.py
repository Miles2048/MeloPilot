"""One profile owner. A waiting client asks the idle owner to release the browser."""
from contextlib import contextmanager
import sys
import time


@contextmanager
def profile_lock(directory, name, *, login=False):
    if login:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not (directory / name).is_dir() and not login:
        raise RuntimeError("AUTH_REQUIRED")
    marker = directory / (name + ".release")
    with (directory / (name + ".lock")).open("a+b", buffering=0) as lock:
        # Lock a byte outside the status string so other Windows clients can
        # still distinguish an interactive login from an idle worker.
        deadline = time.monotonic() + 6
        while True:
            try:
                if sys.platform == "win32":
                    import msvcrt
                    lock.seek(32)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except (BlockingIOError, PermissionError):
                lock.seek(0)
                if lock.read(8) == b"login":
                    raise RuntimeError("LOGIN_IN_PROGRESS") from None
                if time.monotonic() >= deadline:
                    raise RuntimeError("PROFILE_BUSY") from None
                marker.touch(mode=0o600)
                time.sleep(0.2)
        marker.unlink(missing_ok=True)
        lock.seek(0)
        lock.truncate()
        lock.write(b"login" if login else b"worker")
        lock.flush()
        yield marker
