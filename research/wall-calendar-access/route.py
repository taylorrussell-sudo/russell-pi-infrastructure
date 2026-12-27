"""Register two real Core WebSocket commands against the synthetic loopback service."""

import asyncio
import json
from datetime import datetime, timedelta

import aiohttp
import probatio as p
from homeassistant.components import websocket_api as ws


def register(hass, viewer_ids, port, http):
    slots = asyncio.Semaphore(3)

    async def permitted(connection):
        user = await hass.auth.async_get_user(connection.user.id)
        return bool(user and user.is_active and user.id in viewer_ids)

    async def read(connection, msg, kind):
        ident = msg["id"]
        if not await permitted(connection):
            connection.send_error(ident, ws.ERR_UNAUTHORIZED, "Calendar access denied")
            return
        query = {}
        if kind == "events":
            try:
                start, end = (datetime.fromisoformat(msg[k]) for k in ("start", "end"))
                if not (
                    start.tzinfo
                    and end.tzinfo
                    and timedelta(0) < end - start <= timedelta(days=120)
                ):
                    raise ValueError("range")
                query = {"start": start.isoformat(), "end": end.isoformat()}
            except (ValueError, OverflowError):
                connection.send_error(ident, "invalid_range", "Invalid event range")
                return
        if slots.locked():
            connection.send_error(ident, "busy", "Calendar busy")
            return
        try:
            async with (
                slots,
                asyncio.timeout(6),
                http.get(
                    f"http://127.0.0.1:{port}/api/{kind}",
                    params=query,
                    allow_redirects=False,
                ) as response,
            ):
                if (
                    response.status != 200
                    or response.content_type != "application/json"
                ):
                    raise ValueError("backend")
                body = bytearray()
                async for chunk in response.content.iter_chunked(8192):
                    if len(body) + len(chunk) > 512 * 1024:
                        raise ValueError("size")
                    body.extend(chunk)
                data = json.loads(body)
            if kind == "events":
                data = [
                    {
                        k: e[k]
                        for k in ("id", "start", "end", "title", "allDay")
                        if k in e
                    }
                    for e in data
                ]
            else:
                keys = (
                    "location_id",
                    "status",
                    "stale",
                    "retrieved_at",
                    "last_successful_refresh_at",
                    "current",
                    "daily",
                    "hourly",
                    "issued_at",
                    "periods",
                )
                data = {k: data[k] for k in keys if k in data}
        except (TimeoutError, aiohttp.ClientError, ValueError, TypeError, KeyError):
            connection.send_error(
                ident, "unavailable", "Calendar temporarily unavailable"
            )
            return
        if await permitted(connection):
            connection.send_result(ident, data)
        else:
            connection.send_error(ident, ws.ERR_UNAUTHORIZED, "Calendar access denied")

    @ws.websocket_command(
        {
            p.Required("type"): "wall_lab/events",
            p.Required("start"): str,
            p.Required("end"): str,
        }
    )
    @ws.async_response
    async def events(hass, connection, msg):
        await read(connection, msg, "events")

    @ws.websocket_command({p.Required("type"): "wall_lab/weather"})
    @ws.async_response
    async def weather(hass, connection, msg):
        await read(connection, msg, "weather")

    ws.async_register_command(hass, events)
    ws.async_register_command(hass, weather)
