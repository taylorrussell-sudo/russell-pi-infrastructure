"""Disposable, offline Linux Restic experiment. Only a checksum-pinned binary on PATH."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import random
import resource
import secrets
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time

from cohorts import CATS, micro

BINARY = "a77b8f59af4da23256edf1f768bc363c224b259082da8f6cc7fc7913535626d3"
M = 1 << 20


def hashfile(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").digest()


def manifest(root):
    return {p.relative_to(root): (hashfile(p), p.stat().st_mode & 0o777)
            for p in root.rglob("*") if p.is_file()}


def totals(root):
    values = dict(packs=0, index=0, snapshots=0, other=0)
    for p in root.rglob("*"):
        if p.is_file():
            key = p.relative_to(root).parts[0]
            values[{"data": "packs", "index": "index", "snapshots": "snapshots"}.get(key, "other")] += p.stat().st_size
    values["total"] = sum(values.values())
    return values


class Reads:
    """Watch only the synthetic flat stage. Count distinct regular files read."""
    def __init__(self, stage):
        self.names = {p.name.encode() for p in stage.iterdir() if p.is_file()}
        libc = ctypes.CDLL(None)
        self.fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        assert self.fd >= 0 and libc.inotify_add_watch(self.fd, bytes(stage), 1) >= 0

    def count(self):
        seen = set()
        try:
            while True:
                data = os.read(self.fd, 65536)
                i = 0
                while i < len(data):
                    _, mask, _, length = struct.unpack_from("iIII", data, i)
                    assert not mask & 0x4000  # no event queue overflow
                    i += 16
                    if mask & 1:
                        seen.add(data[i:i+length].split(b"\x00")[0])
                    i += length
        except BlockingIOError:
            return len(seen & self.names)
        finally:
            os.close(self.fd)


class Lab:
    def __init__(self, root):
        self.root = root
        self.bin = Path(shutil.which("restic") or "absent").resolve(strict=True)
        assert hashfile(self.bin).hex() == BINARY
        self.env = dict(HOME=str(root), TMPDIR=str(root), TZ="UTC", GOMAXPROCS="1", GOMEMLIMIT="192MiB")
        self.secret = root / "secret"
        self.secret.write_bytes(secrets.token_hex(32).encode())
        self.repo = root / "template"
        assert not self.repo.exists()
        self.run("init", "--repository-version", "2")
        self.config = json.loads(self.run("cat", "config"))
        assert self.config["version"] == 2 and len(self.config["id"]) == 64
        self.results = {}
        self.peak = 0
        self.restores = 0

    def new(self, name):
        # All arms start from the same EMPTY repository, with identical chunker parameters.
        self.repo = self.root / name
        assert self.repo.parent == self.root and not self.repo.exists()
        shutil.copytree(self.root / "template", self.repo)
        assert json.loads(self.run("cat", "config")) == self.config
        self.ids = []
        self.rows = self.results[name] = []

    def run(self, verb, *args, cwd=None, compression="auto"):
        assert verb in ("init", "cat", "backup", "snapshots", "check", "restore")
        assert self.repo.parent == self.root and self.repo.resolve() == self.repo
        assert (cwd or self.root).resolve().is_relative_to(self.root)
        assert self.secret.resolve() == self.root / "secret"
        command = [self.bin, "--repo", "local:" + str(self.repo), "--no-cache", "--compression",
                   compression, "--password-file", self.secret, verb, *args]
        return subprocess.run(command, cwd=cwd or self.root, env=self.env, check=True, timeout=120,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True).stdout

    def stage(self, name="category"):
        p = Path(tempfile.mkdtemp(dir=self.root)) / name
        p.mkdir()
        return p

    def backup(self, stage, event, *, group=False, tag=None, compression="auto", clock=None):
        start = totals(self.repo)
        watch = Reads(stage)
        begin = time.monotonic()
        out = self.run("backup", "--json", "--host", "fixture", "--tag", tag or stage.name,
                       "--time", clock or f"2026-01-04 {len(self.rows):02}:00:00",
                       *(["--group-by", "host,tags"] if group else []), stage.name,
                       cwd=stage.parent, compression=compression)
        elapsed = round(time.monotonic()-begin, 3)
        seen = watch.count()
        info = json.loads(out.splitlines()[-1])
        assert info["message_type"] == "summary" and len(info["snapshot_id"]) == 64
        self.ids.append(info["snapshot_id"])
        end = totals(self.repo)
        self.rows.append(dict(event=event, before=start["total"], after=end["total"],
                              **{k: end[k]-start[k] for k in start}, reads=seen, seconds=elapsed,
                              **{k: info[k] for k in ("files_new", "files_changed", "files_unmodified",
                                                      "total_bytes_processed", "data_blobs", "data_added_packed")}))
        self.peak = max(self.peak, totals(self.root)["total"])
        return self.ids[-1]

    def restore(self, sid, stage):
        assert sid in self.ids
        target = Path(tempfile.mkdtemp(dir=self.root))
        self.run("restore", sid, "--target", target, "--verify")
        assert manifest(target) == {Path(stage.name)/k: v for k, v in manifest(stage).items()}
        self.restores += 1
        self.peak = max(self.peak, totals(self.root)["total"])
        return target / stage.name

    def finish(self):
        snapshots = {x["id"]: x for x in json.loads(self.run("snapshots", "--json"))}
        assert len(snapshots) == len(self.ids)
        for sid, row in zip(self.ids, self.rows, strict=True):
            parent = snapshots[sid].get("parent")
            row["parent_no"] = self.ids.index(parent)+1 if parent else 0
        self.run("check", "--read-data")
        return snapshots


def staging(lab):
    lab.new("paths")
    def populate(p):
        for i in range(128):
            (p / f"tiny{i}").write_text(str(i)*256)
        (p / "large").write_bytes(random.Random(2).randbytes(2*M))
        return p
    p = populate(lab.stage())
    lab.backup(p, "initial")
    lab.backup(p, "unchanged")
    os.utime(p / "large", (1600000000, 1600000000))
    lab.backup(p, "timestamp")
    (p / "large").chmod(0o400)
    lab.backup(p, "mode")
    q = populate(lab.stage())
    lab.backup(q, "random-default")
    r = populate(lab.stage())
    lab.backup(r, "random-grouped", group=True)
    lab.backup(r, "extra-tag", tag="category,special")
    s = populate(lab.stage())
    sid = lab.backup(s, "subset-tag", group=True)
    lab.restore(sid, s)
    snapshots = lab.finish()
    assert [row["parent_no"] for row in lab.rows] == [0, 1, 2, 3, 0, 5, 6, 7]
    assert [row["reads"] for row in lab.rows] == [129, 0, 1, 1, 129, 129, 0, 129]
    assert all(row["data_blobs"] == 0 for row in lab.rows[1:])
    assert len({tuple(x["paths"]) for x in snapshots.values()}) == 4
    assert len({tuple(x["tags"]) for x in snapshots.values()}) == 2


def compression(lab):
    p = lab.stage()
    (p/"text").write_bytes(b"sample value\n" * 160000)
    (p/"entropy").write_bytes(random.Random(13).randbytes(2*M))
    for setting in ("off", "auto", "max"):
        lab.new("compression_"+setting)
        lab.backup(p, "mixed", compression=setting)
        lab.finish()
    assert lab.results["compression_auto"][0]["packs"] < lab.results["compression_off"][0]["packs"]


def check_db(path, source):
    copy = sqlite3.connect(path)
    try:
        assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not copy.execute("PRAGMA foreign_key_check").fetchall()
        q = "SELECT * FROM samples ORDER BY id"
        assert all(a == b for a, b in zip(copy.execute(q), source.execute(q), strict=True))
    finally:
        copy.close()


def database(lab, mode):
    lab.new(mode)
    rng = random.Random(31)
    dbpath = lab.root / ("input-" + mode)
    db = sqlite3.connect(dbpath)
    db.execute("PRAGMA page_size=4096")
    assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
    db.execute("PRAGMA wal_autocheckpoint=0")
    db.execute("CREATE TABLE samples(id INTEGER PRIMARY KEY, value BLOB)")
    db.executemany("INSERT INTO samples VALUES(?,?)", ((i, rng.randbytes(3000)) for i in range(1536)))
    db.commit()
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    for event in ("seed", "repeated", "near", "scattered", "checkpoint", "holes", "vacuum"):
        if event in ("near", "scattered"):
            for i in range(24):
                db.execute("UPDATE samples SET value=? WHERE id=?",
                           (rng.randbytes(3000), i if event == "near" else i*64))
            db.commit()
        if event == "holes":
            db.execute("DELETE FROM samples WHERE id%7=0")  # generated scratch DB only
            db.commit()
        if event == "vacuum":
            db.execute("VACUUM")
        if event in ("checkpoint", "holes", "vacuum"):
            assert db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] == 0
        p = lab.stage()
        (p/"config").write_bytes(b"synthetic authentication and state")
        if mode in ("online", "identical_copy", "dual"):
            target = sqlite3.connect(p/"snapshot")
            db.backup(target, pages=64)
            target.close()
            if mode == "identical_copy":
                shutil.copyfile(p/"snapshot", p/"redundant")
        if mode in ("idle", "dual"):
            # No competing connection or write during stage. This is not a live-copy recipe.
            shutil.copyfile(dbpath, p/"base")
            wal = Path(str(dbpath)+"-wal")
            if wal.stat().st_size:
                shutil.copyfile(wal, p/"base-wal")
        sid = lab.backup(p, event)
        if event in ("scattered", "vacuum"):
            restored = lab.restore(sid, p)
            for file in ("snapshot", "base", "redundant"):
                if (restored/file).exists():
                    check_db(restored/file, db)
    db.close()
    lab.finish()
    assert lab.rows[1]["data_blobs"] == 0


def alternate_histories(lab):
    expected = micro()
    for short in (False, True):
        lab.new("held_only" if short else "full")
        recovered = [0]*4
        for job in range(5):
            for idx, cat in enumerate(CATS):
                if short and idx < 2 and job in (1, 3):
                    continue
                p = lab.stage(cat)
                (p/"persistent").write_bytes(random.Random(100+idx).randbytes(128*1024))
                (p/"generation").write_bytes(random.Random(1000+idx*10+job).randbytes(
                    128*1024 if idx == 0 else 128))
                (p/"config").write_text(f"synthetic {job}")
                if cat == "Music":
                    db = sqlite3.connect(p/"cache")
                    db.execute("CREATE TABLE queue(position INTEGER)")
                    db.execute("INSERT INTO queue VALUES(?)", (job,))
                    db.commit()
                    db.close()
                sid = lab.backup(p, f"{job}-{cat}", clock=f"2026-01-04 {10+job}:00:00")
                if job in (0, 2, 4):
                    recovered[idx] += 1
                    dest = lab.restore(sid, p)
                    if cat == "Music":
                        db = sqlite3.connect(dest/"cache")
                        assert db.execute("SELECT position FROM queue").fetchall() == [(job,)]
                        db.close()
        assert recovered == [3]*4
        assert len(lab.rows) == (sum(expected["retained"]) if short else 20)
        lab.finish()


def main():
    if not __debug__ or sys.argv[1:] or sys.platform != "linux" or os.geteuid() == 0:
        raise SystemExit("use non-root Linux, assertions on, no arguments")
    start = time.monotonic()
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=Path.cwd().resolve(), prefix="wd081-") as directory:
        root = Path(directory)
        assert root.resolve() == root and not any(root.iterdir())
        lab = Lab(root)
        staging(lab)
        compression(lab)
        for mode in ("online", "identical_copy", "idle", "dual"):
            database(lab, mode)
        assert [r["data_blobs"] for r in lab.results["online"]] == [
            r["data_blobs"] for r in lab.results["identical_copy"]]
        alternate_histories(lab)
    run = dict(python=sys.version.split()[0], sqlite=sqlite3.sqlite_version,
               elapsed=round(time.monotonic()-start, 2), restores=lab.restores,
               max_boundary_file_bytes=lab.peak)
    for label, who in (("driver", resource.RUSAGE_SELF), ("restic", resource.RUSAGE_CHILDREN)):
        usage = resource.getrusage(who)
        run[label] = dict(cpu_s=round(usage.ru_utime+usage.ru_stime, 2), maxrss_KiB=usage.ru_maxrss)
    print(json.dumps(dict(run=run, arms=lab.results), indent=2))


if __name__ == "__main__":
    main()
