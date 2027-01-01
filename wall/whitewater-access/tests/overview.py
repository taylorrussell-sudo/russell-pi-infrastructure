"""WW-12C signed-in Overview checks. Only fixture control travels over stdio."""

import json

from expert import BULLETIN, MARKER, SHERPA


async def exercise_overview(child, payload, api, counts):
    from mountain_service.backcountry import Backcountry, POINT_URL
    from mountain_service.store import iso
    from mountain_service.tests.test_backcountry import bulletin_fixture

    original = api.backcountry
    now = api.clock()
    starts = []

    def install(case):
        def fixture(url, types, limit):
            assert url == POINT_URL
            starts.append(case)
            product = bulletin_fixture(now)
            if case == "expiry":
                product["report"]["validUntil"] = iso(now + 4)
            return json.dumps(product).encode(), None

        api.backcountry = Backcountry(api.clock, bulletins=case != "disabled",
                                      automatic=case != "explicit", fetch=fixture)

    install("cold")
    child.stdin.write(json.dumps(payload).encode() + b"\n")
    try:
        for expected in ("legacy", "explicit", "ordinary", "disabled", "expiry", "done"):
            assert (await child.stdout.readline()).decode().strip() == expected, expected
            assert not counts["GET", SHERPA]
            if expected == "legacy":
                # A valid cached edition without a compatible schedule must
                # remain usable on explicit open, never drive automatic demand.
                legacy = api.backcountry.status("bulletin")
                assert legacy.pop("next_check_at") and legacy.pop("checking") is False
                api.overrides[BULLETIN] = (200, json.dumps(legacy).encode(), "application/json")
                previous = counts["GET", BULLETIN]
            elif expected == "explicit":
                assert counts["GET", BULLETIN] == previous + 2
                del api.overrides[BULLETIN]
                assert starts == ["cold"] and counts["GET", BULLETIN] >= 3
                previous = counts["GET", BULLETIN]
                install(expected)
            elif expected == "ordinary":
                assert counts["GET", BULLETIN] == previous
            elif expected == "done":
                assert starts == ["cold", "explicit", "expiry"]
                api.backcountry = original
            else:
                install(expected)
            child.stdin.write(b"ok\n")
            await child.stdin.drain()
        return await child.communicate()
    finally:
        api.overrides.pop(BULLETIN, None)
        api.backcountry = original


def layout(frame):
    from playwright.sync_api import expect

    headings = frame.locator("#overview article:visible h2")
    expect(headings).to_have_text([
        "Snow received", "Snow forecast", "Avalanche Canada",
        "Seven-day outlook", "Mountain conditions", "Webcam",
    ], use_inner_text=True)
    days = frame.locator("#overview-week button")
    expect(days).to_have_count(7)
    assert days.evaluate_all("""nodes => {
        const rects = nodes.map(n => n.getBoundingClientRect());
        return rects.every((r,i) => r.width > 0 && r.left >= 0 && r.right <= innerWidth &&
            Math.abs(r.top-rects[0].top)<1 && (!i || r.left >= rects[i-1].right-1));
    }""")
    expect(frame.locator("#forecast-snow")).to_contain_text("cm")
    expect(frame.locator("#mountain-stations")).to_contain_text("°")
    expect(frame.locator("#regional-copy")).to_contain_text(MARKER)


def check_overview(page, frame, selector, open_peer, evidence):
    from playwright.sync_api import expect

    def control(case):
        print(case, flush=True)
        assert input() == "ok"

    def recreate(case=None):
        page.evaluate("dispatchEvent(new PageTransitionEvent('pagehide'))")
        expect(page.locator(selector)).to_have_count(0)
        if case:
            control(case)
        page.evaluate("dispatchEvent(new PageTransitionEvent('pageshow'))")
        expect(frame.locator("#reported-snow")).to_contain_text("65 cm", timeout=15000)

    copy = frame.locator("#regional-copy")
    entry = frame.locator(".expert-entry")
    detail = frame.locator("#expert-discussion")
    ctx, other, state = open_peer()
    expect(other.frame_locator(selector).locator("#regional-copy")).to_contain_text(MARKER, timeout=15000)
    expect(copy).to_contain_text(MARKER)
    # Fail the browser-facing authenticated operation after a healthy cold render.
    for code in (401, 403):
        def deny(route):
            assert route.request.method == "GET"
            route.fulfill(status=code)

        other.route("**/api/russell_wall_whitewater/guidance/bulletin", deny)
        other.evaluate("dispatchEvent(new PageTransitionEvent('pagehide'))")
        other.evaluate("dispatchEvent(new PageTransitionEvent('pageshow'))")
        expect(other.get_by_text("Whitewater access denied")).to_be_visible(timeout=12000)
        expect(other.locator(selector)).to_have_count(0)
        other.unroute("**/api/russell_wall_whitewater/guidance/bulletin", deny)
        if code == 401:
            other.get_by_text("Retry", exact=True).click()
            expect(other.frame_locator(selector).locator("#regional-copy")).to_contain_text(MARKER)
    assert not state["direct"]
    ctx.close()
    endpoint = "**/api/russell_wall_whitewater/guidance/bulletin"
    with page.expect_response(endpoint) as pending:
        recreate()
    response = pending.value
    assert response.headers["cache-control"] == "private, no-store"
    body = response.json()["body"]
    assert body["checking"] is False and body["next_check_at"] > body["as_of"]
    expect(copy).to_contain_text(MARKER)
    frame.locator("#camera-select").select_option("1")
    frame.locator("#camhero [data-enlarge]").click()
    expect(frame.locator("#camera-dialog")).to_be_visible()
    expect(frame.locator('#dialog-camera-links a[href$=".gif"]')).to_have_attribute(
        "href", "https://webcams.skiwhitewater.com/webcams/time-lapse/summit.gif")
    if evidence:
        page.screenshot(path=evidence / "enlarged.png")
    frame.locator("#camera-dialog [data-close-camera]").click()
    frame.locator("#camera-select").select_option("0")
    with page.expect_response(endpoint):
        recreate("legacy")
    expect(copy).to_contain_text("Open Discussion")
    entry.click()
    expect(detail).to_contain_text(MARKER)
    recreate("explicit")
    expect(copy).to_contain_text("Open Discussion")
    control("ordinary")
    entry.click()
    expect(detail).to_contain_text(MARKER)
    for link, suffix in (("#expert-bulletin", "forecasts/synthetic-example"),
                         ("#expert-detail a:last-of-type", "weather/forecast")):
        frame.locator(link).last.click()
        expect(frame.locator("#external-link-address")).to_have_value("https://avalanche.ca/" + suffix)
        expect(page.locator("#open-lapse")).to_have_count(0)
        assert len(page.context.pages) == 1
        frame.locator("#external-link-close").click()
    recreate("disabled")
    entry.click()
    expect(detail).to_contain_text("display is disabled")
    recreate("expiry")
    expect(copy).to_contain_text(MARKER)
    entry.click()
    expect(detail).to_contain_text(MARKER)
    expect(detail).to_contain_text("Expired", timeout=7000)
    expect(copy).not_to_contain_text(MARKER)
    expect(frame.locator("#expert-bulletin")).to_have_attribute("href", "https://avalanche.ca/en/map")
    page.keyboard.press("Escape")
    assert page.evaluate("""marker=>[localStorage,sessionStorage].every(store=>
        Object.values(store).every(s=>!s.includes(marker)))""", MARKER)
    control("done")
    recreate()
