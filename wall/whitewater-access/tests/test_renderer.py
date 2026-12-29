"""Run with MOUNTAIN pointing at a read-only clone containing the PR #44 history."""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from served import BASE, FROZEN, PATCH, PATCH_REVIEW, MERGED, REVIEW, SUPERSEDED, entities

COMPONENT = (
    Path(__file__).resolve().parents[1] / "custom_components/russell_wall_whitewater"
)
sys.path.insert(0, str(COMPONENT))
import view

BRIDGE = (COMPONENT / "bridge.js").read_text()
REPO = os.environ["MOUNTAIN"]


def reference(name):
    return subprocess.check_output(
        ["git", "-C", REPO, "show", f"{REVIEW}:review/v0.7.0/{name}"]
    )


def digest(body):
    return hashlib.sha256(body).hexdigest()


class Renderer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.served = {rev: entities(REPO, rev) for rev in (BASE, FROZEN, PATCH, SUPERSEDED)}
        cls.oracle = json.loads(reference("host-reference.json"))
        cls.release = json.loads(reference("release.json"))

    def test_transition_and_rollback(self):
        self.assertEqual(len(view.RENDERERS), 6)
        for rev, key in (
            (BASE, "accepted_and_rollback"),
            (FROZEN, "candidate"),
            (BASE, "accepted_and_rollback"),
        ):
            row = self.release[key]
            for flag, (page, js) in self.served[rev].items():
                with self.subTest(release=rev, flag=flag):
                    for body, name in ((page, "html_" + flag), (js, "dashboard_js")):
                        self.assertEqual(len(body), row["served_bytes"][name])
                        self.assertEqual(digest(body), row["sha256"][name])
                    result = view.compile_view(page, js, BRIDGE)
                    expected = self.oracle["fixture_templates"][
                        row["cli_version"] + "_" + flag
                    ]
                    if rev == FROZEN and flag == "on":
                        expected = {
                            "pre_session_sha256": "c8fa84933df717f4db6c4d84a2aaffe6d584e4582cb9e9179b6e4eb66103888f",
                            "script_sha256_base64": [
                                "wP2Dbs8i8IX99gbYFDxP5Bcw75bLuLFSDyYzrh42D3o=",
                                *expected["script_sha256_base64"][1:],
                            ],
                        }
                    self.assertEqual(
                        digest(result.encode()), expected["pre_session_sha256"]
                    )
                    hashes = [
                        base64.b64encode(
                            hashlib.sha256(code.encode()).digest()
                        ).decode()
                        for code in re.findall(
                            "<script>(.*?)</script>", result, re.DOTALL
                        )
                    ]
                    self.assertEqual(len(hashes), 5)
                    self.assertEqual(hashes, expected["script_sha256_base64"])
                    self.assertEqual(hashes, re.findall("'sha256-([^']+)'", result))
                    self.assertEqual(result.count("@@MOUNTAIN_SESSION@@"), 1)
                    self.assertEqual(
                        "connect-src https://webcams." in result, flag == "on"
                    )
                    self.assertNotRegex(result, r"(local|session)Storage\.")

    def test_crossed_and_superseded(self):
        for rev, variants in self.served.items():
            for page, _ in variants.values():
                for other, scripts in self.served.items():
                    if rev != other or rev == SUPERSEDED:
                        with self.assertRaises(ValueError):
                            view.compile_view(page, scripts["off"][1], BRIDGE)

    def test_patch_contract(self):
        for rev in (PATCH_REVIEW, MERGED):
            subprocess.run(["git", "-C", REPO, "diff", "--exit-code", PATCH, rev,
                            "--", "index.html", "mountain_service", "poc"], check=True)
        release = json.loads(subprocess.check_output([
            "git", "-C", REPO, "show", PATCH_REVIEW+":review/v0.7.1/release.json"
        ]))["candidate"]
        self.assertEqual(release["commit"], PATCH)
        for flag, (raw, js) in self.served[PATCH].items():
            for name, body in (("html_"+flag, raw), ("dashboard_js", js)):
                self.assertEqual(len(body), release["served_bytes"][name])
                self.assertEqual(digest(body), release["sha256"][name])
            result = view.compile_view(raw, js, BRIDGE)
            self.assertEqual(result.count("'sha256-"), 5)
            self.assertEqual(result.count("@@MOUNTAIN_SESSION@@"), 1)
            self.assertEqual("connect-src https://webcams." in result, flag == "on")
            self.assertNotRegex(result, r"(local|session)Storage\.")

    def test_blocks(self):
        pins = json.loads(reference("manifest.json"))
        self.assertEqual(digest(view.NATIVE_07.encode()), pins["native_block"])
        self.assertEqual(digest(view.AUTHENTICATED_07.encode()), pins["fixture_block"])
        self.assertEqual(
            view.AUTHENTICATED_07.encode() + b"\n", reference("authenticated.js.txt")
        )
        _, js = self.served[FROZEN]["off"]
        adapted = view.adapt_07(js.decode())
        self.assertEqual(
            digest(adapted.encode()),
            self.oracle["authenticated_js_sha256_before_tab_restore"],
        )
        self.assertNotIn("fetch(", adapted)

    def test_bad_blocks(self):
        page, js = self.served[FROZEN]["on"]
        block = view.NATIVE_07
        for bad in (
            "",
            block * 2,
            block.lstrip(),
            block[:-1],
            view.AUTHENTICATED_07,
            block + "\nfetch('/');",
        ):
            script = js.decode().replace(block, bad)
            with self.assertRaises(ValueError):
                view.compile_view(page, script.encode(), BRIDGE)
            with self.assertRaises(ValueError):
                view.adapt_07(script)

    def test_byte_drift(self):
        for rev in (BASE, FROZEN, PATCH):
            for page, js in self.served[rev].values():
                for change in (
                    lambda b: b[:-1],
                    lambda b: b + b" ",
                    lambda b: b"\xff",
                    lambda b: b.replace(b"\n", b"\r\n"),
                    lambda b: b"",
                ):
                    with self.assertRaises(ValueError):
                        view.compile_view(change(page), js, BRIDGE)
                    with self.assertRaises(ValueError):
                        view.compile_view(page, change(js), BRIDGE)

    def test_inventory(self):
        page, js = self.served[FROZEN]["off"]
        entry = view.RENDERERS[digest(page), digest(js)]
        for literal in (
            b"<script>",
            b"localStorage.getItem(",
            b"sessionStorage.setItem(",
            b"function show(tab) {",
            b"image.src = path;",
        ):
            for replacement in (b"", literal * 2):
                changed = page.replace(literal, replacement, 1)
                with self.assertRaises(ValueError):
                    view.compile_view(changed, js, BRIDGE)
                # Even a mistaken future input pin must trip the compiler guards.
                with (
                    patch.dict(view.RENDERERS, {(digest(changed), digest(js)): entry}),
                    self.assertRaisesRegex(ValueError, "inventory|contract|template"),
                ):
                    view.compile_view(changed, js, BRIDGE)

    def test_output_drift(self):
        for bridge in (
            BRIDGE + " ",
            BRIDGE + "@@MOUNTAIN_SESSION@@",
            BRIDGE + "</script><script>",
            BRIDGE + "localStorage.clear()",
        ):
            with self.assertRaises(ValueError):
                view.compile_view(*self.served[FROZEN]["off"], bridge)


if __name__ == "__main__":
    unittest.main(verbosity=2)
