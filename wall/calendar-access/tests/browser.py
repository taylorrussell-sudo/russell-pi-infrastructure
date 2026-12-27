"""Exercise the candidate through signed-in Chromium using the real Lovelace frontend."""

import hashlib
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check(config):
    origin = config["origin"]
    evidence = Path(config["evidence"])
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=os.environ.get("CHROMIUM"),
            args=[
                "--disable-background-networking",
                "--disable-component-update",
                "--no-proxy-server",
                "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            ],
        )

        def open_page(token, width, height):
            ctx = browser.new_context(
                viewport=dict(width=width, height=height),
                timezone_id="UTC",
                service_workers="block",
            )
            ctx.route(
                "**/*",
                lambda r: (
                    r.continue_()
                    if r.request.url.startswith(origin + "/")
                    else r.abort()
                ),
            )
            auth = dict(
                **token,
                expires_in=1800,
                hassUrl=origin,
                clientId=origin + "/",
                token_type="Bearer",
            )
            theme_file = os.environ.get("WALL_PREFS_JS")
            if theme_file:
                prefs = Path(theme_file).read_bytes()
                assert (
                    hashlib.sha256(prefs).hexdigest()
                    == "14f9c6bc4c3c984bba9e70ed03d3ea83d8d625d08aaec850b6ec10f4f73342d9"
                )
                prefs = prefs.decode()
            else:
                prefs = """let mode='light'; const subs=new Set();
                  window.__russellWallThemeSettingsV1={
                    get:()=>({effectiveTheme:mode==='auto'?'dark':mode}),
                    set:p=>{mode=p.mode;for(const f of subs)f();},
                    subscribe:f=>{subs.add(f); f(); return ()=>subs.delete(f);}};"""
            ctx.add_init_script(
                "if (window===top && location.origin==="
                + json.dumps(origin)
                + ") {const a="
                + json.dumps(auth)
                + ";a.expires=Date.now()+1800000;localStorage.setItem('hassTokens',JSON.stringify(a));"
                + prefs
                + "\nwindow.__russellWallThemeSettingsV1.set({mode:'light'});}"
            )
            page = ctx.new_page()
            page.goto(
                origin + "/wall-integration-test/calendar",
                wait_until="domcontentloaded",
            )
            return ctx, page

        ctx, page = open_page(config["tokens"][0], 1920, 1080)
        frame = page.frame_locator('iframe[title="Calendar"]')
        grid = (
            frame.locator(".fc-daygrid-event")
            .filter(has_text="Observatory visit")
            .first
        )
        expect(grid).to_be_visible(timeout=20000)
        expect(frame.locator("#weather-today-range")).to_contain_text("17")
        expect(frame.locator("html")).to_have_attribute("data-wall-integrated", "")
        expect(frame.locator("html")).to_have_attribute("data-theme", "light")
        page.evaluate("window.__russellWallThemeSettingsV1.set({mode:'dark'})")
        expect(frame.locator("html")).to_have_attribute("data-theme", "dark")
        auto_theme = page.evaluate("""() => {
            const home=window.__russellWallThemeSettingsV1;
            home.set({mode:'auto',lightStart:1140,darkStart:420});
            return home.get().effectiveTheme;
        }""")
        expect(frame.locator("html")).to_have_attribute("data-theme", auto_theme)
        assert (
            grid.locator("[style*=russell-event-accent]").first.evaluate(
                "el => el.style.getPropertyValue('--russell-event-accent')"
            )
            == "#1c6571"
        )
        grid.click()
        detail = frame.locator("#detail-content")
        for label in ("Test dome", "Bring a notebook", "Family"):
            expect(detail).to_contain_text(label)
        frame.locator("#back-to-agenda").click()
        for mode in ("week", "day", "month"):
            frame.locator(f'button[data-mode="{mode}"]').click()
            expect(frame.locator(f'button[data-mode="{mode}"]')).to_have_attribute(
                "aria-pressed", "true"
            )
            expect(
                frame.locator(".fc-event").filter(has_text="Observatory visit").first
            ).to_be_visible()
            if mode in ("week", "day"):
                timed = (
                    frame.locator(".fc-timegrid-event")
                    .filter(has_text="Telescope workshop")
                    .first
                )
                expect(timed).to_be_visible()
                timed.click()
                expect(frame.locator("#detail-content")).to_contain_text("Test studio")
                frame.locator("#back-to-agenda").click()
        # A distant view still has its own requested range and today's separate agenda.
        for _ in range(4):
            frame.locator("#next").click()
        expect(frame.locator("#today-events")).to_contain_text("Observatory visit")
        expect(
            frame.locator(".fc-daygrid-event").filter(has_text="Future lab visit").first
        ).to_be_visible(timeout=12000)
        frame.locator("#today").click()
        expect(grid).to_be_visible()
        frame.locator(".fc-daygrid-body").first.screenshot(
            path=evidence / "desktop-month.png"
        )
        frame.locator('[data-mode="week"]').click()
        page.reload()
        expect(frame.locator('[data-mode="week"]')).to_have_attribute(
            "aria-pressed", "true", timeout=15000
        )
        # Exercise the card's session/privacy lifecycle. Physical Companion resume is separate.
        current_week = frame.locator("#period").inner_text()
        frame.locator("#next").click()
        expect(frame.locator("#period")).not_to_have_text(current_week)
        selected_week = frame.locator("#period").inner_text()
        page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide'))")
        expect(page.locator('iframe[title="Calendar"]')).to_have_count(0)
        page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow'))")
        expect(frame.locator("#period")).to_have_text(selected_week)
        frame.locator("#today").click()
        expect(
            frame.locator(".fc-event").filter(has_text="Observatory visit").first
        ).to_be_visible()
        page.set_viewport_size(dict(width=390, height=844))
        frame.locator('[data-mode="day"]').click()
        expect(
            frame.locator(".fc-event").filter(has_text="Observatory visit").first
        ).to_be_visible()
        box = page.locator('iframe[title="Calendar"]').bounding_box()
        assert (
            0 < box["width"] <= 390
            and 0 < box["height"]
            and box["y"] + box["height"] <= 844 - 67
        )
        frame.locator(".fc-view-harness").first.screenshot(
            path=evidence / "phone-day.png"
        )
        frame.locator("#weather-open").click()
        expect(frame.locator("#weather-detail")).to_be_visible()
        frame.locator("#weather-back").click()
        other, denied = open_page(config["tokens"][1], 390, 844)
        expect(denied.get_by_text("Calendar access denied", exact=True)).to_be_visible(
            timeout=15000
        )
        expect(denied.locator('iframe[title="Calendar"]')).to_have_count(0)
        other.close()
        print("weather-off", flush=True)
        assert sys.stdin.readline().strip() == "ready"
        page.reload()
        expect(frame.locator("#weather-summary")).to_contain_text(
            "unavailable", timeout=15000
        )
        expect(
            frame.locator(".fc-event").filter(has_text="Observatory visit").first
        ).to_be_visible()
        ctx.close()
        browser.close()


if __name__ == "__main__":
    check(json.loads(sys.stdin.readline()))
