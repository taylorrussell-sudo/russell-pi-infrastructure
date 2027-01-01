#!/usr/bin/python3 -IB
"""0.6.0 Linux stdio selector. Never parse or forward a legacy payload."""
import ctypes
import hashlib
import os
from pathlib import Path
import signal
import stat
import struct
import sys
import time

ORIGIN = "__WW_ORIGIN__"
LEGACY_SHA = "__WW_LEGACY__"
HERE = Path(__file__).resolve().parent
HELLO = b'{"op":"ww.lapse.v1"}'
FRAME = struct.pack("=I", len(HELLO)) + HELLO


def selected():
    # tee(2) duplicates a prefix from Chromium's pipe without consuming it.
    # Re-check from the beginning if Chromium split header and payload.
    if not stat.S_ISFIFO(os.fstat(0).st_mode):
        raise ValueError()
    tee = ctypes.CDLL(None, use_errno=True).tee
    tee.restype = ctypes.c_ssize_t
    reader, writer = os.pipe()
    try:
        while True:
            n = tee(0, writer, len(FRAME), 0)
            if n <= 0:
                raise ValueError()
            prefix = os.read(reader, n)
            if prefix != FRAME[:n]:
                return False
            if n == len(FRAME):
                return True
            time.sleep(.005)
    finally:
        os.close(reader)
        os.close(writer)


def main():
    if (not ORIGIN.startswith("chrome-extension://") or sys.argv[1:] != [ORIGIN]
            or os.getuid() != os.geteuid() or os.getuid() == 0):
        raise ValueError()
    signal.alarm(5)
    if not selected():
        prior = HERE / "ww_r05"
        meta = prior.lstat()
        if (not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_uid != os.getuid()
                or stat.S_IMODE(meta.st_mode) != 0o700 or meta.st_size > 2**20
                or hashlib.sha256(prior.read_bytes()).hexdigest() != LEGACY_SHA):
            raise ValueError()
        signal.alarm(0)
        os.execv(prior, [str(prior), ORIGIN])
    if os.read(0, len(FRAME)) != FRAME:
        raise ValueError()
    allowed = ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "DISPLAY", "XAUTHORITY", "LANG", "LC_ALL")
    env = {k:os.environ[k] for k in allowed if k in os.environ}
    os.execve("/usr/bin/python3", ["python3", "-IB", str(HERE/"ww_view.py"), ORIGIN], env)


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        os._exit(1)
