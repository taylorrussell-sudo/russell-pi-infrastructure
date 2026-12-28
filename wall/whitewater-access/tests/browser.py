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
                elif url.startswith(origin + "/") and not path.path.startswith("/v1/"):
                    r.continue_()
                elif native and url.startswith(upstream + "/"):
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
            page = ctx.new_page()
            page.goto(
                origin + "/wall-integration-test/whitewater",
                wait_until="domcontentloaded",
            )
            expect(page.locator("#ha-launch-screen")).to_be_hidden(timeout=15000)
            return ctx, page, state

        ctx, page, state = open_page(mobile)
        assert page.evaluate("window.isSecureContext") == tls
        selector = 'iframe[title="Whitewater Mountain"]'
        frame = page.frame_locator(selector)
        snow = frame.locator("#reported-snow")
        expect(snow).to_contain_text("65 cm", timeout=20000)
        expect(snow).to_contain_text("17")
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

        def tab(name):
            control = frame.locator('button[data-tab="' + name + '"]')
            control.click()
            expect(control).to_have_attribute("aria-current", "page")

        tab("forecast")
        expect(frame.locator("#forecast")).to_be_visible()
        tab("webcams")
        enlarge = frame.locator("#gallery-frame [data-enlarge]")
        expect(enlarge).to_be_visible(timeout=10000)
        enlarge.click()
        expect(frame.locator("#camera-dialog")).to_be_visible()
        frame.locator("#camera-dialog [data-close-camera]").click()
        frame.locator("#refresh-images").click()
        expect(frame.locator("#road-frame img")).to_be_visible()
        tab("avalanche")
        expect(frame.locator("#bulletin-summary .bulletin-region")).to_be_visible(
            timeout=12000
        )
        frame.locator("#sherpa-open").click()
        expect(frame.locator("#sherpa-image")).to_be_visible()
        assert frame.locator("#sherpa-image").evaluate("i=>i.naturalWidth>0")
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
    check(json.load(sys.stdin))
