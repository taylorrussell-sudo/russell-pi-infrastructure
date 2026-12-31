"""WW-11C. Drive the synthetic provider over the lab's private process pipes only."""

import json

MARKER = "Fictional flurries overnight"
BULLETIN = "/v1/backcountry/bulletin"
SHERPA = "/v1/backcountry/sherpa"


async def exercise(child, payload, api, counts):
    """Keep one real disposable feed through clock advances and edition changes."""
    from mountain_service.backcountry import Backcountry, POINT_URL
    from mountain_service.collect import FetchError
    from mountain_service.store import iso
    from mountain_service.tests.test_backcountry import bulletin_fixture

    original = api.backcountry
    start = now = api.clock()
    case = "normal"
    checks = []

    def synthetic(url, types, limit):
        assert url == POINT_URL
        checks.append(now)
        if case == "network":
            raise FetchError("network")
        product = bulletin_fixture(start if case in ("normal", "correction", "superseded") else now,
                                   version=2 if case == "correction" else 1)
        report = product["report"]
        weather = report["summaries"][1]
        if case == "correction":
            weather["content"] = "<p>Revised timing in the synthetic region.</p>"
        elif case == "missing":
            report["summaries"] = []
        elif case == "malformed":
            weather["content"] = {"new": "format"}
        elif case == "foreign":
            product["url"] = "https://avalanche.ca.example.invalid/forecasts/x"
        elif case == "long":
            weather["content"] += "<p>Uncertain timing. " + "Snow may ease. " * 100 + "Except near Ymir.</p>"
        elif case == "expiry":
            report["validUntil"] = iso(now + 3)
        elif case == "normal":
            weather["content"] += "<p>Snow may turn to rain below 1,700 m. Timing remains uncertain in the southern Selkirks.</p>"
        return json.dumps(product).encode(), None

    api.backcountry = Backcountry(lambda: now, bulletins=True, sherpa=False, fetch=synthetic)
    child.stdin.write(json.dumps(payload).encode() + b"\n")
    try:
        while line := await child.stdout.readline():
            command = line.decode().strip()
            if command == "ordinary":
                assert not checks and not counts["GET", BULLETIN]
            elif command in ("shared", "off"):
                assert checks == [start] and counts["GET", BULLETIN] > 1
                assert not counts["GET", SHERPA]
                api.whitewater_webcams = command != "off"
            elif command in ("correction", "superseded", "missing", "malformed",
                             "foreign", "long", "expiry", "network"):
                # Let the previous cache expire before the next eligible check.
                case = command
                now += 7231
            elif command == "disabled":
                api.backcountry = Backcountry(lambda: now, bulletins=False, sherpa=True, fetch=synthetic)
            elif command == "service":
                api.overrides[BULLETIN] = (503, b"{}", "application/json")
            elif command == "done":
                assert checks == [start + i * 7231 for i in range(9)]
                assert not counts["GET", SHERPA]
            else:
                raise AssertionError("Expert fixture did not complete")
            child.stdin.write(b"ok\n")
            await child.stdin.drain()
            if command == "done":
                api.overrides.clear()
                api.backcountry = original
                return await child.communicate()
        raise AssertionError("Expert browser exited early")
    finally:
        api.overrides.clear()
        api.whitewater_webcams = True
        api.backcountry = original


def check_expert(page, frame, selector, tab, evidence):
    from playwright.sync_api import expect

    def control(case):
        print(case, flush=True)
        assert input() == "ok"

    def capture(name):
        html = frame.locator("html")
        assert html.evaluate("e=>e.scrollWidth<=e.clientWidth")
        assert frame.locator("dialog[open] .detail-body").evaluate_all(
            "nodes=>nodes.every(e=>e.scrollWidth<=e.clientWidth)"
        )
        box = page.locator(selector).bounding_box()
        dock = page.locator("navbar-card .navbar").bounding_box()
        assert box["y"] + box["height"] <= dock["y"]
        if evidence:
            page.screenshot(path=evidence / (name + ".png"), animations="disabled")

    entry = frame.locator(".expert-entry")
    discussion = frame.locator("#expert-discussion")
    target = frame.locator("#expert-target")
    bulletin = frame.locator("#expert-bulletin")
    dialog = frame.locator("#expert-detail")
    close = dialog.locator("[data-close-detail]")
    forecast = frame.locator("#forecast-discussion")
    regional = frame.locator("#regional-discussion")
    official = "https://avalanche.ca/"
    before = frame.locator("#forecast-snow").inner_text()
    for name in ("forecast", "overview", "forecast", "overview"):
        tab(name)
    control("ordinary")

    def open_detail():
        entry.press("Enter")
        expect(discussion).to_contain_text(MARKER)
        expect(target).to_contain_text("IFS 6 cm · HRDPS 4 cm")
        expect(target).to_contain_text("Half the snow")
        expect(close).to_be_focused()

    def dismiss():
        page.keyboard.press("Escape")
        expect(discussion).to_be_empty()
        expect(entry).to_be_focused()
        expect(bulletin).to_have_attribute("href", official + "en/map")

    for width, label, mode in ((1920, "wall", "dark"), (320, "narrow", "dark"), (390, "mobile", "light")):
        page.set_viewport_size({"width": width, "height": 1080 if width == 1920 else 844})
        expect(page.locator(selector)).to_have_css("width", f"{1664 if width == 1920 else width}px")
        page.evaluate("m=>window.__russellWallThemeSettingsV1.set(m)", mode)
        expect(frame.locator("html")).to_have_attribute("data-theme", mode)
        frame.locator("#dashboard-scroll").evaluate("e=>{e.scrollTop=0; window.scrollTo(0,0)}")
        capture(label + "-overview")
        open_detail()
        capture(label + "-discussion")
        if width == 390:
            for link, path in ((bulletin, "forecasts/synthetic-example"),
                               (dialog.locator("a").last, "weather/forecast")):
                link.click()
                expect(frame.locator("#external-link-address")).to_have_value(official + path)
                expect(page.locator("#open-lapse")).to_have_count(0)
                assert len(page.context.pages) == 1
                frame.locator("#external-link-close").click()
                expect(link).to_be_focused()
            capture("mobile-sources")
        dismiss()
        if width == 1920:
            tab("forecast")
            frame.locator("#forecast-expert summary").click()
            expect(forecast).to_contain_text(MARKER)
            capture("wall-forecast")
            frame.locator('#forecast-expert button').click()
            expect(discussion).to_contain_text(MARKER)
            close.click()
            tab("avalanche")
            expect(forecast).to_be_empty()
            expect(regional).to_contain_text(MARKER)
            expect(frame.locator(".danger-matrix")).to_contain_text("Considerable")
            capture("wall-weather")
            frame.locator('#avalanche [data-open-detail="expert-detail"]').click()
            expect(discussion).to_contain_text(MARKER)
            close.click()
            tab("overview")
            expect(regional).to_be_empty()

    day = frame.locator("#overview-week button").nth(1)
    day.click()
    coverage = frame.locator('#snow-evidence [data-open-detail="expert-detail"]')
    coverage.click()
    expect(discussion).to_contain_text(MARKER)
    selected = frame.locator("#snow-evidence .evidence").first
    expect(target).to_contain_text(selected.locator("p").first.inner_text().split(" · ")[0])
    for model in selected.locator(".evidence-pair > div").all():
        amount = model.locator("strong").inner_text().replace("ECMWF ", "").replace(" · ", " ")
        expect(target).to_contain_text(amount)
        half = model.locator("p").first.inner_text()
        if half.startswith("Half by "):
            expect(target).to_contain_text(half.removeprefix("Half by "))
    page.keyboard.press("Escape")
    expect(coverage).to_be_focused()
    page.keyboard.press("Escape")
    expect(day).to_be_focused()

    for case in ("off", "shared"):
        open_detail()
        page.evaluate("dispatchEvent(new PageTransitionEvent('pagehide'))")
        expect(page.locator(selector)).to_have_count(0)
        control(case)
        page.evaluate("dispatchEvent(new PageTransitionEvent('pageshow'))")
        expect(entry).to_be_visible(timeout=15000)
        expect(dialog).to_be_hidden()
        expect(frame.locator("body[data-whitewater-webcams]")).to_have_count(int(case == "shared"))
    open_detail()
    dismiss()
    control("shared")

    for case, text in (
        ("correction", "Revised timing"), ("superseded", "Superseded"),
        ("missing", "Weather discussion unavailable"), ("malformed", "Weather discussion unavailable"),
        ("foreign", "could not be verified"), ("long", "Except near Ymir."),
        ("expiry", MARKER), ("network", "Unavailable."), ("disabled", "display is disabled"),
        ("service", "Unavailable."),
    ):
        control(case)
        entry.press("Enter")
        expect(discussion).to_contain_text(text)
        if case == "correction":
            expect(discussion).to_contain_text("v2")
            expect(discussion).not_to_contain_text(MARKER)
        if case == "long":
            body = dialog.locator(".detail-body")
            assert body.evaluate("e=>e.scrollHeight>e.clientHeight && e.scrollWidth<=e.clientWidth")
            dialog.locator("a").last.scroll_into_view_if_needed()
            expect(close).to_be_in_viewport()
        if case == "expiry":
            expect(discussion).to_contain_text("Expired", timeout=6500)
            capture("mobile-expired")
        if case in ("expiry", "superseded", "foreign", "network", "disabled", "service"):
            expect(discussion).not_to_contain_text(MARKER)
            expect(bulletin).to_have_attribute("href", official + "en/map")
        expect(target).to_contain_text("IFS 6 cm · HRDPS 4 cm")
        dismiss()
    assert frame.locator("#forecast-snow").inner_text() == before
    assert page.evaluate("""marker=>[localStorage,sessionStorage].every(store=>
        Object.values(store).every(s=>!s.includes(marker) && !s.includes('Revised timing')))""", MARKER)
    control("done")
