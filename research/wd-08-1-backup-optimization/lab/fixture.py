"""Emit synthetic input for a pipe-only offline demonstration."""
from hashlib import sha256
import json
import sys


def token(label):
    return sha256(("example-only/"+label).encode()).hexdigest()


def example(mode="quota"):
    m = 1 << 20
    ref = dict(mode=mode, binding=token(mode), repo=token("repository"),
               quota_bytes=12000*m if mode == "quota" else 0)
    seq = []
    for h in ((0, 168) if mode == "prefix" else (0, 24, 72, 168)):
        d = h//24
        if mode == "quota":
            data = dict(total=12000*m, used=(3000+5*d)*m, other=(7000+3*d)*m,
                        trashed=4*m, free=(2000-8*d)*m)
        elif mode == "local":
            data = dict(jobs=dict(scheduled=1, extra=0, incomplete=0, unknown=0,
                                  added_bytes=[3*m,m,64,1200], members=[1]*4),
                        minutes=dict(whole_max=4, callout_max=2, restore_max=2, music_stop_max=1),
                        memory=dict(min_available_mib=1200, max_job_mib=500, swap_in_mib=0, swap_out_mib=0),
                        groups=dict(ha_main=(100+d)*m, ha_sidecars=2*m, ha_other=m,
                                    music_library=m, music_cache_db=m, music_media=3*m,
                                    music_other=m, unknown=m),
                        stage=(120+d)*m, restore_age_h=8, failed=0)
        elif mode == "prefix":
            data = dict(count=100+d, bytes=(2500+4*d)*m)
        else:
            raise ValueError("bad mode")
        seq.append(dict(binding=ref["binding"], repo=ref["repo"], elapsed_min=h*60,
                        before=token(str(h)), after=token(str(h)), data=data,
                        guards=dict(window_clear=True, exclusive=True, unchanged=True, complete=True,
                                    approved_source=True, headroom=True, settled=True)))
    return ref, dict(mode=mode, samples=seq)


if __name__ == "__main__":
    print(json.dumps(example(sys.argv[1])[("control", "samples").index(sys.argv[2])]))
