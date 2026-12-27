"""Full candidate through HA's normal custom integration loader and YAML path."""

import asyncio
import hashlib
import ipaddress
import json
import shutil
import socket
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import aiohttp
import ifaddr
from aiohttp import web
from homeassistant import bootstrap, runner
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.components.onboarding.const import STEPS
from homeassistant.const import __version__
from recovery import RecoveryLab

PACKAGE = Path(__file__).resolve().parents[1]
DOMAIN = "russell_wall_calendar"


def restrict_network(event, args):
    if (
        event in {"socket.connect", "socket.sendto"}
        and isinstance(args[1], tuple)
        and not ipaddress.ip_address(args[1][0]).is_loopback
    ):
        raise PermissionError("Lab network restricted to loopback")


def configure(root, port, ready):
    yaml = f"""
homeassistant:
  name: Fixture
  latitude: 0
  longitude: 0
  elevation: 0
  time_zone: UTC
  country: CA
http:
  server_host: 127.0.0.1
  server_port: {port}
frontend:
lovelace:
  resource_mode: yaml
  resources:
    - url: /local/russell-wall-calendar.js
      type: module
  dashboards:
    wall-integration-test:
      mode: yaml
      title: Calendar
      filename: lab.yaml
"""
    if ready:
        yaml += "\nrussell_wall_calendar:\n  viewer_ids: !secret lab_viewers\n"
    if not ready:
        yaml = yaml.replace(
            "  resources:\n    - url: /local/russell-wall-calendar.js\n      type: module\n",
            "",
        )
    (root / "configuration.yaml").write_text(yaml)


def weather(now):
    instant = now.isoformat()
    dates = [
        (now.date().fromordinal(now.date().toordinal() + n)).isoformat()
        for n in range(-1, 6)
    ]
    return {
        "location_id": "bc-37",
        "status": "partial",
        "stale": False,
        "retrieved_at": instant,
        "last_successful_refresh_at": instant,
        "issued_at": instant,
        "hourly_issued_at": instant,
        "periods": [],
        "daylight": None,
        "current": {
            "state": "fresh",
            "observed_at": instant,
            "temperature_2m": 11,
            "weather_kind": "sun",
            "apparent_temperature": 9,
            "apparent_kind": "wind chill",
        },
        "daily": {
            "time": dates,
            "temperature_2m_max": [17] * 7,
            "temperature_2m_min": [6] * 7,
            "weather_kind": ["sun"] * 7,
            "weather_text": ["Clear"] * 7,
            "precipitation_probability_max": [5] * 7,
        },
        "hourly": {
            k: []
            for k in (
                "time",
                "temperature_2m",
                "weather_kind",
                "weather_text",
                "precipitation_probability",
            )
        },
    }


async def run_core(root, stage, browser_python, evidence):
    ifaddr.get_adapters = lambda: [
        ifaddr.Adapter("lo", "lo", [ifaddr.IP("127.0.0.1", 8, "lo")], 1)
    ]
    bootstrap.DEFAULT_INTEGRATIONS = {"frontend", "network", "person", "zone"}
    sys.addaudithook(restrict_network)
    if stage == "seed":
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        (root / "lab-port").write_text(str(port))
    else:
        port = int((root / "lab-port").read_text())
    if stage == "seed":
        configure(root, port, False)
    origin = f"http://127.0.0.1:{port}"
    hass = await bootstrap.async_setup_hass(
        runner.RuntimeConfig(str(root), skip_pip=True)
    )
    assert hass and "frontend" in hass.config.components and __version__ == "2026.10.2"
    try:
        await hass.async_start()
        await hass.async_block_till_done()
        if stage == "seed":
            await hass.auth.async_create_user("Fixture owner")
            viewer = await hass.auth.async_create_user(
                "Permitted", group_ids=[GROUP_ID_USER]
            )
            await hass.auth.async_create_user("Unlisted", group_ids=[GROUP_ID_USER])
            await hass.async_add_executor_job(
                (root / "secrets.yaml").write_text,
                "lab_viewers:\n  - '" + viewer.id + "'\n",
            )
            return
        if stage == "rollback":
            assert DOMAIN not in hass.config.components
            user = next(
                u for u in await hass.auth.async_get_users() if u.name == "Permitted"
            )
            token = await hass.auth.async_create_refresh_token(
                user, client_id=origin + "/"
            )
            async with (
                aiohttp.ClientSession() as client,
                client.ws_connect(origin + "/api/websocket") as sock,
            ):
                await sock.receive_json()
                await sock.send_json(
                    {
                        "type": "auth",
                        "access_token": hass.auth.async_create_access_token(token),
                    }
                )
                assert (await sock.receive_json())["type"] == "auth_ok"
                await sock.send_json(
                    {
                        "id": 1,
                        "type": "lovelace/config",
                        "url_path": "wall-integration-test",
                    }
                )
                reply = await sock.receive_json()
                assert (
                    reply["success"]
                    and reply["result"]["views"][0]["cards"][0]["type"] == "iframe"
                )
            print(
                "PASS restored baseline boots with prior iframe and disposable HA identity",
                flush=True,
            )
            return
        assert DOMAIN in hass.config.components
        users = {u.name: u for u in await hass.auth.async_get_users()}
        tokens = []
        for name in ("Permitted", "Unlisted"):
            u = users[name]
            assert not u.is_admin and not u.is_owner
            refresh = await hass.auth.async_create_refresh_token(
                u, client_id=origin + "/"
            )
            tokens.append(
                dict(
                    access_token=hass.auth.async_create_access_token(refresh),
                    refresh_token=refresh.token,
                )
            )
        reads = Counter()
        state = {"weather": True}

        async def upstream(request):
            kind = request.match_info["kind"]
            reads[kind] += 1
            assert (
                "Authorization" not in request.headers
                and "Cookie" not in request.headers
            )
            now = datetime.now(UTC)
            if kind == "weather" and state["weather"]:
                return web.json_response(weather(now))
            if kind != "events":
                raise web.HTTPServiceUnavailable()
            start, end = (
                datetime.fromisoformat(request.query[k]) for k in ("start", "end")
            )
            assert 0 < (end - start).total_seconds() <= 62 * 86400
            rows = []
            if start.date() <= now.date() <= end.date():
                rows = [
                    {
                        "id": "synthetic",
                        "title": "Observatory visit",
                        "allDay": True,
                        "start": now.date().isoformat(),
                        "backgroundColor": "#1c6571",
                        "borderColor": "#1c6571",
                        "textColor": "#ffffff",
                        "extendedProps": {
                            "location": "Test dome",
                            "description": "<p>Bring a notebook</p>",
                            "label": "Family",
                            "unused": "filtered",
                        },
                        "unused": "filtered",
                    }
                ]
                rows.append(
                    {
                        "id": "timed",
                        "title": "Telescope workshop",
                        "allDay": False,
                        "start": now.replace(
                            hour=10, minute=15, second=0, microsecond=0
                        ).isoformat(),
                        "end": now.replace(
                            hour=11, minute=0, second=0, microsecond=0
                        ).isoformat(),
                        "backgroundColor": "#8a463c",
                        "extendedProps": {"location": "Test studio"},
                    }
                )
            if start.date() > now.date():
                rows.append(
                    {
                        "id": "distant",
                        "title": "Future lab visit",
                        "allDay": True,
                        "start": (start + (end - start) / 2).date().isoformat(),
                    }
                )
            return web.json_response(rows)

        app = web.Application()
        app.router.add_get("/api/{kind}", upstream)
        peer = web.AppRunner(app, access_log=None)
        await peer.setup()
        try:
            await web.TCPSite(peer, "127.0.0.1", 8765).start()
            async with aiohttp.ClientSession() as client:
                async with client.ws_connect(origin + "/api/websocket") as sock:
                    assert (await sock.receive_json())["type"] == "auth_required"
                    await sock.send_json(
                        {"type": "auth", "access_token": "invalid-fixture"}
                    )
                    assert (await sock.receive_json())["type"] == "auth_invalid"
                for path in (
                    "/local/calendar.html",
                    "/local/lab-calendar.html",
                    "/russell_wall_calendar/calendar.html",
                ):
                    async with client.get(origin + path, allow_redirects=False) as res:
                        assert "fullcalendar-6.1.21" not in await res.text()
                for idx, token in enumerate(tokens):
                    before = reads.copy()
                    async with client.ws_connect(origin + "/api/websocket") as sock:
                        await sock.receive_json()
                        await sock.send_json(
                            {"type": "auth", "access_token": token["access_token"]}
                        )
                        assert (await sock.receive_json())["type"] == "auth_ok"
                        for n, op in enumerate(("view", "events", "weather"), 1):
                            dates = (
                                {
                                    "start": "2026-12-01T00:00:00Z",
                                    "end": "2027-01-01T00:00:00Z",
                                }
                                if op == "events"
                                else {}
                            )
                            await sock.send_json(
                                dict(id=n, type=DOMAIN + "/" + op, **dates)
                            )
                            result = await sock.receive_json()
                            assert result["success"] == (idx == 0)
                            if idx:
                                assert result["error"]["code"] == "unauthorized"
                            elif op == "view":
                                assert "Content-Security-Policy" in result["result"]
                        if idx:
                            assert reads == before
                        else:
                            assert reads - before == {"events": 1, "weather": 1}
                            before = reads.copy()
                            await sock.send_json(
                                dict(
                                    id=4,
                                    type=DOMAIN + "/events",
                                    start="2026-01-01T00:00:00Z",
                                    end="2027-01-01T00:00:00Z",
                                )
                            )
                            assert (await sock.receive_json())["error"][
                                "code"
                            ] == "invalid_range" and reads == before
                print(
                    "PASS private renderer, persisted HA allowlist and three authenticated commands",
                    flush=True,
                )
            child = await asyncio.create_subprocess_exec(
                browser_python,
                str(PACKAGE / "tests/browser.py"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
            )
            try:
                child.stdin.write(
                    (
                        json.dumps(
                            dict(origin=origin, tokens=tokens, evidence=str(evidence))
                        )
                        + "\n"
                    ).encode()
                )
                await child.stdin.drain()
                assert (
                    await asyncio.wait_for(child.stdout.readline(), 180)
                ).strip() == b"weather-off"
                state["weather"] = False
                child.stdin.write(b"ready\n")
                await child.stdin.drain()
                assert await asyncio.wait_for(child.wait(), 90) == 0
            finally:
                if child.returncode is None:
                    child.kill()
                    await child.wait()
            print(
                "PASS desktop and phone-width Calendar, details, colours, weather, themes, lifecycle and denial",
                flush=True,
            )
        finally:
            await peer.cleanup()
    finally:
        await hass.async_stop()


def main():
    stage, directory, browser_python, evidence = sys.argv[1:]
    if stage in ("seed", "check", "rollback"):
        with asyncio.Runner(loop_factory=runner.create_event_loop) as loop:
            loop.run(run_core(Path(directory), stage, browser_python, Path(evidence)))
        return
    if stage != "run":
        raise ValueError("Unknown test stage")
    evidence = Path(evidence).resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="calendar-candidate-") as tmp:
        root = Path(tmp) / "config"
        root.mkdir()
        (root / ".storage").mkdir()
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

        def stage_run(name, folder):
            subprocess.run(
                [
                    sys.executable,
                    __file__,
                    name,
                    str(folder),
                    browser_python,
                    str(evidence),
                ],
                check=True,
            )

        (root / "lab.yaml").write_text(
            "views:\n  - title: Calendar\n    path: calendar\n    type: panel\n    cards:\n      - type: iframe\n        url: http://127.0.0.1:8765/\n"
        )
        stage_run("seed", root)
        recovery = RecoveryLab(Path(tmp))
        original = Path(tmp) / "restored-baseline"
        recovery.verify(root, original)
        # Install only into this disposable lab via the candidate's staging entry point.
        staged = Path(
            subprocess.check_output(
                [sys.executable, str(PACKAGE / "stage.py"), directory, "--parent", tmp],
                text=True,
            ).strip()
        )
        for line in (staged / "SHA256SUMS").read_text().splitlines():
            digest, name = line.split("  ", 1)
            src = staged / name
            assert hashlib.sha256(src.read_bytes()).hexdigest() == digest
            dest = root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        (root / "www" / "lab-dock.js").write_text("""
          class FixtureDock extends HTMLElement {
            setConfig() {}
            connectedCallback() {
              if (this.shadowRoot) return;
              const bar=document.createElement('div');
              bar.className='navbar';
              bar.style.cssText='position:fixed;bottom:8px;left:25%;width:50%;height:60px;z-index:5';
              bar.textContent='Test navigation';
              this.attachShadow({mode:'open'}).append(bar);
            }
          }
          customElements.define('navbar-card', FixtureDock);
        """)
        (root / "lab.yaml").write_text("""
views:
  - title: Calendar
    path: calendar
    type: panel
    cards:
      - type: vertical-stack
        cards:
          - type: custom:russell-wall-calendar
          - type: custom:navbar-card
""")
        configure(root, int((root / "lab-port").read_text()), True)
        yaml_file = root / "configuration.yaml"
        yaml_file.write_text(
            yaml_file.read_text().replace(
                "  dashboards:",
                "    - url: /local/lab-dock.js\n      type: module\n  dashboards:",
            )
        )
        recovered = Path(tmp) / "restored-candidate"
        recovery.verify(root, recovered)
        print(
            "PASS encrypted baseline and candidate restores: file paths, modes, contents",
            flush=True,
        )
        stage_run("check", recovered)
        stage_run("rollback", original)


if __name__ == "__main__":
    main()
