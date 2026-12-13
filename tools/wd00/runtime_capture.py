"""Capture only explicitly reviewed software bytes for a disposable image build."""
from email.parser import BytesHeaderParser
import base64
import csv
import gzip
import io
import hashlib
import json
import os
import posixpath
from pathlib import Path, PurePosixPath
import re
import tarfile
import tempfile

from artifacts import HEX, OCI, Refuse, atomic_json, hash_file, json_file, need, private_dir, private_file, verify_oci
from images import verify_local

# Primary state, host/system secrets, process files and caches never belong in this layer.
FORBIDDEN = ("config", "data", "run", "var", "tmp", "root", "home", "proc", "sys", "dev",
             "media", "mnt", "backup", "etc/ssl/private", "etc/ssh", "etc/shadow", "etc/gshadow")
PACKAGE = re.compile(r"(?:^|/)(?:site|dist)-packages/[^/]+\.dist-info/METADATA$")
CERTIFI_BUNDLE = re.compile(r"(?:^|/)(?:site|dist)-packages/certifi/cacert\.pem$")
CERTIFI_RELEASE = "2026.11.20"
# certifi/cacert.pem from the SHA-256-verified PyPI wheel documented in the runbook.
CERTIFI_SHA256 = "bb92c6ac31c92f4f553bffd6bf093db02c858c23e111b0b4df9bafa3fdbe00d1"
CERTIFI_BYTES = 223646
CHUNK = 1024 * 1024
REVIEW_BYTES = re.compile(
    rb"-----BEGIN (?:[A-Z ]*PRIVATE KEY|OPENSSH PRIVATE KEY)-----"
    rb"|(?:password|access[_-]?token|client[_-]?secret|api[_-]?key)\s*[:=]\s*[\"'][A-Za-z0-9/+_.=-]{16,}[\"']"
    rb"|(?:gh[pousr]_[A-Za-z0-9]{30,}|AKIA[A-Z0-9]{16})", re.I)
SMOKE_IMPORTS = ("homeassistant", "ha_mcp", "mcp", "hyundai_kia_connect_api",
                 "lennoxs30api", "uvicorn", "starlette", "authlib")


def canonical(name):
    name = name.removeprefix("./").lstrip("/").rstrip("/")
    p = PurePosixPath(name)
    need(name and str(p) == name and ".." not in p.parts and not any(c in name for c in "\r\n\0"),
         "Unsafe path in software inventory.")
    return name


def software_path(name, *, allow_certifi=False):
    name = canonical(name)
    p = PurePosixPath(name)
    pem_parts = p.parts[:-1] if allow_certifi and CERTIFI_BUNDLE.search(name) else p.parts
    need(not any(name == item or name.startswith(item + "/") for item in FORBIDDEN)
         and not any(part.lower().endswith(".pem") for part in pem_parts)
         and not p.name.startswith(".wh.") and not any(
             part in {".env", ".ssh", ".storage", ".netrc", ".aws", ".git-credentials", "__pycache__", "secrets.yaml"}
             or part.endswith((".sqlite", ".db", ".db-wal", ".db-shm", ".key", ".pyc"))
             for part in p.parts), "A reviewed include is state, secret, volatile, or an unsafe path.")
    return name


def changed(host, identifier):
    result = {}
    for line in host.run("docker", "container", "diff", identifier, timeout=30).decode().splitlines():
        code, path = line.split(" ", 1)
        name = canonical(path)
        need(code in ("A", "C", "D") and name not in result, "Unsupported or duplicate Docker diff entry.")
        result[name] = code
    return result


def name_key(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def package_file(path):
    value = json_file(private_file(path))
    if "installed" in value:
        records = [(row["metadata"]["name"], row["metadata"]["version"]) for row in value["installed"]]
    else:
        records = list(value.items())
    result = {}
    for name, version in records:
        values = version if isinstance(version, list) else [version]
        need(values and all(isinstance(v, str) and v.strip() == v and v for v in values)
             and len(set(values)) == 1, "Package inventory contains conflicting or invalid versions.")
        key = name_key(name)
        need(key and key not in result, "Package inventory contains duplicate normalized names.")
        result[key] = values[0]
    return result


def comparable(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def file_record(member, stream, name):
    need(member.isfile() or member.isdir() or member.issym(),
         "Only regular files, directories and internal symlinks can be captured.")
    link = member.linkname
    if member.issym():
        # No link to a forbidden tree or path escaping the image.
        need(link and not link.startswith("/") and ".." not in PurePosixPath(link).parts,
             "Review unsupported absolute or parent symlinks before capture.")
        software_path(str(PurePosixPath(name).parent / link))
    attributes = {key: value for key, value in member.pax_headers.items()
                  if key.startswith(("SCHILY.xattr.", "SCHILY.acl.", "LIBARCHIVE.xattr."))}
    return {"type": member.type.decode(), "mode": member.mode, "uid": member.uid, "gid": member.gid,
            "link": link, "attributes": attributes,
            "sha256": hashlib.file_digest(stream, "sha256").hexdigest() if member.isfile() else None}


class HashReader:
    """Digest a file while tarfile streams the approved bytes into the build context."""
    def __init__(self, stream):
        self.stream = stream
        self.digest = hashlib.sha256()

    def read(self, size):
        data = self.stream.read(size)
        self.digest.update(data)
        return data


def audited_reader(stream, expected=None):
    """When copying, check each exact chunk before it can reach persistent staging."""
    pending = b""
    for index, chunk in enumerate(iter(lambda: stream.read(CHUNK), b"")):
        digest = hashlib.sha256(chunk).hexdigest()
        if expected is not None:
            need(index < len(expected) and expected[index] == digest,
                 "Software bytes changed after the content audit.")
        suspicious = bool(REVIEW_BYTES.search(pending + chunk))
        yield chunk, digest, suspicious
        pending = chunk[-512:]


class ReviewedReader:
    def __init__(self, stream, expected):
        self.chunks = audited_reader(stream, expected)
        self.buffer = bytearray()
        self.digest = hashlib.sha256()

    def read(self, size):
        while len(self.buffer) < size:
            item = next(self.chunks, None)
            if item is None:
                break
            self.buffer.extend(item[0])
        data = bytes(self.buffer[:size])
        del self.buffer[:size]
        self.digest.update(data)
        return data


def inspect_source(host, identifier, include, overlay=None, *, audit=None, approved=None, check_only=()):
    payload, packages = {}, {}
    with host.export_container(identifier) as source, tarfile.open(fileobj=source, mode="r|*") as tree:
        for item in tree:
            if item.name in (".", "./", "/"):
                continue
            name = canonical(item.name)
            reader = None
            if audit is not None and name.endswith("/RECORD") and PACKAGE.search(name[:-6] + "METADATA"):
                need(item.isfile() and item.size <= 16 * 1024 * 1024, "Unexpected distribution RECORD.")
                contents = tree.extractfile(item).read()
                root = PurePosixPath(name).parents[1]
                owner = str(PurePosixPath(name).parent)
                for fields in csv.reader(io.StringIO(contents.decode())):
                    if len(fields) != 3:
                        continue
                    path = posixpath.normpath(str(root / fields[0]))
                    if path in include and (fields[1].startswith("sha256=") or path == name):
                        audit["records"].setdefault(path, {})[owner] = fields[1]
                reader = io.BytesIO(contents)
            if PACKAGE.search(name):
                need(item.isfile() and item.size <= 8 * 1024 * 1024, "Unexpected package metadata entry.")
                data = tree.extractfile(item).read()
                headers = BytesHeaderParser().parsebytes(data)
                need(headers["Name"] and headers["Version"], "Distribution metadata is incomplete.")
                key = name_key(headers["Name"])
                need(key not in packages, "More than one installed distribution uses the same name.")
                packages[key] = [headers["Version"], hashlib.sha256(data).hexdigest()]
                if audit is not None and key == "certifi":
                    audit["certifi_metadata"] = name
                if name in include:
                    reader = io.BytesIO(data)
                else:
                    continue
            elif name in include:
                if reader is None and item.isfile():
                    reader = tree.extractfile(item)
            else:
                continue
            need(name not in payload, "Duplicate approved path in source filesystem.")
            if audit is not None and not item.isfile():
                try:
                    payload[name] = file_record(item, None, name)
                except Refuse:
                    payload[name] = {"unsupported": True, "type": item.type.hex(), "link": item.linkname}
                if payload[name].get("attributes"):
                    audit["flagged"].add(name)
            elif audit is not None:
                chunks, suspicious = [], False
                digest = hashlib.sha256()
                for data, checksum, flagged in audited_reader(reader):
                    chunks.append(checksum)
                    digest.update(data)
                    suspicious |= flagged
                payload[name] = file_record(item, io.BytesIO(), name)
                payload[name]["sha256"] = digest.hexdigest()
                audit["chunks"][name] = chunks
                if suspicious or any(payload[name]["attributes"].values()):
                    audit["flagged"].add(name)
            elif overlay is None or name in check_only:
                if isinstance(include, dict) and include[name].get("unsupported"):
                    payload[name] = {"unsupported": True, "type": item.type.hex(), "link": item.linkname}
                else:
                    payload[name] = file_record(item, reader, name)
            else:
                record = file_record(item, None, name) if not item.isfile() else None
                if approved is not None:
                    current = record if record is not None else file_record(item, io.BytesIO(), name)
                    need({k: v for k, v in current.items() if k != "sha256"}
                         == {k: v for k, v in include[name].items() if k != "sha256"},
                         "Software metadata changed after the content audit.")
                if CERTIFI_BUNDLE.search(name):
                    need(item.isfile() and item.size == CERTIFI_BYTES,
                         "Certifi bundle size or type differs from the pinned public artifact.")
                    bundle = reader.read(CERTIFI_BYTES)
                    need(hashlib.sha256(bundle).hexdigest() == CERTIFI_SHA256 and not REVIEW_BYTES.search(bundle),
                         "Certifi bundle bytes differ from the pinned public artifact.")
                    reader = io.BytesIO(bundle)
                item.name = name
                # Drop unrelated header data such as access timestamps and original path aliases.
                item.pax_headers = {key: value for key, value in item.pax_headers.items()
                                    if key.startswith(("SCHILY.xattr.", "SCHILY.acl.", "LIBARCHIVE.xattr."))}
                if item.isfile():
                    hashed = ReviewedReader(reader, approved[name]) if approved is not None else HashReader(reader)
                    overlay.addfile(item, hashed)
                    payload[name] = {"type": item.type.decode(), "mode": item.mode, "uid": item.uid, "gid": item.gid,
                                     "link": item.linkname, "attributes": item.pax_headers,
                                     "sha256": hashed.digest.hexdigest()}
                else:
                    overlay.addfile(item)
                    payload[name] = record
    need(set(payload) == set(include), "A required software path is absent from the source.")
    return payload, packages


def package_owners(records, payload):
    owners = {}
    for path, claims in records.items():
        exact = payload.get(path, {}).get("sha256")
        if exact and len(claims) == 1:
            owner, recorded = next(iter(claims.items()))
            encoded = "sha256=" + base64.urlsafe_b64encode(bytes.fromhex(exact)).decode().rstrip("=")
            if recorded == encoded or not recorded and path == f"{owner}/RECORD":
                owners[path] = owner
    return owners


def certifi_owner(path):
    return str(PurePosixPath(path).parents[1] / f"certifi-{CERTIFI_RELEASE}.dist-info")


def pinned_certifi(path, entry, owners, packages):
    return (entry.get("sha256") == CERTIFI_SHA256 and not entry.get("attributes")
            and owners.get(path) == certifi_owner(path)
            and packages.get("certifi", [None])[0] == CERTIFI_RELEASE)


def runtime_audit(host, identifier):
    delta = changed(host, identifier)
    eligible, excluded = {}, {}
    for path, change in delta.items():
        try:
            software_path(path, allow_certifi=change != "D")
        except Refuse:
            excluded[path] = ("Package path requires separate review"
                              if re.search(r"(?:^|/)(?:site|dist)-packages/", path)
                              and "__pycache__" not in PurePosixPath(path).parts and not path.endswith(".pyc")
                              else "Known state, volatile path, or credential store")
        else:
            eligible[path] = change
    audit = {"records": {}, "chunks": {}, "flagged": set()}
    payload, packages = inspect_source(host, identifier, {p for p in eligible if delta[p] != "D"}, audit=audit)
    owners = package_owners(audit["records"], payload)
    parents = {str(directory) for path in owners for directory in PurePosixPath(path).parents}
    exceptions = {}
    for path, change in eligible.items():
        entry = payload.get(path, {"deleted": True})
        reason = None
        if CERTIFI_BUNDLE.search(path):
            if (not pinned_certifi(path, entry, owners, packages) or path in audit["flagged"]
                    or audit.get("certifi_metadata") != f"{certifi_owner(path)}/METADATA"):
                reason = "Certifi bundle lacks exact public bytes or a matching installed Certifi RECORD"
        elif entry.get("unsupported") or path in audit["flagged"]:
            reason = "Unsupported metadata or possible secret"
        elif path not in owners and not (path in parents and entry.get("type") == tarfile.DIRTYPE.decode()):
            reason = "No matching package RECORD; review bytes or deletion"
        if reason:
            exceptions[path] = {"reason": reason, "fingerprint": comparable([path, change, entry])}
    need(changed(host, identifier) == delta, "The source changed while software was audited.")
    return {"format": 2, "source": identifier, "changes": delta, "excluded": excluded,
            "payload": payload, "deleted": sorted(path for path in eligible if delta[path] == "D"),
            "owners": owners, "exceptions": exceptions, "chunks": audit["chunks"],
            "packages": packages}


def capture(host, identifier, metadata, version, review_path, baseline_path, live_path, destination,
            audit_sha256, approvals_path=None):
    info = host.container(identifier)
    raw = verify_oci(metadata, version)
    need(info["Image"] in ["sha256:" + digest for digest in OCI[version]],
         "Capture source is not a container from the reviewed official base.")
    verify_local(host, info["Image"], {"ids": ["sha256:" + digest for digest in OCI[version]],
                                      "manifest": raw["manifest"], "version": version,
                                      "layers": raw["diff_ids"]},
                 identity=info["Image"], descriptor=(info.get("ImageManifestDescriptor") or {}).get("digest"))
    audited = private_file(review_path).read_bytes()
    need(re.fullmatch(HEX, audit_sha256) and hashlib.sha256(audited).hexdigest() == audit_sha256,
         "The approved audit SHA-256 differs from the exact private report.")
    review = json.loads(audited)
    need(review.get("format") == 2 and review.get("source") == identifier,
         "Create a fingerprinted runtime audit for this source first.")
    delta = changed(host, identifier)
    need(review["changes"] == delta, "The reviewed diff differs from the current source.")
    need("Package path requires separate review" not in review["excluded"].values(),
         "A protected package path requires separate review before capture.")
    approvals = json_file(private_file(approvals_path)) if approvals_path else {}
    need(set(approvals) == set(review["exceptions"]), "Resolve each private audit exception by exact fingerprint.")
    retained = set(review["payload"]) | set(review["deleted"])
    need(retained.isdisjoint(review["excluded"]) and retained | set(review["excluded"]) == set(delta),
         "Audit dispositions do not cover the complete runtime diff.")
    for path in retained:
        if CERTIFI_BUNDLE.search(path):
            need(delta[path] != "D" and path not in review["exceptions"]
                 and pinned_certifi(path, review["payload"][path], review["owners"], review["packages"]),
                 "Only the pinned public Certifi bundle with a matching installed RECORD may be captured.")
    check_only = {}
    for path, decision in approvals.items():
        entry = review["payload"].get(path, {"deleted": True})
        need(decision["fingerprint"] == review["exceptions"][path]["fingerprint"]
             == comparable([path, delta[path], entry]) and decision["reason"].strip()
             and decision["action"] in ("include", "exclude"), "An exception approval differs from the audited bytes.")
        if decision["action"] == "exclude":
            need(not re.search(r"(?:^|/)(?:site|dist)-packages/", path),
                 "An installed package change cannot be manually excluded.")
            retained.remove(path)
            if path in review["payload"]:
                check_only[path] = entry
        else:
            need(not entry.get("unsupported"), "Unsupported software needs an explicit alternative before capture.")
    selected = {software_path(path, allow_certifi=True) for path in retained}
    copied = {path: review["payload"][path] for path in selected if delta[path] != "D"}
    deleted = sorted(path for path in selected if delta[path] == "D")
    need(copied or deleted, "There is no approved software delta to capture.")
    need(all(not PurePosixPath(path).is_relative_to(m["Destination"].lstrip("/"))
             and (path not in deleted or not PurePosixPath(m["Destination"].lstrip("/")).is_relative_to(path))
             for path in selected for m in info["Mounts"]),
         "A selected path overlaps a mounted volume.")
    before, live = package_file(baseline_path), package_file(live_path)
    counts = {"base": len(before), "live": len(live), "added": len(live.keys() - before.keys()),
              "modified": sum(before[k] != live[k] for k in before.keys() & live.keys()),
              "removed": len(before.keys() - live.keys())}
    destination = private_dir(destination)
    need(not any(destination.iterdir()), "Capture needs an empty owner-only build context.")
    base = json_file(metadata / "config.json")
    with tempfile.TemporaryDirectory(prefix=".capture-", dir=destination.parent) as directory:
        stage = Path(directory)
        tar_path = stage / "overlay.tar"
        with tarfile.open(tar_path, "x", format=tarfile.PAX_FORMAT) as overlay:
            payload, packages = inspect_source(host, identifier, copied | check_only, overlay,
                                               approved=review["chunks"], check_only=check_only)
        need(payload == copied | check_only and packages == review["packages"],
             "Software bytes, metadata or package inventory changed after the content audit.")
        need({key: data[0] for key, data in packages.items()} == live,
             "Captured installed distributions differ from the complete private live inventory.")
        need(changed(host, identifier) == delta, "The source changed while software was captured.")
        receipt = {"format": 1, "source": identifier, "version": version, "base": raw["image"],
                   "base_layers": raw["diff_ids"], "launch": comparable(base["config"]),
                   "diff": comparable(delta), "payload": copied, "deleted": deleted, "excluded": check_only,
                   "packages": comparable(packages), "smoke_imports": SMOKE_IMPORTS, "counts": counts,
                   "overlay_sha256": hash_file(tar_path), "audit": audit_sha256}
        atomic_json(stage / "runtime.json", receipt)
        removal = 'RUN ' + json.dumps(["/bin/rm", "-rf", "--", *("/" + p for p in deleted)]) + "\n" if deleted else ""
        (stage / "Dockerfile").write_text("ARG WD00_BASE\nFROM ${WD00_BASE}\n" + removal +
                                        ("ADD overlay.tar /\n" if copied else ""))
        (stage / ".dockerignore").write_text("*\n!Dockerfile\n!overlay.tar\n")
        host.run("sync", "-f", stage, timeout=120)
        os.replace(stage, destination)
        host.run("sync", "-f", destination.parent, timeout=120)
    return counts


def verify_source(host, identifier, receipt):
    need(receipt["format"] == 1 and identifier == receipt["source"]
         and comparable(changed(host, identifier)) == receipt["diff"],
         "Current runtime delta differs from the captured source.")
    expected = receipt["payload"] | receipt.get("excluded", {})
    payload, packages = inspect_source(host, identifier, expected)
    need(payload == expected and comparable(packages) == receipt["packages"],
         "Current software bytes or installed distributions changed after capture.")


def verify_image_delta(archive, receipt):
    need(receipt["format"] == 1, "Unsupported runtime capture receipt.")
    added = {}
    removed = set()
    with tarfile.open(archive, "r:*") as bundle:
        with bundle.extractfile("manifest.json") as source:
            entry, = json.load(source)
        with bundle.extractfile(entry["Config"]) as source:
            config = json.load(source)
        prefix = receipt["base_layers"]
        need(config["rootfs"]["diff_ids"][:len(prefix)] == prefix
             and len(entry["Layers"]) == len(config["rootfs"]["diff_ids"])
             and comparable(config["config"]) == receipt["launch"],
             "Captured image changed the pinned base lineage or inherited image launch settings.")
        for layer, diff_id in zip(entry["Layers"][len(prefix):], config["rootfs"]["diff_ids"][len(prefix):]):
            member = bundle.getmember(layer)
            need(member.isfile() and layer == canonical(layer), "Unsafe Docker layer entry.")
            with bundle.extractfile(member) as raw:
                magic = raw.read(4)
                raw.seek(0)
                need(magic != b"\x28\xb5\x2f\xfd", "Zstandard capture layer needs a qualified audit path.")
                stream = gzip.GzipFile(fileobj=raw) if magic.startswith(b"\x1f\x8b") else raw
                audited = HashReader(stream)
                with tarfile.open(fileobj=audited, mode="r|") as contents:
                    for member in contents:
                        if member.name in (".", "./", "/"):
                            continue
                        name = canonical(member.name)
                        path = PurePosixPath(name)
                        if path.name.startswith(".wh."):
                            need(member.isfile() and member.size == 0 and path.name != ".wh..wh..opq",
                                 "An unaudited opaque directory appears in the captured image.")
                            target = str(path.parent / path.name[4:])
                            need(target in receipt["deleted"] and target not in removed,
                                 "Captured image contains an unreviewed deletion.")
                            removed.add(target)
                        else:
                            need(name in receipt["payload"] and name not in added,
                                 "Captured image includes an unreviewed path or duplicate layer entry.")
                            added[name] = file_record(member, contents.extractfile(member) if member.isfile() else None,
                                                      name)
                while audited.read(1024 * 1024):
                    pass
                need(diff_id == "sha256:" + audited.digest.hexdigest(),
                     "Captured layer bytes do not match the selected uncompressed digest.")
    need(added == receipt["payload"] and removed == set(receipt["deleted"]),
         "Captured image bytes, ownership, metadata or deletion set differ from the approved software.")


def qualifying_pin(host, reference, archive, receipt):
    from images import verify_archive

    identifier, selected = host.image_details(reference)
    with tarfile.open(archive, "r:*") as bundle:
        with bundle.extractfile("manifest.json") as source:
            item, = json.load(source)
        with bundle.extractfile(item["Config"]) as source:
            raw = source.read(8 * 1024 * 1024 + 1)
    need(len(raw) <= 8 * 1024 * 1024, "Captured configuration is too large.")
    config = "sha256:" + hashlib.sha256(raw).hexdigest()
    layers = selected["RootFS"]["Layers"]
    expected = {"ids": [identifier, config], "config": config, "manifest": None,
                "version": receipt["version"], "layers": layers}
    verify_local(host, reference, expected, identity=identifier)
    verify_archive(archive, expected)
    verify_image_delta(archive, receipt)
    return {"recovery": {"id": identifier, "config": config, "layers": layers}}
