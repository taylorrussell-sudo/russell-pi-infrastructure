"""Synthetic source in this file is parsed as text only."""

import io
from contextlib import redirect_stdout, closing
from unittest.mock import Mock
import qualify as q
import recovery as rc
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import inspect_v6 as iv
import migrate as m
from test_migration import review, source

SETTINGS = """const DEFAULTS={mode:"auto",lightStart:"07:00",darkStart:"19:00"};
const key="russell-wall-theme-settings-v1";
function set(prefs){localStorage.setItem(key,JSON.stringify(prefs))}
window.__russellWallThemeSettingsV1={get,set,reset,subscribe,effectiveTheme};"""
ART = "/local/test.png"
PNG = b"\x89PNG\r\n\x1a\n"


def texts():
    # Entity literals deliberately precede their shuffled semantic uses.
    pre = source().split(";")[0] + ";\n"
    private = m.extract_home(pre)
    refs = "\n".join(
        "const " + key + "='" + private[alias] + "';"
        for key, alias in review()["roles"].items()
    )
    direct = private["E18"].split(".")[1]
    return {
        "home": pre
        + refs
        + """
 const christmasMembers=[patio,tree];
 function openChristmas(){return christmasMembers.some(k=>states[k].state==="on");}
 if(action==="christmas") return openChristmas();
 const chargerStates={rest:"Standby",active:"Charging"};
 const status=chargerStates[charger.state];
 const charging=link.state==="on";
 const stale=Date.now()-Date.parse(battery.last_reported)>5400*1000;
 const old=Date.now()-Date.parse(charger.last_reported)>1800*1000;
 const car='/local/test.png';const unrelated='https://unrelated.example/secret';
 const markup=`<img alt="IONIQ 5" src="${car}">`;
 const api=window.__russellWallThemeSettingsV1;
 api.get();api.set({mode,lightStart,darkStart});api.reset();
 function route(domain,op,who){return hass.callService(domain,op,{entity_id:who});}
 route('light','toggle',desk);
 route('light','turn_on',patio);
 route('light','turn_off',patio);
 route('switch','toggle',fan);
 route('light','toggle',spark);
 route('light','turn_on',tree);
 route('light','turn_off',tree);
 hass.callService('climate','set_temperature',{entity_id:climate,temperature:next});
 if(confirm("hidden")) hass.callService("script","turn_on",{entity_id:departure});
 if(!confirm("hidden"))return;route("script","turn_on",frost);
 route("script","turn_on",christmas);
 hass.callService('script','"""
        + direct
        + """',{});
 this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:desk}}));
 this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:spark}}));
 this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:climate}}));
 """,
        "settings": SETTINGS,
        "bridge": "__russellWallThemeSettingsV1 subscribe",
    }


class Recognition(TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.base = Path(d.name)
        (self.base / "www").mkdir()
        (self.base / "www/test.png").write_bytes(PNG)

    def extract(self, *pairs):
        found = texts()
        for old, new in pairs:
            for k, v in found.items():
                found[k] = v.replace(old, new)
        return iv.analyze_legacy_sample(found, self.base)

    def test_bindings_are_semantic(self):
        ev = self.extract()
        self.assertFalse(ev.issues)
        self.assertEqual(ev.profile["roles"], review()["roles"])
        self.assertEqual(
            ev.profile["actions"], {**review()["actions"], "tree": "explicit"}
        )
        self.assertEqual(ev.profile["age"], review()["age"])
        self.assertEqual(ev.profile["artwork"]["sha256"], m.sha(PNG))
        self.assertEqual(ev.profile["details"], review()["details"])
        self.assertEqual(set(ev.profile["confirm"]), {"departure", "frost"})
        self.assertEqual(ev.profile["members"], ["E4", "E2"])
        self.assertEqual(ev.profile["group"], "any")
        self.assertEqual(ev.profile["states"], review()["states"])
        self.assertEqual(self.extract((".some(", ".every(")).profile["group"], "all")

    def test_unknown_or_ambiguous(self):
        for old, new, area in [
            ("const spark=", "const unknown=", "Entity bindings"),
            (
                "const spark=",
                "const twinkly= 'light.fixture_2';const spark=",
                "Entity bindings",
            ),
            (
                "const spark=",
                "const spark= 'light.fixture_2';const spark=",
                "Entity bindings",
            ),
            ("return openChristmas();", "return run();", "Christmas management"),
            ("[patio,tree]", "[patio,...more]", "Christmas management"),
            ('==="on"', '==="off"', "Christmas management"),
            ('if(confirm("hidden"))', "", "Service contracts"),
            (
                'if(confirm("hidden"))',
                'if(false || prompt("unknown"))',
                "Service contracts",
            ),
            (
                "entity_id:departure",
                "entity_id:departure,variables:{secret:1}",
                "Service contracts",
            ),
            ("temperature:next", "other:next", "Thermostat"),
            ("entityId:climate", "entityId:weather", "Thermostat"),
            ("charger.last_reported", "charger.last_updated", "Vehicle"),
            ("link.state", "something.state", "Vehicle"),
            ('active:"Charging"', 'active:"secret"', "Vehicle"),
            (
                "api.set({mode,lightStart,darkStart})",
                "api.set(mode,lightStart)",
                "Theme writer",
            ),
            ("api.set(", "something.set(", "Theme writer"),
            ("07:00", "08:00", "Theme writer"),
        ]:
            with self.subTest(old=old):
                ev = self.extract((old, new))
                self.assertIn(area, ev.issues)
                self.assertNotIn("secret", str(ev.issues) + str(ev.lines))

    def test_service_variants(self):
        ev = self.extract(
            (
                "route('light','toggle',desk);",
                "hass.callService(desk.split('.')[0],'toggle',{entity_id:desk});",
            ),
            ("'script','fixture_18',{}", "'script',warm.split('.')[1]"),
            ('"07:00"', "420"),
            ('"19:00"', "1140"),
        )
        self.assertFalse(ev.issues)
        self.assertEqual(ev.profile["theme"], "minutes")
        self.assertEqual(ev.profile["actions"]["warm"], "direct")
        ev = self.extract(("route(domain,op,who)", "route(who,op,domain)"))
        self.assertIn("Service contracts", ev.issues)
        ev = self.extract(
            ("route('light','toggle',desk)", "route('light','turn_off',desk)")
        )
        self.assertIn("Service contracts", ev.issues)

    def test_derived_domain_helper(self):
        ev = self.extract(
            (
                "function route(domain,op,who){return hass.callService(domain,op,{entity_id:who});}",
                "function route(op,who){return hass.callService(who.split('.')[0],op,{entity_id:who});}",
            ),
            ("route('light',", "route("),
            ("route('switch',", "route("),
            ('route("script",', "route("),
        )
        self.assertFalse(ev.issues, ev.issues)
        self.assertEqual(ev.profile["actions"]["desk"], "toggle")

    def test_annotated_dynamic_exception(self):
        ev = self.extract(
            ("route('light','toggle',desk)", "route('light',secretMethod,desk)"),
            ("api.set(", "opaque.set("),
        )
        self.assertIn("Service contracts", ev.issues)
        self.assertIn("Theme writer", ev.issues)
        self.assertIn("Helper uses", str(ev.lines))
        for text in (
            "opaque",
            "secretMethod",
            "fixture_",
            "secret",
            "https",
            "test.png",
        ):
            self.assertNotIn(text, str(ev.lines) + str(ev.issues))

    def test_artwork_independent(self):
        for value, term in [
            ("https://private.example/secret.png", "remote"),
            ("/local/missing.png", "missing"),
            ("/local/../secret.png", "unsupported"),
            ("/local/test.png?key=secret", "unsupported"),
        ]:
            ev = self.extract((ART, value))
            self.assertEqual(set(ev.issues), {"Artwork"})
            self.assertIn(term, str(ev.issues))
            self.assertNotIn("secret", str(ev.issues) + str(ev.lines))
            self.assertNotIn("artwork", ev.profile)
        (self.base / "www/test.png").write_bytes(b"not image data")
        self.assertIn("Artwork", self.extract().issues)


class Qualification(TestCase):
    def setUp(self):
        import test_migration
        from urllib.parse import quote
        import shutil

        test_migration.Migration.setUp(self)
        # Legacy examples still exercise their original synthetic grammar.
        self.enterContext(patch.object(iv, "analyze", iv.analyze_legacy_sample))
        root = self.config.parent
        self.enterContext(patch.object(Path, "home", return_value=root))
        self.case = root / ".wd08b.abcdefgh" / "case"
        self.case.parent.mkdir(mode=0o700)
        self.receipt = self.enterContext(
            patch.object(rc, "receipt", side_effect=OSError("private"))
        )
        for k, v in texts().items():
            i = list(m.PINS).index(k)
            data = v.encode()
            m.PINS[k] = len(data), m.sha(data)
            next(r for r in self.items if r["id"] == str(i))["url"] = (
                "data:text/javascript," + quote(v)
            )
        self.write(self.before, self.items)
        (self.config / "www/test.png").write_bytes(PNG)
        shutil.copytree(self.config, self.restore, dirs_exist_ok=True)

    def write(self, dash, items):
        import test_migration

        test_migration.Migration.write(self, dash, items)

    def probe(self, restored=None):
        buf = io.StringIO()
        with (
            redirect_stdout(buf),
            patch.object(
                rc.Host, "run", side_effect=AssertionError("no backup")
            ) as run,
        ):
            complete = q.qualify(self.config, self.case, "test", restored)
        run.assert_not_called()
        report = buf.getvalue()
        for private in [
            "fixture_",
            "example/",
            "/local/",
            "secret",
            "rest:",
            "https:",
            "entityId:",
            str(self.config),
        ]:
            self.assertNotIn(private, report)
        return complete, report

    def test_private_candidate_without_restore(self):
        ok, report = self.probe()
        self.assertTrue(ok, report)
        self.assertIn("Recovery evidence", report)
        self.assertIn("no eligible offline recorder", report)
        self.assertIn("Installation readiness    REVIEW", report)
        self.assertEqual(self.case.stat().st_mode & 0o777, 0o700)
        candidate = self.case / "candidate.json"
        self.assertEqual(candidate.stat().st_mode & 0o777, 0o600)
        self.assertEqual(
            m.parse(candidate.read_bytes())["ids"]["spark"], "light.fixture_1"
        )
        self.assertFalse((self.case / "bundle").exists())
        self.assertFalse(self.probe()[0])  # no overwriting

    def test_multiple_failures(self):
        self.items[0]["url"] = "data:text/javascript,changed"
        next(r for r in self.items if r["id"] == "0")["url"] += "changed"
        self.before["views"][1]["visible"] = False
        self.write(self.before, self.items)
        (self.config / "www" / m.MAIN).write_bytes(b"occupied")
        ok, report = self.probe()
        self.assertFalse(ok)
        for phrase in [
            "Home v6 identity",
            "missing, changed or duplicate",
            "Retained dock",
            "v7 destination occupied",
            "six panels",
            "Recovery evidence",
            "Theme writer",
            "blocked".upper(),
        ]:
            self.assertIn(phrase, report)
        self.assertIsNone(m.parse(m.read(self.case, "candidate.json"))["key"])
        with self.assertRaises(m.Stop):
            q.follow("stage", self.config, self.case, "test")

    def test_unsafe_destination(self):
        self.case.parent.chmod(0o755)
        self.assertFalse(self.probe()[0])
        self.assertFalse(self.case.exists())
        self.case.parent.chmod(0o700)
        (self.case.parent / ".git").mkdir()
        (self.case.parent / ".git" / "HEAD").touch()
        self.assertFalse(self.probe()[0])

    def test_recorder_copy(self):
        import sqlite3

        with closing(sqlite3.connect(self.restore / "home-assistant_v2.db")) as conn:
            conn.executescript("""
            CREATE TABLE states (metadata_id,attributes_id,last_updated_ts,state);
            CREATE TABLE state_attributes (attributes_id,shared_attrs);
            CREATE TABLE states_meta (metadata_id,entity_id);
            INSERT INTO states_meta VALUES (1,'sensor.fixture_15'),(2,'sensor.fixture_14');
            INSERT INTO state_attributes VALUES (1,'{"unit_of_measurement":"%","other":"secret"}'),(2,'{"unit_of_measurement":"secret"}');
            INSERT INTO states VALUES(1,1,1,'75'),(2,2,2,'secret');
            """)
        ok, report = self.probe(self.restore)
        self.assertTrue(ok)
        self.assertIn("E15=%", report)
        self.assertIn("E14=unknown", report)
        with self.assertRaises(m.Stop):
            q.runtime(self.restore, self.restore, {}, {})

    def test_reject_drift_and_candidate_edits(self):
        self.probe()
        candidate = m.parse(m.read(self.case, "candidate.json"))
        candidate["profile"]["actions"]["desk"] = "explicit"
        candidate["key"] = m.plan_key(
            self.before, self.items, candidate["profile"], self.files
        )
        (self.case / "candidate.json").write_bytes(m.encode(candidate))
        with self.assertRaises(m.Stop):
            q.follow("stage", self.config, self.case, "test")
        self.assertFalse((self.case / "bundle").exists())

    def test_staging_and_partial_reversal(self):
        ok, _ = self.probe(self.restore)
        self.assertTrue(ok)
        self.receipt.side_effect = None
        self.receipt.return_value = {"started": 1, "ended": 2}

        def follow(mode):
            with redirect_stdout(io.StringIO()) as out:
                q.follow(mode, self.config, self.case, "test")
            return out.getvalue()

        with patch.object(
            rc,
            "checkpoint",
            return_value=(
                self.restore,
                {
                    "restored": "restore-ABC",
                    "snapshot": "e" * 64,
                    "digests": {
                        k: m.sha(m.read(self.config, k))
                        for k in (m.DASH, m.RES, "www/test.png")
                    },
                },
            ),
        ):
            follow("stage")
        import shutil

        shutil.copytree(self.restore, self.case / "restore-ABC")
        follow("check")
        bundle = self.case / "bundle"
        for p in bundle.iterdir():
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
        self.assertIn("modules none", follow("rollback"))
        (self.config / "www" / m.MAIN).write_bytes(self.files[m.MAIN])
        self.assertIn(m.MAIN, follow("rollback"))
        (self.config / "www" / m.ENTRY).write_bytes(self.files[m.ENTRY])
        extra = dict(
            id="extra",
            res_type="module",
            url="/local/" + m.ENTRY + "?v=" + m.sha(self.files[m.ENTRY])[:12],
        )
        self.write(self.before, self.items + [extra])
        self.assertIn("registration True", follow("rollback"))
        self.write(m.parse(m.read(bundle, "after.json")), self.items + [extra])
        follow("installed")
        self.assertIn("dashboard True", follow("rollback"))
        follow("accepted")
        with (
            patch.object(rc, "checkpoint", return_value=(self.restore, {})),
            self.assertRaises(m.Stop),
        ):
            follow("final")
        self.write(self.before, self.items + [dict(extra, url="/drift")])
        with self.assertRaises(m.Stop):
            follow("rollback")
        self.write(self.before, self.items)
        (self.config / "www" / m.MAIN).write_bytes(b"private")
        with self.assertRaises(m.Stop):
            follow("rollback")
        for k in self.files:
            (self.config / "www" / k).unlink()
        follow("rolled")

    def test_targeted_restore_and_job_timing(self):
        import shutil

        self.probe()
        self.receipt.side_effect = None
        self.receipt.return_value = {"started": 10, "ended": 12}
        profile = m.parse(m.read(self.case, "candidate.json"))["profile"]
        host = Mock()

        def fake(*args, **kwargs):
            self.assertEqual(
                args[:3], ("restic", "restore", "a" * 64 + ":/home-assistant/config")
            )
            self.assertIn("--verify", args)
            dest = args[args.index("--target") + 1]
            self.assertTrue(dest.is_relative_to(self.case))
            for key in rc.targets(profile):
                self.assertIn("/" + key, args)
                (dest / key).parent.mkdir(exist_ok=True)
                shutil.copy2(self.config / key, dest / key)

        host.run.side_effect = fake
        host.snapshots.return_value = [
            dict(id="a" * 64, time="1970-01-01T00:00:11Z", tags=["home-assistant"])
        ]
        host.archive_paths.side_effect = lambda _, required, timeout: required
        _, record = rc.checkpoint(self.config, self.case, profile, host=host)
        self.assertEqual(record["snapshot"], "a" * 64)
        q.save(self.case, "acceptance.json", dict(at=13))
        with self.assertRaises(m.Stop):
            rc.checkpoint(self.config, self.case, profile, True, host)
        self.receipt.return_value["started"] = 14
        self.receipt.return_value["ended"] = 16
        host.snapshots.return_value[0]["time"] = "1970-01-01T00:00:15Z"
        host.archive_paths.side_effect = lambda _, required, timeout: required - {
            rc.PREFIX + "www/" + m.MAIN
        }
        with self.assertRaises(rc.snapshots.Refuse):
            rc.checkpoint(self.config, self.case, profile, True, host)


class BackupEvidence(TestCase):
    def test_receipt_timer_and_config_identity(self):
        import os

        with (
            TemporaryDirectory() as tmp,
            patch.dict(os.environ, {"WD00_ROOT": tmp}, clear=True),
        ):
            base = Path(tmp)
            config = base / "config"
            config.mkdir()
            q.save(
                base,
                "site.json",
                dict(backup_unit="test.service", backup_timer="test.timer"),
            )
            proof = dict(
                started=1,
                ended=2,
                id="a" * 64,
                inode=[config.stat().st_dev, config.stat().st_ino],
            )
            q.save(base, "backup-receipt.json", proof)
            host = Mock()
            values = dict(
                Unit="test.service",
                TimersCalendar="03:00:00",
                NextElapseUSecRealtime="tomorrow",
                Result="success",
                ExecMainStatus="0",
            )

            def prop(unit, k):
                if k == "ActiveState":
                    return "active" if unit.endswith(".timer") else "inactive"
                return values[k]

            host.unit_property.side_effect = prop
            self.assertEqual(rc.receipt(config, host), proof)
            host.run.assert_called_once_with(
                "systemctl", "is-enabled", "--quiet", "test.timer", timeout=10
            )
            for k, bad in [
                ("Unit", "other.service"),
                ("TimersCalendar", "17:00"),
                ("NextElapseUSecRealtime", "n/a"),
                ("Result", "failed"),
                ("ExecMainStatus", "1"),
            ]:
                with (
                    self.subTest(k=k),
                    patch.dict(values, {k: bad}),
                    self.assertRaises(m.Stop),
                ):
                    rc.receipt(config, host)
            with self.assertRaises(m.Stop):
                rc.receipt(base, host)
