"""WD-08B.4A line-shaped synthetic text. This JavaScript is never executed."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import quote
import re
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


def observed(field="wallChoice"):
    """Anonymized event receiver, independent markup and L533 ordering."""
    f = fixture()
    rows = [""] + f["home"].splitlines()
    attr = "data-" + re.sub("[A-Z]", lambda x: "-" + x[0].lower(), field)
    rows[509] = "async handle(ev){"
    rows[510] = f"const btn=ev.target.closest('button[{attr}]');"
    rows[515] = f"const key=btn.dataset.{field};"
    rows[520] = rows[520].replace(
        "const domain", "const entity=btn.dataset.entity;const domain"
    )
    rows[523] = rows[523].replace(
        "const s=", "const entity=btn.dataset.entity;const s="
    )
    rows[524] = rows[524].replace("entityId:entity", "entityId:btn.dataset.entity")
    rows[534] = rows[534].replace(",entity)", ",btn.dataset.entity)")
    rows[527] = "const cold=action==='frost';"
    rows[528] = "this.pending=cold?'script.fixture_19':'script.fixture_20';"
    rows[529] = "this.setHeading(cold?'Frost':'Warm');"
    rows[530] = "this.setBody(cold);"
    rows[531] = "this.open('vehicle');"
    rows[533] = (
        "if(action==='confirm-car'){const id=this.pending;this.close();if(id){this.pending=null;this.service('script','turn_on',id);this.showMessage('ok');}}"
    )
    # The buttons can be separate from the three state-rendering loops.
    rows[402] = "quick.forEach(refresh);"
    rows[417] = "outdoor.forEach(refresh);"
    rows[423] = "lights.map(id=>states[id].attributes.brightness);"
    rows[424] = ""
    rows[15] = (
        "const extra=\x60"
        + "".join(
            f'<button data-action="{op}" data-entity="{domain}.fixture_{i}"></button>'
            for op, domain, ids in [
                ("toggle", "light", (1, 2)),
                ("toggle", "switch", (3,)),
                ("light", "light", (4, 5)),
                ("adjust", "light", (4, 5)),
                ("member", "switch", (6, 7)),
            ]
            for i in ids
        )
        + "\x60;"
    )
    f["home"] = (
        "\n".join(rows[1:]).replace("action===", "key===").replace("data-action", attr)
    )
    return f


class Associations(TestCase):
    def analyze(self, f):
        # Negative structural cases re-pin *only* their synthetic input.
        with patch.dict(m.PINS, pins(f)):
            return iv.analyze(f, None)

    def with_guard(self, old=None, new=""):
        f = observed("act")
        lines = f["home"].splitlines()
        line = "if(this.skip){this.skip=false;if(key==='manage'){ev.preventDefault();ev.stopPropagation();return;}}"
        lines[518] = line.replace(old, new) if old else line
        f["home"] = "\n".join(lines)
        return f

    def test_management_click_consumed(self):
        self.assertFalse(self.analyze(self.with_guard()).issues)

    def test_management_guard_rejections(self):
        for old, new in [
            ("return;", ""), ("return;", "this.open('other');return;"),
            ("return;", "this.service('switch','toggle',id);return;"),
            ("ev.stopPropagation", "other.stopPropagation"),
            ("manage", "toggle"), ("skip=false", "another=false"),
            ("ev.preventDefault", "ev.stopPropagation"),
            ("return;}}", "return;}} if(key==='manage')this.open('other');"),
        ]:
            with self.subTest(change=(old,new)):
                self.assertIn("overlapping handler actions",
                              self.analyze(self.with_guard(old, new)).issues["Service contracts"])

    def test_real_duplicate_outside_guard(self):
        f = self.with_guard()
        lines = f["home"].splitlines()
        lines[517] = "if(key==='manage')this.open('other');"
        f["home"] = "\n".join(lines)
        self.assertIn("overlapping handler actions", self.analyze(f).issues["Service contracts"])

    def test_independent_reproductions(self):
        for short, close_first in [(True, False), (False, True), (True, True)]:
            with self.subTest(short=short, close_first=close_first):
                f = fixture()
                if short:
                    for a, b in [
                        ("data-action", "data-act"),
                        ("dataset.action", "dataset.act"),
                        ("const action", "const act"),
                        ("action===", "act==="),
                    ]:
                        f["home"] = f["home"].replace(a, b)
                if close_first:
                    f["home"] = f["home"].replace(
                        "this.pending=null;this.close();if(id)this.service('script','turn_on',id);",
                        "this.close();if(id){this.pending=null;this.service('script','turn_on',id);}",
                    )
                self.assertFalse(self.analyze(f).issues)

    def test_delegated_and_separate(self):
        for field in ["action", "act", "wallChoice"]:
            with self.subTest(field=field):
                f = observed(field)
                ev = self.analyze(f)
                self.assertFalse(ev.issues)
                self.assertEqual(ev.profile["confirm"], ["warm", "frost", "departure"])
                self.assertEqual(ev.profile["members"], ["E6", "E7"])
                self.assertEqual(ev.profile["details"], ["tree", "spark"])

    def test_interpolation(self):
        f = observed()
        f["home"] = (
            f["home"]
            .replace('data-entity="light.fixture_1"', 'data-entity="\x24{deskRef}"')
            .replace("const extra=", "const deskRef='light.fixture_1';const extra=")
        )
        self.assertFalse(self.analyze(f).issues)

    def test_object_references(self):
        f = observed("act")
        f["home"] = (
            f["home"]
            .replace('data-entity="light.fixture_1"', 'data-entity="\x24{group.desk}"')
            .replace(
                "const extra=", "const group={desk:'light.fixture_1'};const extra="
            )
        )
        self.assertFalse(self.analyze(f).issues)
        f["home"] = f["home"].replace("group.desk", "unrelated.desk")
        self.assertIn("Service contracts", self.analyze(f).issues)

    def test_mapped_property_requires_a_binding(self):
        f = fixture()
        f["home"] = f["home"].replace(
            'quick.map(id=>\x60<button data-action="toggle" data-entity="\x24{id}"',
            'quick.map(id=>\x60<button data-action="toggle" data-entity="\x24{id.entity}"',
        )
        self.assertIn("Service contracts", self.analyze(f).issues)
        f["home"] = f["home"].replace(
            "['light.fixture_1','light.fixture_2','switch.fixture_3']",
            "[{entity:'light.fixture_1'},{entity:'light.fixture_2'},{entity:'switch.fixture_3'}]",
        )
        self.assertFalse(self.analyze(f).issues)

    def refuse(self, pairs):
        for old, new in pairs:
            f = observed()
            with self.subTest(old=old, new=new):
                self.assertIn(old, f["home"])
                f["home"] = f["home"].replace(old, new)
                self.assertTrue(self.analyze(f).issues)

    def test_bad_dataset(self):
        self.refuse(
            [
                ("key=btn.dataset.wallChoice", "key=btn.dataset.unknown"),
                ("key=btn.dataset.wallChoice", "key=btn.dataset.entity"),
                ("key=btn.dataset.wallChoice", "key=other.dataset.wallChoice"),
                (
                    "key=btn.dataset.wallChoice",
                    "key=btn.dataset.wallChoice;const alt=btn.dataset.extra",
                ),
                (
                    "key=btn.dataset.wallChoice",
                    "key=btn.dataset.wallChoice, alt=btn.dataset.other",
                ),
                ("ev.target.closest", "other.target.closest"),
                ("button[data-wall-choice]", "button[data-other]"),
                ("button[data-wall-choice]", "[title]"),
                ("key==='manage'", "other==='manage'"),
                ("key==='mode'", "key==='manage'"),
                ("key==='adjust'", "key==='light'"),
                ("key==='confirm-car'", "key==='warm'"),
                ("key==='toggle'", "btn.dataset.other==='toggle'"),
                ("entity=btn.dataset.entity", "entity=btn.dataset.other"),
                ("this.service(domain,", "this.service(anotherDomain,"),
                ("entityId:btn.dataset.entity", "entityId:other.dataset.entity"),
                (
                    "'switch','toggle',btn.dataset.entity",
                    "'switch','toggle',btn.dataset.other",
                ),
            ]
        )

    def test_wrong_control_or_member(self):
        self.refuse(
            [
                (
                    'data-wall-choice="member" data-entity="switch.fixture_7"',
                    'data-wall-choice="member" data-entity="switch.fixture_6"',
                ),
                ('data-entity="switch.fixture_6"', 'data-entity="switch.fixture_3"'),
                ('data-entity="light.fixture_4"', 'data-entity="light.fixture_1"'),
                ('data-entity="light.fixture_5"', 'data-entity="\x24{unknown}"'),
                (
                    'data-wall-choice="toggle" data-entity="light.fixture_1"',
                    'data-wall-choice="other" data-entity="light.fixture_1"',
                ),
                (
                    'data-wall-choice="manage"',
                    'data-wall-choice="manage" data-wall-choice="all"',
                ),
                ('data-wall-choice="all"', 'data-wall-choice="manage"'),
                (
                    'data-wall-choice="all"',
                    'data-wall-choice="all"></button><button data-wall-choice="all"',
                ),
                ('data-wall-choice="confirm-car"', 'title="confirm-car"'),
                (
                    'data-wall-choice="confirm-car"',
                    """title='wrong data-wall-choice="confirm-car"'""",
                ),
                ('data-wall-choice="warm"', 'data-wall-choice="frost"'),
            ]
        )

    def test_confirmation_guards(self):
        call = "this.service('script','turn_on',id);"
        self.refuse(
            [
                ("cold=key==='frost'", "cold=key==='warm'"),
                ("pending=cold?", "pending=other?"),
                (
                    "'script.fixture_19':'script.fixture_20'",
                    "'script.fixture_18':'script.fixture_20'",
                ),
                ("this.open('vehicle');", "this.open('vehicle');" + call),
                ("this.open('vehicle');", "this.showMessage('no');"),
                ("this.open('vehicle');", "this.pending=other;this.open('vehicle');"),
                ("const id=this.pending;", "}const id=this.pending;{"),
                ("const id=this.pending;", "const id=this.other;"),
                ("this.close();", ""),
                ("this.close();", "this.showMessage('ok');"),
                ("this.close();if(id)", "if(id)"),
                ("if(id){", "if(other){"),
                ("if(id){", "if(!id){"),
                ("if(id){", "if(id){}if(other){"),
                ("this.pending=null;", ""),
                ("this.pending=null;", "this.other=null;"),
                ("this.pending=null;" + call, call + "this.pending=null;"),
                ("this.pending=null;" + call, "this.pending=null;}" + call),
                (
                    "this.close();if(id){this.pending=null;" + call,
                    "if(id){this.pending=null;" + call + "this.close();",
                ),
                (call, call + call),
                (call, "this.service('script','turn_on',other);"),
                (call, "this.service('script','toggle',id);"),
            ]
        )

    def test_changed_pin(self):
        f = observed()
        with patch.dict(m.PINS, pins(f)):
            f["home"] += " "
            ev = iv.analyze(f, None)
            self.assertIn("pinned Home unavailable", ev.issues["Service contracts"])
            self.assertFalse(ev.profile)

    def test_redacted_evidence(self):
        f = observed()
        f["home"] = (
            f["home"]
            .replace("this.pending=null;", "")
            .replace("confirm-car", "privateControl")
        )
        ev = self.analyze(f)
        output = "\n".join(ev.lines) + str(ev.issues)
        for marker in [
            "Dataset",
            "L520",
            "E1",
            "L533",
            "L534",
            "E7",
            "select",
            "read",
            "close",
            "clear",
            "dispatch",
        ]:
            self.assertIn(marker, output)
        for private in [
            "wallChoice",
            "wall-choice",
            "privateControl",
            "fixture_",
            "https:",
            "this.pending",
            "showMessage",
            "btn.dataset",
            "script.fixture",
        ]:
            self.assertNotIn(private, output)
        self.assertIn("Service contracts", ev.issues)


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
        self.qualify_case(fixture())

    def test_consumed_click_qualification(self):
        self.qualify_case(Associations().with_guard())

    def test_observed_qualification(self):
        self.qualify_case(observed())

    def test_same_run_predicates(self):
        f = observed()
        f["home"] = (
            f["home"]
            .replace("this.pending=null;", "")
            .replace(
                'data-wall-choice="member" data-entity="switch.fixture_7"',
                'data-wall-choice="member" data-entity="switch.fixture_3"',
            )
            .replace("confirm-car", "privateControl")
        )
        self.qualify_case(f, complete=False)

    def qualify_case(self, f, complete=True):
        test_migration.Migration.setUp(self)
        self.enterContext(patch.object(Path, "home", return_value=self.config.parent))
        self.enterContext(patch.object(rc, "receipt", side_effect=OSError))
        case = self.config.parent / ".wd08b.abcdefgh" / "case"
        case.parent.mkdir(mode=0o700)
        m.PINS.update(pins(f))
        for k, v in f.items():
            row = next(
                row for row in self.items if row["id"] == str(list(m.PINS).index(k))
            )
            row["url"] = "data:text/javascript," + quote(v)
        self.write(self.before, self.items)
        with redirect_stdout(StringIO()) as out:
            ready = q.qualify(self.config, case, "test")
        report = out.getvalue()
        self.assertEqual(ready, complete, report)
        self.assertIn("WD-08B.5b QUALIFICATION", report)
        for marker in [
            "fixture_",
            "images.example",
            IMAGE,
            "https:",
            "privateControl",
            "wall-choice",
            "wallChoice",
            "this.pending",
            "btn.dataset",
        ]:
            self.assertNotIn(marker, out.getvalue())
        for gate in ("Runtime", "Recovery evidence", "Artwork approval"):
            self.assertRegex(report, gate + r"\s+REVIEW")
        for check in ("Control source", "Private plan", "Candidate completeness"):
            self.assertRegex(
                report, check + r"\s+" + ("PASS" if complete else "BLOCKED")
            )
        self.assertRegex(
            report, r"Installation readiness\s+" + ("REVIEW" if complete else "BLOCKED")
        )
        if not complete:
            for hint in (
                "selector=field",
                "L520 controls=3 aliases=E1,E2,E3",
                "L526 controls=1+1",
                "L534 controls=2 aliases=E3,E6",
                "select > open > read > close > guard > dispatch",
                "L533 pending target clear",
                "L534 entity coverage mismatch",
            ):
                self.assertIn(hint, report)
            self.assertIsNone(m.parse(m.read(case, "candidate.json"))["key"])
            with self.assertRaises(m.Stop):
                q.follow("stage-approved-image", self.config, case, "test")
            self.assertFalse((case / "bundle").exists())
            return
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
