"""Private filesystem and public OCI validation for WD-00."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import stat
import tempfile


class Refuse(Exception):
    """Failure with a message suitable for public diagnostics."""


ROLES = {
    "A": ("2026.10.2", "9.2.0"),
    "B": ("2026.12.2", "9.2.0"),
    "C": ("2026.12.2", "9.5.0"),
}
OCI = {
    "2026.10.2": (
        "33afb0659d786213264c2211f8d91c5fe87461c56eba6a3a546eb05fc71e89f4",
        "1edf9ce6c140826cdfcd6358802cf3466e38045cd7ed62ccf42c78980ff937ae",
        "e993d746d4b722f844d8791caa28c4bce66507c87dcc11b4d3fa13e61c05ade0",
    ),
    "2026.12.2": (
        "03c0f60f78b6957be16883a996aca11ba3b8bb9cdde4110e6f926a85cdcb2c6d",
        "4003b64579a9a0a585f141ae49a4213d92fa808af47813c8ea7f40bffeba824f",
        "ed6d4eeea3c146fba1bbd7fc9659b0ff9f03ac63f2ecc934aac9d231fc20a5e7",
    ),
}
HEX = r"[0-9a-f]{64}"


def need(condition, message):
    if not condition:
        raise Refuse(message)


def hash_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def json_file(path):
    return json.loads(path.read_bytes())


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_bytes(path, data, *, mode=0o600, owner=None, xattrs=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            if owner is not None:
                os.fchown(stream.fileno(), *owner)
            os.fchmod(stream.fileno(), mode)
            for name, value in (xattrs or {}).items():
                os.setxattr(stream.fileno(), name, value)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
            sync_dir(path.parent)
        finally:
            temporary.unlink(missing_ok=True)


def atomic_json(path, data):
    atomic_bytes(path, json.dumps(data, sort_keys=True).encode() + b"\n")


def absolute_dir(value):
    path = Path(value)
    need(path.is_absolute() and path.resolve() == path and path.is_dir() and
         str(path) == str(value) and path != Path("/"),
         "Use an existing canonical directory with no symlink components.")
    return path


def private_dir(value):
    path = absolute_dir(value)
    info = path.stat()
    need(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
         "Private directory must be owned by the invoking UID with mode 0700.")
    return path


def private_file(value):
    path = Path(value)
    info = path.lstat()
    need(path.is_absolute() and path.resolve() == path and stat.S_ISREG(info.st_mode)
         and info.st_nlink == 1 and info.st_uid == os.geteuid()
         and not info.st_mode & 0o077, "Private file must be owner-only and unlinked.")
    return path


def relative(value):
    path = PurePosixPath(value)
    need(bool(path.parts) and not path.is_absolute() and ".." not in path.parts
         and str(path) == value, "Invalid relative path.")
    return path


def disjoint(left, right):
    return not (left.is_relative_to(right) or right.is_relative_to(left))


def mount_paths():
    """Linux mountinfo escapes whitespace and backslashes in mount points."""
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        raw = line.split()[4]
        yield Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), raw))


def tree_hash(root, owners=None):
    """Hash data, ownership, modes, xattrs, symlinks and hard-link relationships."""
    root = absolute_dir(root)
    need(all(not p.is_relative_to(root) or p == root for p in mount_paths()),
         "Nested mount in a checkpoint tree.")
    digest = hashlib.sha256()
    links = {}

    def add(path):
        info = path.lstat()
        mode = info.st_mode
        name = str(path.relative_to(root))
        if owners is not None:
            need(info.st_uid in owners, "Unexpected file owner in configuration tree.")
        attributes = {
            key: os.getxattr(path, key, follow_symlinks=False).hex()
            for key in sorted(os.listxattr(path, follow_symlinks=False))
        }
        record = [name, mode, info.st_uid, info.st_gid, attributes]
        if stat.S_ISREG(mode):
            first, seen, total = links.get(info.st_ino, (name, 0, info.st_nlink))
            links[info.st_ino] = (first, seen + 1, total)
            record.extend((first, hash_file(path)))
        elif stat.S_ISLNK(mode):
            target = os.readlink(path)
            need(not os.path.isabs(target) and path.resolve(strict=True).is_relative_to(root),
                 "Symlink target escapes or is absent from the checkpoint tree.")
            record.append(target)
        else:
            need(stat.S_ISDIR(mode), "Unsupported special file in checkpoint tree.")
        digest.update(json.dumps(record, sort_keys=True).encode() + b"\n")
        if stat.S_ISDIR(mode):
            for child in sorted(path.iterdir()):
                add(child)

    add(root)
    need(all(seen == total for _, seen, total in links.values()),
         "A hard link reaches outside the checkpoint tree.")
    return digest.hexdigest()


def sqlite_check(root, recorder, *, full=False, watermark=None):
    """Open a scratch copy so SQLite cannot alter the stopped original or its WAL."""
    db = root / relative(recorder)
    sidecar = db.with_name(db.name + "-wal")
    need(db.is_file() and db.resolve() == db, "Recorder database is missing or a symlink.")
    need(not sidecar.is_symlink() and (not sidecar.exists() or sidecar.is_file()),
         "Recorder WAL must be a regular file.")
    with tempfile.TemporaryDirectory(dir=root.parent, prefix=".recorder-") as scratch:
        copy = Path(scratch) / "recorder.db"
        shutil.copyfile(db, copy)
        if sidecar.exists():
            shutil.copyfile(sidecar, copy.with_suffix(".db-wal"))
        with closing(sqlite3.connect(copy.as_uri() + "?mode=ro", uri=True)) as connection:
            check = "integrity_check" if full else "quick_check"
            need(connection.execute(f"PRAGMA {check}").fetchall() == [("ok",)],
                 "Recorder integrity check failed.")
            schema = connection.execute("SELECT max(schema_version) FROM schema_changes").fetchone()[0]
            connection.execute("SELECT 1 FROM states LIMIT 1").fetchone()
            need(isinstance(schema, int) and schema > 0, "Recorder schema is missing.")
            if watermark is None:
                return schema
            latest = connection.execute(
                "SELECT state_id, last_updated_ts FROM states ORDER BY state_id DESC LIMIT 1"
            ).fetchone()
            need(latest is not None and all(item is not None for item in latest),
                 "Recorder has no qualifying history row.")
            if watermark:
                prior = connection.execute(
                    "SELECT last_updated_ts FROM states WHERE state_id = ?", (watermark[0],)
                ).fetchone()
                need(prior == (watermark[1],) and latest[0] > watermark[0] and latest[1] > watermark[1],
                     "Recorder history or new persisted writes were not demonstrated.")
            return schema, list(latest)


def verify_oci(directory, version, identities=None):
    expected = (identities or OCI)[version]
    raw = [(directory / name).read_bytes() for name in ("index.json", "manifest.json", "config.json")]
    need(tuple(hashlib.sha256(item).hexdigest() for item in raw) == expected,
         "OCI content does not match the pinned digests.")
    index, manifest, config = map(json.loads, raw)
    index_type = "application/vnd.oci.image.index.v1+json"
    manifest_type = "application/vnd.oci.image.manifest.v1+json"
    config_type = "application/vnd.oci.image.config.v1+json"
    need(index["schemaVersion"] == manifest["schemaVersion"] == 2
         and index["mediaType"] == index_type and manifest["mediaType"] == manifest_type,
         "Unexpected OCI index or manifest format.")
    children = [item for item in index["manifests"]
                if item["platform"].get("os") == "linux"
                and item["platform"].get("architecture") == "arm64"]
    need(len(children) == 1
         and children[0]["digest"] == "sha256:" + expected[1]
         and children[0]["size"] == len(raw[1]) and children[0]["mediaType"] == manifest_type,
         "OCI ARM64 descriptor does not match the pinned manifest.")
    desc = manifest["config"]
    need(desc["digest"] == "sha256:" + expected[2] and desc["size"] == len(raw[2])
         and desc["mediaType"] == config_type and config["os"] == "linux"
         and config["architecture"] == "arm64"
         and config["config"]["Labels"]["io.hass.version"] == version,
         "OCI config platform, release or identity mismatch.")
    layers = manifest["layers"]
    diff_ids = config["rootfs"]["diff_ids"]
    need(layers and len(layers) == len(diff_ids)
         and all(re.fullmatch("sha256:" + HEX, item) for item in diff_ids)
         and all(re.fullmatch("sha256:" + HEX, d["digest"]) and type(d["size"]) is int
                 and d["size"] > 0 for d in layers), "Invalid OCI layer descriptors.")
    return {"index": "sha256:" + expected[0], "manifest": "sha256:" + expected[1],
            "image": "sha256:" + expected[2], "compressed_bytes": sum(d["size"] for d in layers),
            "layers": len(layers), "diff_ids": diff_ids}
