"""Rebuild the 0.3.2 bill of materials and pre-session evidence from Git and HTTP."""

import base64
import hashlib
import json
import re
import subprocess
from pathlib import Path

from served import BASE, FROZEN, PATCH, EXPERT, OVERVIEW_REVIEW, OVERVIEW, entities
from test_renderer import BRIDGE, COMPONENT, REPO, digest, view

ACCESS = Path(__file__).resolve().parents[1]
PREVIOUS = "805af2417b365f61787d9d075e12077027d5e971"
PACKAGE = "351a26cb5b036889755184cb5839837c4046aa3c"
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
    if digest(code) != "994bda539970c8aff5923b9fc74b04653e7a52d88d366bfa3085e319a54ab6d4":
        raise ValueError("Historical compiler drift")
    old = {}
    exec(compile(code, "view-0.3.1", "exec"), old)
    assert blob(PREVIOUS, str((COMPONENT / "bridge.js").relative_to(ACCESS))) == BRIDGE.encode()
    assert len(view.RENDERERS) == 10
    for version, rev in (("0.6.0", BASE), ("0.7.0", FROZEN), ("0.7.1", PATCH), ("0.7.2", EXPERT), ("0.8.0", OVERVIEW)):
        for flag, (html, js) in entities(REPO, rev).items():
            enabled = flag == "on"
            after = view.compile_view(html, js, BRIDGE)
            try:
                before = old["compile_view"](html, js, BRIDGE)
            except ValueError as exc:
                assert rev == OVERVIEW and str(exc) == "Unsupported Mountain release"
                before = None
            else:
                assert rev != OVERVIEW and before == after
            assert ('<body data-live data-whitewater-webcams>' in after) == enabled
            offer = enabled and rev != BASE
            assert ('<meta name="mountain-time-lapse"' in after) == offer
            yield dict(
                mountain=version, application=rev, webcams=enabled, host_confirmation=offer,
                html_bytes=len(html), html_sha256=digest(html), script_bytes=len(js),
                script_sha256=digest(js), accepted_by_0_3_1=before is not None,
                previous_template_sha256=digest(before.encode()) if before else None,
                template_sha256=digest(after.encode()), template_bytes=len(after.encode()),
                script_sha256_base64=scripts(after),
            )


def manifest():
    paths = ("custom_components", "frontend")
    previous = blob(PREVIOUS, "release/0.3.1/manifest.json")
    assert digest(previous) == "991e5b33ac0120c493a059958d231616e3dd64d5f18eafbacc4c784f0866076b"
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
    assert json.loads(blob(PACKAGE, COMPILER.replace("view.py", "manifest.json")))["version"] == "0.3.2"
    return dict(
        version="0.3.2", base=PREVIOUS, package_commit=PACKAGE,
        previous_version=prior["version"], previous_package_commit=prior["package_commit"],
        previous_manifest_sha256=digest(previous),
        previous_git_archive_tar_sha256=prior["git_archive_tar_sha256"],
        mountain_review=OVERVIEW_REVIEW, mountain_merge=OVERVIEW,
        resource=dict(type="module", url="/local/russell-wall-whitewater.js?v=0.3.0"),
        install_root="/config",
        metadata="Preserve each verified 0.3.1 file's numeric UID, GID and mode exactly. Stop on drift.",
        git_archive_tar_sha256=digest(git("archive", "--format=tar", PACKAGE, *paths)),
        installed=files, renderers=list(matrix()),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    print(json.dumps(manifest(), indent=2))
