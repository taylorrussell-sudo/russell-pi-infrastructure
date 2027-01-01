"""Test the real Lovelace view in Chromium. All images and upstream data are fixtures."""

import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def check(settings):
    tls = settings["tls"]
    mobile = "https://ha-fixture.test:18443" if tls else "http://ha-fixture.test:8123"
    wall = "http://127.0.0.1:8123"
    upstream = "http://127.0.0.1:8766"
    evidence = Path(settings["evidence"])
    photo = (Path(settings["source"]) / "review/v0.4.0/road-fixture.jpg").read_bytes()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=os.getenv("CHROMIUM"),
            args=[
                "--proxy-server=direct://",
                "--proxy-bypass-list=*",
                "--disable-background-networking",
                "--disable-component-update",
                "--host-resolver-rules=MAP ha-fixture.test 127.0.0.1, MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            ],
        )

        def open_page(origin, account=0):
            native = origin == wall
            ctx = browser.new_context(
                viewport={
                    "width": 1440 if native else 390,
                    "height": 900 if native else 844,
                },
                has_touch=not native,
                ignore_https_errors=tls,
                service_workers="block",
            )
            state = {"direct": [], "cams": []}

            def route(r):
                url = r.request.url
                path = urlsplit(url)
                if path.hostname == "webcams.skiwhitewater.com" and re.fullmatch(
                    r"/webcams/(lodge|summit|glory|weatherstick|raven)/current\.jpg",
                    path.path,
                ):
                    state["cams"].append((path.path, r.request.resource_type))
                    r.fulfill(body=photo, content_type="image/jpeg")
                elif (
                    url.startswith(origin + "/") and not path.path.startswith("/v1/")
                ) or (native and url.startswith(upstream + "/")):
                    r.continue_()
                elif (
                    r.request.frame == r.request.frame.page.main_frame
                    and path.path
                    == "/home-assistant/frontend/20260930.4/src/util/register-service-worker.ts"
                ):
                    # HA can request this diagnostic source when fixture service workers are blocked.
                    r.abort()
                else:
                    state["direct"].append(path.path)
                    r.abort()

            ctx.route("**/*", route)
            auth = dict(
                **settings["tokens"][account],
                expires_in=1800,
                hassUrl=origin,
                clientId=origin + "/",
                token_type="Bearer",
            )
            ctx.add_init_script(
                "if(window===top && location.origin==="
                + json.dumps(origin)
                + "){const a="
                + json.dumps(auth)
                + ";a.expires=Date.now()+1800000;localStorage.setItem('hassTokens',JSON.stringify(a));"
                + """let mode='light';const subs=new Set();window.__russellWallThemeSettingsV1={
                                get:()=>({effectiveTheme:mode}),set:m=>{mode=m;for(const f of subs)f()},
                                subscribe:f=>{subs.add(f);f();return ()=>subs.delete(f)}};}"""
            )
            if not native and not tls:
                # Exercise manual selection when both browser copy APIs are unavailable.
                ctx.add_init_script("document.execCommand = () => false")
            page = ctx.new_page()
            page.goto(
                origin + "/wall-integration-test/whitewater",
                wait_until="domcontentloaded",
            )
            expect(page.locator("#ha-launch-screen")).to_be_hidden(timeout=15000)
            return ctx, page, state

        if settings.get("native_only"):
            ctx, page, state = open_page(wall)
            page.set_viewport_size({"width": 1920, "height": 1080})
            native = page.frame_locator("hui-iframe-card iframe")
            expect(native.locator("#reported-snow")).to_contain_text("65 cm", timeout=20000)
            expect(page.locator('iframe[title="Whitewater Mountain"]')).to_have_count(0)
            # The native card may reserve two pixels within the panel.
            expect(page.locator("hui-iframe-card iframe")).to_have_css(
                "width", re.compile(r"^166[24]px$")
            )

            def shot(name):
                area = native.locator("#dashboard-scroll")
                assert area.evaluate("e=>e.scrollWidth<=e.clientWidth")
                box = area.bounding_box()
                dock = page.locator("navbar-card .navbar").bounding_box()
                assert box["y"] + box["height"] <= dock["y"]
                page.screenshot(path=evidence / f"native-{name}.png", animations="disabled")

            shot("overview")
            native.locator(".expert-entry").click()
            expect(native.locator("#expert-discussion")).to_contain_text("Fictional flurries")
            shot("discussion")
            native.locator("#expert-detail [data-close-detail]").click()
            native.locator('[data-tab="forecast"]').click()
            native.locator("#forecast-expert summary").click()
            expect(native.locator("#forecast-discussion")).to_contain_text("Fictional flurries")
            shot("forecast")
            native.locator('[data-tab="avalanche"]').click()
            expect(native.locator("#regional-discussion")).to_contain_text("Fictional flurries")
            shot("weather")
            assert not state["direct"]
            ctx.close()
            browser.close()
            print("PASS native kiosk branch, 1920 wall, expert discussion and dock")
            return

        ctx, page, state = open_page(mobile)
        assert page.evaluate("window.isSecureContext") == tls
        selector = 'iframe[title="Whitewater Mountain"]'
        frame = page.frame_locator(selector)
        expect(page.locator(selector)).to_have_attribute(
            "sandbox", "allow-scripts", timeout=20000
        )
        snow = frame.locator("#reported-snow")
        expect(snow).to_contain_text("65 cm", timeout=20000)
        expect(snow).to_contain_text("17")
        expect(snow).to_contain_text("22")
        overview = settings.get("overview")
        if overview:
            from overview import check_overview, layout
            expect(frame.locator("#regional-copy")).to_contain_text("Fictional flurries", timeout=12000)
        candidate = settings["candidate"]
        expect(frame.locator("#report-tier")).to_have_count(int(candidate))
        expect(frame.locator("html")).to_have_attribute("data-theme", "light")
        page.evaluate("window.__russellWallThemeSettingsV1.set('dark')")
        expect(frame.locator("html")).to_have_attribute("data-theme", "dark")
        page.evaluate("window.__russellWallThemeSettingsV1.set('light')")
        assert frame.locator("html").evaluate("e=>e.scrollWidth <= e.clientWidth+1")
        box = page.locator(selector).bounding_box()
        dock = page.locator("navbar-card .navbar").bounding_box()
        assert box and dock and box["y"] + box["height"] <= dock["y"] + 1, (box, dock)
        if not tls:
            page.screenshot(path=evidence / "mobile-overview.jpg", quality=75)

        if candidate and not tls:
            sizes = [
                ("wall", 1920, 1080),
                ("desktop", 1440, 900),
                ("phone", 390, 844),
            ]
            if overview:
                sizes.insert(-1, ("narrow", 320, 844))
            for label, width, height in sizes:
                page.set_viewport_size({"width": width, "height": height})
                # Wait for Lovelace to finish adding/removing its 256px sidebar.
                # Otherwise a resized capture can show the previous frame width.
                frame_width = width if width < 500 else width - 256
                expect(page.locator(selector)).to_have_css("width", f"{frame_width}px")
                for theme in ("dark", "light"):
                    page.evaluate(
                        "t=>window.__russellWallThemeSettingsV1.set(t)", theme
                    )
                    expect(frame.locator("html")).to_have_attribute("data-theme", theme)
                    frame.locator("html").evaluate(
                        "() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))"
                    )
                    if overview:
                        layout(frame)
                    page.screenshot(
                        path=evidence / f"{label}-{theme}.jpg", animations="disabled"
                    )
                    assert frame.locator("html").evaluate(
                        "e=>e.scrollWidth <= e.clientWidth+1"
                    )
                    box = page.locator(selector).bounding_box()
                    dock = page.locator("navbar-card .navbar").bounding_box()
                    assert box["y"] + box["height"] <= dock["y"] + 1
            if overview:
                week = frame.locator("#week")
                week.scroll_into_view_if_needed()
                expect(week).to_be_in_viewport(ratio=0.95)
                page.screenshot(path=evidence / "week.png", animations="disabled")
            for detail in ("snow-detail", "profile-detail"):
                frame.locator(f'#overview [data-open-detail="{detail}"]').first.click()
                expect(frame.locator("#" + detail)).to_be_visible()
                page.screenshot(path=evidence / f"{detail}.jpg")
                frame.locator(f"#{detail} [data-close-detail]").click()

        def tab(name):
            control = frame.locator('button[data-tab="' + name + '"]')
            control.click()
            expect(control).to_have_attribute("aria-current", "page")

        if overview:
            check_overview(page, frame, selector, lambda: open_page(mobile, 2),
                           evidence if not tls else None)
        if settings["expert"]:
            from expert import check_expert
            check_expert(page, frame, selector, tab, evidence if not tls else None)
        tab("forecast")
        expect(frame.locator("#forecast")).to_be_visible()
        tab("webcams")
        enlarge = frame.locator("#gallery-frame [data-enlarge]")
        expect(enlarge).to_be_visible(timeout=10000)
        enlarge.click()
        expect(frame.locator("#camera-dialog")).to_be_visible()
        if settings["expert"] and not tls:
            page.screenshot(path=evidence / "mobile-enlarged.png")
        frame.locator("#camera-dialog [data-close-camera]").click()
        if candidate:
            for index, key in enumerate(
                ("lodge", "summit", "raven", "glory", "weatherstick")
            ):
                frame.locator(f'[data-gallery-cam="{index}"]').click()
                link = frame.locator('#gallery-history a[href$=".gif"]')
                link.click()
                expect(page.locator("#open-lapse")).to_be_visible()
                if index == 0 and not tls:
                    page.screenshot(path=evidence / "host-confirmation.jpg", quality=90)
                page.locator("#copy-lapse").click()
                page.wait_for_timeout(1050)  # host recheck cooldown
                address = frame.locator("#external-link-address")
                expect(address).to_have_value(
                    f"https://webcams.skiwhitewater.com/webcams/time-lapse/{key}.gif"
                )
                expect(address).to_have_attribute("readonly", "")
                if index == 0:
                    frame.locator("#external-link-copy").click()
                    expect(frame.locator("#external-link-status")).to_have_text(
                        re.compile("Link copied|Address selected")
                    )
                    if not tls:
                        expect(frame.locator("#external-link-status")).to_contain_text(
                            "Address selected"
                        )
                        assert address.evaluate(
                            "e=>e.selectionStart===0 && e.selectionEnd===e.value.length"
                        )
                        page.screenshot(path=evidence / "manual-address.jpg")
                frame.locator("#external-link-close").click()
                expect(link).to_be_focused()
                assert len(ctx.pages) == 1
            frame.locator('[data-gallery-cam="0"]').click()
            frame.locator("#road-frame [data-enlarge]").click()
            expect(frame.locator('#camera-dialog a[href$=".gif"]')).to_have_count(0)
            frame.locator("#camera-dialog [data-close-camera]").click()
        frame.locator("#refresh-images").click()
        expect(frame.locator("#road-frame img")).to_be_visible()
        tab("avalanche")
        expect(frame.locator("#bulletin-summary .bulletin-region")).to_be_visible(
            timeout=12000
        )
        frame.locator("#sherpa-open").click()
        expect(frame.locator("#sherpa-image")).to_be_visible()
        assert frame.locator("#sherpa-image").evaluate(
            "i=>(i.naturalWidth ?? i.width)>0"
        )
        if candidate and not tls:
            page.screenshot(path=evidence / "sherpa.jpg")
        frame.locator("#sherpa-detail [data-close-detail]").click()
        if not tls:
            page.screenshot(path=evidence / "mobile-guidance.jpg", quality=75)
        frame.locator("#avalanche a").filter(has_text="Read official outlook").click()
        expect(frame.locator("#external-link-dialog")).to_be_visible()
        frame.locator("#external-link-close").click()
        tab("sources")
        tab("overview")
        frame.locator("#refresh-button").click()
        tab("forecast")
        page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide'))")
        expect(page.locator(selector)).to_have_count(0)
        page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow'))")
        expect(frame.locator('[data-tab="forecast"]')).to_have_attribute(
            "aria-current", "page", timeout=12000
        )
        tab("webcams")
        expect(frame.locator("#gallery-frame [data-enlarge]")).to_be_visible()
        checks = [path for path, kind in state["cams"] if kind == "fetch"]
        assert state["cams"] and not checks, state["cams"]
        # Advance the stored camera clock alone, then recreate this same view.
        expired = page.evaluate("""() => {
            const key = Object.keys(sessionStorage).find(k=>k.endsWith('webcam-check.lodge'));
            if (!key) return false;
            sessionStorage.setItem(key,String(Date.now()-11*60*1000));return true;
        }""")
        assert expired
        page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide'))")
        page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow'))")
        expect(frame.locator("#gallery-frame [data-enlarge]")).to_be_visible()
        assert [path for path, kind in state["cams"] if kind == "fetch"] == [
            "/webcams/lodge/current.jpg"
        ]
        assert not state["direct"], state
        tab("forecast")
        page.goto(mobile + "/wall-integration-test/home", wait_until="domcontentloaded")
        expect(page.get_by_text("Fixture home view", exact=True)).to_be_visible()
        expect(page.locator(selector)).to_have_count(0)
        page.go_back(wait_until="domcontentloaded")
        expect(frame.locator('[data-tab="forecast"]')).to_have_attribute(
            "aria-current", "page", timeout=15000
        )
        ctx.close()
        ctx, page, _ = open_page(mobile, 1)
        expect(page.get_by_text("Whitewater access denied", exact=True)).to_be_visible(
            timeout=15000
        )
        expect(page.locator(selector)).to_have_count(0)
        ctx.close()
        if not tls:
            ctx, page, _ = open_page(wall)
            native = page.frame_locator("hui-iframe-card iframe")
            expect(native.locator("#reported-snow")).to_contain_text(
                "17", timeout=20000
            )
            expect(page.locator(selector)).to_have_count(0)
            page.screenshot(path=evidence / "wall-native.jpg", quality=65)
            ctx.close()
        browser.close()
    print(
        "PASS signed-in mobile "
        + ("HTTPS" if tls else "HTTP and native wall")
        + ", five tabs, theme, dock, webcams, road and guidance graphics, refresh, resume and denied viewer"
    )


if __name__ == "__main__":
    check(json.loads(sys.stdin.readline()))
