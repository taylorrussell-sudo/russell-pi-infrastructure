"""Exercise the actual HA frontend, with synthetic users and signed-in browser contexts."""

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def month(root):
    item = root.locator(".fc-daygrid-event").filter(has_text="Observatory visit").first
    expect(item).to_be_visible(timeout=16000)
    temps = root.locator("#weather-today-range")
    expect(temps).to_contain_text("17")
    expect(temps).to_contain_text("6")
    return item.inner_text(), temps.inner_text()


def check(settings):
    origin, fixture = settings["origin"], settings["fixture"]
    evidence = Path(settings["evidence"])
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("CHROMIUM"),
            args=[
                "--disable-background-networking",
                "--disable-component-update",
                "--no-proxy-server",
                "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            ],
        )

        def context(token=None):
            ctx = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                timezone_id="UTC",
                service_workers="block",
            )
            allowed = origin if token else fixture
            unexpected = []

            def restrict(route):
                if route.request.url.startswith(allowed + "/"):
                    route.continue_()
                else:
                    unexpected.append(urlsplit(route.request.url).path)
                    route.abort()

            ctx.route("**/*", restrict)
            if token:
                auth = {
                    **token,
                    "expires_in": 1800,
                    "hassUrl": origin,
                    "clientId": origin + "/",
                    "token_type": "Bearer",
                }
                ctx.add_init_script(
                    "if (window===top && location.origin==="
                    + json.dumps(origin)
                    + ") { const auth="
                    + json.dumps(auth)
                    + "; auth.expires=Date.now()+1800000; localStorage.setItem('hassTokens',JSON.stringify(auth)); }"
                )
            return ctx, unexpected

        standalone, _ = context()
        page = standalone.new_page()
        page.goto(fixture)
        expected = month(page)
        standalone.close()
        viewer, requests = context(settings["tokens"][0])
        page = viewer.new_page()
        page.goto(origin + "/lab-calendar/calendar", wait_until="domcontentloaded")
        frame = page.frame_locator('iframe[title="Calendar lab"]')
        try:
            assert month(frame) == expected
        except AssertionError:
            print(
                "Browser state",
                page.evaluate(
                    """() => ({path:location.pathname, hass:!!document.querySelector('home-assistant')?.hass, connected:document.querySelector('home-assistant')?.hass?.connection?.connected, registered:!!customElements.get('calendar-lab-card')})"""
                ),
                [urlsplit(f.url).path for f in page.frames],
                file=sys.stderr,
            )
            raise
        frame.locator(".fc-daygrid-body").first.screenshot(path=evidence / "month.png")
        frame.locator("#weather-today-range").screenshot(path=evidence / "weather.png")
        page.reload()
        assert month(frame) == expected

        other, other_requests = context(settings["tokens"][1])
        denied = other.new_page()
        denied.goto(origin + "/lab-calendar/calendar", wait_until="domcontentloaded")
        expect(denied.get_by_text("Calendar access denied", exact=True)).to_be_visible(
            timeout=15000
        )
        assert not denied.locator('iframe[title="Calendar lab"]').count()
        other.close()

        print("weather-off", flush=True)
        assert sys.stdin.readline().strip() == "ready"
        page.reload()
        expect(frame.locator("#weather-summary")).to_contain_text(
            "unavailable", timeout=15000
        )
        expect(
            frame.locator(".fc-daygrid-event")
            .filter(has_text="Observatory visit")
            .first
        ).to_be_visible()
        assert not any(
            url.startswith(("/api/events", "/api/weather"))
            for url in requests + other_requests
        )
        viewer.close()
        browser.close()


if __name__ == "__main__":
    check(json.loads(sys.stdin.readline()))
