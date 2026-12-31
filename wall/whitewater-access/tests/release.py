"""Rebuild the 0.3.1 bill of materials and pre-session evidence from Git and HTTP."""

import base64
import hashlib
import json
import re
import subprocess
from pathlib import Path

from served import BASE, FROZEN, PATCH, EXPERT, EXPERT_REVIEW, EXPERT_MERGE, entities
from test_renderer import BRIDGE, COMPONENT, REPO, digest, view

ACCESS = Path(__file__).resolve().parents[1]
PREVIOUS = "b1773080d21ecc7ad326be366b007474330a618e"
PACKAGE = "2b8e58694cf31d1ddd24edc429220b258b01a0ec"
COMPILER = "custom_components/russell_wall_whitewater/view.py"


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ACCESS)


def blob(rev, name):
    return git("show", f"{rev}:wall/whitewater-access/{name}")


def scripts(template):
    hashes = [
        base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()
        for s in re.findall(r"<script>(.*?)</script>", template, re.S)
    ]
    assert len(hashes) == 5 and hashes == re.findall("'sha256-([^']+)'", template)
    return hashes


def matrix():
    # Execute only the reviewed historical compiler after verifying its bytes.
    code = blob(PREVIOUS, COMPILER)
    if digest(code) != "4eaaa65c3fb555cfc10bca38c11bf1cfc422ed07c95fbd9e72e08edb5db3662b":
        raise ValueError("Historical compiler drift")
    old = {}
    exec(compile(code, "view-0.3.0", "exec"), old)
    assert blob(PREVIOUS, str((COMPONENT / "bridge.js").relative_to(ACCESS))) == BRIDGE.encode()
    assert len(view.RENDERERS) == 8
    for version, rev in (("0.6.0", BASE), ("0.7.0", FROZEN), ("0.7.1", PATCH), ("0.7.2", EXPERT)):
        for flag, (html, js) in entities(REPO, rev).items():
            enabled = flag == "on"
            after = view.compile_view(html, js, BRIDGE)
            try:
                before = old["compile_view"](html, js, BRIDGE)
            except ValueError as exc:
                assert rev == EXPERT and str(exc) == "Unsupported Mountain release"
                before = None
            else:
                assert rev != EXPERT and before == after
            assert ('<body data-live data-whitewater-webcams>' in after) == enabled
            offer = enabled and rev != BASE
            assert ('<meta name="mountain-time-lapse"' in after) == offer
            yield dict(
                mountain=version, application=rev, webcams=enabled, host_confirmation=offer,
                html_bytes=len(html), html_sha256=digest(html), script_bytes=len(js),
                script_sha256=digest(js), accepted_by_0_3_0=before is not None,
                previous_template_sha256=digest(before.encode()) if before else None,
                template_sha256=digest(after.encode()), template_bytes=len(after.encode()),
                script_sha256_base64=scripts(after),
            )


def manifest():
    paths = ("custom_components", "frontend")
    previous = blob(PREVIOUS, "release/0.3.0/manifest.json")
    assert digest(previous) == "2a032a515db3765cb6b9733baa749b2dfc1da306249d3bf8f7020a5afc702523"
    prior = json.loads(previous)
    files = {}
    for path in git("ls-tree", "-r", "--name-only", PACKAGE, *paths).decode().splitlines():
        body = blob(PACKAGE, path)
        assert (ACCESS / path).read_bytes() == body
        files[path.replace("frontend/", "www/")] = dict(
            previous_sha256=digest(blob(PREVIOUS, path)), sha256=digest(body), bytes=len(body)
        )
    assert files.keys() == prior["installed"].keys()
    for path, row in files.items():
        assert row["previous_sha256"] == prior["installed"][path]["sha256"]
        assert (row["sha256"] != row["previous_sha256"]) == (Path(path).name in {"manifest.json", "view.py"})
    assert json.loads(blob(PACKAGE, COMPILER.replace("view.py", "manifest.json")))["version"] == "0.3.1"
    return dict(
        version="0.3.1", base=PREVIOUS, package_commit=PACKAGE,
        previous_version=prior["version"], previous_package_commit=prior["package_commit"],
        previous_manifest_sha256=digest(previous),
        previous_git_archive_tar_sha256=prior["git_archive_tar_sha256"],
        mountain_review=EXPERT_REVIEW, mountain_merge=EXPERT_MERGE,
        resource=dict(type="module", url="/local/russell-wall-whitewater.js?v=0.3.0"),
        install_root="/config",
        metadata="Preserve each verified 0.3.0 file's numeric UID, GID and mode exactly. Stop on drift.",
        git_archive_tar_sha256=digest(git("archive", "--format=tar", PACKAGE, *paths)),
        installed=files, renderers=list(matrix()),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    print(json.dumps(manifest(), indent=2))
