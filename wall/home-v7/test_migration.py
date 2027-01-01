"""Synthetic structures only. No V6 code runs and no installed files are accessed."""

import base64
import copy
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

import migrate as m


# Deliberately shuffled within domains. These are NOT the installed assignments.
def review():
    return dict(
        source_sha256=m.sha(source().encode()),
        roles=dict(
            desk="E5",
            patio="E4",
            fan="E7",
            spark="E1",
            tree="E2",
            weather="E8",
            climate="E9",
            battery="E15",
            range="E14",
            charger="E12",
            power="E13",
            link="E11",
            radon="E6",
            indoor="E17",
            christmas="E21",
            departure="E20",
            warm="E18",
            frost="E19",
        ),
        actions=dict(
            desk="toggle",
            patio="explicit",
            tree="toggle",
            fan="toggle",
            spark="toggle",
            members="explicit",
            christmas="start",
            departure="start",
            warm="direct",
            frost="start",
        ),
        members=["E4", "E2"],
        theme="clock",
        group="any",
        link="charging",
        positive="on",
        states={"rest": "Standby", "active": "Charging"},
        age={"vehicle": 5400, "charger": 1800},
        details=["desk", "spark"],
        confirm=["departure", "frost"],
        artwork="omit",
        reviewed=[
            "roles",
            "calls",
            "group",
            "measurements",
            "theme",
            "art",
            "other-resources",
        ],
    )


def source():
    literals = [f"{domain}.fixture_{i}" for i, domain in enumerate(m.ORDER, 1)]
    return (
        "const list="
        + json.dumps(literals + [literals[0]])
        + ";\n"
        + "const preferences=window.__russellWallThemeSettingsV1.get();\n"
        + "if(confirm('fixture')) hass.callService('script','turn_on',{entity_id:list[19]});\n"
        + "const detail='hass-more-info'; const art='/local/demo.png';"
    )


def bindings():
    return m.bindings(
        review(),
        {f"E{i}": f"{d}.fixture_{i}" for i, d in enumerate(m.ORDER, 1)},
        source(),
        None,
    )


def dashboard():
    views = []
    for i, kind in enumerate(
        [
            "custom:russell-wall-calendar",
            m.V6,
            "custom:fixture-music",
            "iframe",
            "custom:russell-wall-whitewater",
            "custom:fixture-chores",
        ]
    ):
        content = {"type": kind}
        if i != 1:
            content["options"] = {"appearance": "independent", "arbitrary": [1, 2]}
        if i == 4:
            content["kiosk_card"] = {
                "type": "iframe",
                "url": "https://kiosk.example/",
                "aspect_ratio": "51%",
                "allow_open_top_navigation": False,
            }
        if i == 3:
            content["url"] = "https://music.example/"
        views.append(
            dict(
                path=f"route_{i}",
                type="panel",
                title=f"Label {i}",
                icon="mdi:home",
                cards=[
                    {
                        "type": "vertical-stack",
                        "cards": [content, {"type": "custom:navbar-card", "other": i}],
                    }
                ],
            )
        )
    return dict(views=views, unrelated={"preserve": True})


class Migration(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        self.config = root / "config"
        self.restore = root / "restore"
        self.bundle = root / "bundle"
        self.before = dashboard()
        self.items = []
        (self.config / "www").mkdir(parents=True)
        (self.config / ".storage").mkdir()
        pins = dict(m.PINS)
        for i, key in enumerate(pins):
            if key in ("calendar", "whitewater"):
                name = f"russell-wall-{key}.js"
                shutil.copyfile(
                    m.ROOT.parent / (key + "-access") / "frontend" / name,
                    self.config / "www" / name,
                )
                url = "/local/" + name + "?v=example"
            else:
                data = {
                    "home": source(),
                    "settings": "__russellWallThemeSettingsV1 russell-wall-theme-settings-v1 get set subscribe reset effectiveTheme lightStart darkStart",
                    "bridge": "__russellWallThemeSettingsV1 subscribe",
                }.get(key, key).encode()
                pins[key] = len(data), m.sha(data)
                url = "data:text/javascript" + (
                    "," + quote(data.decode())
                    if i % 2
                    else ";base64," + base64.b64encode(data).decode()
                )
            self.items.insert(0, dict(id=str(i), url=url, res_type="module"))
        self.items.extend(
            {"id": str(n), "url": f"/hacsfiles/fixture/{n}.js"} for n in range(50)
        )
        self.write(self.before, self.items)
        shutil.copytree(self.config, self.restore)
        self.files = {
            k: (m.ROOT / "frontend" / k).read_bytes() for k in (m.MAIN, m.ENTRY)
        }
        self.profile = root / "review.json"
        self.profile.write_bytes(m.encode(review()))
        self.profile.chmod(0o600)
        self.enterContext(patch.object(m, "PINS", pins))
        self.enterContext(patch.object(m, "candidate", return_value=self.files))
        self.key = m.plan_key(self.before, self.items, review(), self.files)

    def write(self, dash, items):
        (self.config / m.DASH).write_bytes(m.encode({"data": {"config": dash}}))
        (self.config / m.RES).write_bytes(m.encode({"data": {"items": items}}))

    def run_mode(self, mode="preflight"):
        output = io.StringIO()
        with (
            patch(
                "sys.argv",
                [
                    "migrate.py",
                    mode,
                    "--config",
                    str(self.config),
                    "--revision",
                    "test",
                    "--review",
                    str(self.profile),
                    "--bundle",
                    str(self.bundle),
                    "--expect",
                    self.key,
                    "--restored",
                    str(self.restore),
                ],
            ),
            redirect_stdout(output),
        ):
            m.main()
        self.assertNotIn(".fixture_", output.getvalue())
        self.assertNotIn("example/", output.getvalue())

    def test_roundtrip(self):
        self.run_mode()
        self.assertFalse(self.bundle.exists())
        self.run_mode("stage")
        self.run_mode("check")
        after = json.loads((self.bundle / "after.json").read_bytes())
        self.assertEqual(after["unrelated"], self.before["unrelated"])
        self.assertEqual(
            [i for i, v in enumerate(after["views"]) if not v.get("subview")], [0]
        )
        for i, v in enumerate(after["views"]):
            old = self.before["views"][i]
            self.assertEqual(
                {k: v[k] for k in old if k != "cards"},
                {k: val for k, val in old.items() if k != "cards"},
            )
            shell = v["cards"][0]
            self.assertEqual(
                shell["routes"],
                ["/wall-integration-test/route_" + str(j) for j in range(6)],
            )
            self.assertEqual(
                shell["card"],
                old["cards"][0]["cards"][0]
                if i != 1
                else dict(type=m.HOME, bindings=bindings()),
            )
        for name, data in self.files.items():
            (self.config / "www" / name).write_bytes(data)
        extra = dict(
            res_type="module",
            url="/local/" + m.ENTRY + "?v=" + m.sha(self.files[m.ENTRY])[:12],
            id="extra",
        )
        self.write(after, self.items + [extra])
        self.run_mode("installed")
        with self.assertRaises(m.Stop):
            self.run_mode("final")
        shutil.copytree(self.config, self.restore, dirs_exist_ok=True)
        self.run_mode("final")
        after["views"][4]["cards"][0]["card"]["kiosk_card"]["url"] = (
            "https://drift.example/"
        )
        self.write(after, self.items + [extra])
        with self.assertRaises(m.Stop):
            self.run_mode("installed")
        self.write(json.loads((self.bundle / "before.json").read_bytes()), self.items)
        self.run_mode("rolled")

    def test_dependency_refusals(self):
        for url in (
            "data:text/javascript,wrong",
            "data:text/javascript,russell-wall-v7",
            self.items[1]["url"],
        ):
            items = copy.deepcopy(self.items)
            items[0]["url"] = url
            with self.assertRaises(m.Stop):
                m.resources(self.config, items)
        with self.assertRaises(m.Stop):
            m.resources(self.config, self.items[:-1])

    def test_ambiguous_and_incompatible(self):
        found = m.resources(self.config, self.items)
        aliases = m.extract(found)
        for key, change in [
            ("roles", {"tree": "E1"}),
            ("actions", {"warm": "anything"}),
            ("roles", {"indoor": "E9"}),
        ]:
            r = review()
            r[key].update(change)
            with self.assertRaises(m.Stop):
                m.bindings(r, aliases, source(), self.config)
        for key, value in [
            ("members", ["E6"]),
            ("confirm", []),
            (
                "artwork",
                {"path": "https://remote.example/img.png", "sha256": "unknown"},
            ),
        ]:
            r = review()
            r[key] = value
            with self.assertRaises(m.Stop):
                m.bindings(r, aliases, source(), self.config)

    def test_redaction_and_source_pin(self):
        found = m.resources(self.config, self.items)
        out = io.StringIO()
        with redirect_stdout(out):
            m.report(found, m.extract(found))
        self.assertNotIn("fixture", out.getvalue())
        self.assertIn("callService", out.getvalue())
        with self.assertRaises(m.Stop):
            m.bindings(review(), m.extract(found), source() + " ", self.config)
        with self.assertRaises(m.Stop):
            m.parse('{"roles":1,"roles":2}')

    def test_nesting(self):
        for key, value in [
            ("visible", False),
            ("subview", True),
            ("cards", []),
            ("path", "route_2"),
            ("type", "sections"),
        ]:
            d = dashboard()
            d["views"][0][key] = value
            with self.assertRaises(m.Stop):
                m.transform(d, {})
        d = dashboard()
        d["views"][1]["cards"][0]["cards"][0]["private"] = "unknown"
        with self.assertRaises(m.Stop):
            m.transform(d, {})

    def test_preflight_drift_and_collisions(self):
        self.items[12]["url"] = "/other.js"
        self.write(self.before, self.items)
        with self.assertRaises(m.Stop):
            self.run_mode("stage")
        self.assertFalse(self.bundle.exists())
        (self.config / "www" / m.MAIN).write_bytes(b"collision")
        with self.assertRaises(m.Stop):
            self.run_mode()

    def test_drift(self):
        self.run_mode("stage")
        self.before["views"][3]["title"] = "changed"
        self.write(self.before, self.items)
        with self.assertRaises(m.Stop):
            self.run_mode("check")

    def test_missing_art_and_inventory(self):
        found = m.resources(self.config, self.items)
        found["home"] += "'sensor.fixture_extra'"
        with self.assertRaises(m.Stop):
            m.extract(found)
        (self.config / "www" / "demo.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        r = review()
        r["artwork"] = {
            "path": "/local/demo.png",
            "sha256": m.sha(b"\x89PNG\r\n\x1a\n"),
        }
        found["home"] = source()
        self.assertEqual(
            m.bindings(r, m.extract(found), source(), self.config)["art"],
            "/local/demo.png",
        )
