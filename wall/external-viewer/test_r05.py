"""Synthetic tables only. No installed sources, browser, guest process or network."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import r05

BASE = "https://webcams.skiwhitewater.com/webcams/"
KEYS = ("lodge", "summit", "raven", "glory", "weatherstick")
EXPECTED = [BASE+"time-lapse/"+key+".gif" for key in KEYS]
OLD = [BASE+key+"/current.jpg" for key in KEYS] + [
    "https://calendar.example/weather", "https://avalanche.example/en/map",
    *(f"https://calendar.example/weather/{i}" for i in range(12))]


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
        116: "    if not caller or not isinstance(message.get('url'), str): return",
        117: "    raw = message.get('url')",
        118: "    if not approved(raw):", 119: "        return",
        120: "    return guest(raw)",
    }
    lines.update({int(k): v for k, v in changes.items()})
    return numbered("host", lines, "\r\n")


def installed_host():
    # Synthetic equivalents of the reported field validator and separate caller check.
    return numbered("host", {
        1: "#!/usr/bin/python3",
        12: "CALLER = 'synthetic'",
        13: "permitted = frozenset(" + json.dumps(OLD) + ")",
        57: "def checked(message):",
        58: "    if (not isinstance(message, dict) or set(message) != {'url'} or "
            "not isinstance(message['url'], str) or message['url'] not in permitted):",
        59: "        raise ValueError('refused')",
        60: "    return message['url']",
        95: "def handle(message, launch):",
        96: "    return launch(checked(message))",
        114: "def setup(): pass",
        115: "def launch(message, caller, guest=None):",
        116: "    setup()",
        117: "    if caller != CALLER:",
        118: "        raise ValueError('caller')",
        119: "    return handle(message, guest)",
    }, "\r\n")


class NativeField(unittest.TestCase):
    def test_validated_field_and_independent_caller(self):
        original = installed_host()
        facts = {}
        candidate = r05.host_gate(original.decode(), facts)
        self.assertEqual(undo(candidate), original)
        self.assertEqual((facts["gate"],facts["caller_denial"]), (58,118))
        for source in (original, candidate):
            scope = {}
            exec(source, scope)
            valid = OLD + (EXPECTED if source == candidate else [])
            self.assertEqual(scope["permitted"], frozenset(valid))
            calls = []
            for url in valid:
                scope["launch"]({"url":url}, "synthetic", calls.append)
            self.assertEqual(calls, valid)
            for url in OLD + EXPECTED:
                with self.assertRaises(ValueError):
                    scope["launch"]({"url":url}, "other", calls.append)
            bad = list(negatives()) + ["", False, 0, {}, [], None, [EXPECTED[0]]]
            if source == original:
                bad += EXPECTED
            for message in [None, [], {}, {"href":OLD[0]}, {"url":OLD[0],"extra":True},
                            *({"url":url} for url in bad)]:
                with self.assertRaises(ValueError):
                    scope["launch"](message, "synthetic", calls.append)
            self.assertEqual(calls, valid)

    def test_reject_different_field_polarity_schema_and_caller(self):
        original = installed_host().decode()
        for old, new in (("not in permitted","in permitted"),
                         ("not in permitted","not in other"),
                         ("set(message) !=", "set(message) =="),
                         ("message['url'] not", "message['url'].strip() not"),
                         ("return message['url']", "return message['other']"),
                         ("return message['url']", "return message['url'].lower()"),
                         ("raise ValueError('refused')", "return False"),
                         ("caller !=", "caller =="), ("handle(message, guest)", "handle(caller, guest)"),
                         ("checked(message))", "message['url'])")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                r05.host_gate(original.replace(old,new),{})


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
                       {"119":"        guest(raw); return"}, {"120":"    return guest(other)"},
                       {"117":"    raw = message.get('href')"},
                       {"56":"frozenset = other"}, {"56":"def approved(raw): return True"},
                       {"117":"    raw = message.get('url').strip()"},
                       {"14":"    extra,})"}, {"14":"})\nother = "+repr(OLD)},
                       {"12":"permitted = unknown({"}):
            with self.subTest(lines=list(change)), self.assertRaises(ValueError):
                r05.host_gate(host_source(**change).decode(),{})

    def test_mapping_is_reported_without_guessing_values(self):
        pairs = ", ".join(repr(u)+": 'PRIVATE_SENTINEL'" for u in OLD)
        data = host_source(**{"12":"", "13":"permitted = {"+pairs+"}", "14":""})
        facts = {}
        with self.assertRaises(ValueError):
            r05.host_gate(data.decode(),facts)
        self.assertTrue(facts["camera_mapping"])
        self.assertNotIn("PRIVATE_SENTINEL",json.dumps(facts))


def undo(candidate):
    added = "".join(', "'+url+'"' for url in EXPECTED).encode()
    if candidate.count(added) != 1:
        raise AssertionError("unexpected insertion count")
    return candidate.replace(added, b"", 1)


def javascript(role):
    table = "const permits = new Set([" + ", ".join(map(json.dumps, OLD)) + ",]);"
    if role == "worker":
        return numbered(role, {
            1: table,
            8: "function policy(raw) { if (permits.has(raw)) return true;",
            9: "  return false; }",
            10: "function worker(message, frame) {",
            11: "  const target = message.url;",
            12: "  if (!frame || !policy(target)) { return false; }",
            17: "  chrome.runtime.sendNativeMessage('SYNTHETIC_HOST', {url:target});",
            18: "}",
        }, "\r\n")
    return numbered(role, {
        4: table,
        16: "const policy = (x) => permits.has(x);",
        26: "function click(event, anchor) {",
        27: "  const target = anchor.getAttribute('href');",
        28: "  if (!event.isTrusted || !policy(target)) return;",
        30: "  chrome.runtime.sendMessage({url:target});",
        31: "}",
    })


def installed_js(role):
    # Only the reported shapes are reproduced. Line 3 is an explicitly
    # synthetic example of a provably unchanged projection.
    table = "const permits = new Set(" + json.dumps(OLD) + ");"
    if role == "worker":
        return numbered(role, {
            1: table,
            3: "const origins = new Set([...permits].map(url => new URL(url).origin));",
            7: "function validate(message, sender) {",
            8: "  if (!message || Object.keys(message).sort().join(',') !== 'type,url' || "
               "message.type !== 'open' || !permits.has(message.url)) return false;",
            9: "  if (sender.id !== 'synthetic') return false;",
            10: "  if (sender.frame !== 1) return false;",
            11: "  if (sender.origin !== 'https://wall.example') return false;",
            12: "  return origins.has(new URL(message.url).origin);",
            13: "}",
            15: "function worker(message, sender, reply) {",
            16: "  if (!validate(message,sender)) {reply({ok:false,reason:'denied'});return false;}",
            17: "  chrome.runtime.sendNativeMessage('SYNTHETIC_HOST',{url:message.url}, reply);",
            18: "}",
        }, "\r\n")
    return numbered(role, {
        4: table,
        15: "function refresh() {",
        16: "  const available = permits.has(address.value);",
        17: "  button.disabled = busy || !dialog.open || !available;",
        18: "  label.textContent = available ? 'Open' : 'Denied';",
        19: "}",
        27: "function click(event) {",
        28: "  if (!event.isTrusted || !dialog.open || !navigator.userActivation.isActive || "
            "button.disabled || busy || !permits.has(address.value)) return;",
        29: "  busy = true;",
        30: "  chrome.runtime.sendMessage({type:'open',url:address.value}, reply);",
        31: "}",
    })


class Change(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)/"original"
        self.root.mkdir()
        self.scratch = self.root.parent/"scratch"
        self.scratch.mkdir(mode=0o700)
        self.out = self.scratch/"ww12b-stage"
        manifest = dict(manifest_version=3, version="0.5.0", key="synthetic-only",
                        permissions=["nativeMessaging"], background={"service_worker":"worker"},
                        content_scripts=[{"js":["content2","content1"]}])
        self.data = dict(launcher=b"test-only", manifest=json.dumps(manifest).encode(),
                         worker=javascript("worker"), content1=javascript("content1"),
                         content2=numbered("content2",{1:"// PRIVATE_SENTINEL location.href"}),
                         host=host_source())
        self.pins = {}
        for role, data in self.data.items():
            p = self.root/role
            p.write_bytes(data)
            p.chmod(0o700 if role in ("launcher","host") else 0o600)
            self.pins[role] = hashlib.sha256(data).hexdigest()
        self.paths = [self.root/k for k in ("launcher","manifest","host")]
        self.files = r05.baseline(self.pins,*self.paths)

    def run_tool(self, *args, pins=None, private=False):
        tool = Path(r05.__file__).resolve()
        paths = list(self.paths)
        if private:
            copy = self.scratch/"private.py"
            copy.write_text(tool.read_text().replace("PINS = None","PINS = "+repr(self.pins)))
            tool = copy
        else:
            receipt = self.scratch/"pins"
            receipt.write_text(json.dumps(pins or self.pins))
            paths.append(receipt)
        result = subprocess.run([sys.executable,"-IBS",str(tool),"stage",*args],
                                cwd=self.scratch, capture_output=True, text=True,
                                input="".join(str(p)+"\n" for p in paths))
        self.assertEqual(result.stderr,"")
        for private_text in [str(self.root),"PRIVATE_SENTINEL","synthetic-only","SYNTHETIC_HOST",
                             "permits","policy","approved","https://",*self.pins.values()]:
            self.assertNotIn(private_text,result.stdout)
        return result

    def test_noninteractive_rollback_and_unchanged_files(self):
        result = self.run_tool(private=True)
        self.assertEqual(result.returncode,0,result.stdout)
        roles = json.loads(result.stdout)["roles"]
        self.assertEqual(roles["content2"],{"status":"unchanged"})
        self.assertEqual([roles[k]["gate"] for k in r05.EDIT],[8,16,58])
        self.assertEqual(roles["content1"]["gesture"],28)
        self.assertEqual(roles["worker"]["send"],17)
        self.assertEqual(r05.baseline(self.pins,*self.paths),self.files)
        self.assertEqual(stat.S_IMODE(self.out.stat().st_mode),0o700)
        self.assertEqual({p.name for p in self.out.iterdir()},
                         {k+"."+suffix for k in r05.EDIT for suffix in ("original","candidate")})
        for role in r05.EDIT:
            live = self.root/role
            shutil.copy2(self.out/(role+".candidate"),live)
            self.assertEqual(undo(live.read_bytes()),self.data[role])
            self.assertEqual(stat.S_IMODE(live.stat().st_mode),self.files[role][1])
        for role in ("launcher","manifest","content2"):
            self.assertEqual(r05.read(self.root/role),self.files[role])
        for role in r05.EDIT:
            shutil.copy2(self.out/(role+".original"),self.root/role)
        self.assertEqual(r05.baseline(self.pins,*self.paths),self.files)

    def test_blocked_host_shape_sanitized_in_same_run(self):
        host = host_source(**{"12":"PRIVATE_SENTINEL = dict.fromkeys([",
                              "14":"])", "58":"    if raw in PRIVATE_SENTINEL:"})
        self.paths[-1].write_bytes(host)
        result = self.run_tool(pins=dict(self.pins,host=hashlib.sha256(host).hexdigest()))
        self.assertEqual(result.returncode,2,result.stdout)
        report = json.loads(result.stdout)["roles"]
        self.assertEqual(report["worker"]["status"],"matched")
        self.assertEqual(report["host"]["status"],"unsupported")
        self.assertIn("in",report["host"]["structure"]["58"])
        self.assertIn("118",report["host"]["structure"])
        self.assertFalse(self.out.exists())

    def test_each_guard_and_path(self):
        for role in self.data:
            with self.assertRaises(ValueError):
                r05.baseline(dict(self.pins,**{role:"0"*64}),*self.paths)
        self.assertEqual(self.run_tool(pins=dict(self.pins,worker="0"*64)).returncode,1)
        self.assertFalse(self.out.exists())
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

    def test_redacted_js_and_host_failure_together(self):
        modified = dict(self.pins)
        for role, old, new in (
                ("worker", "message.url", "new URL(message.url).href"),
                ("content1", "target = anchor", "target = PRIVATE_SENTINEL || anchor"),
                ("host", "raw in permitted", "raw.strip() in permitted")):
            data = self.data[role].replace(old.encode(),new.encode())
            (self.root/role).write_bytes(data)
            modified[role] = hashlib.sha256(data).hexdigest()
        result = self.run_tool(pins=modified)
        self.assertEqual(result.returncode,2)
        report = json.loads(result.stdout)["roles"]
        for role in r05.EDIT:
            self.assertEqual(report[role]["status"],"unsupported")
            self.assertIn("structure",report[role])
        self.assertIn("URL",report["worker"]["structure"]["11"])
        self.assertIn("strip",report["host"]["structure"]["58"])
        self.assertNotIn("structure",report["content2"])
        self.assertFalse(self.out.exists())

    def test_legacy_check_drift_blocked_by_independent_receipt(self):
        # Sender and guest isolation are existing r05 policy. No inference
        # from names like "frame" or private launcher arguments is needed.
        for role, guard in (("worker", b"!frame || "), ("host", b"not caller or ")):
            with self.subTest(role=role):
                path = self.root/role
                self.assertIn(guard,self.data[role])
                path.write_bytes(self.data[role].replace(guard,b""))
                result = self.run_tool(private=True)
                self.assertEqual(result.returncode,1)
                self.assertFalse(self.out.exists())
                path.write_bytes(self.data[role])

    def test_no_bypass_partial_write_or_overwrite(self):
        self.assertEqual(self.run_tool("worker:1").returncode,1)
        self.assertFalse(self.out.exists())
        self.scratch.chmod(0o755)
        self.assertEqual(self.run_tool().returncode,1)
        self.scratch.chmod(0o700)
        with patch.object(r05,"read",side_effect=OSError), self.assertRaises(OSError):
            r05.stage(self.files,r05.analyze(self.files)[1],self.out)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.run_tool().returncode,0)
        before = {p:p.read_bytes() for p in self.out.iterdir()}
        self.assertEqual(self.run_tool().returncode,1)
        self.assertEqual(before,{p:p.read_bytes() for p in self.out.iterdir()})

    def test_ambiguous_or_unsafe_js_blocks_entire_stage(self):
        for role, old, new in (
            ("worker","permits.has(raw)","other.has(raw)"),
            ("worker","permits.has(raw)","permits.has(raw.trim())"),
            ("worker","if (permits.has(raw))","if (!permits.has(raw))"),
            ("worker","return true","return false"),
            ("worker","return false; }","return false; } const other = permits;"),
            ("worker","!policy(target)","policy(target)"),
            ("worker","!policy(target)","!policy(target) && false"),
            ("worker","{ return false; }","{ if (frame) return false; }"),
            ("worker","if (!frame","if (frame) if (!frame"),
            ("worker","message.url;","message.url.trim();"),
            ("worker","message.url;","message.href;"),
            ("worker","url:target","url:other"),
            ("worker","url:target","url:target, ...extra"),
            ("worker","url:target","url:target, url:other"),
            ("worker","return false; }","return false; } permits.add('x');"),
            ("worker","new Set","new Map"),
            ("worker","lodge/","road/"),
            ("worker","function policy","// function policy"),
            ("worker","function policy","/* "+EXPECTED[1]+" */ function policy"),
            ("worker","sendNativeMessage","sendMessage"),
            ("content1","anchor.getAttribute('href')","anchor.href"),
            ("content1","!event.isTrusted","event.isTrusted"),
            ("content1","isTrusted","trusted"),
            ("content1","!policy(target)","!policy(other)"),
            ("content1","!policy(target)","!policy(target.trim())"),
            ("content1","permits.has(x)","'permits.has(x)'"),
            ("content1","permits.has(x)","permits.has(x) || false ? false : true"),
            ("content1","url:target","href:target"),
            ("content2","PRIVATE_SENTINEL",OLD[0]),
        ):
            with self.subTest(role=role, new=new):
                raw, mode = self.files[role]
                self.assertIn(old.encode(),raw)
                changed = raw.replace(old.encode(),new.encode())
                report, changes = r05.analyze({**self.files,role:(changed,mode)})
                self.assertEqual(changes,{})
                self.assertEqual(report[role]["status"],"unsupported")
                self.assertNotIn("PRIVATE_SENTINEL",json.dumps(report))

    def test_direct_negative_guard(self):
        raw = javascript("worker").replace(b"function policy(raw) { if (permits.has(raw)) return true;",b"")
        raw = raw.replace(b"  return false; }",b"").replace(b"policy(target)",b"permits.has(target)")
        self.assertEqual(undo(r05.js_gate("worker",raw.decode(),{})),raw)

    def test_synthetic_chain(self):
        self.assertEqual(list(r05.GIFS),EXPECTED)
        self.assertEqual(len(set(negatives())),122)
        values = OLD + EXPECTED + list(negatives()) + ["",None,False,0,[],{},[EXPECTED[0]]]
        self.assertEqual(self.run_tool().returncode,0)
        for after in (False,True):
            suffix = ".candidate" if after else ".original"
            # Execute only locally authored fixtures. The JS contexts model
            # distinct isolated scripts and capture the native message.
            code = """
            let sent = [];
            const chrome = {runtime:{
              sendMessage: message => worker(message, frame),
              sendNativeMessage: (host, message) => sent.push(message)
            }};
            const worker = (() => { WORKER ; return worker; })();
            const click = (() => { CONTENT ; return click; })();
            let frame;
            const inputs=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
            console.log(JSON.stringify(inputs.map(raw => {
              const invoke = (trusted,valid) => {
                sent = []; frame = valid;
                click({isTrusted:trusted},{getAttribute:key => key==='href'?raw:null});
                return sent;
              };
              sent = []; worker({url:raw},true); const direct = sent;
              return [invoke(true,true),invoke(false,true),invoke(true,false),direct];
            })));
            """.replace("WORKER",(self.out/("worker"+suffix)).read_text()).replace(
                "CONTENT",(self.out/("content1"+suffix)).read_text())
            results = json.loads(subprocess.check_output(["node","-e",code],input=json.dumps(values).encode()))
            namespace = {}
            exec((self.out/("host"+suffix)).read_bytes(),namespace)
            accepted = OLD + (EXPECTED if after else [])
            for raw,flags in zip(values,results,strict=True):
                messages = [{"url":raw}] if raw in accepted else []
                self.assertEqual(flags,[messages,[],[],messages])
                calls = []
                view = {"camera":4,"modal":True,"scroll":182,"focus":"origin"}
                windows = [view]
                def guest(url):
                    calls.append(url)
                    windows.append({"url":url,"profile":"disposable"})
                    return windows.pop()
                launch = namespace["launch"]
                self.assertIsNone(launch({"url":raw},False,guest))
                result = launch({"url":raw},True,guest)
                self.assertEqual(calls,[raw] if messages else [])
                self.assertEqual(result,{"url":raw,"profile":"disposable"} if messages else None)
                self.assertIs(windows[0],view)
                self.assertEqual(windows,[{"camera":4,"modal":True,"scroll":182,"focus":"origin"}])

    def observed_files(self):
        for role in r05.EDIT:
            raw = installed_host() if role == "host" else installed_js(role)
            self.data[role] = raw
            (self.root/role).write_bytes(raw)
            self.pins[role] = hashlib.sha256(raw).hexdigest()
        return r05.baseline(self.pins,*self.paths)

    def test_observed_stage_and_rollback(self):
        files = self.observed_files()
        result = self.run_tool()
        self.assertEqual(result.returncode,0,result.stdout)
        roles = json.loads(result.stdout)["roles"]
        self.assertEqual(roles["worker"]["secondary"],"unchanged origin set")
        self.assertEqual(roles["worker"]["table_references"],[3,8])
        self.assertEqual(roles["content1"]["table_references"],[16,28])
        self.assertEqual(roles["host"]["validated_return"],60)
        self.assertEqual(r05.baseline(self.pins,*self.paths),files)
        for role in r05.EDIT:
            candidate, mode = r05.read(self.out/(role+".candidate"))
            self.assertEqual((undo(candidate),mode),files[role])
            self.assertEqual(r05.read(self.out/(role+".original")),files[role])
            shutil.copy2(self.out/(role+".candidate"),self.root/role)
        for role in ("launcher","manifest","content2"):
            self.assertEqual(r05.read(self.root/role),files[role])
        for role in r05.EDIT:
            shutil.copy2(self.out/(role+".original"),self.root/role)
        self.assertEqual(r05.baseline(self.pins,*self.paths),files)

    def test_tampered_candidate_suppresses_all_output(self):
        files = self.observed_files()
        _, changes = r05.analyze(files)
        for role, candidate in changes.items():
            for altered in (candidate+b" ", candidate.replace(b"lodge.gif",b"other.gif"),
                            candidate+r05.ADDITION, candidate.replace(b"current.jpg",b"gone.jpg")):
                with self.subTest(role=role), self.assertRaises(ValueError):
                    r05.stage(files,{**changes,role:altered},self.out)
                self.assertFalse(self.out.exists())

    def test_unknown_secondary_operation_reports_only_line_three(self):
        self.observed_files()
        worker = self.data["worker"].splitlines(keepends=True)
        worker[2] = b"const PRIVATE_SENTINEL = permits.size;\r\n"
        changed = b"".join(worker)
        (self.root/"worker").write_bytes(changed)
        result = self.run_tool(pins=dict(self.pins,worker=hashlib.sha256(changed).hexdigest()))
        self.assertEqual(result.returncode,2)
        report = json.loads(result.stdout)["roles"]
        self.assertEqual(report["worker"]["secondary"],"unverified")
        self.assertEqual(list(report["worker"]["structure"]),["3"])
        self.assertIn("size",report["worker"]["structure"]["3"])
        self.assertEqual(report["content1"]["status"],"matched")
        self.assertEqual(report["host"]["status"],"matched")
        self.assertFalse(self.out.exists())

    def test_refuse_secondary_mutations_escapes_and_changed_results(self):
        worker = installed_js("worker").decode().splitlines()
        for operation in ("permits.clear();", "permits.delete('x');", "permits.add('x');",
                          "const alias = permits;", "inspect(permits);", "const n = permits.size;",
                          "const probe = permits.has(message.url);",
                          "const origins = [...permits].map(x=>new URL(x).origin);",
                          "const origins = new Set([...permits].map(x=>new URL(x).pathname));",
                          "const origins = new Set([...permits].map(x=>new URL(other).host));"):
            worker[2] = operation
            with self.subTest(operation=operation), self.assertRaises(ValueError):
                r05.js_gate("worker","\n".join(worker),{})
        for operation in ("const probe = permits.has('fixed');",
                          "const sites = new Set(Array.from(permits).map((x)=>new URL(x).host));",
                          "const sites = new Set(Array.from(permits, x=>new URL(x).hostname));"):
            worker[2] = operation
            source = "\n".join(worker)
            with self.subTest(operation=operation):
                self.assertEqual(undo(r05.js_gate("worker",source,{})),source.encode())

    def test_installed_guard_mismatches_fail_closed(self):
        files = self.observed_files()
        for role, old, new in (
            ("worker","!permits.has","permits.has"),
            ("worker","!validate(message,sender)","!validate(other,sender)"),
            ("worker","!validate(message,sender)","validate(message,sender)"),
            ("worker","url:message.url","url:message.href"),
            ("worker","{url:message.url}","{url:message.url,extra:true}"),
            ("content1","available = permits.has(address.value)","available = permits.has(other.value)"),
            ("content1","!permits.has(address.value)","!permits.has(address.href)"),
            ("content1","url:address.value","url:address.other"),
            ("content1","!available;","available;"),
            ("content1","!event.isTrusted","event.isTrusted"),
            ("content1","!navigator.userActivation.isActive","true"),
            ("content1","button.disabled || busy","button.disabled && busy"),
            ("content1","!dialog.open","dialog.open"),
        ):
            raw, mode = files[role]
            self.assertIn(old.encode(),raw)
            with self.subTest(role=role,old=old):
                altered = raw.replace(old.encode(),new.encode())
                self.assertFalse(r05.analyze({**files,role:(altered,mode)})[1])
        for role in r05.EDIT:
            raw, mode = files[role]
            last = ', "'+OLD[-1]+'"'
            for substitute in ("", last+', "https://extra.example/"', ', "'+OLD[-2]+'"'):
                altered = raw.replace(last.encode(),substitute.encode())
                with self.subTest(role=role,substitute=substitute):
                    self.assertFalse(r05.analyze({**files,role:(altered,mode)})[1])

    def test_observed_availability_click_worker_and_native_decisions(self):
        self.observed_files()
        self.assertEqual(self.run_tool().returncode,0)
        inputs = OLD + EXPECTED + list(negatives()) + ["",None,False,0,[],{},[EXPECTED[0]]]
        for suffix in (".original",".candidate"):
            # Execute only our own synthetic fixtures. Simulate each boundary
            # separately too, so upstream denial cannot mask a downstream grant.
            code = """
            let bridge=[], native=[];
            const sender={id:'synthetic',frame:1,origin:'https://wall.example'};
            const reply=()=>{};
            const chrome={runtime:{
              sendMessage(m){bridge.push(m);worker(m,sender,reply)},
              sendNativeMessage(h,m){native.push(m)}
            }};
            const {worker,origins}=(()=>{ WORKER ;return {worker,origins:[...origins]}})();
            const address={},button={},dialog={},label={},navigator={userActivation:{}};
            let busy;
            const {click,refresh}=(()=>{ CONTENT ;return {click,refresh}})();
            const matrix=JSON.parse(require('node:fs').readFileSync(0,'utf8')).map(url=>{
              function invoke(mode){
                bridge=[]; native=[]; address.value=url; dialog.open=true; busy=false;
                navigator.userActivation.isActive=true;
                refresh();
                const enabled=!button.disabled;
                if(mode==='force') button.disabled=false;
                if(mode==='stale') address.value='https://unapproved.example/';
                if(mode==='closed') dialog.open=false;
                if(mode==='busy') busy=true;
                if(mode==='inactive') navigator.userActivation.isActive=false;
                if(mode==='disabled') button.disabled=true;
                click({isTrusted:mode!=='untrusted'});
                if(mode==='repeat') click({isTrusted:true});
                return [enabled, bridge, native];
              }
              const msg={type:'open',url};
              function direct(data,change={}){
                native=[];
                worker(data,{...sender,...change},reply);
                return native;
              }
              return [invoke('repeat'),invoke('force'),direct(msg),
                ['untrusted','closed','inactive','busy','disabled','stale'].map(k=>invoke(k).slice(1)),
                [direct(msg,{frame:0}),direct(msg,{id:'other'}),direct(msg,{origin:'https://other.example'}),
                 direct({...msg,type:'other'}),direct({...msg,extra:1}),direct(null)]];
            });
            console.log(JSON.stringify({matrix,origins}));
            """.replace("WORKER",(self.out/("worker"+suffix)).read_text()).replace(
                "CONTENT",(self.out/("content1"+suffix)).read_text())
            outcome = json.loads(subprocess.check_output(["node","-e",code],input=json.dumps(inputs).encode()))
            self.assertEqual(outcome["origins"],["https://webcams.skiwhitewater.com",
                             "https://calendar.example","https://avalanche.example"])
            namespace = {}
            exec((self.out/("host"+suffix)).read_bytes(),namespace)
            accepted = OLD + (EXPECTED if suffix == ".candidate" else [])
            guests = []
            for url, (tap, forced, direct, blocked, invalid) in zip(inputs,outcome["matrix"],strict=True):
                allowed = url in accepted
                sent = [{"url":url}] if allowed else []
                self.assertEqual(tap,[allowed,[{"type":"open","url":url}] if allowed else [],sent])
                self.assertEqual(forced,tap)
                self.assertEqual(direct,sent)
                self.assertEqual(blocked,[[[],[]]]*6)
                self.assertEqual(invalid,[[]]*6)
                for message in tap[2]:
                    namespace["launch"](message,"synthetic",guests.append)
            self.assertEqual(guests,accepted)

    def fixed_files(self):
        files = self.observed_files()
        extra = "https://other.example/approved"
        lines = files["worker"][0].splitlines()
        lines[1] = b'const extra = "https://other.example/approved";'
        lines[2] = b'permits.add(extra);'
        lines[11] = b'  return true;'
        files["worker"] = (b"\n".join(lines)+b"\n", 0o600)
        files["host"] = (installed_host().replace(json.dumps(OLD).encode(),
                         json.dumps(OLD+[extra]).encode()), 0o700)
        return files, extra

    def test_fixed_add_native_equality(self):
        files, extra = self.fixed_files()
        reports, changes = r05.analyze(files)
        self.assertTrue(reports["host"]["worker_set_match"])
        r05.stage(files, changes, self.out)
        for role in r05.EDIT:
            self.assertEqual(undo(changes[role]), files[role][0])
        for suffix in (".original", ".candidate"):
            code = (self.out/("worker"+suffix)).read_text() + """
            const sender = {id:"synthetic",frame:1,origin:"https://wall.example"};
            const inputs = JSON.parse(require("fs").readFileSync(0,"utf8"));
            console.log(JSON.stringify(inputs.map(url=>validate({url,type:"open"},sender))));
            """
            scope = {}
            exec((self.out/("host"+suffix)).read_bytes(), scope)
            inputs = OLD + [extra] + EXPECTED + list(negatives())
            results = json.loads(subprocess.check_output(["node","-e",code],
                                 input=json.dumps(inputs).encode()))
            accepted = OLD + [extra] + (EXPECTED if suffix == ".candidate" else [])
            for url, ok in zip(inputs, results, strict=True):
                self.assertEqual(ok, url in accepted)
                if ok:
                    self.assertEqual(scope["checked"]({"url":url}), url)
                else:
                    with self.assertRaises(ValueError):
                        scope["checked"]({"url":url})

    def test_fixed_add_mismatch(self):
        files, extra = self.fixed_files()
        for role, old, new in [
            ("host",extra,"https://other.example/different"),
            ("worker","permits.add(extra)","permits.add(other)"),
            ("worker",json.dumps(extra),"message.url"),
            ("worker","const extra","let extra"),
            ("worker",extra,"http://other.example/approved"),
            ("worker",extra,OLD[0]),
        ]:
            data, mode = files[role]
            changed = data.replace(old.encode(),new.encode())
            self.assertNotEqual(changed,data)
            with self.subTest(role=role,new=new):
                self.assertEqual(r05.analyze({**files, role:(changed,mode)})[1], {})
        self.assertFalse(self.out.exists())

    def test_mobile_contract(self):
        path = Path(__file__).resolve().parents[1]/"whitewater-access/frontend/russell-wall-whitewater.js"
        frontend = path.read_bytes()
        self.assertEqual(hashlib.sha256(frontend).hexdigest(),
                         "54662b7d35a2e18126e2a3cafe29842f175707f3739ed3b2487170ac8da7f8d8")
        for url in EXPECTED:
            self.assertIn(url.encode(),frontend)


if __name__ == "__main__":
    unittest.main()
