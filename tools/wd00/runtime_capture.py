"""Capture only explicitly reviewed software bytes for a disposable image build."""
from email.parser import BytesHeaderParser
import gzip
import io
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import tarfile

from artifacts import OCI, Refuse, atomic_json, hash_file, json_file, need, private_dir, private_file, verify_oci
from images import verify_local

# Primary state, host/system secrets, process files and caches never belong in this layer.
FORBIDDEN = ("config", "data", "run", "var", "tmp", "root", "home", "proc", "sys", "dev",
             "media", "mnt", "backup", "etc/ssl/private", "etc/ssh", "etc/shadow", "etc/gshadow")
PACKAGE = re.compile(r"(?:^|/)(?:site|dist)-packages/[^/]+\.dist-info/METADATA$")


def canonical(name):
    name = name.removeprefix("./").lstrip("/").rstrip("/")
    p = PurePosixPath(name)
    need(name and str(p) == name and ".." not in p.parts and not any(c in name for c in "\r\n\0"),
         "Unsafe path in software inventory.")
    return name


def software_path(name):
    name = canonical(name)
    p = PurePosixPath(name)
    need(not any(name == item or name.startswith(item + "/") for item in FORBIDDEN)
         and not p.name.startswith(".wh.") and not any(
             part in {".env", ".ssh", ".storage", "__pycache__", "secrets.yaml"}
             or part.endswith((".sqlite", ".db", ".db-wal", ".db-shm", ".key", ".pem", ".pyc"))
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


def draft_review(delta):
    include, exclude = [], {}
    for path in sorted(delta):
        try:
            software_path(path)
        except Refuse:
            exclude[path] = "State, secret, volatile, or unsupported path. Verify this disposition."
        else:
            include.append(path)
    return {"changes": delta, "include": include, "exclude": exclude, "reviewed_no_secrets": False,
            "smoke_imports": ["homeassistant", "uvicorn", "starlette", "authlib"]}


def name_key(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def package_file(path):
    value = json_file(private_file(path))
    if "installed" in value:
        records = [(row["metadata"]["name"], row["metadata"]["version"]) for row in value["installed"]]
    else:
        records = list(value.items())
    result = {name_key(name): version for name, version in records}
    need(len(records) == len(result) and all(isinstance(v, str) and v for v in result.values()),
         "Review duplicate or invalid distribution inventory entries.")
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


def inspect_source(host, identifier, include, overlay=None):
    payload, packages = {}, {}
    with host.export_container(identifier) as source, tarfile.open(fileobj=source, mode="r|*") as tree:
        for item in tree:
            if item.name in (".", "./", "/"):
                continue
            name = canonical(item.name)
            if PACKAGE.search(name):
                need(item.isfile() and item.size <= 8 * 1024 * 1024, "Unexpected package metadata entry.")
                data = tree.extractfile(item).read()
                headers = BytesHeaderParser().parsebytes(data)
                need(headers["Name"] and headers["Version"], "Distribution metadata is incomplete.")
                key = name_key(headers["Name"])
                need(key not in packages, "More than one installed distribution uses the same name.")
                packages[key] = [headers["Version"], hashlib.sha256(data).hexdigest()]
                if name in include:
                    reader = io.BytesIO(data)
                else:
                    continue
            elif name in include:
                reader = tree.extractfile(item) if item.isfile() else None
            else:
                continue
            need(name not in payload, "Duplicate approved path in source filesystem.")
            if overlay is None:
                payload[name] = file_record(item, reader, name)
            else:
                record = file_record(item, None, name) if not item.isfile() else None
                item.name = name
                # Drop unrelated header data such as access timestamps and original path aliases.
                item.pax_headers = {key: value for key, value in item.pax_headers.items()
                                    if key.startswith(("SCHILY.xattr.", "SCHILY.acl.", "LIBARCHIVE.xattr."))}
                if item.isfile():
                    hashed = HashReader(reader)
                    overlay.addfile(item, hashed)
                    payload[name] = {"type": item.type.decode(), "mode": item.mode, "uid": item.uid, "gid": item.gid,
                                     "link": item.linkname, "attributes": item.pax_headers,
                                     "sha256": hashed.digest.hexdigest()}
                else:
                    overlay.addfile(item)
                    payload[name] = record
    need(set(payload) == set(include), "A required software path is absent from the source.")
    return payload, packages


def capture(host, identifier, metadata, version, review_path, baseline_path, live_path, destination):
    info = host.container(identifier)
    raw = verify_oci(metadata, version)
    need(info["Image"] in ["sha256:" + digest for digest in OCI[version]],
         "Capture source is not a container from the reviewed official base.")
    verify_local(host, info["Image"], {"ids": ["sha256:" + digest for digest in OCI[version]],
                                      "manifest": raw["manifest"], "version": version,
                                      "layers": raw["diff_ids"]},
                 identity=info["Image"], descriptor=(info.get("ImageManifestDescriptor") or {}).get("digest"))
    review = json_file(private_file(review_path))
    need(review.get("reviewed_no_secrets") is True, "Review the exact software bytes for secrets before capture.")
    delta = changed(host, identifier)
    need(review["changes"] == delta, "The reviewed diff differs from the current source.")
    imports = review["smoke_imports"]
    need("homeassistant" in imports and all(re.fullmatch(r"[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)*", name)
                                            for name in imports),
         "Specify reviewed Python import names for native qualification.")
    selected = [software_path(path) for path in review["include"]]
    excluded = {canonical(path): reason for path, reason in review["exclude"].items()}
    need(len(set(selected)) == len(selected) and not set(selected).intersection(excluded)
         and set(selected).union(excluded) == set(delta)
         and all(isinstance(reason, str) and reason.strip() for reason in excluded.values()),
         "Give every changed path an explicit, nonoverlapping software or exclusion disposition.")
    need(all(not re.search(r"(?:^|/)(?:site|dist)-packages/", name)
             or "__pycache__" in PurePosixPath(name).parts or name.endswith(".pyc")
             for name in excluded), "Installed package changes cannot be excluded except regenerated bytecode.")
    copied = sorted(path for path in selected if delta[path] != "D")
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
    tar_path = destination / "overlay.tar"
    with tarfile.open(tar_path, "x", format=tarfile.PAX_FORMAT) as overlay:
        payload, packages = inspect_source(host, identifier, copied, overlay)
    need({key: data[0] for key, data in packages.items()} == live,
         "Captured installed distributions differ from the complete private live inventory.")
    need(changed(host, identifier) == delta, "The source changed while software was captured.")
    base = json_file(metadata / "config.json")
    receipt = {"format": 1, "source": identifier, "version": version, "base": raw["image"],
               "base_layers": raw["diff_ids"], "launch": comparable(base["config"]),
               "diff": comparable(delta), "payload": payload, "deleted": deleted,
               "packages": comparable(packages), "smoke_imports": imports, "counts": counts,
               "overlay_sha256": hash_file(tar_path)}
    atomic_json(destination / "runtime.json", receipt)
    # The offline builder must attest the local base alias selected in FROM before use.
    removal = 'RUN ' + json.dumps(["/bin/rm", "-rf", "--", *("/" + p for p in deleted)]) + "\n" if deleted else ""
    (destination / "Dockerfile").write_text("ARG WD00_BASE\nFROM ${WD00_BASE}\n" + removal +
                                            ("ADD overlay.tar /\n" if copied else ""))
    (destination / ".dockerignore").write_text("*\n!Dockerfile\n!overlay.tar\n")
    return counts


def verify_source(host, identifier, receipt):
    need(receipt["format"] == 1 and identifier == receipt["source"]
         and comparable(changed(host, identifier)) == receipt["diff"],
         "Current runtime delta differs from the captured source.")
    payload, packages = inspect_source(host, identifier, receipt["payload"])
    need(payload == receipt["payload"] and comparable(packages) == receipt["packages"],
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
