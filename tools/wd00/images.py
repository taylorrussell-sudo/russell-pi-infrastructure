"""Keep local Docker IDs distinct from the OCI platform config and diff IDs."""
import hashlib
import json
from pathlib import PurePosixPath
import re
import tarfile

from artifacts import HEX, OCI, ROLES, need, verify_oci


def is_digest(value):
    return isinstance(value, str) and re.fullmatch("sha256:" + HEX, value) is not None


def pin(support, endpoint):
    version = ROLES[endpoint["role"]][0]
    official = verify_oci(support / "oci" / version, version)
    known = ["sha256:" + item for item in OCI[version]]
    if endpoint["image"] in known:
        return {"version": version, "ids": known, "config": official["image"],
                "manifest": official["manifest"], "layers": official["diff_ids"]}
    qualified = endpoint["qualified"]
    need(qualified["id"] == endpoint["image"] and is_digest(qualified["config"])
         and qualified["layers"] and all(map(is_digest, qualified["layers"])),
         "The effective image needs an independently qualified config and layer list.")
    manifest = qualified.get("manifest")
    ids = list({qualified["id"], qualified["config"]})
    if manifest is not None:
        need(is_digest(manifest), "Invalid qualified platform manifest.")
        ids.append(manifest)
    return {"version": version, "ids": sorted(ids), "config": qualified["config"],
            "manifest": manifest, "layers": qualified["layers"]}


def verify_local(host, reference, expected, *, identity=None, descriptor=None):
    image_id, selected = host.image_details(reference)
    need(image_id in expected["ids"] and (identity is None or image_id == identity)
         and selected["Os"] == "linux" and selected["Architecture"] == "arm64"
         and selected["Config"]["Labels"]["io.hass.version"] == expected["version"]
         and selected["RootFS"]["Layers"] == expected["layers"],
         "Docker image or selected ARM64 config/layers differ from the immutable pin.")
    if descriptor is not None and expected["manifest"] is not None:
        need(descriptor == expected["manifest"], "Container platform manifest differs from the ARM64 pin.")
    return image_id


def verify_archive(archive, expected):
    """Record the exact config from Docker's platform-filtered archive without extracting it."""
    with tarfile.open(archive, "r:*") as bundle:
        def read(name):
            path = PurePosixPath(name)
            need(not path.is_absolute() and ".." not in path.parts, "Invalid archive metadata path.")
            member = bundle.getmember(name)
            need(member.isfile() and member.size <= 8 * 1024 * 1024,
                 "Invalid archive metadata file.")
            with bundle.extractfile(member) as stream:
                return stream.read()

        entry, = json.loads(read("manifest.json"))
        need(not entry.get("RepoTags"), "Archive must not restore mutable repository tags.")
        raw = read(entry["Config"])
        need("sha256:" + hashlib.sha256(raw).hexdigest() == expected["config"],
             "Archive does not contain the pinned ARM64 image configuration.")
        info = json.loads(raw)
        need(info["rootfs"]["diff_ids"] == expected["layers"] and info["architecture"] == "arm64"
             and info["os"] == "linux", "Archive platform or layer identities differ.")


def import_archive(host, archive, expected, *, clean=False):
    verify_archive(archive, expected)
    before = host.image_ids()
    need(not clean or before.isdisjoint(expected["ids"]),
         "Use an isolated store without any of the known image identities.")
    host.load(archive)
    after = host.image_ids()
    candidates = after.intersection(expected["ids"])
    need(before.issuperset(after - set(expected["ids"])),
         "Archive import introduced an unrecognized image identity.")
    for identifier in sorted(candidates):
        verify_local(host, identifier, expected, identity=identifier)
    need(candidates, "Offline import did not produce a recognized immutable identity.")
    return sorted(candidates)
