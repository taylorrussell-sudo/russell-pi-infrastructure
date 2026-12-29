"""Rebuild the 0.3.0 bill of materials and pre-session evidence from Git and HTTP."""

import base64
import hashlib
import json
import re
import subprocess
from pathlib import Path

from served import BASE, FROZEN, PATCH, entities
from test_renderer import BRIDGE, COMPONENT, REPO, digest, view

ACCESS = Path(__file__).resolve().parents[1]
PREVIOUS = "a367ec0220c260a00639d1f82ea3f8102f69f872"
PACKAGE = "3695460f9b3723e33ee6216bf2a499fc5b51a9bd"
COMPILER = "custom_components/russell_wall_whitewater/view.py"
PATCH_EXPECTED = {
    "off": "671928f2047bfafd5e516906ec8b03e62f072fea29f4be41b5cdd7788bafd546",
    "on": "b861d052ff6da5e7f925831e06fa8ec9f0343a7c2c7f40662df2bb9058408330",
}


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
    # Execute only the reviewed historical compiler, after verifying its bytes.
    code = blob(PREVIOUS, COMPILER)
    if digest(code) != "ac4c309a5f2fa68cc586f981a936e66601acd02e4fa2b8bbfc16716bce2c2f8b":
        raise ValueError("Historical compiler drift")
    old = {}
    exec(compile(code, "view-0.2.0", "exec"), old)
    compile_old = old["compile_view"]
    assert blob(PREVIOUS, str((COMPONENT / "bridge.js").relative_to(ACCESS))) == BRIDGE.encode()
    for version, rev in (("0.6.0", BASE), ("0.7.0", FROZEN), ("0.7.1", PATCH)):
        for flag, (html, js) in entities(REPO, rev).items():
            pair = digest(html), digest(js)
            enabled = flag == "on"
            if rev == PATCH:
                try:
                    compile_old(html, js, BRIDGE)
                except ValueError as exc:
                    assert str(exc) == "Unsupported Mountain release"
                else:
                    raise AssertionError("Expected 0.2.0 rejection")
                # Isolated reference only. Preserve the entire output check.
                old["RENDERERS"][pair] = old["adapt_07"], enabled, PATCH_EXPECTED[flag]
            before = compile_old(html, js, BRIDGE)
            after = view.compile_view(html, js, BRIDGE)
            assert ('<body data-live data-whitewater-webcams>' in after) == enabled
            offer = enabled and rev != BASE
            assert ('<meta name="mountain-time-lapse"' in after) == offer
            assert (before != after) == offer
            assert scripts(before)[1:] == scripts(after)[1:]
            if offer:
                # Remove exactly the new hook, capability marker and its CSP hash.
                restored = after.replace(view.LAPSE_HOOK, "", 1).replace(
                    '<meta name="mountain-time-lapse" content="1">', "", 1
                ).replace(scripts(after)[0], scripts(before)[0], 1)
                assert restored == before
            yield dict(
                mountain=version, application=rev, webcams=enabled, host_confirmation=offer,
                html_bytes=len(html), html_sha256=pair[0], script_bytes=len(js),
                script_sha256=pair[1], accepted_by_0_2_0=rev != PATCH,
                pre_navigation_sha256=digest(before.encode()),
                template_sha256=digest(after.encode()), template_bytes=len(after.encode()),
                previous_script_sha256_base64=scripts(before),
                script_sha256_base64=scripts(after),
            )


def manifest():
    paths = ("custom_components", "frontend")
    files = {}
    for path in git("ls-tree", "-r", "--name-only", PACKAGE, *paths).decode().splitlines():
        body = blob(PACKAGE, path)
        assert (ACCESS / path).read_bytes() == body
        files[path.replace("frontend/", "www/")] = dict(
            previous_sha256=digest(blob(PREVIOUS, path)), sha256=digest(body), bytes=len(body)
        )
    assert len(files) == 5
    return dict(
        version="0.3.0", base=PREVIOUS, package_commit=PACKAGE,
        git_archive_tar_sha256=digest(git("archive", "--format=tar", PACKAGE, *paths)),
        installed=files, renderers=list(matrix()),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    print(json.dumps(manifest(), indent=2))
