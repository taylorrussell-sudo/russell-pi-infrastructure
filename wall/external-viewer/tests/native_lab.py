"""Exercise the native messaging lifecycle without needing a browser."""
import json
import os
from pathlib import Path
import subprocess
import time
from contextlib import ExitStack
from tempfile import TemporaryDirectory

import psutil
import wall
import animations
from fixture import HOST
from test_host import packet, HELLO, view


def sample(proc):
    rss = pss = cpu = 0
    viewer = proc.memory_info().rss
    group = [proc, *proc.children(recursive=True)]
    for p in group:
        try:
            rss += p.memory_info().rss
            pss += p.memory_full_info().pss
            t = p.cpu_times()
            cpu += t.user + t.system
        except psutil.NoSuchProcess:
            pass
    return (time.monotonic(), rss / 2**20, pss / 2**20, cpu, len(group), viewer/2**20, (rss-viewer)/2**20)


def summary(seq):
    duration = seq[-1][0]-seq[0][0]
    return dict(seconds=round(duration,2), samples=len(seq),
                rss_peak_mib=round(max(x[1] for x in seq),1),
                pss_peak_mib=round(max(x[2] for x in seq),1),
                cpu_pct_core=round((seq[-1][3]-seq[0][3])*100/duration,1),
                viewer_rss_peak_mib=round(max(x[5] for x in seq),1),
                decoder_rss_peak_mib=round(max(x[6] for x in seq),1),
                processes_max=max(x[4] for x in seq))


def start(root, key, fault=""):
    wall.Peer.fault = fault
    reg = json.loads((root/"profile/NativeMessagingHosts"/(HOST+".json")).read_text())
    p = subprocess.Popen([reg["path"], *reg["allowed_origins"]], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE)
    p.stdin.write(packet(HELLO))
    p.stdin.flush()
    nonce = view.receive(p.stdout)["challenge"]
    request = dict(op="play", key=key, href=view.DESTINATIONS[key], nonce=nonce)
    p.stdin.write(packet(json.dumps(request).encode()))
    p.stdin.flush()
    assert view.receive(p.stdout) == {"state":"opened"}
    return p


def close(p, action="click"):
    owned = psutil.Process(p.pid).children()
    if action == "click":
        wall.display.click(1750,42)
    if action == "esc":
        wall.display.key("Escape")
    if action == "enter":
        wall.display.key("Return")
    if action == "disconnect":
        p.stdin.close()
    if action == "crash":
        p.kill()
    p.wait(timeout=3)
    if action != "crash":
        assert view.receive(p.stdout) == {"state":"closed"}
    p.stdin.close()
    p.stdout.close()
    wall.wait(lambda: not wall.window_up())
    wall.wait(lambda: all(not child.is_running() or child.status() == psutil.STATUS_ZOMBIE
                          for child in owned))


def run(root):
    results = []
    default = wall.loop
    for i, key in enumerate(wall.CAMERAS*4 + ("summit","raven")):
        if i == 20:
            wall.loop = animations.build((1280,720),90)
        if i == 21:
            wall.loop = animations.build((1920,1080),48,160)
        w,h,delays = view.inspect_gif(wall.loop)
        t0 = time.monotonic()
        with start(root,key) as p:
            opened = time.monotonic()
            proc = psutil.Process(p.pid)
            seq = [sample(proc)]
            wall.wait(wall.active)
            first = time.monotonic()
            seq.append(sample(proc))
            if i == 4:
                time.sleep(1.2)
            if i in (0,4):
                wall.shot("03-lodge" if i == 0 else "04-plot")
            if i == 0:
                first_frame = wall.display.grab()
                time.sleep(.65)
                assert first_frame.tobytes() != wall.display.grab().tobytes()
                wall.shot("05-close")
            while time.monotonic()-first < (13 if i in (0,20,21) else 1.25):
                seq.append(sample(proc))
                time.sleep(.12)
            assert max(s[4] for s in seq) == 2
            end = time.monotonic()
            close(p, ("click","esc","enter")[i%3])
        assert not proc.is_running()
        results.append(dict(camera=key, width=w,height=h,frames=len(delays),bytes=len(wall.loop),
                            opened_ms=round((opened-t0)*1000), closed_live_processes=0,
                            ready_ms=round((first-t0)*1000),
                            close_ms=round((time.monotonic()-end)*1000), **summary(seq)))
        print("cycle", i+1, results[-1], flush=True)
        assert len(wall.Peer.media) == i+1
    wall.loop = default
    n = len(wall.Peer.media)
    time.sleep(6.5)
    assert len(wall.Peer.media) == n
    for fault in ("redirect", "offline", "invalid", "slow", "early", "crash", "decoder"):
        with start(root,"lodge","slow" if fault == "early" else fault) as p:
            wall.wait(wall.window_up)
            if fault in ("decoder","crash"):
                wall.wait(wall.active)
            if fault == "decoder":
                psutil.Process(p.pid).children()[0].kill()
            if fault in ("early", "crash"):
                close(p, "disconnect" if fault == "early" else "crash")
            else:
                time.sleep(2.6 if fault == "slow" else .65)
                assert wall.window_up() and not wall.active()
                if fault == "redirect":
                    wall.shot("07-unavailable")
                close(p)
        print("handled",fault,flush=True)
    time.sleep(4.5)
    assert not wall.Peer.traps and not wall.Peer.unexpected
    assert len(wall.Peer.media) == n+7
    report = dict(bytes=len(wall.loop), cycles=results, fault_cases=7, requests=len(wall.Peer.media),
                  redirect_hits=wall.Peer.traps, unexpected_headers=wall.Peer.unexpected,
                  post_close_requests=0, post_close_seconds=6.5)
    (wall.OUT/"measurements.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    wall.still, wall.loop = wall.scene()
    with ExitStack() as stack:
        root = Path(stack.enter_context(TemporaryDirectory()))
        port = wall.start(stack, 0)
        wall.Peer.local = f"http://127.0.0.1:{port}"
        wall.Peer.child = wall.Peer.local+"/mountain/"
        wall.prepare(root, port)
        run(root)
