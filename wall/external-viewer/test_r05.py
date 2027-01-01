"""Synthetic tables only. No installed sources, browser, guest process or network."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import r05

BASE = "https://webcams.skiwhitewater.com/webcams/"
KEYS = ("lodge", "summit", "raven", "glory", "weatherstick")
EXPECTED = [BASE+"time-lapse/"+key+".gif" for key in KEYS]
OLD = [BASE+key+"/current.jpg" for key in KEYS] + [
    "https://calendar.example/weather", "https://avalanche.example/en/map"]
ROWS = ",\r\n  ".join(json.dumps(value) for value in OLD)
JS = ('const permitted = new Set([\r\n  '+ROWS+',\r\n]);\r\n'
      'function request(raw, trusted, frame) {\r\n'
      '  return trusted && frame && permitted.has(raw);\r\n}\r\n').encode()
PY = ('''#!/usr/bin/python3
permitted = {
  '''+ROWS+'''
}
def launch(raw, caller, guest):
    if caller and raw in permitted:
        return guest(raw)
''').encode()


def negatives():
    for u in EXPECTED:
        yield from (u+"?",u+"?x",u+"#",u+"#x",u+"\n"," "+u,u.upper(),u+"/",
                    u.replace("https:", "http:"),u.replace("https:", "file:"),
                    u.replace("https:", ""),u.replace("//","//user@"),
                    u.replace(".com/",".com:443/"),u.replace(".com/",".com:8443/"),
                    u.replace(".com/",".com./"),u.replace(".com/",".com.other.example/"),
                    u.replace("webcams.", "other."),u.replace(".com/",".com@other.example/"),
                    u.replace("time-lapse/", "time-lapse/../time-lapse/"),
                    u.replace("/webcams/","//webcams/"),u.replace(".gif","%2egif"),
                    u.replace(".gif",".GIF"),u.replace("time-lapse/", "time-lapse\\"))
    for name in ("road.gif","highway6.gif","snowplot.gif","other.gif","lodge.jpg",""):
        yield BASE+"time-lapse/"+name
    yield "https://unapproved.example/"


def numbered(role, code, newline="\n"):
    return (newline.join(code.get(i, "") for i in range(1, r05.LINES[role]+1)) + newline).encode()


def host_source(**changes):
    # Fabricated source matching only the observed layout, including a wrapper
    # and a comment that the old literal-collection regex could not recognize.
    lines = {
        1: "#!/usr/bin/python3",
        12: "permitted: frozenset = frozenset({  # synthetic",
        13: "    " + ", ".join(map(json.dumps, OLD)) + ",  # keep",
        14: "})", 57: "def approved(raw):", 58: "    if raw in permitted:",
        59: "        return True", 60: "    return False",
        115: "def launch(message, caller, guest):",
        116: "    if not caller: return",
        117: "    raw = message.get('url')",
        118: "    if not approved(raw):", 119: "        return",
        120: "    return guest(raw)",
    }
    lines.update({int(k): v for k, v in changes.items()})
    return numbered("host", lines, "\r\n")


class HostGate(unittest.TestCase):
    def test_literal_collections_and_verified_consumer(self):
        for opener, end in (("{","}"), ("[","]"), ("(",")"), ("set([","])"),
                            ("frozenset({","})"), ("tuple([","])")):
            for membership in ({"58":"    return raw in permitted", "59":""},
                               {"58":"", "59":"    return raw in permitted or False"}, {}):
                with self.subTest(opener=opener, membership=membership):
                    original = host_source(**{"12":"permitted = "+opener, "14":end,
                                              **membership}).replace(b'keep', 'café'.encode())
                    facts = {}
                    changed = r05.host_gate(original.decode(), facts)
                    self.assertEqual(facts["denial"],118)
                    self.assertEqual(undo(changed), original)
                    scope = {}
                    exec(changed,scope)  # Synthetic fixture only.
                    self.assertEqual(set(scope["permitted"]),set(OLD + EXPECTED))

    def test_refuse_unused_mutating_inverted_or_normalized_policy(self):
        for change in ({"58":"    if raw not in permitted:"}, {"59":"        return False"},
                       {"58":"    if raw.strip() in permitted:"},
                       {"58":"    if raw in other:"}, {"58":"    return not raw in permitted","59":""},
                       {"56":"spare = permitted"}, {"56":"permitted = other"},
                       {"57":"def approved(raw): raw = raw.strip()", "58":"", "59":"", "60":""},
                       {"118":"    if approved(raw):"}, {"118":"    if not approved(raw.lower()):"},
                       {"118":"    if not other(raw):"}, {"119":"        return True"},
                       {"117":"    raw = message.get('url').strip()"},
                       {"14":"    extra,})"}, {"14":"})\nother = "+repr(OLD)},
                       {"12":"permitted = unknown({"}):
            with self.subTest(lines=list(change)), self.assertRaises(ValueError):
                r05.host_gate(host_source(**change).decode(),{})


def undo(candidate):
    added = "".join(', "'+url+'"' for url in EXPECTED).encode()
    if candidate.count(added) != 1:
        raise AssertionError("unexpected insertion count")
    return candidate.replace(added, b"", 1)


class Change(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        manifest = dict(manifest_version=3, version="0.5.0", key="synthetic-only",
                        permissions=["nativeMessaging"], background={"service_worker":"worker"},
                        content_scripts=[{"js":["content2","content1"]}])
        self.data = dict(launcher=b"test-only",manifest=json.dumps(manifest).encode(),
                         worker=JS,content1=b"// synthetic getAttribute('href')",
                         content2=b"// PRIVATE_SENTINEL location.href",host=PY)
        self.pins = {}
        for role, data in self.data.items():
            p = self.root/role
            p.write_bytes(data)
            p.chmod(0o700 if role in ("launcher","host") else 0o600)
            self.pins[role] = hashlib.sha256(data).hexdigest()
        self.paths = [self.root/k for k in ("launcher","manifest","host")]
        self.files = r05.baseline(self.pins,*self.paths)

    def test_inspection_is_redacted_and_read_only(self):
        with patch.object(r05, "PINS", self.pins), patch("getpass.getpass",side_effect=map(str,self.paths)), \
             patch("sys.stdout", new_callable=io.StringIO) as output:
            r05.main(["inspect"])
        report = output.getvalue()
        for private in [str(self.root),"PRIVATE_SENTINEL","synthetic-only","https://",*self.pins.values()]:
            self.assertNotIn(private,report)
        self.assertEqual([v["table_lines"] for v in json.loads(report).values()],[[1],[],[],[2]])
        self.assertEqual(self.data,{p.name:p.read_bytes() for p in self.root.iterdir()})

    def test_each_guard_and_path(self):
        for role in self.data:
            with self.assertRaises(ValueError):
                r05.baseline(dict(self.pins,**{role:"0"*64}),*self.paths)
        self.paths[2].chmod(0o755)
        with self.assertRaises(ValueError):
            r05.baseline(self.pins,*self.paths)
        self.paths[2].chmod(0o700)
        link = self.root/"other"
        link.symlink_to(self.paths[2])
        with self.assertRaises(ValueError):
            r05.baseline(self.pins,*self.paths[:2],link)
        link.unlink()
        os.link(self.paths[2],link)
        with self.assertRaises(ValueError):
            r05.baseline(self.pins,*self.paths)

    def test_no_guessing_or_partial_stage(self):
        out = self.root/"stage"
        for bad in ([],["worker:1","host:10"],["worker:1","worker:1"],["content1:1"],["launcher:1"]):
            with self.assertRaises(ValueError):
                r05.stage(self.files,bad,out)
            self.assertFalse(out.exists())
        for data in (b"const paths = buildCameras();",JS.replace(b"lodge",b"road"),
                     JS.replace(b"current.jpg",b"current.png"),JS+b"// "+EXPECTED[1].encode()):
            with self.assertRaises(ValueError):
                r05.patched("worker",data,1)
        r05.stage(self.files,["worker:1"],out)
        self.assertEqual(sorted(p.name for p in out.iterdir()),["worker.candidate","worker.original"])
        with self.assertRaises(FileExistsError):
            r05.stage(self.files,["worker:1"],out)

    def test_only_five_additions_and_exact_restoration(self):
        out = self.root/"stage"
        r05.stage(self.files,["worker:1","host:2"],out)
        self.assertEqual(r05.baseline(self.pins,*self.paths), self.files)
        for role in ("worker","host"):
            live = self.root/role
            shutil.copy2(out/(role+".candidate"),live)
            changed = live.read_bytes()
            original = self.data[role]
            gap = "\r\n  " if role=="worker" else "\n  "
            additions = "".join(','+gap+'"'+url+'"' for url in EXPECTED).encode()
            self.assertEqual(changed.replace(additions,b"",1),original)
            self.assertEqual(changed.count(additions),1)
            shutil.copy2(out/(role+".original"),live)
            self.assertEqual(live.read_bytes(),original)
            self.assertEqual(stat.S_IMODE(live.stat().st_mode),self.files[role][1])
        self.assertEqual(r05.baseline(self.pins,*self.paths),self.files)

    def test_synthetic_worker_and_host(self):
        self.assertEqual(list(r05.GIFS),EXPECTED)
        bad = list(negatives())
        values = OLD + EXPECTED + bad
        for after in (False,True):
            js = r05.patched("worker",JS,1) if after else JS
            py = r05.patched("host",PY,2) if after else PY
            # Execute only these two locally authored fixtures.
            code = js.decode()+'''
            const inputs=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
            console.log(JSON.stringify(inputs.map(u=>[request(u,true,true),
                request(u,false,true),request(u,true,false)])));'''
            results = json.loads(subprocess.check_output(["node","-e",code],input=json.dumps(values).encode()))
            namespace = {}
            exec(py,namespace)
            launch = namespace["launch"]
            accepted = set(OLD + (EXPECTED if after else []))
            for raw,flags in zip(values,results,strict=True):
                self.assertEqual(flags,[raw in accepted,False,False])
                calls = []
                self.assertIsNone(launch(raw,False,calls.append))
                launch(raw,True,calls.append)
                self.assertEqual(calls,[raw] if raw in accepted else [])

    def test_existing_guest_return_contract_double(self):
        # Model the existing call and return. No window or URL is actually opened.
        for source in (PY,r05.patched("host",PY,2)):
            namespace = {}
            exec(source,namespace)
            allowed = OLD if source == PY else OLD + EXPECTED
            for target in allowed:
                view = {"camera":4,"modal":True,"scroll":182,"focus":"origin"}
                windows = [view]
                def guest(url):
                    windows.append({"url":url,"profile":"disposable"})
                    return windows.pop()
                self.assertEqual(namespace["launch"](target,True,guest),
                                 {"url":target,"profile":"disposable"})
                self.assertIs(windows[0],view)
                self.assertEqual(windows,[{"camera":4,"modal":True,"scroll":182,"focus":"origin"}])

    def test_mobile_contract(self):
        path = Path(__file__).resolve().parents[1]/"whitewater-access/frontend/russell-wall-whitewater.js"
        frontend = path.read_bytes()
        self.assertEqual(hashlib.sha256(frontend).hexdigest(),
                         "54662b7d35a2e18126e2a3cafe29842f175707f3739ed3b2487170ac8da7f8d8")
        for url in EXPECTED:
            self.assertIn(url.encode(),frontend)


if __name__ == "__main__":
    unittest.main()
