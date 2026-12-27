"""Disposable HA Core + synthetic peer. No element of this runner belongs on the Pi."""

import asyncio
import ipaddress
import json
import shutil
import socket
import sys
import tempfile
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

import aiohttp
import ifaddr
from aiohttp import web
from homeassistant import bootstrap, runner
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.components.onboarding.const import STEPS
from homeassistant.const import __version__

from build import build
from route import register

HERE = Path(__file__).resolve().parent


def local_only(event, args):
    if (
        event in {"socket.connect", "socket.sendto"}
        and isinstance(args[1], tuple)
        and not ipaddress.ip_address(args[1][0]).is_loopback
    ):
        raise PermissionError("Lab permits only loopback connections")


def weather(now):
    dates = [(now + timedelta(days=n)).date().isoformat() for n in range(-1, 6)]
    instant = now.isoformat()
    return {
        "location_id": "bc-37",
        "status": "partial",
        "stale": False,
        "retrieved_at": instant,
        "last_successful_refresh_at": instant,
        "issued_at": instant,
        "periods": [],
        "current": {
            "state": "fresh",
            "observed_at": instant,
            "temperature_2m": 11,
            "weather_kind": "sun",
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


def config(root, port, source):
    (root / "www").mkdir()
    (root / ".storage").mkdir()
    build(source, root / "www/lab-calendar.html")
    shutil.copyfile(HERE / "card.js", root / "www/card.js")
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
    (root / "configuration.yaml").write_text(f"""
homeassistant:
  name: Calendar lab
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
    - url: /local/card.js
      type: module
  dashboards:
    lab-calendar:
      mode: yaml
      title: Calendar lab
      filename: lab.yaml
""")
    (root / "lab.yaml").write_text("""
views:
  - title: Calendar
    path: calendar
    type: panel
    cards:
      - type: custom:calendar-lab-card
""")


async def check_access(http, origin, users, tokens, allowed, reads):
    async with http.ws_connect(origin + "/api/websocket") as sock:
        assert (await sock.receive_json())["type"] == "auth_required"
        await sock.send_json({"type": "auth", "access_token": "invalid-fixture"})
        assert (await sock.receive_json())["type"] == "auth_invalid"
    for user, auth in zip(users, tokens, strict=True):
        async with http.ws_connect(origin + "/api/websocket") as sock:
            assert (await sock.receive_json())["type"] == "auth_required"
            await sock.send_json({"type": "auth", "access_token": auth["access_token"]})
            assert (await sock.receive_json())["type"] == "auth_ok"
            before = reads.copy()
            dates = {"start": "2026-12-01T00:00:00Z", "end": "2027-01-01T00:00:00Z"}
            for i, kind in enumerate(("events", "weather"), 1):
                await sock.send_json(
                    {
                        "id": i,
                        "type": "wall_lab/" + kind,
                        **(dates if kind == "events" else {}),
                    }
                )
                result = await sock.receive_json()
                assert result["success"] == (user.id in allowed)
                if user.id not in allowed:
                    assert result["error"]["code"] == "unauthorized" and reads == before
            if user.id in allowed:
                assert reads - before == {"events": 1, "weather": 1}
                allowed.clear()
                before = reads.copy()
                await sock.send_json({"id": 3, "type": "wall_lab/weather"})
                assert (await sock.receive_json())["error"][
                    "code"
                ] == "unauthorized" and reads == before
                allowed.add(user.id)
                await sock.send_json(
                    {
                        "id": 4,
                        "type": "wall_lab/events",
                        "start": dates["end"],
                        "end": dates["start"],
                    }
                )
                assert (await sock.receive_json())["error"][
                    "code"
                ] == "invalid_range" and reads == before


async def run(source, browser_python, evidence, root):
    assert __version__ == "2026.10.2"
    # Describe the loopback adapter because host interface enumeration is unavailable.
    ifaddr.get_adapters = lambda: [
        ifaddr.Adapter("lo", "lo", [ifaddr.IP("127.0.0.1", 8, "lo")], 1)
    ]
    # Load the real frontend and its dependencies, plus the components in our config.
    bootstrap.DEFAULT_INTEGRATIONS = {"frontend", "network", "person", "zone"}
    sys.addaudithook(local_only)
    reads = Counter()
    state = {"weather": True}

    async def endpoint(request):
        now = datetime.now(UTC)
        kind = request.match_info["kind"]
        reads[kind] += 1
        if kind == "events":
            return web.json_response(
                [
                    {
                        "id": "synthetic",
                        "title": "Observatory visit",
                        "allDay": True,
                        "start": now.date().isoformat(),
                    }
                ]
            )
        if kind == "weather" and state["weather"]:
            return web.json_response(weather(now))
        raise web.HTTPServiceUnavailable()

    async def standalone(request):
        return web.FileResponse(source)

    service = web.Application()
    service.router.add_get("/", standalone)
    service.router.add_get("/api/{kind}", endpoint)
    fixture = web.AppRunner(service, access_log=None)
    await fixture.setup()
    try:
        await web.TCPSite(fixture, "127.0.0.1", 0).start()
        fixture_port = fixture.addresses[0][1]
        with socket.socket() as candidate:
            candidate.bind(("127.0.0.1", 0))
            port = candidate.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        config(root, port, source)
        hass = await bootstrap.async_setup_hass(
            runner.RuntimeConfig(str(root), skip_pip=True)
        )
        assert (
            hass and {"frontend", "lovelace", "websocket_api"} <= hass.config.components
        )
        async with aiohttp.ClientSession(
            cookie_jar=aiohttp.DummyCookieJar(), trust_env=False
        ) as http:
            try:
                await hass.async_start()
                await hass.auth.async_create_user("Disposable owner")
                users = [
                    await hass.auth.async_create_user(name, group_ids=[GROUP_ID_USER])
                    for name in ("Permitted viewer", "Unlisted viewer")
                ]
                assert all(not u.is_admin and not u.is_owner for u in users)
                tokens = []
                for user in users:
                    refresh = await hass.auth.async_create_refresh_token(
                        user, client_id=origin + "/"
                    )
                    tokens.append(
                        {
                            "access_token": hass.auth.async_create_access_token(
                                refresh
                            ),
                            "refresh_token": refresh.token,
                        }
                    )
                allowed = {users[0].id}
                register(hass, allowed, fixture_port, http)
                await check_access(http, origin, users, tokens, allowed, reads)
                print(
                    "PASS Core authentication, household authorization and event range",
                    flush=True,
                )
                settings = {
                    "origin": origin,
                    "fixture": f"http://127.0.0.1:{fixture_port}",
                    "tokens": tokens,
                    "evidence": str(evidence),
                }
                child = await asyncio.create_subprocess_exec(
                    browser_python,
                    str(HERE / "browser.py"),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                )
                try:
                    child.stdin.write((json.dumps(settings) + "\n").encode())
                    await child.stdin.drain()
                    assert (
                        await asyncio.wait_for(child.stdout.readline(), 120)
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
                    "PASS Month parity, reload, access-denied screen and weather outage",
                    flush=True,
                )
            finally:
                await hass.async_stop()
    finally:
        await fixture.cleanup()


if __name__ == "__main__":
    source, browser_python, evidence = sys.argv[1:]
    output = Path(evidence).resolve()
    output.mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory(prefix="wall-calendar-lab-") as tmp,
        asyncio.Runner(loop_factory=runner.create_event_loop) as loop,
    ):
        loop.run(run(Path(source).resolve(), browser_python, output, Path(tmp)))
