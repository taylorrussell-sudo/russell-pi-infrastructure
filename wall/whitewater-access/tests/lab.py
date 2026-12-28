"""Real HA, Mountain and Restic on loopback. All provider data and identities are fixtures."""

import asyncio
import base64
import ipaddress
import json
import logging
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
from threading import Thread

import aiohttp
import ifaddr
from homeassistant import bootstrap, runner
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.components.onboarding.const import STEPS
from homeassistant.const import __version__

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE.parent / "calendar-access/tests"))
from recovery import RecoveryLab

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
    if event in ("socket.connect", "socket.sendto") and isinstance(args[1], tuple):
        if not ipaddress.ip_address(args[1][0]).is_loopback:
            raise PermissionError("Local fixture only")


def configuration(root, candidate, tls=False):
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
        text += f"    - url: /local/{RESOURCE}\n      type: module\n"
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
    api.whitewater_webcams = True
    api.frame_parents[ADDRESS.rstrip("/")] = {WALL}
    thread = Thread(target=api.serve_forever, daemon=True)
    thread.start()
    return manager, api, thread, counts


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
        tokens = []
        for name in ("Household", "Other"):
            assert not users[name].is_admin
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
                sock = await connected(1)
                before = counts.copy()
                for product in ("bulletin", "sherpa", "123.png"):
                    await guidance(product, None, 401)
                    await guidance(product, 1, 403)
                await guidance("unknown", 0, 404)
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
                for ident, operation in enumerate(("bulletin", "sherpa", "image"), 5):
                    msg = {
                        "id": ident,
                        "type": DOMAIN + "/request",
                        "operation": operation,
                    }
                    if operation == "image":
                        msg["key"] = "/v1/backcountry/sherpa/123.png"
                    await sock.send_json(msg)
                    assert not (await sock.receive_json())["success"]
                assert counts == before
                await sock.close()
                child = await asyncio.create_subprocess_exec(
                    browser_python,
                    str(PACKAGE / "tests/browser.py"),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                )
                payload = {
                    "tls": tls,
                    "tokens": tokens,
                    "source": str(source),
                    "evidence": str(evidence),
                }
                try:
                    stdout, _ = await asyncio.wait_for(
                        child.communicate(json.dumps(payload).encode()), 160
                    )
                finally:
                    if child.returncode is None:
                        child.kill()
                        await child.wait()
                assert child.returncode == 0, "browser qualification failed"
                print(stdout.decode().strip(), flush=True)
                bulletin = await guidance("bulletin", 0, 200)
                assert "Synthetic Kootenay bulletin" in json.dumps(bulletin)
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
    if stage != "run":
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

        def boot(which, directory):
            subprocess.run(
                [
                    sys.executable,
                    __file__,
                    which,
                    str(directory),
                    browser_python,
                    str(evidence),
                    str(source),
                ],
                check=True,
            )

        configuration(root, False)
        boot("seed", root)
        recovery = RecoveryLab(tmp)
        recovery.verify(root, tmp / "baseline")
        shutil.copytree(
            PACKAGE / "custom_components" / DOMAIN,
            root / "custom_components" / DOMAIN,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        shutil.copyfile(PACKAGE / "frontend" / RESOURCE, root / "www" / RESOURCE)
        configuration(root, True)
        recovery.verify(root, tmp / "candidate")
        print(
            "PASS two exact encrypted snapshot restores including bytes, permissions, dashboard and private viewer configuration",
            flush=True,
        )
        boot("http", tmp / "candidate")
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
            tmp / "candidate",
            secure,
            ignore=lambda folder, names: (
                {"http"} if Path(folder).name == ".storage" else set()
            ),
        )
        configuration(secure, True, tls=True)
        boot("https", secure)
        boot("rollback", tmp / "baseline")


if __name__ == "__main__":
    main()
