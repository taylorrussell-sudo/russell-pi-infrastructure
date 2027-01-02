"""WD-08B.4A line-shaped synthetic text. This JavaScript is never executed."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import quote
import shutil
import inspect_v6 as iv
import migrate as m
import qualify as q
import recovery as rc
import test_migration

IMAGE = "https://images.example/fixture/car.png"


def lines(count, rows):
    return "\n".join(rows.get(i, "") for i in range(1, count + 1))


def fixture():
    home = lines(
        537,
        {
            5: "const quick=['light.fixture_1','light.fixture_2','switch.fixture_3'];",
            6: "const lights=['light.fixture_4','light.fixture_5'];",
            7: "const outdoor=['switch.fixture_6','switch.fixture_7'];",
            11: 'const markup=\x60<img src="' + IMAGE + '" alt="Black IONIQ 5">',
            12: '<button data-action="manage">Christmas Lights</button><button data-action="all">All</button>',
            13: '<button data-action="depart">Departure</button><button data-action="confirm-depart">Confirm</button>',
            14: '<button data-action="warm">Warm cabin</button><button data-action="frost">Frost trial</button><button data-action="confirm-car">Confirm</button>\x60;',
            374: "const h=await window.loadCardHelpers();",
            378: "const weatherCard=h.createCardElement({type:'weather-forecast',entity:'weather.fixture_8'});",
            388: "const native=h.createCardElement({type:'thermostat',entity:'climate.fixture_9'});",
            402: 'quick.map(id=>\x60<button data-action="toggle" data-entity="\x24{id}">\x24{id}</button>\x60);',
            413: "const count=outdoor.filter(id=>states[id].state==='on').length;",
            414: "const mode=count===2?'Complete':count>0?'Partial':'Off';",
            417: 'outdoor.map(id=>\x60<button data-action="member" data-entity="\x24{id}">Member</button>\x60);',
            423: 'lights.map(id=>\x60<button data-action="light" data-entity="\x24{id}">\x24{states[id].attributes.brightness}</button>',
            424: '<button data-action="adjust" data-entity="\x24{id}">Adjust</button>\x60);',
            432: "const power=num('sensor.fixture_10');",
            433: "const plugged=state('binary_sensor.fixture_11')==='on';",
            434: "const status=power!==null&&power>37?'Charging':plugged?'Connected':'Not charging';",
            435: "const measured=(power/1000).toFixed(1)+' kW';",
            436: "const batt=num('sensor.fixture_12')+'%';",
            437: "const range=Math.round(num('sensor.fixture_13'));",
            439: "const indoor=num('sensor.fixture_14');",
            440: "const outside=num('sensor.fixture_15');",
            442: "const mode=state('climate.fixture_9');",
            445: "const radon=state('switch.fixture_16');",
            446: "const status=state('sensor.fixture_17');",
            459: "window.__russellWallThemeSettingsV1.subscribe(refresh);",
            481: "if(!controller.set(patch)) showError();",
            498: "async service(domain,op,id){",
            499: "if(!this.hass)return;",
            500: "try {await this.hass.callService(domain,op,{entity_id:id});}",
            501: "catch(error){this.showError(error);}",
            502: "}",
            509: "async actionHandler(button){",
            510: "const action=button.dataset.action;const entity=button.dataset.entity;",
            517: "if(action==='mode')this.save({mode:button.dataset.mode});",
            518: "if(action==='reset')controller.reset();",
            520: "if(action==='toggle'){const domain=entity.split('.')[0];return this.service(domain,'toggle',entity);}",
            521: "if(action==='manage')return this.open('christmas');",
            522: "if(action==='all')return this.service('script','turn_on','script.fixture_18');",
            523: "if(action==='light'){const s=state(entity);if(s==='on'||s==='off')return this.service('light',s==='on'?'turn_off':'turn_on',entity);}",
            524: "if(action==='adjust')this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:entity}}));",
            525: "if(action==='depart')return this.open('confirm');",
            526: "if(action==='warm'||action==='frost'){",
            527: "this.pending=action==='frost'?'script.fixture_19':'script.fixture_20';",
            530: "this.open('vehicle');",
            532: "}",
            533: "if(action==='confirm-car'){const id=this.pending;this.pending=null;this.close();if(id)this.service('script','turn_on',id);}",
            534: "if(action==='member')this.service('switch','toggle',entity);",
            536: "if(action==='confirm-depart'){const panel=this.panel;if(!panel||panel.hidden)return;this.service('script','turn_on','script.fixture_21');}",
            537: "}",
        },
    )
    settings = lines(
        33,
        {
            3: "const key='russell-wall-theme-settings-v1';",
            5: "const defaults=Object.freeze({mode:'auto',lightStart:420,darkStart:1140});",
            6: "const valid=x=>[x.lightStart,x.darkStart].every(v=>Number.isInteger(v)&&v>=0&&v<1440&&v%15===0)&&x.lightStart!==x.darkStart;",
            7: "function inLight(t,a,b){return a<b?t>=a&&t<b:t>=a||t<b}",
            16: "function get(){return {...current,effectiveTheme:theme()}}",
            24: "function set(patch){if(!applicableRoute())return false;",
            25: "const next={...current,...patch};if(!valid(next))return false;",
            27: "current={mode:next.mode,lightStart:next.lightStart,darkStart:next.darkStart};",
            29: "localStorage.setItem(key,JSON.stringify(current));notify(true);return true;}",
            32: "function subscribe(fn){fn(get());return ()=>off(fn)}",
            33: "window.__russellWallThemeSettingsV1={get,set,subscribe,reset:()=>set(defaults)};",
        },
    )
    return dict(
        home=home, settings=settings, bridge="__russellWallThemeSettingsV1 subscribe"
    )


def pins(found):
    return {k: (len(v.encode()), m.sha(v.encode())) for k, v in found.items()}


def migrated():
    found = fixture()
    with patch.dict(m.PINS, pins(found)):
        ev = iv.analyze(found, None)
        assert not ev.issues, ev.issues
        return m.bindings(ev.profile, m.extract(found), found["home"], None)


class Pinned(TestCase):
    def test_contract(self):
        b = migrated()
        self.assertEqual(b["ids"]["outside"], "sensor.fixture_15")
        self.assertEqual(b["ids"]["indoor"], "sensor.fixture_14")
        self.assertEqual(b["members"], ["switch.fixture_6", "switch.fixture_7"])
        self.assertEqual(b["threshold"], dict(operator=">", value=37))
        self.assertEqual(b["details"], ["tree", "spark"])
        self.assertEqual(b["theme"], "minutes")
        self.assertEqual(b["confirm"], ["warm", "frost", "departure"])
        self.assertFalse({"age", "states"} & b.keys())
        self.assertEqual(b["art"], IMAGE)

    def test_fingerprints(self):
        for k in fixture():
            f = fixture()
            with patch.dict(m.PINS, pins(f)):
                f[k] += " "
                self.assertTrue(iv.analyze(f, None).issues)

    def test_independent_structure_guards(self):
        # Even with a synthetic pin intentionally refreshed, structure matters.
        for a, b in [
            ("light.fixture_1", "switch.fixture_1"),
            ("switch.fixture_7", "switch.fixture_16"),
            ('data-action="member"', 'data-action="toggle"'),
            ('data-action="adjust"', 'data-action="manage"'),
            ('data-action="warm"', 'data-action="frost"'),
            ('data-entity="\x24{id}"', 'data-entity="switch.fixture_16"'),
            ("count===2", "count===1"),
            ("entity_id:id", "entity_id:wrong"),
            ("'turn_off':'turn_on'", "'turn_on':'turn_off'"),
            ("'turn_on','script.fixture_18'", "'toggle','script.fixture_18'"),
            (
                "'script.fixture_19':'script.fixture_20'",
                "'script.fixture_18':'script.fixture_20'",
            ),
            ("this.pending=null", "this.pending=id"),
            (
                "if(id)this.service('script','turn_on',id)",
                "if(id)this.service('script','turn_on',other)",
            ),
            ("this.open('vehicle');", ""),
            ("this.close();if(id)", "if(id)"),
            ("this.pending=action==='frost'", "this.pending=action==='warm'"),
            ("if(!panel||panel.hidden)return;", ""),
            ("'thermostat'", "'button'"),
            ("num('sensor.fixture_14')", "num('sensor.fixture_13')"),
            ("power>37", "power===37"),
            ("lightStart:420", "lightStart:1"),
            ("v%15", "v%10"),
            ("...patch", "patch"),
        ]:
            f = fixture()
            for k in f:
                f[k] = f[k].replace(a, b)
            with self.subTest(a=a), patch.dict(m.PINS, pins(f)):
                self.assertTrue(iv.analyze(f, None).issues)

    def test_conflicting_label(self):
        f = fixture()
        f["home"] = f["home"].replace(
            "const lights=['light.fixture_4','light.fixture_5']",
            "const lights=[{id:'light.fixture_4',label:'Kids Twinkly'},{id:'light.fixture_5',label:'Christmas Tree'}]",
        )
        with patch.dict(m.PINS, pins(f)):
            self.assertIn("Entity bindings", iv.analyze(f, None).issues)

    def test_e15_unassigned(self):
        f = fixture()
        f["home"] = f["home"].replace("const outside=", "const other=")
        with patch.dict(m.PINS, pins(f)):
            ev = iv.analyze(f, None)
            self.assertNotIn("outside", ev.profile["roles"])
            self.assertFalse(ev.issues)

    def test_restricted_image(self):
        for url in (
            "http://images.example/a.png",
            "https://images.example/a.png?key=secret",
            "https://images.example/../a.png",
            "https://127.0.0.1/a.png",
            "https://private.localhost/a.png",
            "https://test@images.example/a.png",
            "https://images.example/test.svg",
        ):
            f = fixture()
            f["home"] = f["home"].replace(IMAGE, url)
            with self.subTest(url=url), patch.dict(m.PINS, pins(f)):
                ev = iv.analyze(f, None)
                self.assertEqual(set(ev.issues), {"Artwork"})
                self.assertNotIn(url, str(ev.lines) + str(ev.issues))

    def test_nested_collections(self):
        f = fixture()
        f["home"] = f["home"].replace(
            "['switch.fixture_6','switch.fixture_7']",
            "[['switch.fixture_6','Left'],['switch.fixture_7','Right']]",
        )
        f["settings"] = f["settings"].replace("420", "7*60").replace("1140", "19 * 60")
        with patch.dict(m.PINS, pins(f)):
            self.assertFalse(iv.analyze(f, None).issues)

    def test_private_schema_substitution(self):
        f = fixture()
        with patch.dict(m.PINS, pins(f)):
            for key, bad in (
                ("roles", dict(m.V6_ROLES, warm="E19", frost="E20")),
                ("members", ["E6", "E16"]),
                ("confirm", ["departure"]),
                ("artwork", {"remote": "https://other.example/new.png"}),
            ):
                ev = iv.analyze(f, None)
                ev.profile[key] = bad
                with self.assertRaises(m.Stop):
                    m.bindings(ev.profile, m.extract(f), f["home"], None)

    def test_qualification(self):
        test_migration.Migration.setUp(self)
        self.enterContext(patch.object(Path, "home", return_value=self.config.parent))
        self.enterContext(patch.object(rc, "receipt", side_effect=OSError))
        case = self.config.parent / ".wd08b.abcdefgh" / "case"
        case.parent.mkdir(mode=0o700)
        f = fixture()
        m.PINS.update(pins(f))
        for k, v in f.items():
            row = next(
                row for row in self.items if row["id"] == str(list(m.PINS).index(k))
            )
            row["url"] = "data:text/javascript," + quote(v)
        self.write(self.before, self.items)
        with redirect_stdout(StringIO()) as out:
            self.assertTrue(q.qualify(self.config, case, "test"), out.getvalue())
        for marker in ["fixture_", "images.example", IMAGE, "https:"]:
            self.assertNotIn(marker, out.getvalue())
        self.assertIn("Recovery evidence", out.getvalue())
        self.assertIn("Artwork approval", out.getvalue())
        self.assertEqual(
            rc.targets(m.parse(m.read(case, "candidate.json"))["profile"]),
            [m.DASH, m.RES],
        )
        with self.assertRaises(m.Stop):
            q.follow("stage", self.config, case, "test")
        self.assertFalse((case / "bundle").exists())
        self.assertEqual((case / "candidate.json").stat().st_mode & 0o777, 0o600)
        restored = case / "restore-synthetic"
        shutil.copytree(self.config, restored)
        proof = dict(
            snapshot="b" * 64,
            restored=restored.name,
            digests={k: m.sha(m.read(restored, k)) for k in (m.DASH, m.RES)},
        )
        with (
            patch.object(rc, "checkpoint", return_value=(restored, proof)),
            patch.object(rc, "receipt", return_value={}),
            redirect_stdout(StringIO()) as steps,
        ):

            def phase(mode):
                q.follow(mode, self.config, case, "test")

            phase("stage-approved-image")
            phase("check")
            bundle = case / "bundle"
            after = m.parse(m.read(bundle, "after.json"))
            self.assertEqual(
                after["views"][4]["cards"][0]["card"],
                self.before["views"][4]["cards"][0]["cards"][0],
            )
            self.assertIn(IMAGE.encode(), m.read(bundle, "after.json"))
            for name, data in self.files.items():
                self.assertNotIn(IMAGE.encode(), data)
                (self.config / "www" / name).write_bytes(data)
            extra = dict(
                id="addition",
                res_type="module",
                url="/local/" + m.ENTRY + "?v=" + m.sha(self.files[m.ENTRY])[:12],
            )
            self.write(self.before, self.items + [extra])
            phase("rollback")
            self.write(after, self.items + [extra])
            phase("installed")
            phase("rollback")
            self.write(m.parse(m.read(bundle, "before.json")), self.items)
            for k in self.files:
                (self.config / "www" / k).unlink()
            phase("rolled")
        self.assertNotIn(IMAGE, steps.getvalue())

    def write(self, dash, items):
        test_migration.Migration.write(self, dash, items)
