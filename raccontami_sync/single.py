"""One server per data folder.

A second server started on the same folder would find the first one's running job "unfinished" and
ask about it, start it again beside the first, or delete it, all before noticing that the port is
taken (the port is opened last). So a start takes a lock in the data folder first and keeps it for
as long as it runs; the system drops it when the process ends, however it ends.

A second start from the Start menu or a shortcut asks the running server to show itself instead
(ring and listen, a named Windows event per data folder): to the reader, starting a running server
should bring it up, not refuse.
"""

from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path

NAME = "server.lock"


def take(data: Path):
    """The lock, to be kept (an open file), or None when another server already runs on this folder."""
    f = open(data / NAME, "a+b")
    try:
        if os.name == "nt":
            import msvcrt

            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def _event_name(data: Path) -> str:
    """One name per data folder, the same for every way of writing its path."""
    where = os.path.normcase(str(Path(data).resolve()))
    return "Local\\Raccontami-show-" + hashlib.sha256(where.encode("utf-8")).hexdigest()[:24]


def listen(data: Path, show) -> bool:
    """Calls [show] (on a thread of its own) each time a later start rings for this folder.
    False where there is no such signal (not Windows)."""
    if os.name != "nt":
        return False
    import ctypes

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateEventW.restype = ctypes.c_void_p
    handle = kernel32.CreateEventW(None, False, False, _event_name(data))  # resets itself after each ring
    if not handle:
        return False

    def wait() -> None:
        while kernel32.WaitForSingleObject(ctypes.c_void_p(handle), 0xFFFFFFFF) == 0:
            try:
                show()
            except Exception:  # noqa: BLE001  a window that can't open must not end the listening
                pass

    threading.Thread(target=wait, name="show-on-second-start", daemon=True).start()
    return True


def ring(data: Path) -> bool:
    """Asks the server running on this folder to show itself; False when none listens (an older one)."""
    if os.name != "nt":
        return False
    import ctypes

    kernel32 = ctypes.windll.kernel32
    kernel32.OpenEventW.restype = ctypes.c_void_p
    handle = kernel32.OpenEventW(0x0002, False, _event_name(data))  # EVENT_MODIFY_STATE
    if not handle:
        return False
    try:
        return bool(kernel32.SetEvent(ctypes.c_void_p(handle)))
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(handle))
