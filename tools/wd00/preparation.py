"""Manually submitted, bounded systemd jobs for non-disruptive preparation."""
from datetime import datetime, time as clock, timedelta
import os
from pathlib import Path
import re
import subprocess
import time

from artifacts import atomic_json, json_file, need, private_dir, private_file, Refuse

COMMANDS = {"runtime-audit", "capture-runtime", "runtime-pin", "prepare", "media-verify"}


def require_slot(limit, now=None):
    now = datetime.now() if now is None else now
    begin = datetime.combine(now.date(), clock(2, 30))
    end = datetime.combine(now.date(), clock(4))
    need(not begin <= now < end, "Heavy preparation is blocked during the 02:30–04:00 local backup window.")
    if now >= end:
        begin += timedelta(days=1)
    need(limit + 60 < min(begin.timestamp() - now.timestamp(), (begin - now).total_seconds()),
         "The job limit and cleanup reserve must fit before 02:30 local time.")
    need(30 <= limit <= 7200, "Use a preparation job limit between 30 and 7200 seconds.")


def job_file(root, name, *, create=False):
    need(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", name), "Use a short lowercase preparation job name.")
    directory = root / "preparation-jobs"
    if create:
        directory.mkdir(mode=0o700, exist_ok=True)
    return private_dir(directory) / (name + ".json")


def unit_name(name):
    return "wd00-prep-" + name + ".service"


def submit(host, root, program, revision, name, limit, command):
    require_slot(limit)
    need(command and command[0] in COMMANDS, "Select a non-disruptive preparation command.")
    path = job_file(root, name, create=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    data = {"phase": "submitted", "operation": command[0], "unit": unit_name(name), "revision": revision}
    atomic_json(path, data)
    try:
        host.run("systemd-run", "--quiet", "--collect", "--expand-environment=no",
                 "--service-type=exec", "--unit=" + data["unit"],
                 f"--property=RuntimeMaxSec={limit}s", "--property=TimeoutStopSec=20s",
                 "--property=KillMode=control-group", "--property=Restart=no",
                 "--property=Nice=10", "--property=IOSchedulingClass=best-effort",
                 "--property=IOSchedulingPriority=6", "--",
                 program, "--root", root, "--socket", host.socket, "prep-worker",
                 name, str(limit), "--", *command, timeout=20)
    except Refuse:
        # The service may have started before systemd-run disconnected. Keep its private
        # record, and let the operator check the unit before selecting a new job name.
        raise Refuse("Preparation submission could not be confirmed. Check the recorded unit.") from None
    return data


def run_worker(root, program, revision, socket, name, limit, command):
    path = private_file(job_file(root, name))
    data = json_file(path)
    expected = unit_name(name)
    need(expected == data["unit"] and data["phase"] == "submitted" and revision == data["revision"]
         and command and command[0] == data["operation"] and command[0] in COMMANDS
         and ("/" + expected).encode() in Path("/proc/self/cgroup").read_bytes(),
         "Start this worker only through its submitted preparation unit.")
    began = time.monotonic()
    data.update(phase="running", started_utc_epoch=int(time.time()))
    atomic_json(path, data)
    result = "failed"
    try:
        require_slot(limit)
        print(f"WD-00 preparation: {command[0]} started", flush=True)
        fd = os.open(path.with_suffix(".log"), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as log:
            try:
                subprocess.run([program, "--root", root, "--socket", socket, *command],
                               check=True, stdout=subprocess.DEVNULL, stderr=log, timeout=limit - 10)
            finally:
                os.fsync(log.fileno())
        result = "passed"
    except (subprocess.SubprocessError, OSError):
        raise Refuse("Preparation did not complete. Review the unit's sanitized progress.") from None
    finally:
        duration = round(time.monotonic() - began, 1)
        data.update(phase=result, elapsed_seconds=duration)
        atomic_json(path, data)
        print(f"WD-00 preparation: {result} after {duration:.1f}s", flush=True)
    return data


def job_status(host, root, name):
    path = job_file(root, name)
    data = json_file(private_file(path))
    if data["phase"] in ("submitted", "running"):
        try:
            current = host.unit_property(unit_name(name), "ActiveState").strip()
        except Refuse:
            data["phase"] = "unconfirmed"
        else:
            if current not in ("activating", "active", "deactivating"):
                data["phase"] = "interrupted"
    if path.with_suffix(".log").exists():
        data["progress_file"] = str(private_file(path.with_suffix(".log")))
    return data
