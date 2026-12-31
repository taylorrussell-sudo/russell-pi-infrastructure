"""Linux offline lab. No arguments, existing repositories, caller data or remote backends."""
import hashlib
import json
import os
from pathlib import Path
import random
import resource
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

CATS = ("music-assistant", "home-assistant", "russell-calendar", "raspberry-pi-system")
M = 1 << 20


def sizes(root):
    length = allocated = 0
    for base, _, files in os.walk(root):
        for filename in files:
            try:
                st = (Path(base) / filename).lstat()
            except FileNotFoundError:  # ephemeral locks
                continue
            length += st.st_size
            allocated += st.st_blocks * 512
    return length, allocated


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").digest()


class Fixture:
    def __init__(self, root, binary):
        self.home = Path(tempfile.mkdtemp(dir=root))
        self.repo = self.home / "new"
        self.key = self.home / "secret"
        with self.key.open("xb") as file:
            file.write(secrets.token_hex(32).encode())
        self.binary = binary
        self.env = dict(HOME=str(self.home), TMPDIR=str(self.home), TZ="UTC",
                        GOMAXPROCS="1", GOMEMLIMIT="192MiB")
        assert not self.repo.exists() and self.home.parent == root
        self.run("init", "--repository-version", "2")
        self.identity = json.loads(self.run("cat", "config"))
        assert self.identity["version"] == 2 and len(self.identity["id"]) == 64

    def run(self, verb, *args, cwd=None):
        assert verb in {"init", "backup", "cat", "restore", "snapshots", "check"}
        assert self.repo.resolve() == self.home / "new"
        assert self.key.resolve() == self.home / "secret"
        assert not cwd or cwd.resolve().is_relative_to(self.home)
        cmd = [self.binary, "--repo", "local:" + str(self.repo), "--password-file",
               self.key, "--no-cache", verb, *args]
        return subprocess.run(cmd, env=self.env, cwd=cwd or self.home, check=True,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              timeout=90, text=True).stdout

    def stage(self, category):
        directory = Path(tempfile.mkdtemp(dir=self.home)) / category
        directory.mkdir()
        return directory

    def save(self, stage, hour, host="fixture", extra=False):
        before = sizes(self.repo)[0]
        out = self.run("backup", "--json", "--host", host, "--tag", stage.name,
                       *(["--tag", "special"] if extra else []),
                       "--time", f"2026-01-04 {hour:02d}:00:00", stage.name, cwd=stage.parent)
        info = json.loads(out.splitlines()[-1])
        assert info["message_type"] == "summary"
        sid = info["snapshot_id"]
        assert len(sid) == 64
        delta = sizes(self.repo)[0] - before
        return sid, dict(logical=info["total_bytes_processed"], packed=info["data_added_packed"],
                         new_plain=info["data_added"], data_blobs=info["data_blobs"],
                         repository_delta=delta)

    def recover(self, sid, stage):
        dest = Path(tempfile.mkdtemp(dir=self.home))
        self.run("restore", sid, "--target", dest, "--verify")
        recovered = dest / stage.name
        assert {p.relative_to(dest): digest(p) for p in dest.rglob("*") if p.is_file()} == {
            p.relative_to(stage.parent): digest(p) for p in stage.rglob("*") if p.is_file()}
        return recovered

    def check(self):
        assert self.identity == json.loads(self.run("cat", "config"))
        self.run("check", "--read-data")


def household(f):
    results = []
    ids = {}
    for job in range(3):
        for i, category in enumerate(CATS):
            stage = f.stage(category)
            (stage / "stable").write_bytes(random.Random(i).randbytes(M))
            (stage / "epoch").write_text(str(job))
            sid, row = f.save(stage, job * 5 + i, "old" if job == 0 else "new")
            ids[sid] = (job, stage)
            if job:
                assert row["data_blobs"] == int(i == 0)  # epoch shared across categories
            results.append(row)
    # An unrelated partial job, also tests a second tag.
    stage = f.stage(CATS[0])
    (stage / "partial").write_text("special")
    f.save(stage, 20, "new", True)
    groups = {}
    for key in ("host,paths", "host,tags,paths", "host,tags", "tags"):
        listing = json.loads(f.run("snapshots", "--json", "--group-by", key))
        groups[key] = len(listing)
        if key == "host,tags":
            assert sum("special" not in g["group_key"]["tags"] for g in listing) == 8
    assert list(groups.values()) == [13, 13, 9, 5]
    listing = json.loads(f.run("snapshots", "--json"))
    assert len(listing) == 13
    for row in listing:
        if row["id"] in ids:
            job, stage = ids[row["id"]]
            assert row["paths"] == [str(stage)] and row["tags"] == [stage.name]
            assert not row.get("parent")
            if job == 1:  # deliberately recover an earlier complete job
                assert (f.recover(row["id"], stage) / "epoch").read_text() == "1"
    assert len(ids) == 12 and set(ids) <= {row["id"] for row in listing}
    f.check()
    return dict(groups=groups, restored_categories=4,
                first_job={k: sum(r[k] for r in results[:4]) for k in results[0]},
                same_host_repeat={k: sum(r[k] for r in results[8:]) for k in results[0]})


def database(f, online):
    rng = random.Random(42)
    src = f.home / "source"
    db = sqlite3.connect(src)
    db.execute("PRAGMA page_size=4096")
    assert db.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
    db.execute("PRAGMA wal_autocheckpoint=0")
    db.execute("CREATE TABLE sample(id INTEGER PRIMARY KEY, payload BLOB)")
    db.executemany("INSERT INTO sample VALUES(?,?)",
                   ((i, rng.randbytes(3000)) for i in range(2048)))
    db.commit()
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    result = {}
    for hour, name in enumerate(("seed", "identical", "clustered", "distributed",
                                 "checkpoint", "rewrite")):
        if name in ("clustered", "distributed"):
            for i in range(32):
                db.execute("UPDATE sample SET payload=? WHERE id=?",
                           (rng.randbytes(3000), i if name == "clustered" else i*64))
            db.commit()
        if name == "checkpoint":
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        if name == "rewrite":
            db.execute("DELETE FROM sample WHERE id%11=0")
            db.commit()
            db.execute("VACUUM")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        stage = f.stage("db")
        if online:
            copy = sqlite3.connect(stage / "main")
            db.backup(copy, pages=128)
            copy.close()
        else:
            # Exactly one idle connection, no other writers or checkpoints during copy.
            shutil.copyfile(src, stage / "main")
            wal = f.home / "source-wal"
            if wal.exists() and wal.stat().st_size:
                shutil.copyfile(wal, stage / "main-wal")
        sid, row = f.save(stage, hour)
        result[name] = row
        if name == "identical":
            assert row["data_blobs"] == 0
        if name in ("distributed", "rewrite"):
            target = f.recover(sid, stage)
            restored = sqlite3.connect(target / "main")
            assert restored.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            query = "SELECT * FROM sample ORDER BY id"
            assert all(a == b for a, b in zip(db.execute(query), restored.execute(query), strict=True))
            restored.close()
    db.close()
    f.check()
    return result


def main():
    if not __debug__ or sys.argv[1:] or os.geteuid() == 0 or sys.platform != "linux":
        raise SystemExit("Use unprivileged Linux Python with assertions and no arguments")
    os.umask(0o077)
    binary = str(Path(shutil.which("restic") or "missing").resolve(strict=True))
    started = time.monotonic()
    report = {}
    with tempfile.TemporaryDirectory(prefix="wd08-", dir=Path.cwd().resolve()) as temp:
        root = Path(temp)
        assert root.resolve() == root and not any(root.iterdir())
        version = subprocess.check_output([binary, "version"], env={"HOME": temp}, text=True)
        assert version.startswith("restic 0.18.0 ")
        report.update(restic=version.strip(), python_version=sys.version.split()[0], sqlite=sqlite3.sqlite_version)
        stop = threading.Event()
        samples = []

        def sample():
            while not stop.is_set():
                samples.append(sizes(root)[1])
                stop.wait(.1)

        monitor = threading.Thread(target=sample)
        monitor.start()
        try:
            report["household"] = household(Fixture(root, binary))
            for mode in ("idle_wal", "online"):
                report[mode] = database(Fixture(root, binary), mode == "online")
        finally:
            stop.set()
            monitor.join()
        report["peak_sampled_file_allocation_bytes"] = max(*samples, sizes(root)[1])
    report["elapsed_s"] = round(time.monotonic() - started, 2)
    for label, who in (("python", resource.RUSAGE_SELF), ("children", resource.RUSAGE_CHILDREN)):
        usage = resource.getrusage(who)
        report[label] = dict(max_rss_KiB=usage.ru_maxrss, cpu_s=round(usage.ru_utime + usage.ru_stime, 2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
