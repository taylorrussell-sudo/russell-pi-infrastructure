"""Real HA, Mountain and Restic on loopback. All provider data and identities are fixtures."""

import asyncio
import base64
import hashlib
import ipaddress
import json
import logging
import os
import runpy
import shutil
import ssl
import subprocess
import sys
import tempfile
from collections import Counter
from email.utils import formatdate
from functools import partial
from pathlib import Path
from threading import Event, Thread

import aiohttp
import ifaddr
from homeassistant import bootstrap, runner
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.components.onboarding.const import STEPS
from homeassistant.const import __version__

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE.parent / "calendar-access/tests"))
from expert import MARKER, exercise
from overview import exercise_overview
from transition import rehearse, verify
from recovery import RecoveryLab
from served import BASE, EXPERT, FROZEN, PATCH, OVERVIEW, entities

DOMAIN = "russell_wall_whitewater"
API = "/v1/"
RESOURCE = "russell-wall-whitewater.js"
ROUTE = "wall-integration-test"
WALL = "http://127.0.0.1:8123"
ADDRESS = "http://127.0.0.1:8766/"


class DebugProbe(logging.Handler):
    """Keep only flags. Never write request credentials or content to test output."""

    def __init__(self, png):
        super().__init__()
        self.markers = (
            "Synthetic Kootenay bulletin",
            MARKER,
            base64.b64encode(png)[:256].decode(),
            repr(png[:64])[2:-1],
        )
        self.content_seen = False
        self.saw_websocket = False
        self.saw_guidance = False

    def emit(self, record):
        message = record.getMessage()
        self.content_seen |= any(marker in message for marker in self.markers)
        self.saw_websocket |= "Sending " in message and "mountain-session" in message
        self.saw_guidance |= "Serving /api/russell_wall_whitewater/guidance/" in message


def isolate(event, args):
    if (
        event in ("socket.connect", "socket.sendto")
        and isinstance(args[1], tuple)
        and not ipaddress.ip_address(args[1][0]).is_loopback
    ):
        raise PermissionError("Local fixture only")


def configuration(root, candidate, tls=False, module="0.3.0"):
    text = """homeassistant:
  name: Fixture
  latitude: 0
  longitude: 0
  elevation: 0
  time_zone: UTC
  country: CA
http:
  server_host: 127.0.0.1
  server_port: PORT
"""
    text = text.replace("PORT", "18443" if tls else "8123")
    if tls:
        text = text.replace(
            "  country: CA",
            "  country: CA\n  internal_url: https://ha-fixture.test:18443",
        )
        text += f"  ssl_certificate: {root.parent}/cert.pem\n  ssl_key: {root.parent}/key.pem\n"
    text += "frontend:\nlovelace:\n  resource_mode: yaml\n  resources:\n    - url: /local/dock.js\n      type: module\n"
    if candidate:
        text += f"    - url: /local/{RESOURCE}?v={module}\n      type: module\n"
    text += f"  dashboards:\n    {ROUTE}:\n      mode: yaml\n      title: Wall\n      filename: dashboard.yaml\n"
    if candidate:
        text += f"{DOMAIN}:\n  viewer_ids: !secret viewers\n"
    (root / "configuration.yaml").write_text(text)
    native = {"type": "iframe", "url": ADDRESS, "aspect_ratio": "56%"}
    card = (
        {"type": "custom:russell-wall-whitewater", "kiosk_card": native}
        if candidate
        else native
    )
    # One panel and the same adjacent floating dock through every stage.
    (root / "dashboard.yaml").write_text(
        json.dumps(
            {
                "views": [
                    {
                        "title": "Whitewater",
                        "path": "whitewater",
                        "type": "panel",
                        "cards": [
                            {
                                "type": "vertical-stack",
                                "cards": [card, {"type": "custom:navbar-card"}],
                            }
                        ],
                    },
                    {
                        "title": "Home",
                        "path": "home",
                        "cards": [{"type": "markdown", "content": "Fixture home view"}],
                    },
                ]
            }
        )
    )


def serve_mountain(source):
    preview = runpy.run_path(str(source / "review/v0.4.0/preview.py"))
    from mountain_service import backcountry
    from mountain_service.api import Handler
    from mountain_service.tests.test_backcountry import bulletin_fixture

    counts = Counter()

    class Recorded(Handler):
        def note(self):
            counts[(self.command, self.path)] += 1
            assert (
                self.headers.get("Authorization") is None
                and self.headers.get("Cookie") is None
            )

        def send_content(self, status, data, content_type, *args, **kwargs):
            if self.path == "/dashboard.js" and getattr(
                self.server, "changed_release", False
            ):
                data += b"\n// fixture release change"
            if self.path in self.server.overrides:
                status, data, content_type = self.server.overrides[self.path]
                if self.path in self.server.observed:
                    self.server.observed[self.path].set()
            if self.path in self.server.held:
                self.server.held[self.path].set()
                assert self.server.release.wait(15)
            super().send_content(status, data, content_type, *args, **kwargs)

        def do_GET(self):
            self.note()
            super().do_GET()

        def do_POST(self):
            self.note()
            super().do_POST()

    manager = preview["preview_server"]("fresh", 8766, handler=Recorded)
    api = manager.__enter__()
    now = api.clock()

    def guidance(url, types, limit):
        if url == backcountry.POINT_URL:
            return json.dumps(bulletin_fixture(now)).encode(), None
        cycle = backcountry.sherpa_cycle(now)
        assert url == backcountry.SHERPA_URL.format(hour=cycle.hour)
        return (source / "review/v0.6.0/sherpa-synthetic.png").read_bytes(), formatdate(
            cycle.timestamp() + 3600, usegmt=True
        )

    api.backcountry = backcountry.Backcountry(
        api.clock, bulletins=True, sherpa=True, fetch=guidance
    )
    api.overrides = {}
    api.observed = {}
    api.held = {}
    api.release = Event()
    api.whitewater_webcams = True
    api.frame_parents[ADDRESS.rstrip("/")] = {WALL}
    thread = Thread(target=api.serve_forever, daemon=True)
    thread.start()
    return manager, api, thread, counts


async def check_views(hass, sock, api, counts, repo):
    """Replay actual entities across upgrades on one authenticated connection."""
    pairs = {}
    for rev in (BASE, FROZEN, PATCH, EXPERT, OVERVIEW):
        pairs[rev] = await hass.async_add_executor_job(entities, repo, rev)
    ident = 0

    async def attempt(html, js, valid, *, status=200, mime="text/html", script_mime="text/javascript"):
        nonlocal ident
        ident += 1
        api.overrides = {
            "/": (status, html, mime),
            "/dashboard.js": (200, js, script_mime),
        }
        api.observed = {path: Event() for path in api.overrides}
        before = counts.copy()
        await sock.send_json(
            {"id": ident, "type": DOMAIN + "/request", "operation": "view"}
        )
        answer = await sock.receive_json()
        assert answer["success"] is valid
        if not valid:
            assert answer["error"] == {
                "code": "unavailable",
                "message": "Whitewater unavailable",
            }
        # gather can report a failed read before its peer reaches the fixture.
        # Keep both overrides stable through that peer's response selection.
        for observed in api.observed.values():
            if not observed.is_set():
                assert await hass.async_add_executor_job(observed.wait, 5)
        assert counts - before == {("GET", "/"): 1, ("GET", "/dashboard.js"): 1}

    try:
        for selected in (BASE, FROZEN, PATCH, EXPERT, OVERVIEW, EXPERT, PATCH, FROZEN):
            for flag, (html, js) in pairs[selected].items():
                await attempt(html, js, True)
                for other in pairs:
                    if other != selected:
                        await attempt(html, pairs[other][flag][1], False)
        html, js = pairs[OVERVIEW]["on"]
        await attempt(html, js, False, status=302)
        await attempt(html, js, False, mime="text/plain")
        await attempt(html, js, False, script_mime="application/javascript")
        await attempt(b"x" * 300_001, js, False)
        await attempt(html, b"x" * 120_001, False)
        await attempt(*pairs[BASE]["on"], True)
    finally:
        api.overrides = {}
        api.observed = {}
        await sock.close()
    print(
        "PASS fresh paired reads through Core, both directions, MIME, status and size faults",
        flush=True,
    )


async def check_limits(sock, api, guidance):
    """Hold six reads, verify the shared ceiling, then let the upstream deadline fire."""
    api.held = {"/v1/weather": Event()}
    try:
        for ident in range(1, 8):
            await sock.send_json(
                {"id": ident, "type": DOMAIN + "/request", "operation": "weather"}
            )
        assert (await sock.receive_json(timeout=5))["error"]["code"] == "busy"
        await guidance("bulletin", 0, 503)
        for _ in range(6):
            assert (await sock.receive_json(timeout=11))["error"][
                "code"
            ] == "unavailable"
    finally:
        api.release.set()
        api.held = {}
        await sock.close()
    print(
        "PASS six shared slots, busy denial and redacted upstream timeouts", flush=True
    )


async def core(root, stage, source, evidence, browser_python):
    ifaddr.get_adapters = lambda: [
        ifaddr.Adapter("lo", "lo", [ifaddr.IP("127.0.0.1", 8, "lo")], 1)
    ]
    bootstrap.DEFAULT_INTEGRATIONS = {"frontend", "network", "person", "zone"}
    sys.addaudithook(isolate)
    hass = await bootstrap.async_setup_hass(
        runner.RuntimeConfig(str(root), skip_pip=True)
    )
    assert hass and __version__ == "2026.10.2" and "frontend" in hass.config.components
    try:
        await hass.async_start()
        await hass.async_block_till_done()
        if stage == "seed":
            await hass.auth.async_create_user("Fixture owner")
            viewer = await hass.auth.async_create_user(
                "Household", group_ids=[GROUP_ID_USER]
            )
            await hass.auth.async_create_user("Other", group_ids=[GROUP_ID_USER])
            await hass.async_add_executor_job(
                (root / "secrets.yaml").write_text,
                "viewers:\n  - '" + viewer.id + "'\n",
            )
            return
        tls = stage == "https"
        origin = "https://127.0.0.1:18443" if tls else WALL
        ctx = (
            await hass.async_add_executor_job(
                partial(
                    ssl.create_default_context, cafile=str(root.parent / "cert.pem")
                )
            )
            if tls
            else None
        )
        users = {u.name: u for u in await hass.auth.async_get_users()}
        transition = stage in {"before", "compatible", "overview", "reverted", "after"}
        tokens = []
        accounts = ["Household", "Other"]
        if not transition:
            accounts.append("Household")  # Second independent session for simultaneous clients.
        for name in accounts:
            assert not users[name].is_admin
            if transition and stage != "before":
                # Reuse the original synthetic login across both file changes.
                (rt,) = users[name].refresh_tokens.values()
                assert rt.client_id == origin + "/"
            else:
                rt = await hass.auth.async_create_refresh_token(
                    users[name], client_id=origin + "/"
                )
            tokens.append(
                {
                    "access_token": hass.auth.async_create_access_token(rt),
                    "refresh_token": rt.token,
                }
            )
        png = await hass.async_add_executor_job(
            (source / "review/v0.6.0/sherpa-synthetic.png").read_bytes
        )
        probe = DebugProbe(png)
        for name in (
            "homeassistant.components.websocket_api.http.connection",
            "homeassistant.helpers.http",
            "homeassistant.components.http",
            "aiohttp.access",
        ):
            logger = logging.getLogger(name)
            logger.propagate = False
            logger.addHandler(probe)
            logger.setLevel(logging.DEBUG)
        async with aiohttp.ClientSession() as client:

            async def guidance(product, account, status):
                headers = (
                    {}
                    if account is None
                    else {"Authorization": "Bearer " + tokens[account]["access_token"]}
                )
                async with client.get(
                    origin + "/api/russell_wall_whitewater/guidance/" + product,
                    headers=headers,
                    ssl=ctx or True,
                ) as response:
                    assert response.status == status, (product, response.status, status)
                    if status == 200:
                        assert "no-store" in response.headers["Cache-Control"]
                        return await response.json()

            async def connected(index):
                sock = await client.ws_connect(
                    origin + "/api/websocket", ssl=ctx or True
                )
                assert (await sock.receive_json())["type"] == "auth_required"
                await sock.send_json(
                    {"type": "auth", "access_token": tokens[index]["access_token"]}
                )
                assert (await sock.receive_json())["type"] == "auth_ok"
                return sock

            if stage == "rollback":
                assert DOMAIN not in hass.config.components
                sock = await connected(0)
                await sock.send_json(
                    {"id": 1, "type": "lovelace/config", "url_path": ROUTE}
                )
                card = (await sock.receive_json())["result"]["views"][0]["cards"][0][
                    "cards"
                ][0]
                assert card["type"] == "iframe" and card["url"] == ADDRESS
                await sock.close()
                print(
                    "PASS restored baseline boots with native iframe and previous account",
                    flush=True,
                )
                return
            assert DOMAIN in hass.config.components
            manager, api, thread, counts = await hass.async_add_executor_job(
                serve_mountain, source
            )
            try:
                if transition:
                    await verify(stage, root, await connected(0), api, hass, os.environ["MOUNTAIN"])
                    if stage == "overview":
                        payload = dict(native_only=True, tls=False, tokens=tokens,
                                       source=str(source), evidence=str(evidence))
                        await hass.async_add_executor_job(partial(
                            subprocess.run, [browser_python, str(PACKAGE / "tests/browser.py")],
                            input=json.dumps(payload).encode(), check=True, timeout=90,
                        ))
                    return
                if stage == "previous":
                    sock = await connected(0)
                    await sock.send_json({"id": 1, "type": DOMAIN + "/request", "operation": "view"})
                    result = await sock.receive_json()
                    assert result["success"]
                    assert hashlib.sha256(result["result"].encode()).hexdigest() == (
                        "7b02c26332923e83095f1e64d7e2c7512f50ff7c6415f50e51db4a290a2084f1"
                    )
                    await sock.close()
                    print("PASS restored 0.2.0 serves the exact 0.7.0 enabled template", flush=True)
                    return
                sock = await connected(1)
                before = counts.copy()
                for product in ("bulletin", "sherpa", "123.png"):
                    await guidance(product, None, 401)
                    await guidance(product, 1, 403)
                for method in ("POST", "PUT", "DELETE"):
                    async with client.request(
                        method, origin + "/api/russell_wall_whitewater/guidance/bulletin",
                        headers={"Authorization": "Bearer " + tokens[0]["access_token"]},
                        ssl=ctx or True,
                    ) as response:
                        assert response.status == 405
                await guidance("unknown", 0, 404)
                await guidance("bulletin?extra=1", 0, 403)
                await guidance("123456789012.png", 0, 404)
                for i, op in enumerate(
                    (
                        "view",
                        "weather",
                        "refresh_status",
                        "refresh",
                        "image",
                    ),
                    1,
                ):
                    msg = {"id": i, "type": DOMAIN + "/request", "operation": op}
                    if op == "image":
                        msg["key"] = "/mountain_service/camera_fixtures/lodge.webp"
                    await sock.send_json(msg)
                    assert (await sock.receive_json())["error"][
                        "code"
                    ] == "unauthorized"
                assert counts == before
                await sock.close()
                sock = await connected(0)
                for i, flag in enumerate((False, True), 1):
                    api.whitewater_webcams = flag
                    await sock.send_json(
                        {"id": i, "type": DOMAIN + "/request", "operation": "view"}
                    )
                    result = await sock.receive_json()
                    assert (
                        result["success"]
                        and (
                            "<body data-live data-whitewater-webcams>"
                            in result["result"]
                        )
                        == flag
                    )
                    assert "Content-Security-Policy" in result["result"]
                api.changed_release = True
                await sock.send_json(
                    {"id": 3, "type": DOMAIN + "/request", "operation": "view"}
                )
                assert (await sock.receive_json())["error"]["code"] == "unavailable"
                api.changed_release = False
                await sock.send_json(
                    {
                        "id": 4,
                        "type": DOMAIN + "/request",
                        "operation": "image",
                        "key": "mountain_service/camera_fixtures/lodge.webp",
                    }
                )
                sample = await sock.receive_json()
                assert (
                    sample["success"]
                    and sample["result"]["mime"] == "image/webp"
                    and sample["result"]["data"]
                )
                before = counts.copy()
                for ident, (operation, key) in enumerate(
                    (
                        ("bulletin", None),
                        ("sherpa", None),
                        ("image", "/v1/backcountry/sherpa/123.png"),
                        ("image", "https://example.test/still.jpg"),
                        (
                            "image",
                            "/v1/cameras/drivebc_whitewater/" + "a" * 64 + ".jpg?extra",
                        ),
                    ),
                    5,
                ):
                    msg = {
                        "id": ident,
                        "type": DOMAIN + "/request",
                        "operation": operation,
                    }
                    if operation == "image":
                        msg["key"] = key
                    await sock.send_json(msg)
                    assert not (await sock.receive_json())["success"]
                assert counts == before
                await sock.close()
                if os.getenv("MOUNTAIN"):
                    await check_views(
                        hass, await connected(0), api, counts, os.environ["MOUNTAIN"]
                    )
                if not tls:
                    await check_limits(await connected(0), api, guidance)
                child = await asyncio.create_subprocess_exec(
                    browser_python,
                    str(PACKAGE / "tests/browser.py"),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                )
                script = await hass.async_add_executor_job(
                    (source / "mountain_service/dashboard.js").read_bytes
                )
                digest = hashlib.sha256(script).hexdigest()
                expert = digest == (
                    "edbd827902f886bcf9725f3144ac3978ee05d558c9e391cbdf94992fc7af00fb"
                )
                overview = digest == (
                    "d60749ebab0872292db2911ab48fea29c8c9af60db73f40fa75d4805d7cf671f"
                )
                payload = {
                    "overview": overview,
                    "expert": expert,
                    "candidate": expert or overview or digest in {
                        "abfe5889a4bd15d01f1c296ad7a7812a56470539e47db58ffc1612a1cd2fecb6",
                        "24cb9637137bf1629202e0da062aaa7d04aa7ef90bd0c9333308bbfeec5ecb36",
                    },
                    "tls": tls,
                    "tokens": tokens,
                    "source": str(source),
                    "evidence": str(evidence),
                }
                try:
                    if overview or expert:
                        driver = exercise_overview if overview else exercise
                        scenario = driver(child, payload, api, counts)
                    else:
                        scenario = child.communicate(json.dumps(payload).encode())
                    stdout, _ = await asyncio.wait_for(scenario, 300 if expert else 160)
                finally:
                    if child.returncode is None:
                        child.kill()
                        await child.wait()
                assert child.returncode == 0, "browser qualification failed"
                print(stdout.decode().strip(), flush=True)
                if expert or overview:
                    assert not any(
                        MARKER in str(state.state) or MARKER in str(state.attributes)
                        for state in hass.states.async_all()
                    )
                bulletin = await guidance("bulletin", 0, 200)
                assert "Synthetic Kootenay bulletin" in json.dumps(bulletin)
                if overview:
                    body = bulletin["body"]
                    assert body["checking"] is False and body["next_check_at"] > body["as_of"]
                    sock = await connected(0)
                    await sock.send_json({"id": 1, "type": DOMAIN + "/request", "operation": "weather"})
                    weather = (await sock.receive_json())["result"]["body"]
                    await sock.close()
                    assert weather["automatic_bulletin"] is False
                    assert not {"checking", "next_check_at", "bulletin"} & weather.keys()
                    assert MARKER not in json.dumps(weather)
                    for status, data, mime in ((302, b"{}", "application/json"),
                                               (200, b"{}", "text/plain"),
                                               (200, b" " * 2_000_000 + b"{}", "application/json")):
                        api.overrides["/v1/backcountry/bulletin"] = (status, data, mime)
                        await guidance("bulletin", 0, 502)
                    api.overrides.clear()
                    print("PASS Overview shared cold check, wake, fallback, expiry and scheduling metadata")
                sherpa = await guidance("sherpa", 0, 200)
                graphic = await guidance(
                    sherpa["body"]["data"]["image"].split("/")[-1], 0, 200
                )
                assert base64.b64decode(graphic["data"]) == png
                assert (
                    probe.saw_websocket
                    and probe.saw_guidance
                    and not probe.content_seen
                ), (probe.saw_websocket, probe.saw_guidance, probe.content_seen)
                print(
                    "PASS active WebSocket and HTTP debug probes, no bulletin or Sherpa markers, exact graphic and no-store responses",
                    flush=True,
                )
                refresh_token = hass.auth.async_get_refresh_token_by_token(
                    tokens[0]["refresh_token"]
                )
                assert refresh_token
                # Hold both deliveries after upstream I/O starts. Disable the
                # disposable viewer in memory, then independently revoke its token.
                api.release = Event()
                api.held = {"/v1/weather": Event(), "/v1/backcountry/bulletin": Event()}
                sock = await connected(0)
                await sock.send_json(
                    {"id": 1, "type": DOMAIN + "/request", "operation": "weather"}
                )
                delayed = asyncio.create_task(guidance("bulletin", 0, 403))
                try:
                    for started in api.held.values():
                        assert await hass.async_add_executor_job(started.wait, 5)
                    users["Household"].is_active = False
                    api.release.set()
                    assert (await sock.receive_json())["error"][
                        "code"
                    ] == "unauthorized"
                    await delayed
                finally:
                    api.release.set()
                    users["Household"].is_active = True
                    await sock.close()
                print(
                    "PASS viewer disabled during weather and bulletin reads, both withheld",
                    flush=True,
                )
                hass.auth.async_remove_refresh_token(refresh_token)
                before = counts.copy()
                await guidance("bulletin", 0, 401)
                async with client.ws_connect(
                    origin + "/api/websocket", ssl=ctx or True
                ) as revoked:
                    assert (await revoked.receive_json())["type"] == "auth_required"
                    await revoked.send_json(
                        {"type": "auth", "access_token": tokens[0]["access_token"]}
                    )
                    assert (await revoked.receive_json())["type"] == "auth_invalid"
                assert counts == before
                print(
                    "PASS revoked session denied and unrecognized Mountain release withheld",
                    flush=True,
                )
                assert counts[("POST", API + "refresh")] == 1
                assert all(
                    counts[("GET", API + "backcountry/" + k)]
                    for k in ("bulletin", "sherpa")
                )
                assert any(k[1].startswith(API + "cameras/") for k in counts)
                assert any(k[1].startswith(API + "backcountry/sherpa/") for k in counts)
                print(
                    "PASS real Mountain reads and single user refresh; unlisted HTTP and WebSocket operations denied before upstream",
                    flush=True,
                )
            finally:
                await hass.async_add_executor_job(api.shutdown)
                thread.join()
                await hass.async_add_executor_job(manager.__exit__, None, None, None)
    finally:
        await hass.async_stop()


def main():
    stage, root_or_source, browser_python, evidence = sys.argv[1:5]
    evidence = Path(evidence).resolve()
    if stage not in ("run", "upgrade", "transition", "qualify", "pair"):
        with asyncio.Runner(loop_factory=runner.create_event_loop) as loop:
            loop.run(
                core(
                    Path(root_or_source),
                    stage,
                    Path(sys.argv[5]).resolve(),
                    evidence,
                    browser_python,
                )
            )
        return
    source = Path(root_or_source).resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="whitewater-ha-") as td:
        tmp = Path(td)
        root = tmp / "config"
        (root / ".storage").mkdir(parents=True)
        (root / ".storage/onboarding").write_text(
            json.dumps(
                {
                    "version": 4,
                    "minor_version": 1,
                    "key": "onboarding",
                    "data": {"done": STEPS},
                }
            )
        )
        (root / "www").mkdir()
        (root / "www/dock.js").write_text("""
        customElements.define('navbar-card',class extends HTMLElement {
          setConfig() {}
          connectedCallback(){
            if (this.shadowRoot) return;
            const n=document.createElement('div'); n.className='navbar'; n.textContent='Fixture navigation';
            n.style.cssText='position:fixed;bottom:8px;left:20%;width:60%;height:56px;background:#233342;color:white;display:grid;place-items:center;text-align:center';
            this.attachShadow({mode:'open'}).append(n);
          }
        });""")

        def boot(which, directory, mountain=source):
            subprocess.run(
                [
                    sys.executable,
                    __file__,
                    which,
                    str(directory),
                    browser_python,
                    str(evidence),
                    str(mountain),
                ],
                check=True,
            )

        configuration(root, False)
        boot("seed", root)
        if stage in ("transition", "pair"):
            configuration(root, True)
            rehearse(root, RecoveryLab(tmp) if stage == "transition" else None, boot, Path(sys.argv[5]).resolve())
            return
        if stage == "upgrade":
            # Recreate the installed 0.2.0 package from the verified merge.
            component = Path("custom_components") / DOMAIN
            for name in ("manifest.json", "view.py", "__init__.py", "bridge.js", RESOURCE):
                path = Path("frontend") / name if name == RESOURCE else component / name
                target = root / "www" / RESOURCE if name == RESOURCE else root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(subprocess.check_output([
                    "git", "--no-replace-objects", "show",
                    f"a367ec0220c260a00639d1f82ea3f8102f69f872:wall/whitewater-access/{path}",
                ], cwd=PACKAGE))
            configuration(root, True, module="0.1.1")
        if stage != "qualify":
            recovery = RecoveryLab(tmp)
            recovery.verify(root, tmp / "baseline")
        shutil.copytree(
            PACKAGE / "custom_components" / DOMAIN,
            root / "custom_components" / DOMAIN,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        shutil.copyfile(PACKAGE / "frontend" / RESOURCE, root / "www" / RESOURCE)
        configuration(root, True)
        candidate = root
        if stage == "qualify":
            subprocess.run([sys.executable, "-m", "homeassistant", "--script",
                            "check_config", "-c", root], check=True)
        else:
            candidate = tmp / "candidate"
            recovery.verify(root, candidate)
            print("PASS two exact encrypted snapshot restores including bytes, permissions,"
                  " dashboard and private viewer configuration", flush=True)
        boot("http", candidate)
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-subj",
                "/CN=ha-fixture.test",
                "-addext",
                "subjectAltName=IP:127.0.0.1,DNS:ha-fixture.test",
                "-keyout",
                str(tmp / "key.pem"),
                "-out",
                str(tmp / "cert.pem"),
            ],
            check=True,
            capture_output=True,
        )
        # The first Core boot imports HTTP settings into its configuration store.
        # Use an independent fixture for the TLS import, retaining the restored users.
        secure = tmp / "secure"
        shutil.copytree(
            candidate,
            secure,
            ignore=lambda folder, names: (
                {"http"} if Path(folder).name == ".storage" else set()
            ),
        )
        configuration(secure, True, tls=True)
        boot("https", secure)
        if stage != "qualify":
            boot("previous" if stage == "upgrade" else "rollback", tmp / "baseline")


if __name__ == "__main__":
    main()
