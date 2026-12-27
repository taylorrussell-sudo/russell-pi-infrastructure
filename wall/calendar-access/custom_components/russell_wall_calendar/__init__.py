"""Private, read-only Calendar delivery for the shared Wall dashboard."""

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta
from pathlib import Path

import aiohttp
import probatio as p
from homeassistant.components import websocket_api as ws
from homeassistant.const import EVENT_HOMEASSISTANT_STOP

from .view import compile_view

DOMAIN = "russell_wall_calendar"
BASE = "http://127.0.0.1:8765"
CONFIG_SCHEMA = p.Schema(
    {
        p.Required(DOMAIN): p.Schema(
            {p.Required("viewer_ids"): [p.All(str, p.Match(r"^[0-9a-f]{32}$"))]}
        )
    },
    extra=p.ALLOW_EXTRA,
)
_LOGGER = logging.getLogger(__name__)
WEATHER_KEYS = {
    "location_id",
    "status",
    "stale",
    "retrieved_at",
    "last_successful_refresh_at",
    "issued_at",
    "hourly_issued_at",
    "current",
    "daily",
    "hourly",
    "periods",
    "daylight",
}
CURRENT = "state station_code apparent_kind observed_at temperature_2m apparent_temperature wind_speed_10m wind_gust weather_kind weather_text".split()
DAILY = "time weather_kind weather_text temperature_2m_max temperature_2m_min precipitation_probability_max".split()
HOURLY = (
    "time weather_kind weather_text temperature_2m precipitation_probability".split()
)


def project(obj, keys):
    if not isinstance(obj, dict):
        raise ValueError("Expected object")
    return {k: obj[k] for k in keys if k in obj}


def project_weather(obj):
    data = project(obj, WEATHER_KEYS)
    for key, fields in (
        ("current", CURRENT),
        ("daily", DAILY),
        ("hourly", HOURLY),
        ("daylight", ("date", "sunrise", "sunset")),
    ):
        if data.get(key) is not None:
            data[key] = project(data[key], fields)
    periods = []
    for item in data["periods"]:
        period = project(item, ("date", "label", "text", "accumulation"))
        if period.get("accumulation") is not None:
            period["accumulation"] = project(
                period["accumulation"], ("kind", "amount", "units")
            )
        periods.append(period)
    data["periods"] = periods
    return data


def project_events(rows):
    if not isinstance(rows, list):
        raise ValueError("Expected list")
    events = []
    for row in rows:
        event = project(row, ("id", "title", "start", "end", "allDay"))
        if not isinstance(event.get("start"), str) or not isinstance(
            event.get("title"), str
        ):
            raise ValueError("Invalid event")
        for key in ("backgroundColor", "borderColor", "textColor"):
            color = row.get(key)
            if isinstance(color, str) and re.fullmatch(
                r"#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3}", color
            ):
                event[key] = color
        extras = project(
            row.get("extendedProps", {}), ("label", "location", "description")
        )
        event["extendedProps"] = {k: v for k, v in extras.items() if isinstance(v, str)}
        events.append(event)
    return events


async def async_setup(hass, config):
    allowed = frozenset(config[DOMAIN]["viewer_ids"])
    path = Path(hass.config.path(DOMAIN, "calendar.html"))
    try:
        html = await hass.async_add_executor_job(compile_view, path)
    except (OSError, ValueError):
        _LOGGER.error(
            "Calendar source missing or incompatible. Check the private staged release"
        )
        return False
    http = aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar(), trust_env=False)

    async def stop_session(event):
        await http.close()

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop_session)
    slots = asyncio.Semaphore(4)

    async def permitted(connection):
        if not connection.refresh_token_id or connection.user.id not in allowed:
            return False
        user = await hass.auth.async_get_user(connection.user.id)
        token = hass.auth.async_get_refresh_token(connection.refresh_token_id)
        return bool(user and user.is_active and token and token.user.id == user.id)

    async def serve(connection, msg, kind):
        ident = msg["id"]
        if not await permitted(connection):
            connection.send_error(ident, ws.ERR_UNAUTHORIZED, "Calendar access denied")
            return
        if kind == "view":
            connection.send_result(ident, html)
            return
        query = {}
        if kind == "events":
            try:
                start, end = (datetime.fromisoformat(msg[k]) for k in ("start", "end"))
                if not (
                    start.tzinfo
                    and end.tzinfo
                    and timedelta(0) < end - start <= timedelta(days=62)
                ):
                    raise ValueError("range")
                query = {"start": start.isoformat(), "end": end.isoformat()}
            except (ValueError, OverflowError):
                connection.send_error(ident, "invalid_range", "Invalid calendar range")
                return
        if slots.locked():
            connection.send_error(ident, "busy", "Calendar busy")
            return
        try:
            async with slots, asyncio.timeout(24 if kind == "weather" else 55):
                async with http.get(
                    f"{BASE}/api/{kind}", params=query, allow_redirects=False
                ) as res:
                    if res.status != 200 or res.content_type != "application/json":
                        raise ValueError("Unavailable")
                    body = bytearray()
                    async for chunk in res.content.iter_chunked(16384):
                        if len(body) + len(chunk) > 2 * 1024 * 1024:
                            raise ValueError("Response size")
                        body.extend(chunk)
                obj = json.loads(body)
                result = (
                    project_events(obj) if kind == "events" else project_weather(obj)
                )
        except (
            TimeoutError,
            aiohttp.ClientError,
            KeyError,
            ValueError,
            TypeError,
            RecursionError,
        ):
            connection.send_error(
                ident, "unavailable", "Calendar temporarily unavailable"
            )
            return
        if await permitted(connection):
            connection.send_result(ident, result)
        else:
            connection.send_error(ident, ws.ERR_UNAUTHORIZED, "Calendar access denied")

    @ws.websocket_command({p.Required("type"): DOMAIN + "/view"})
    @ws.async_response
    async def view(hass, connection, msg):
        await serve(connection, msg, "view")

    @ws.websocket_command(
        {
            p.Required("type"): DOMAIN + "/events",
            p.Required("start"): str,
            p.Required("end"): str,
        }
    )
    @ws.async_response
    async def events(hass, connection, msg):
        await serve(connection, msg, "events")

    @ws.websocket_command({p.Required("type"): DOMAIN + "/weather"})
    @ws.async_response
    async def weather(hass, connection, msg):
        await serve(connection, msg, "weather")

    for command in (view, events, weather):
        ws.async_register_command(hass, command)
    return True
