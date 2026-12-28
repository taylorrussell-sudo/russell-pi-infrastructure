"""Deliver the approved Mountain UI and fixed operations through a household HA session."""

import asyncio
import base64
import json
import re
from pathlib import Path

import aiohttp
import probatio as p
from homeassistant.components import websocket_api as ws
from homeassistant.const import EVENT_HOMEASSISTANT_STOP

from .view import compile_view

DOMAIN = "russell_wall_whitewater"
ORIGIN = "http://127.0.0.1:8766"
CONFIG_SCHEMA = p.Schema(
    {
        p.Required(DOMAIN): {
            p.Required("viewer_ids"): [p.All(str, p.Match(r"^[a-f0-9]{32}$"))]
        }
    },
    extra=p.ALLOW_EXTRA,
)
READS = {
    "weather": "/v1/weather",
    "refresh_status": "/v1/refresh",
    "bulletin": "/v1/backcountry/bulletin",
    "sherpa": "/v1/backcountry/sherpa",
}
MEDIA = (
    (
        re.compile(r"/v1/cameras/drivebc_whitewater/[a-f0-9]{64}\.jpg"),
        "image/jpeg",
        2_500_000,
    ),
    (re.compile(r"/v1/backcountry/sherpa/[0-9]{1,11}\.png"), "image/png", 2_500_000),
    (
        re.compile(
            r"/mountain_service/camera_fixtures/(?:lodge|summit|raven|glory|weatherstick|road)\.webp"
        ),
        "image/webp",
        512_000,
    ),
)


async def async_setup(hass, config):
    allowed = frozenset(config[DOMAIN]["viewer_ids"])
    bridge = await hass.async_add_executor_job(
        Path(__file__).with_name("bridge.js").read_text, "utf-8"
    )
    http = aiohttp.ClientSession(
        cookie_jar=aiohttp.DummyCookieJar(),
        trust_env=False,
        timeout=aiohttp.ClientTimeout(total=8),
    )
    slots = asyncio.Semaphore(6)

    async def stop(_event):
        await http.close()

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop)

    async def permitted(connection):
        if not connection.refresh_token_id or connection.user.id not in allowed:
            return False
        user = await hass.auth.async_get_user(connection.user.id)
        session = hass.auth.async_get_refresh_token(connection.refresh_token_id)
        return bool(user and user.is_active and session and session.user.id == user.id)

    async def fetch(
        path, mime, maximum, *, method="GET", headers=None, statuses=(200,)
    ):
        async with http.request(
            method, ORIGIN + path, headers=headers, allow_redirects=False
        ) as response:
            if response.status not in statuses or response.content_type != mime:
                raise ValueError("Upstream response unavailable")
            body = bytearray()
            async for chunk in response.content.iter_chunked(16384):
                if len(body) + len(chunk) > maximum:
                    raise ValueError("Upstream size limit")
                body.extend(chunk)
            return response.status, bytes(body)

    async def result(op, key):
        if op == "view":
            (_, page), (_, js) = await asyncio.gather(
                fetch("/", "text/html", 300_000),
                fetch("/dashboard.js", "text/javascript", 120_000),
            )
            return await hass.async_add_executor_job(compile_view, page, js, bridge)
        if op == "image":
            path = (
                "/" + key
                if key.startswith("mountain_service/camera_fixtures/")
                else key
            )
            for pattern, mime, maximum in MEDIA:
                if pattern.fullmatch(path):
                    _, body = await fetch(path, mime, maximum)
                    return {
                        "mime": mime,
                        "data": base64.b64encode(body).decode("ascii"),
                    }
            raise ValueError("Unsupported image")
        if op == "refresh":
            # Exactly one bodyless request. The collector owns eligibility and cooldown.
            status, body = await fetch(
                "/v1/refresh",
                "application/json",
                65536,
                method="POST",
                headers={"Origin": ORIGIN, "X-Mountain-Refresh": "1"},
                statuses=(200, 202, 409, 429, 503),
            )
        else:
            headers = (
                {"X-Mountain-Guidance": "1"} if op in ("bulletin", "sherpa") else None
            )
            status, body = await fetch(
                READS[op], "application/json", 2_000_000, headers=headers
            )
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError("Expected Mountain object")
        return {"status": status, "body": data}

    @ws.websocket_command(
        {
            p.Required("type"): DOMAIN + "/request",
            p.Required("operation"): p.In(["view", "image", "refresh", *READS]),
            p.Optional("key"): p.All(str, p.Length(max=160)),
        }
    )
    @ws.async_response
    async def request(hass, connection, msg):
        ident = msg["id"]
        if not await permitted(connection):
            connection.send_error(
                ident, ws.ERR_UNAUTHORIZED, "Whitewater access denied"
            )
            return
        if (msg["operation"] == "image") != ("key" in msg):
            connection.send_error(ident, "invalid_format", "Invalid Mountain operation")
            return
        if slots.locked():
            connection.send_error(ident, "busy", "Whitewater busy")
            return
        try:
            async with slots:
                value = await result(msg["operation"], msg.get("key"))
        except (TimeoutError, aiohttp.ClientError, ValueError, RecursionError):
            connection.send_error(ident, "unavailable", "Whitewater unavailable")
            return
        if await permitted(connection):
            connection.send_result(ident, value)
        else:
            connection.send_error(
                ident, ws.ERR_UNAUTHORIZED, "Whitewater access denied"
            )

    ws.async_register_command(hass, request)
    return True
