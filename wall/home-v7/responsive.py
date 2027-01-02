"""Actual public renderers, synthetic data and HA chrome. See WD-08C handoff."""

import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from artwork import Fixture, LOCAL, PUBLIC, NAMES, ROOT, ROUTES, launch, views

APPS = Path(os.environ["WALL_FIXTURES"]).resolve()
MOUNTAIN = APPS / "whitewater-mountain"
OUTPUT = ROOT / "evidence/wd-08c"
SIZES = [(1920, 1080), (1366, 768), (430, 932), (390, 844), (375, 812), (844, 390)]
PLAYER = """<!doctype html><meta charset=utf-8><style>
body{margin:0;background:#101010;color:#eee;font:18px system-ui;display:grid;
grid-template-rows:auto 1fr auto;box-sizing:border-box;height:100dvh;padding:1em}
main{place-self:center;text-align:center;color:#bbb}footer{border-top:2px solid #333;padding-top:.7em}
</style><strong>Spotify</strong><main>Fixed-dark iframe<br>Synthetic player</main><footer>Playback area</footer>"""


def fixtures(pw):
    for repo, rev in {
        "russell-calendar": "b43864b8618d98ff1e2caada9f5e09206ae3a946",
        "whitewater-mountain": "e8d299a2ed29626ade4af596fc4df22264276cdb",
        "russell-chores": "c3aec7940bb0e26eaf32fed9323c0fff5e59bd29",
        "russell-wall-music": "708800ab8b5de7888c5c51bb565c66fa72120f13",
    }.items():
        assert (
            subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=APPS / repo)
            .decode()
            .strip()
            == rev
        )
        assert not subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=APPS / repo
        )
    cal = ROOT.parent / "calendar-access"
    ww = ROOT.parent / "whitewater-access"
    calendar = runpy.run_path(
        str(cal / "custom_components/russell_wall_calendar/view.py")
    )["compile_view"](APPS / "russell-calendar/index.html")
    sys.path.insert(0, str(ww / "tests"))
    os.environ["MOUNTAIN"] = str(MOUNTAIN)
    from test_renderer import view, BRIDGE, entities, OVERVIEW

    html, js = entities(MOUNTAIN, OVERVIEW)["on"]
    mountain = view.compile_view(html, js, BRIDGE)
    capture = runpy.run_path(str(MOUNTAIN / "review/ww-12a-2/capture.py"))
    preview = capture["preview"]
    with preview["wall_preview"]("fresh", 0, 0, whitewater_webcams=True) as hosts:
        request = pw.request.new_context()
        base = request.get(preview["loopback_origin"](hosts[0]) + "/v1/weather").json()
        request.dispose()
    forecast = capture["weather"](base, "light")
    times = [f"2027-01-{d}" for d in range(15, 22)]
    weather = dict(
        location_id="bc-37",
        last_successful_refresh_at=forecast["as_of"],
        issued_at=forecast["as_of"],
        hourly_issued_at=forecast["as_of"],
        status="partial",
        stale=False,
        periods=[],
        retrieved_at=forecast["as_of"],
        current=dict(
            state="fresh",
            observed_at=forecast["as_of"],
            temperature_2m=11,
            weather_kind="sun",
        ),
        daily=dict(
            time=times,
            temperature_2m_max=[17] * 7,
            temperature_2m_min=[6] * 7,
            weather_kind=["sun"] * 7,
            weather_text=["Clear"] * 7,
            precipitation_probability_max=[5] * 7,
        ),
        hourly=dict(
            time=[],
            weather_kind=[],
            weather_text=[],
            temperature_2m=[],
            precipitation_probability=[],
        ),
    )
    events = [
        dict(
            id=str(i),
            title=name,
            allDay=True,
            start=times[1],
            backgroundColor="#1c6571",
            extendedProps=dict(location="Test dome", label="Fixture"),
        )
        for i, name in enumerate(["Observatory", "Open house", "Workshop"])
    ]
    events.append(
        dict(
            id="show",
            title="Matinee",
            start=times[1] + "T16:00:00Z",
            end=times[1] + "T17:00:00Z",
            allDay=False,
            backgroundColor="#945023",
        )
    )
    files = {
        "/music.js": APPS / "russell-wall-music/dist/russell-music-v0.2.0.js",
        "/lit.js": APPS / "lit.js",
        "/calendar.js": cal / "frontend/russell-wall-calendar.js",
        "/whitewater.js": ww / "frontend/russell-wall-whitewater.js",
    }
    for file in (APPS / "russell-chores/deploy/sprint-c5a/www").glob("*.js"):
        files["/" + file.name] = file
    return (
        dict(
            views=views(),
            calendar=calendar,
            mountain=mountain,
            forecast=forecast,
            events=events,
            weather=weather,
        ),
        {name: path.read_bytes() for name, path in files.items()},
        html,
        js,
    )


class Panel(Fixture):
    def __init__(self, browser, assets, before, kiosk, missing=False):
        self.props, files, self.html, self.js = assets
        super().__init__(browser, before, LOCAL if kiosk else PUBLIC)
        self.data.update(files)
        p = self.page
        p.clock.set_fixed_time(self.props["forecast"]["as_of"])
        if missing:
            self.responses = ["missing"]
        self.open()
        if missing:
            p.wait_for_function("()=>home.failedArt || home.artwork?.retryAt")
        else:
            expect(p.locator(".car img")).to_be_visible()
            p.locator(".car img").evaluate("i=>i.decode()")
        p.evaluate(
            (ROOT / "responsive-fixture.js").read_text(),
            dict(**self.props, kiosk=kiosk),
        )

    def route(self, route):
        u = urlsplit(route.request.url)
        if u.netloc == "player.example":
            return route.fulfill(content_type="text/html", body=PLAYER)
        if u.netloc == "kiosk.example":
            if u.path == "/":
                return route.fulfill(
                    content_type="text/html; charset=utf-8", body=self.html
                )
            if u.path == "/dashboard.js":
                return route.fulfill(content_type="text/javascript", body=self.js)
            if u.path == "/v1/weather":
                return route.fulfill(json=self.props["forecast"])
            return route.fulfill(status=503, body="")
        if u.path.endswith("/current.jpg"):
            return route.fulfill(
                status=503, body="", headers={"Access-Control-Allow-Origin": "*"}
            )
        super().route(route)


SETTLE = """()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true)))))"""
MEASURE = """()=>{
 const main=wall.shadowRoot.querySelector("main"),dock=main.nextElementSibling;
 const rect=e=>e.getBoundingClientRect(),box=e=>[rect(e).x,rect(e).y,rect(e).width,rect(e).height].map(Math.round);
 const links=[...dock.children], frame=wall.child.shadowRoot?.querySelector("iframe")||main.querySelector("iframe");
 const art=wall.child.shadowRoot?.querySelector(".car img");
 const ctx=document.createElement("canvas").getContext("2d",{willReadFrequently:true});
 const rgb=value=>{
   ctx.fillStyle=value;ctx.fillRect(0,0,1,1);
   return "#"+Array.from(ctx.getImageData(0,0,1,1).data).slice(0,3).map(n=>n.toString(16).padStart(2,"0")).join("");
 };
 const active=getComputedStyle(dock.querySelector("[aria-current]"));
 const palette=[getComputedStyle(main.parentElement).backgroundColor,getComputedStyle(dock).backgroundColor,
  getComputedStyle(dock.querySelector("a:not([aria-current])")).color,active.backgroundColor,active.color].map(rgb);
 return {main:box(main),dock:box(dock),surround:box(main.parentElement),palette,scroll:[main.scrollHeight,main.clientHeight],
  overflow:getComputedStyle(main).overflow, page:document.documentElement.scrollHeight,
  width:Math.max(document.documentElement.scrollWidth,main.scrollWidth),
  frame:frame&&box(frame),image:art&&box(art),active:links.filter(a=>a.hasAttribute("aria-current")).map(a=>a.pathname),
  targets:links.length===6&&links.every(a=>rect(a).width>=44&&rect(a).height>=44),
  overlap:Math.max(0,rect(main).bottom-rect(dock).top),
  header:document.getElementById("toolbar").getBoundingClientRect().bottom}
}"""


def size(p, w, h, kiosk):
    top, bottom, side = (
        (59, 34, 0) if w < 600 else (0, 21, 47) if h < 500 else (0, 0, 0)
    )
    p.set_viewport_size(dict(width=w, height=h))
    p.evaluate("args=>layout(...args)", [top, bottom, side, not kiosk])
    p.evaluate("dispatchEvent(new Event('resize'))")
    p.evaluate(SETTLE)
    return top, bottom, side


def navigate(p, i):
    p.locator("nav a").nth(i).evaluate("a=>a.click()")
    p.evaluate(SETTLE)
    frame = p.frame_locator("iframe")
    if i == 0:
        expect(frame.locator("#weather-today-range")).to_contain_text("17")
        expect(frame.locator("#today-events")).to_contain_text("Observatory")
    if i == 4:
        frame.locator("#dashboard-scroll").wait_for()
        expect(frame.locator("#forecast-snow dd").first).to_contain_text("2")
    if i == 5:
        p.locator(".panel-body .name").first.wait_for()
    if i == 3:
        frame.locator("footer").wait_for()
    if i == 2:
        p.locator(".surface").wait_for()


def measure(p, i, w):
    frame = p.frame_locator("iframe")
    if i == 0:
        frame.locator(
            '[data-mode="' + ("week" if w > 950 else "month") + '"]'
        ).evaluate("b=>b.click()")
    p.evaluate(SETTLE)
    row = p.evaluate(MEASURE)
    if i == 4:
        row["mountain"] = frame.locator("#dashboard-scroll").evaluate("""e=>({
         height:e.clientHeight,scroll:e.scrollHeight,clearance:innerHeight-e.clientHeight,
         footerGap:Math.round(innerHeight-document.querySelector("footer").getBoundingClientRect().bottom)})""")
    if i == 0 and w < 600:
        row["label"] = frame.locator(".fc-daygrid-more-link").first.evaluate(
            "e=>[innerWidth,e.clientWidth,e.scrollWidth,e.textContent]"
        )
    if i in [2, 5]:
        row["panel"] = p.locator(
            ".panel-body:visible" if i == 5 else ".panel"
        ).first.evaluate("e=>[e.scrollHeight,e.clientHeight]")
    return row


def capture(browser, assets):
    OUTPUT.mkdir(exist_ok=True, parents=True)
    records = {}
    for before in [True, False]:
        label = "before" if before else "after"
        for kiosk, (w, h) in [(True, SIZES[0]), (False, SIZES[2])]:
            for missing in [True, False]:
                f = Panel(browser, assets, before, kiosk, missing)
                p = f.page
                size(p, w, h, kiosk)
                for i in [1] if missing else [1, 0, 4, 2, 3, 5]:
                    if i != 1:
                        navigate(p, i)
                    name = (
                        ("wall-" if kiosk else "phone-")
                        + NAMES[i]
                        + ("-missing" if missing else "")
                    )
                    row = measure(p, i, w)
                    print(label, name, row)
                    records.setdefault(name, {})[label] = row
                    p.screenshot(
                        path=OUTPUT / f"{name}-{label}.png", animations="disabled"
                    )
                    f.check()
                p.close()
    (OUTPUT / "measurements.json").write_text(json.dumps(records, indent=2) + "\n")


def verify(row, i, w, h, top, bottom, side, kiosk):
    x, y, width, height = row["main"]
    assert (x, y, width) == (side, top + (0 if kiosk else 56), w - 2 * side), row
    assert (
        row["width"] <= w
        and row["page"] <= h
        and row["targets"]
        and row["active"] == [ROUTES[i]]
    ), row
    dx, dy, dw, dh = row["dock"]
    assert (
        dx >= side
        and dx + dw <= w - side + 1
        and dy + dh <= h - bottom + 1
        and not row["overlap"]
    ), row
    if i != 2 or w >= 1366:
        assert row["scroll"][0] <= height + 1 or (i == 1 and w < 1366), row
    if i in [0, 3, 4]:
        assert all(abs(a - b) <= 1 for a, b in zip(row["main"], row["frame"])), row
    if i == 4:
        mt = row["mountain"]
        assert mt["clearance"] == 0, row
        if w == 1920 and kiosk:
            assert mt["scroll"] <= mt["height"] + 1, row
    if i == 0 and w < 600:
        assert row["label"][0] == w, row
    if i == 1:
        assert row["image"][2] > 0 and row["image"][3] > 0, row


def reach(p, i):
    if i in (0, 3, 4):
        frame = p.frame_locator("iframe")
        end = frame.locator("#tomorrow-heading" if i == 0 else "footer")
    else:
        end = p.locator(
            {
                1: '[data-action="frost"]',
                2: 'input[data-action="volume"]:visible',
                5: ".panel-body:visible .name",
            }[i]
        ).last
    end.evaluate("e=>e.scrollIntoView({block:'nearest'})")
    p.evaluate(SETTLE)
    box = end.bounding_box()
    main = p.locator("main").first
    bounds = main.bounding_box()
    assert (
        box
        and box["y"] >= bounds["y"] - 1
        and box["y"] + box["height"] <= bounds["y"] + bounds["height"] + 1
    ), (i, box, bounds)
    p.evaluate("wall.shadowRoot.querySelector('main').scrollTop=0")


def viewport_events(p):
    # A synthetic keyboard pans the visual viewport, then a resume restores it.
    size(p, 430, 932, False)
    p.evaluate("""()=>{
      Object.defineProperties(visualViewport,{
        height:{value:600,configurable:true}, offsetTop:{value:32,configurable:true}
      });
      visualViewport.dispatchEvent(new Event("scroll"));
    }""")
    p.evaluate(SETTLE)
    row = p.evaluate(MEASURE)
    assert (
        row["main"][1] == 115 and abs(sum(row["dock"][1::2]) - (632 - 34 - 6)) <= 1
    ), row
    p.evaluate("""()=>{
      delete visualViewport.height;delete visualViewport.offsetTop;
      document.body.style.setProperty("--header-height","68px");
      dispatchEvent(new Event("pageshow"))
    }""")
    p.evaluate(SETTLE)
    row = p.evaluate(MEASURE)
    assert row["main"][1] == 127 and row["page"] == 932, row
    p.evaluate("""()=>{
      document.body.style.setProperty("--header-height","76px");
    }""")
    p.wait_for_function("()=>wall.style.getPropertyValue('--available')==='797px'")
    p.evaluate(
        "document.body.style.setProperty('--header-height','56px');dispatchEvent(new Event('resize'))"
    )
    p.evaluate(SETTLE)


def contrast(a, b):
    def lum(color):
        values = [n / 255 for n in bytes.fromhex(color[1:])]
        return 0.05 + sum(
            weight * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
            for weight, v in zip([0.2126, 0.7152, 0.0722], values)
        )

    ratio = lum(a) / lum(b)
    return max(ratio, 1 / ratio)


def palette(row, i, theme, w, h):
    surround, dock, muted, active, label = row["palette"]
    expected = [
        ("#17231f", "#f4f1e9"),
        ("#17231f", "#f4f1e9"),
        ("#191e19", "#f2f0e9"),
        ("#101010", "#101010"),
        ("#0d1b28", "#eaf1f6"),
        ("#111111", "#fafafa"),
    ]
    assert surround == expected[i][theme == "light"], row
    left, top, width, height = row["surround"]
    assert (left, width, top + height) == (0, w, h), row
    assert contrast(muted, dock) >= 4.5 and contrast(label, active) >= 4.5, row
    if i > 1:
        assert contrast(active, dock) >= 3, row
    if i == 4 and theme == "dark":
        assert row["palette"][1:] == ["#15283a", "#b5cadd", "#89d9ff", "#0e1e30"], row


def matrix(browser, assets):
    print("Panel", browser.version)
    for kiosk in (True, False):
        f = Panel(browser, assets, False, kiosk)
        p = f.page
        docks = {}
        if not kiosk:
            viewport_events(p)
        for i in [1, 0, 4, 3, 2, 5]:
            if i != 1:
                navigate(p, i)
            for w, h in SIZES:
                edges = size(p, w, h, kiosk)
                for theme in ["dark", "light"]:
                    p.evaluate("theme=>mode(theme)", theme)
                    row = measure(p, i, w)
                    verify(row, i, w, h, *edges, kiosk)
                    palette(row, i, theme, w, h)
                    assert docks.setdefault((w, h), row["dock"]) == row["dock"], row
                    assert p.evaluate("wall.hasAttribute('light')") == (
                        theme == "light"
                    )
                    if i == 1:
                        assert (
                            p.locator('[data-action="departure"]').bounding_box()[
                                "height"
                            ]
                            >= 44
                        )
                        if w in (430, 1920):
                            assert row["scroll"][0] <= row["scroll"][1] + 1, row
                    if i == 1 and w < 600:
                        assert (
                            p.locator("h1").first.evaluate("e=>e.clientWidth>1")
                            == kiosk
                        )
                    if i == 3:
                        assert p.evaluate("wall.child.layout==='panel'")
                        assert (
                            p.frame_locator("iframe")
                            .locator("body")
                            .evaluate("e=>getComputedStyle(e).backgroundColor")
                            == "rgb(16, 16, 16)"
                        )
                reach(p, i)
            if i in (0, 4):
                size(p, 430, 932, kiosk)
                p.evaluate("""()=>{
                  Object.defineProperty(document,"hidden",{value:true,configurable:true});
                  document.dispatchEvent(new Event("visibilitychange"));delete document.hidden;
                  document.dispatchEvent(new Event("visibilitychange"));dispatchEvent(new Event("pageshow"))
                }""")
                p.locator("iframe").wait_for()
                if i == 0:
                    frame = p.frame_locator("iframe")
                    frame.locator(".fc-daygrid-more-link").first.click()
                    expect(frame.locator(".fc-popover")).to_be_visible()
                    frame.locator(".fc-popover-close").click()
                else:
                    p.frame_locator("iframe").locator("#dashboard-scroll").wait_for()
                verify(measure(p, i, 430), i, 430, 932, 59, 34, 0, kiosk)
                if i == 0:
                    size(p, 1920, 1080, kiosk)
                    frame.locator('[data-mode="month"]').click()
                    frame.locator(".fc-daygrid-event").filter(
                        has_text="Observatory"
                    ).first.click()
                    expect(frame.locator("#detail-content")).to_contain_text(
                        "Test dome"
                    )
                    frame.locator("#back-to-agenda").click()
                    assert p.evaluate(MEASURE)["overlap"] == 0
            if i in (2, 5):
                # A change in shared theme alone must not recolour native apps.
                p.evaluate("window.__russellWallThemeSettingsV1.set({mode:'dark'})")
                palette(p.evaluate(MEASURE), i, "light", w, h)
                if i == 2:
                    p.evaluate("wall.child.themeMode='dark'")
                    palette(p.evaluate(MEASURE), i, "dark", w, h)
                p.evaluate("async()=>{fill(35);await render()}")
                for w, h in [(1920, 1080), (375, 812)]:
                    edges = size(p, w, h, kiosk)
                    row = measure(p, i, w)
                    verify(row, i, w, h, *edges, kiosk)
                    assert (
                        row["panel"][0] > row["panel"][1]
                        or row["scroll"][0] > row["scroll"][1]
                    ), row
                    reach(p, i)
                p.evaluate("fill(4)")
            f.check()
            print("kiosk" if kiosk else "toolbar", NAMES[i], "passed")
        for move, route in [("back", 2), ("forward", 5)]:
            p.evaluate("history." + move + "()")
            p.wait_for_function("r=>location.pathname===r", arg=ROUTES[route])
            expect(p.locator("nav a[aria-current]")).to_have_text(
                ["Music", "Chores"][route == 5]
            )
        f.check()
        assert len(f.requests) == 1
        p.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        assets = fixtures(pw)
        browser = launch(pw)
        if "--capture" in sys.argv:
            capture(browser, assets)
        else:
            matrix(browser, assets)
        browser.close()
