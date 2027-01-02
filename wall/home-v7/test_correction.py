"""Synthetic v7 files and mocked WD-00 responses only. Never invoke the operator CLI."""

import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import correction as c
import migrate as m
import recovery as rc


def dashboard():
    routes = [f"/wall-integration-test/test-{i}" for i in range(6)]
    cards = [
        dict(type="custom:russell-wall-calendar"),
        dict(
            type=m.HOME,
            bindings=dict(
                version=2, theme="minutes", art="https://image.example/test.png"
            ),
        ),
        dict(type="custom:russell-music-v02-card"),
        dict(type="iframe"),
        dict(
            type="custom:russell-wall-whitewater",
            kiosk_card=dict(type="iframe", url="https://kiosk.example/"),
        ),
        dict(type="custom:russell-chores-family"),
    ]
    return dict(
        data=dict(
            config=dict(
                views=[
                    dict(
                        type="panel",
                        path=f"test-{i}",
                        subview=i != 0,
                        cards=[dict(type=m.SHELL, routes=routes, card=card)],
                    )
                    for i, card in enumerate(cards)
                ]
            )
        )
    )


class Correction(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.config = root / "fixture"
        self.case = root / "private"
        self.case.mkdir()
        (self.config / "www").mkdir(parents=True)
        (self.config / ".storage").mkdir()
        self.old = {name: ("old " + name).encode() for name in c.BASE}
        self.files = {name: ("new " + name).encode() for name in c.BASE}
        self.url = "/local/" + m.ENTRY + "?v=" + m.sha(self.files[m.ENTRY])[:12]
        self.enterContext(
            patch.dict(c.BASE, {name: m.sha(data) for name, data in self.old.items()})
        )
        for name, data in self.old.items():
            self.put("www/" + name, data)
            os.chmod(self.config / "www" / name, 0o644)
        self.put(m.DASH, m.encode(dashboard()))
        items = [
            dict(id=str(i), url=f"/local/example{i}.js", type="module")
            for i in range(59)
        ]
        items.append(dict(id="test", url=c.OLD, res_type="module"))
        self.put(m.RES, m.encode(dict(data=dict(items=items))))
        self.host = Mock()
        self.host.run.side_effect = self.fake
        self.host.archive_paths.side_effect = lambda _, required, timeout: required
        self.enterContext(patch.dict(os.environ, {"WD08_SNAPSHOT": ""}))
        self.enterContext(patch.object(c.time, "time", return_value=20))
        self.receipts = self.enterContext(patch.object(rc, "receipt"))
        self.proof = dict(id="0" * 64, inode=[3, 4])
        self.job(10, "a")

    def put(self, key, data):
        (self.config / key).write_bytes(data)

    def job(self, second, letter):
        self.proof.update(started=second, ended=second + 1)
        self.receipts.return_value = self.proof
        self.host.snapshots.return_value = [
            dict(
                id=letter * 64,
                time=f"1970-01-01T00:00:{second}Z",
                tags=["home-assistant"],
            )
        ]

    def fake(self, *args, **kwargs):
        self.assertEqual(args[:2], ("restic", "restore"))
        self.assertIn("--verify", args)
        dest = args[args.index("--target") + 1]
        self.assertTrue(dest.is_relative_to(self.case))
        self.assertEqual(list(dest.iterdir()), [])
        self.assertEqual(
            {args[i + 1] for i, k in enumerate(args) if k == "--include"},
            {"/" + k for k in c.KEYS},
        )
        for key in c.KEYS:
            (dest / key).parent.mkdir(exist_ok=True)
            shutil.copy2(self.config / key, dest / key)

    def simulate(self, rollback=False):
        return c.step(
            self.config,
            self.case,
            "f" * 40,
            self.files,
            self.host,
            self.proof,
            rollback,
        )

    def edit(self, url):
        value = c.load(self.config, m.RES)
        c.resource(value)["url"] = url
        self.put(m.RES, m.encode(value))

    def test_install_verify_and_revert(self):
        for _ in range(2):
            self.assertIn(self.url, self.simulate())
        self.assertEqual(self.host.run.call_count, 1)
        self.edit(self.url)
        self.assertIn("Await one", self.simulate())
        self.assertFalse((self.case / "acceptance.json").exists())
        self.job(30, "b")
        for _ in range(2):
            self.assertIn("encrypted recovery", self.simulate())
        self.assertEqual(self.host.run.call_count, 2)
        self.assertIn(c.OLD, self.simulate(True))
        self.edit(c.OLD)
        with patch.object(c.time, "time", return_value=40):
            self.assertIn("Await one", self.simulate(True))
        self.job(50, "c")
        for _ in range(2):
            self.assertIn("encrypted recovery", self.simulate(True))
        self.assertEqual(self.host.run.call_count, 3)
        self.assertRaises(m.Stop, self.simulate)
        c.baseline(self.config)

    def test_partial_pair(self):
        for rollback in (False, True):
            with self.subTest(rollback=rollback):
                if not rollback:
                    self.simulate()
                self.put("www/" + m.ENTRY, self.old[m.ENTRY])
                self.simulate(rollback)
                for name, data in (self.old if rollback else self.files).items():
                    self.assertEqual(m.read(self.config, "www/" + name), data)
        self.assertEqual(self.host.run.call_count, 1)

    def test_bad_baseline(self):
        self.assertRaises(m.Stop, self.simulate, True)
        self.put("www/" + m.MAIN, b"changed")
        self.assertRaises(m.Stop, self.simulate)
        self.put("www/" + m.MAIN, self.old[m.MAIN])
        self.edit(self.url)
        self.assertRaises(m.Stop, self.simulate)
        self.edit(c.OLD)
        bad = dashboard()
        bad["data"]["config"]["views"][2]["cards"][0]["routes"][1] = "/other"
        self.put(m.DASH, m.encode(bad))
        self.assertRaises(m.Stop, self.simulate)
        self.host.run.assert_not_called()

    def test_foreign_registration_and_drift(self):
        self.simulate()
        store = c.load(self.config, m.RES)
        for row in (
            dict(id="second", url=c.OLD),
            dict(id="second", url="/local/" + m.MAIN),
            dict(id="test", url="/local/other.js"),
            dict(id="0", url="/local/drift.js"),
        ):
            store["data"]["items"][0] = row
            self.put(m.RES, m.encode(store))
            self.assertRaises(m.Stop, self.simulate, True)
        self.assertEqual(m.read(self.config, "www/" + m.MAIN), self.files[m.MAIN])

    def test_file_dashboard_and_container_drift(self):
        self.simulate()
        self.proof["id"] = "1" * 64
        self.assertRaises(m.Stop, self.simulate)
        self.proof["id"] = "0" * 64
        for key in [m.DASH, "www/" + m.ENTRY]:
            data = m.read(self.config, key)
            self.put(key, data + b" ")
            self.assertRaises(m.Stop, self.simulate, True)
            self.put(key, data)
        os.chmod(self.config / "www" / m.MAIN, 0o600)
        self.assertRaises(m.Stop, self.simulate, True)

    def test_prior_tamper(self):
        self.simulate()
        prior = c.load(self.case, "before.json")["proof"]["restored"]
        (self.case / prior / "www" / m.MAIN).write_bytes(b"bad")
        self.assertRaises(m.Stop, self.simulate, True)

    def test_links_refused(self):
        os.link(self.config / "www" / m.ENTRY, self.case / "link")
        self.assertRaises(m.Stop, self.simulate)
        self.host.run.assert_not_called()

    def test_snapshot_guard(self):
        self.host.archive_paths.side_effect = lambda *a, **kw: set()
        self.assertRaises(rc.snapshots.Refuse, self.simulate)
        self.host.run.assert_not_called()
        c.baseline(self.config)

    def test_mismatched_pre_restore(self):
        def wrong(*args, **kw):
            self.fake(*args, **kw)
            (args[args.index("--target") + 1] / m.DASH).write_bytes(b"wrong")

        self.host.run.side_effect = wrong
        self.assertRaises(m.Stop, self.simulate)
        c.baseline(self.config)

    def test_post_timing_and_integrity(self):
        self.simulate()
        self.edit(self.url)
        self.simulate()
        self.job(20, "b")
        self.assertIn("Await one", self.simulate())
        self.job(30, "a")
        self.assertRaises(m.Stop, self.simulate)
        self.assertFalse((self.case / "installed-recovery.json").exists())

    def test_journal_gate(self):
        (self.case / "transaction.json").write_bytes(m.encode(dict(phase="candidate")))
        self.assertRaises(m.Stop, c.guarded, self.case, {}, self.host)
        self.host.run.assert_not_called()

    def test_terminal_selection_supersedes_enrollment(self):
        transaction = self.enterContext(patch.object(c, "Transaction")).return_value
        self.enterContext(patch.object(c, "verify_program"))
        deployment = self.enterContext(patch.object(c, "Enrolled")).return_value
        site = dict(project="test")
        transaction.plan = dict(deployment=site)
        selected = dict(pin=dict(version="2026.10.2"), inode=[3, 4])
        transaction.state = dict(selection=selected, backup=self.proof)
        transaction.from_dir = self.config
        transaction.check_selected.return_value = {"Id": self.proof["id"]}
        for phase in ["accepted", "rolled_back"]:
            c.atomic_json(self.case / "transaction.json", dict(phase=phase))
            self.assertEqual(
                c.guarded(self.case, site, self.host), (self.config, self.proof)
            )
            transaction.check_selected.assert_called_with(
                selected, need_running=True, require_policy="unless-stopped"
            )
            deployment.check_units.assert_called()
        transaction.state["backup"] = dict(self.proof, started=1)
        self.assertRaises(m.Stop, c.guarded, self.case, site, self.host)
        selected["pin"]["version"] = "drift"
        self.assertRaises(m.Stop, c.guarded, self.case, site, self.host)
        self.host.run.assert_not_called()

    def test_enrolled_guard_identity(self):
        compose = self.case / "compose"
        compose.write_bytes(b"test")
        enrollment = dict(
            config=str(self.config),
            file=m.sha(b"test"),
            model=c.model_hash({}),
            ref="test",
            pin={"version": "2026.10.2"},
            inode=[3, 4],
        )
        c.atomic_json(self.case / "enrollment.json", enrollment)
        site = dict(compose=str(compose), compose_owner=[1, 2])
        self.enterContext(patch.object(c, "verify_program"))
        info = {"Id": "0" * 64, "Image": "test"}
        observe = self.enterContext(
            patch.object(c, "observe", return_value=(info, compose, self.config))
        )
        verify = self.enterContext(patch.object(c, "verify_local"))
        deployment = self.enterContext(patch.object(c, "Enrolled")).return_value
        deployment.model.return_value = {}
        self.assertEqual(
            c.guarded(self.case, site, self.host), (self.config, self.proof)
        )
        observe.assert_called_once()
        verify.assert_called_once_with(
            self.host, "test", enrollment["pin"], identity="test"
        )
        deployment.check_units.assert_called_once()
        info["Id"] = "1" * 64
        self.assertRaises(m.Stop, c.guarded, self.case, site, self.host)
        info["Id"] = "0" * 64
        deployment.model.return_value = {"unexpected": True}
        self.assertRaises(m.Stop, c.guarded, self.case, site, self.host)
        self.host.run.assert_not_called()
