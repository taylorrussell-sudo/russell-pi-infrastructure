"""Disposable Linux GIF decoder. Its only output is a live, fixed-size RGB surface."""
import copy  # Pillow imports this lazily during GIF seek.
import ctypes
import io
import os
import resource
import signal
import struct
import sys

from PIL import Image, GifImagePlugin  # Register the only decoder before confinement.


def confine(parent):
    libc = ctypes.CDLL(None)
    if libc.prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
        raise RuntimeError()
    if libc.prctl(38, 1, 0, 0, 0):  # PR_SET_NO_NEW_PRIVS
        raise RuntimeError()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_AS, (160 << 20, 160 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (90, 90))
    # No open, socket, exec, process creation or signals to other processes.
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = ctypes.c_void_p
    ctx = ctypes.c_void_p(lib.seccomp_init(0x80000000))  # KILL_PROCESS
    if not ctx:
        raise RuntimeError()
    for name in ("read write close exit exit_group brk mmap mremap munmap madvise mprotect "
                 "futex clock_gettime rt_sigreturn rt_sigprocmask getrandom").split():
        number = lib.seccomp_syscall_resolve_name(name.encode())
        if number < 0 or lib.seccomp_rule_add(ctx, 0x7fff0000, number, 0):
            raise RuntimeError()
    if lib.seccomp_load(ctx):
        raise RuntimeError()


def play():
    Image.preinit()
    confine(int(sys.argv[1]))
    pipe = sys.stdin.buffer
    size, width, height, count = struct.unpack(">IHHH", pipe.read(10))
    data = io.BytesIO(pipe.read(size))
    with Image.open(data, formats=["GIF"]) as gif:
        while True:
            for index in range(count):
                if pipe.read(1) != b"+":
                    return
                gif.seek(index)
                if gif.size != (width, height):
                    raise ValueError()
                # Back pressure from the window. No file, frame list or export API.
                sys.stdout.buffer.write(gif.convert("RGB").tobytes())
                sys.stdout.buffer.flush()


if __name__ == "__main__":
    try:
        play()
    except BaseException:
        os._exit(1)
    os._exit(0)
