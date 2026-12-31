"""Offline arithmetic on a bounded, owner-prepared aggregate export. No collector."""
import json
import os
import re
import stat
import sys
import time
import select

MIB = 1 << 20
LIMIT = 24576
ORDER = (0, 24, 72, 168)
LOCAL = ("jobs", "minutes", "memory", "groups", "stage", "restore_age_h", "failed")
GROUPS = ("ha_main", "ha_sidecars", "ha_other", "music_library", "music_cache_db",
          "music_media", "music_other", "unknown")


def need(condition):
    if not condition:
        raise ValueError("refused")


def exact(x, names):
    need(type(x) is dict and set(x) == set(names))


def number(x, maximum=1 << 50):
    need(type(x) is int and 0 <= x <= maximum)
    return x


def seal(value):
    need(type(value) is str and re.fullmatch("[a-f0-9]{64}", value) and len(set(value)) > 1)
    return value


def unique(pairs):
    obj = dict(pairs)
    need(len(obj) == len(pairs))
    return obj


def parse(raw):
    need(0 < len(raw) <= LIMIT)
    return json.loads(raw.decode("ascii"), object_pairs_hook=unique)


def local(x):
    exact(x, LOCAL)
    exact(x["jobs"], ("scheduled", "extra", "incomplete", "unknown", "added_bytes", "members"))
    jobs = x["jobs"]
    for k in ("scheduled", "extra", "incomplete", "unknown"):
        number(jobs[k], 512)
    for k in ("added_bytes", "members"):
        need(type(jobs[k]) is list and len(jobs[k]) == 4)
        for v in jobs[k]:
            number(v, 512 if k == "members" else 1 << 40)
    complete = jobs["scheduled"] + jobs["extra"]
    need(all(n >= complete for n in jobs["members"]))
    if not jobs["incomplete"]:
        need(jobs["members"] == [complete]*4)
    need(all(n or v == 0 for n, v in zip(jobs["members"], jobs["added_bytes"])))
    exact(x["groups"], GROUPS)
    exact(x["minutes"], ("whole_max", "callout_max", "restore_max", "music_stop_max"))
    exact(x["memory"], ("min_available_mib", "max_job_mib", "swap_in_mib", "swap_out_mib"))
    need(x["minutes"]["whole_max"] or not complete)
    for v in x["minutes"].values():
        number(v, 1440)
    need(x["minutes"]["whole_max"] >= max(x["minutes"]["callout_max"], x["minutes"]["music_stop_max"]))
    for v in x["memory"].values():
        number(v, 1 << 20)
    number(x["restore_age_h"], 1 << 20)
    number(x["failed"], 512)
    result = {"groups_mib": {k: round(number(v)/MIB, 1) for k, v in x["groups"].items()},
              "stage_mib": round(number(x["stage"])/MIB, 1), "memory": x["memory"],
              "minutes": x["minutes"], "restore_age_h": x["restore_age_h"],
              "added_mib": [round(v/MIB, 2) for v in jobs["added_bytes"]],
              "scheduled": jobs["scheduled"], "extra": jobs["extra"],
              "failed": x["failed"], "incomplete": jobs["incomplete"], "unknown": jobs["unknown"]}
    result["status"] = "review" if (not jobs["scheduled"] or x["failed"] or jobs["incomplete"]
                                    or jobs["unknown"] or x["memory"]["min_available_mib"] < 1024
                                    or x["memory"]["swap_in_mib"] or x["memory"]["swap_out_mib"]) else "sample"
    return result


def evaluate(reference, packet):
    exact(reference, ("mode", "binding", "repo", "quota_bytes"))
    mode = reference["mode"]
    need(mode in ("local", "quota", "prefix"))
    binding, repo = seal(reference["binding"]), seal(reference["repo"])
    need(repo != binding)
    quota = number(reference["quota_bytes"])
    need(quota > 0 if mode == "quota" else quota == 0)
    exact(packet, ("mode", "samples"))
    need(packet["mode"] == mode and type(packet["samples"]) is list and 1 <= len(packet["samples"]) <= 4)
    schedule = (0, 168) if mode == "prefix" else ORDER
    need(len(packet["samples"]) <= len(schedule))
    out = []
    base = previous = None
    for index, sample in enumerate(packet["samples"]):
        exact(sample, ("binding", "repo", "elapsed_min", "guards", "before", "after", "data"))
        need(sample["binding"] == binding and sample["repo"] == repo)
        need(seal(sample["before"]) == seal(sample["after"]))
        exact(sample["guards"], ("window_clear", "exclusive", "unchanged", "complete",
                                 "approved_source", "headroom", "settled"))
        need(all(v is True for v in sample["guards"].values()))
        elapsed = number(sample["elapsed_min"], 11000)
        need(elapsed == 0 if index == 0 else abs(elapsed - schedule[index]*60) <= 120)
        data = sample["data"]
        if mode == "local":
            result = local(data)
            values = {"stage": data["stage"], **data["groups"]}
        elif mode == "quota":
            exact(data, ("total", "used", "free", "trashed", "other"))
            for v in data.values():
                number(v)
            need(data["total"] == quota == data["used"] + data["other"] + data["free"])
            need(data["trashed"] <= data["used"])
            values = {"drive": data["used"], "other": data["other"], "trash": data["trashed"],
                      "consumed": quota - data["free"]}
            free = data["free"]/MIB
            result = {"free_mib": round(free, 1), "status": (
                "floor" if free <= 1024 else "warning" if free <= 1536 else "sample")}
        else:
            exact(data, ("bytes", "count"))
            need(number(data["count"], 1000000) and number(data["bytes"]))
            values = {"visible": data["bytes"]}
            result = {"visible_mib": round(data["bytes"]/MIB, 1), "status": "sample"}
        if index:
            result["delta_mib"] = {k: round((v-previous[k])/MIB, 2) for k, v in values.items()}
            result["since_start_mib_day"] = {k: round((v-base[k])*1440/elapsed/MIB, 2)
                                              for k, v in values.items()}
            if mode == "quota":
                rate = max((values["consumed"]-base["consumed"])*1440/elapsed/MIB,
                           (values["consumed"]-previous["consumed"])*1440/(elapsed-last)/MIB)
                if free <= 1024:
                    result["days_to_floor"] = 0
                elif rate > 0:
                    days = (free-1024)/rate
                    result["days_to_floor"] = round(days, 1)
                    if days <= 30:
                        result["status"] = "urgent" if days <= 14 else "warning"
                else:
                    result["days_to_floor"] = None
        else:
            base = values
        if index and mode == "local":
            result["additional_job_change"] = data["jobs"]["extra"] - out[-1]["extra"]
        last, previous = elapsed, values
        out.append({"hour": schedule[index], **result})
    return {"mode": mode, "samples": out}


def pipe(fd):
    need(stat.S_ISFIFO(os.fstat(fd).st_mode))
    end = time.monotonic() + 3
    raw = bytearray()
    while len(raw) <= LIMIT:
        left = end-time.monotonic()
        need(left > 0 and select.select([fd], [], [], left)[0])
        part = os.read(fd, min(4096, LIMIT+1-len(raw)))
        if not part:
            return parse(raw)
        raw.extend(part)
    raise ValueError("oversize")


if __name__ == "__main__":
    try:
        need(len(sys.argv) == 1 and sys.flags.isolated and sys.flags.no_site
             and sys.dont_write_bytecode and os.geteuid() != 0)
        print(json.dumps(evaluate(pipe(3), pipe(0)), sort_keys=True))
    except Exception:
        print('{"status":"refused"}')
        raise SystemExit(2) from None
