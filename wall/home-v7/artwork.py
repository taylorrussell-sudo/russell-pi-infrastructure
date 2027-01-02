"""Offline image lifecycle tests. No connected accounts or external image reads."""

import base64
import os
import subprocess
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from browser import ROOT
from integration import PEER

BASE = "c982ea97f187a88bdf1ab72a518dd77d43f5bf47"
IMAGE = "https://images.example/grid.png"
PUBLIC = "https://wall.example"
LOCAL = "http://127.0.0.1:8123"
NAMES = ["calendar", "home", "music", "spotify", "whitewater", "chores"]
ROUTES = ["/wall-integration-test/" + n for n in NAMES]


def views():
    # Already-installed v7 contract. No qualification or dashboard migration.
    roles = dict(
        light="desk patio tree spark",
        switch="fan radon",
        sensor="power range charger battery outside indoor",
        binary_sensor="link",
        climate="climate",
        weather="weather",
        script="christmas frost warm departure",
    )
    profile = dict(
        version=2,
        art=IMAGE,
        theme="minutes",
        group="all",
        ids={
            k: f"{domain}.test_{k}"
            for domain, keys in roles.items()
            for k in keys.split()
        },
        members=["switch.test_a", "switch.test_b"],
        link="connected",
        positive="on",
        confirm=["warm", "frost", "departure"],
        details=["tree", "spark"],
        threshold=dict(operator=">", value=37),
        actions={
            key: action
            for action, keys in {
                "toggle": "desk patio fan members",
                "explicit": "tree spark",
                "start": roles["script"],
            }.items()
            for key in keys.split()
        },
    )
    cards = [
        dict(type="custom:russell-wall-calendar"),
        dict(type="custom:russell-home-layout-v7-card", bindings=profile),
        dict(type="custom:russell-music-v02-card"),
        dict(type="iframe", url="https://player.example/"),
        dict(
            type="custom:russell-wall-whitewater",
            kiosk_card=dict(type="iframe", url="https://kiosk.example/"),
        ),
        dict(type="custom:russell-chores-family", entity="sensor.test_board"),
    ]
    return [
        dict(
            type="panel",
            path=name,
            subview=i != 0,
            cards=[dict(type="custom:russell-wall-v7", routes=ROUTES, card=card)],
        )
        for i, (card, name) in enumerate(zip(cards, NAMES))
    ]


def launch(pw):
    if os.environ.get("ENGINE") == "webkit":
        return pw.webkit.launch()
    return pw.chromium.launch(
        executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium")
    )


def modules(before):
    def read(name):
        if before:
            return subprocess.check_output(
                ["git", "show", f"{BASE}:wall/home-v7/frontend/{name}"], cwd=ROOT
            )
        return (ROOT / "frontend" / name).read_bytes()

    return {
        "/" + name: read(name) for name in ("production-v7.js", "russell-wall-v7.js")
    }


def target(page):
    # Plain PNG calibration chart, deliberately no depiction of a vehicle.
    data = page.evaluate("""()=>{
      const c=document.createElement("canvas");c.width=800;c.height=360;
      const g=c.getContext("2d");g.fillStyle="#224037";g.fillRect(0,0,800,360);
      g.strokeStyle="#729988";g.lineWidth=2;
      for(let x=0;x<800;x+=40)for(let y=0;y<360;y+=40)g.strokeRect(x,y,40,40);
      g.strokeStyle="#b4e7c5";g.lineWidth=7;g.strokeRect(4,4,792,352);
      g.fillStyle="#224037";g.fillRect(120,100,560,160);
      g.fillStyle="white";g.textAlign="center";g.font="bold 52px system-ui";
      g.fillText("TEST IMAGE",400,172);g.font="42px system-ui";g.fillText("800 × 360",400,232);
      return c.toDataURL().split(",")[1];
    }""")
    return base64.b64decode(data)


class Fixture:
    def __init__(self, browser, before=False, origin=PUBLIC):
        self.origin = origin
        self.requests = []
        self.errors = []
        self.data = modules(before)
        self.responses = ["success"]
        self.pending = []
        self.page = p = browser.new_page(timezone_id="UTC", has_touch=True)
        p.set_default_timeout(6000)
        p.on("pageerror", lambda e: self.errors.append(str(e)))
        p.route("**/*", self.route)
        self.png = target(p)

    def route(self, route):
        url = urlsplit(route.request.url)
        if route.request.url == IMAGE:
            self.requests.append(route.request.all_headers())
            action = self.responses.pop(0) if self.responses else "unexpected"
            if action == "delay":
                self.pending.append(route)
                return
            if action == "unexpected":
                self.errors.append("extra image request")
            return self.respond(route, action)
        if f"{url.scheme}://{url.netloc}" == self.origin:
            if url.path in ROUTES:
                return route.fulfill(
                    content_type="text/html",
                    body='<!doctype html><meta charset=utf-8><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><body style="margin:0">',
                )
            if url.path in self.data:
                return route.fulfill(
                    content_type="text/javascript", body=self.data[url.path]
                )
        self.errors.append("unexpected request")
        route.abort()

    def respond(self, route, action):
        route.fulfill(
            status=404 if action == "missing" else 200,
            content_type="image/png",
            headers={
                "Cache-Control": "no-store",
                "Access-Control-Allow-Origin": "https://other.example"
                if action == "cors"
                else self.origin,
            },
            body=b"invalid" if action in ("invalid", "missing") else self.png,
        )

    def open(self):
        p = self.page
        p.goto(
            self.origin + ROUTES[1] + ("?kiosk&cache" if self.origin == LOCAL else "")
        )
        p.evaluate(PEER, views())
        p.evaluate("""()=>{
          for(const id of profile.members)peer.states[id]={state:'off',attributes:{}};
          state('outside','3',{unit_of_measurement:'°C'});
          state('charger','Standby');state('link','on'); update();
        }""")
        return p

    def check(self):
        assert not self.errors, self.errors
        for h in self.requests:
            assert not {"cookie", "referer", "authorization"}.intersection(h)
            assert h.get("origin") == self.origin, h
        assert not self.page.evaluate("calls")


BURST = """()=>{for(let i=0;i<20;i++){
  state('battery',String(60+i),{unit_of_measurement:'%'});update()
}}"""


def test(browser):
    print("Artwork", browser.version)
    for scenario in ("success", "delay", "missing", "cors", "invalid"):
        f = Fixture(browser)
        p = f.page
        p.context.add_cookies(
            [
                dict(
                    name="fixture",
                    value="test",
                    url=IMAGE,
                    sameSite="None",
                    secure=True,
                )
            ]
        )
        p.clock.install(time="2026-12-30T18:42:00Z")
        f.responses = [scenario]
        f.open()
        image = p.locator(".car img")
        if scenario == "delay":
            p.wait_for_function("()=>home.artwork?.attempts===1")
            p.evaluate(BURST)
            p.evaluate("peer.connection.connected=false; update()")
            assert not image.count() and len(f.pending) == 1
            f.respond(f.pending.pop(), "success")
            p.wait_for_function("()=>home.artwork.ready")
            assert not image.count()
            p.evaluate("peer.connection.connected=true; update()")
        elif scenario != "success":
            p.wait_for_function("()=>home.artwork.retryAt>0")
            p.evaluate(BURST)
            expect(p.locator(".car")).not_to_contain_text("Image unavailable")
            assert not p.locator(".art,img").count()
            expect(p.locator('[data-action="warm"]')).to_be_enabled()
            f.responses = ["missing" if scenario == "missing" else "success"]
            p.evaluate(
                "peer.connection.connected=false;update();peer.connection.connected=true;update()"
            )
            p.clock.fast_forward(25000)
            assert len(f.requests) == 1
            p.clock.fast_forward(6000)
            if scenario == "missing":
                p.wait_for_function(
                    "()=>home.artwork.attempts===2 && home.artwork.retryAt>0"
                )
                p.evaluate(BURST)
                p.evaluate("dispatchEvent(new Event('online'))")
                p.clock.fast_forward(301000)
                assert len(f.requests) == 2 and not image.count()
                f.responses = ["success"]
                p.evaluate("dispatchEvent(new Event('pageshow'))")
        expect(image).to_be_visible()
        assert image.evaluate("""e=>{
            window.original=e;
            return e.naturalWidth===800 && e.naturalHeight===360 &&
             e.crossOrigin==='anonymous' && e.referrerPolicy==='no-referrer' &&
             getComputedStyle(e).objectFit==='contain'
        }""")
        p.evaluate(BURST)
        p.evaluate("peer.connection.connected=false;update()")
        assert not image.count()
        p.evaluate("peer.connection.connected=true;update()")
        p.clock.fast_forward(61000)
        expect(p.locator(".readout")).to_contain_text("79%")
        assert image.evaluate("e=>e===original")
        assert len(f.requests) == {"missing": 3, "cors": 2, "invalid": 2}.get(
            scenario, 1
        )
        f.check()
        p.close()
        print(scenario, "passed", len(f.requests), "requests")


if __name__ == "__main__":
    with sync_playwright() as pw:
        test(launch(pw))
