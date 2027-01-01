"""Real pinned templates and card with a simulated HA peer. No network passthrough."""

import os
import subprocess
import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from served import BASE, FROZEN, PATCH, OVERVIEW, EXPERT, entities
from test_renderer import BRIDGE, COMPONENT, REPO, view

KEYS = ("lodge", "summit", "raven", "glory", "weatherstick")
ROOT = "https://webcams.skiwhitewater.com/webcams/"
GIF = [ROOT + "time-lapse/" + key + ".gif" for key in KEYS]
STILLS = [ROOT + key + "/current.jpg" for key in KEYS]
PEER = """([on,off])=>{
  window.card=document.createElement('russell-wall-whitewater');
  window.calls=0;
  window.peer={
    user:{id:'synthetic'},connection:Object.assign(new EventTarget(),{connected:true}),
    async callWS({operation}){
      if(operation!=='view')return {status:503};
      calls++;
      if(window.denied)throw {code:'unauthorized'};
      if(window.busy)throw {code:'busy'};
      if(window.hold)return new Promise(resolve=>window.release=()=>resolve(on));
      return window.disabled?off:on;
    },
    async fetchWithAuth(){return {status:503,ok:false}}
  };
  card.setConfig({});card.hass=peer;document.body.append(card);
}"""
REQUEST = "{op:'time-lapse',key:'lodge',enlarged:false}"


class Navigation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.views = {
            (rev, flag): view.compile_view(*pair, BRIDGE)
            for rev in (BASE, FROZEN, PATCH, OVERVIEW, EXPERT)
            for flag, pair in entities(REPO, rev).items()
        }
        cls.photo = subprocess.check_output([
            "git", "-C", REPO, "show", PATCH + ":review/v0.4.0/road-fixture.jpg"
        ])
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.chrome = cls.pw.chromium.launch(
            executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium")
        )
        cls.addClassCleanup(cls.chrome.close)

    def mount(self, rev=EXPERT, flag="on", width=390, browser=None):
        ctx = (browser or self.chrome).new_context(
            viewport={"width": width, "height": 844 if width < 500 else 900},
            has_touch=True, service_workers="block",
        )
        self.addCleanup(ctx.close)
        self.visits = []
        blocked = []
        self.addCleanup(self.assertEqual, blocked, [])

        def route(r):
            req = r.request
            if req.url == "https://wall.test/":
                r.fulfill(content_type="text/html", body="""<!doctype html><meta charset="utf-8">
                  <style>body{margin:0;padding:50px 0 0;background:#15334a}
                  header{position:absolute;top:14px;left:18px;color:white;font:16px system-ui}
                  </style><body><header>Whitewater · Synthetic household</header></body>""")
            elif req.url in STILLS:
                r.fulfill(body=self.photo, content_type="image/jpeg",
                          headers={"Access-Control-Allow-Origin": "*"})
            elif req.url in GIF and req.resource_type == "document":
                self.visits.append((req.url, req.headers))
                r.fulfill(content_type="text/html", body="<body>Intercepted fixture</body>")
            else:
                blocked.append(req.url)
                r.abort()

        ctx.route("**/*", route)
        p = self.p = ctx.new_page()
        p.set_default_timeout(6000)
        p.goto("https://wall.test/")
        p.add_script_tag(path=COMPONENT.parents[1] / "frontend/russell-wall-whitewater.js",
                         type="module")
        p.wait_for_function("!!customElements.get('russell-wall-whitewater')")
        p.evaluate(PEER, [self.views[rev, flag], self.views[rev, "off"]])
        p.wait_for_function("!!card.port")
        self.frame = p.frame_locator("iframe")
        expect(p.locator("iframe")).to_have_attribute("sandbox", "allow-scripts")
        self.open = p.locator("#open-lapse")
        self.fallback = self.frame.locator("#external-link-dialog")
        return p

    def shot(self, name):
        if directory := os.getenv("WW_EVIDENCE"):
            self.p.screenshot(path=Path(directory) / (name + ".png"))

    def gallery(self):
        self.frame.locator('[data-tab="webcams"]').click()
        return self.frame.locator('#gallery-history a[href$=".gif"]')

    def confirmed(self, index):
        p = self.p
        expect(self.open).to_be_visible()
        self.open.evaluate("b=>b.click()")  # synthetic confirmation has no authority
        self.assertEqual(len(p.context.pages), 1)
        self.assertEqual(self.visits, [])
        with p.context.expect_page(timeout=6000) as new:
            self.open.tap()
        child = new.value
        expect(child.locator("body")).to_have_text("Intercepted fixture")
        self.assertTrue(child.evaluate("!opener && !document.referrer"))
        self.assertEqual(len(self.visits), 1)
        url, headers = self.visits[0]
        self.assertEqual(url, GIF[index])
        for field in ("referer", "authorization", "cookie", "origin"):
            self.assertNotIn(field, headers)
        child.close()
        p.bring_to_front()
        self.assertEqual(p.url, "https://wall.test/")

    def test_mobile_webkit(self):
        browser = self.pw.webkit.launch()
        self.addCleanup(browser.close)
        p = self.mount(OVERVIEW, browser=browser)
        link = self.gallery()
        self.frame.locator('[data-gallery-cam="4"]').tap()
        link.tap()
        expect(self.open).to_be_visible()
        self.shot("webkit-mobile")
        self.confirmed(4)
        expect(link).to_have_attribute("href", GIF[4])
        self.assertEqual(len(p.context.pages), 1)

    def test_compact_selector_confirmation(self):
        p = self.mount(OVERVIEW)
        f = self.frame
        f.locator("#camera-select").select_option("1")
        f.locator('#camlink a[href$=".gif"]').tap()
        expect(self.open).to_be_visible()
        self.confirmed(1)
        p.evaluate("card.onHide();card.onShow()")
        expect(f.locator("#camera-select")).to_have_value("1")

    def test_overview_and_return(self):
        p = self.mount(FROZEN, width=1366)
        f = self.frame
        f.locator('[data-cam="1"]').click()
        f.locator('#camlink a[href$=".gif"]').click()
        expect(self.open).to_be_visible()
        self.shot("desktop")
        self.confirmed(1)
        p.evaluate("card.onHide();card.onShow()")
        expect(f.locator('#camlink a[href$=".gif"]')).to_have_attribute("href", GIF[1])

    def test_enlarged_resume(self):
        p = self.mount()
        self.gallery()
        f = self.frame
        f.locator("#gallery-frame [data-enlarge]").tap()
        f.locator('[data-dialog-cam="2"]').tap()
        f.locator('#dialog-camera-links a[href$=".gif"]').tap()
        expect(p.locator("#lapse-title")).to_have_text("Raven time-lapse")
        self.shot("mobile")
        self.confirmed(2)
        p.evaluate("card.onHide();card.onShow()")
        expect(f.locator("#camera-dialog")).to_be_visible()
        expect(f.locator('#dialog-camera-links a[href$=".gif"]')).to_have_attribute("href", GIF[2])
        expect(self.open).to_have_count(0)
        self.assertEqual(len(self.visits), 1)

    def test_cancel_repeat_and_copy(self):
        p = self.mount(width=320)
        link = self.gallery()
        link.tap()
        expect(self.open).to_be_visible()
        self.assertTrue(p.locator("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth"))
        p.evaluate(f"for(let i=0;i<10;i++)card.deliver(card.port,{REQUEST})")
        self.assertEqual(p.evaluate("calls"), 2)
        p.keyboard.press("Escape")
        expect(self.fallback).to_be_hidden()
        expect(link).to_be_focused()
        p.wait_for_function("performance.now() > card.nextCheck")
        link.tap()
        p.locator("#copy-lapse").tap()
        expect(self.fallback).to_be_visible()
        expect(self.frame.locator("#external-link-address")).to_have_value(GIF[0])
        self.shot("copy")
        self.assertEqual(self.visits, [])

    def test_restricted_browser_and_busy(self):
        p = self.mount()
        link = self.gallery()
        p.evaluate("HTMLAnchorElement.prototype.click=function(){}")
        link.click()
        self.open.click()
        expect(self.fallback).to_be_visible()
        self.frame.locator("#external-link-close").click()
        p.wait_for_function("performance.now() > card.nextCheck")
        p.evaluate("window.busy=true")
        link.click()
        p.wait_for_function("calls===3 && !card.checking")
        expect(self.fallback).to_be_visible()
        expect(self.open).to_have_count(0)
        self.assertEqual(self.visits, [])

    def test_exact_gallery_targets(self):
        p = self.mount()
        link = self.gallery()
        for index in range(len(KEYS)):
            self.frame.locator(f'[data-gallery-cam="{index}"]').click()
            expect(link).to_have_attribute("href", GIF[index])
            link.click()
            self.confirmed(index)
            self.visits.clear()
            self.frame.locator("#external-link-close").click()
            p.wait_for_function("performance.now() > card.nextCheck")

    def test_changed_selection_and_cancellation(self):
        p = self.mount()
        link = self.gallery()
        link.evaluate("(a,url)=>a.setAttribute('href',url)", GIF[3])
        link.click()
        expect(self.fallback).to_be_visible()
        self.frame.locator("#external-link-close").click()
        self.assertEqual(p.evaluate("calls"), 1)
        link.evaluate("(a,url)=>a.setAttribute('href',url)", GIF[0])
        link.click()
        p.locator("#cancel-lapse").click()
        expect(self.fallback).to_be_hidden()
        expect(link).to_be_focused()
        self.assertEqual(self.visits, [])

    def test_invalid_and_other_links(self):
        p = self.mount()
        p.evaluate("""()=>{
          const valid=""" + REQUEST + """;
          for(const key of ['drivebc','__proto__','LOdge','lodge?x','%6codge','../lodge',
              'https://example.test','javascript:alert(1)','sherpa','lodge.gif',0,{},null])
            card.deliver(card.port,{...valid,key});
          card.deliver(card.port,{...valid,url:'https://example.test'});
          card.deliver(card.port,{...valid,enlarged:1});
          card.deliver(null,valid);
          card.deliver(new MessageChannel().port1,valid);
          postMessage(valid,'*');
        }""")
        self.gallery()
        self.frame.locator('#gallery-history a[href$=".jpg"]').click()
        expect(self.fallback).to_be_visible()
        expect(self.open).to_have_count(0)
        self.assertEqual(p.evaluate("calls"), 1)
        self.assertEqual(self.visits, [])

    def test_disabled_or_legacy(self):
        for rev, flag in ((BASE, "on"), (OVERVIEW, "off"), (PATCH, "off"), (EXPERT, "off"), (FROZEN, "off"), (BASE, "off")):
            p = self.mount(rev, flag)
            p.evaluate(f"card.deliver(card.port,{REQUEST})")
            self.assertEqual(p.evaluate("calls"), 1)
            expect(self.open).to_have_count(0)

    def test_revocation_and_opt_out(self):
        p = self.mount()
        p.evaluate("window.disabled=true")
        self.gallery().click()
        p.wait_for_function("calls===3 && card.port && !card.lapseTemplate")
        expect(self.open).to_have_count(0)
        p = self.mount()
        p.evaluate("window.denied=true")
        self.gallery().click()
        expect(p.get_by_text("Whitewater access denied")).to_be_visible()
        self.assertTrue(p.evaluate("!card.frame && !card.port && !card.offer"))

    def test_late_reply_retired_port_and_disconnect(self):
        p = self.mount()
        p.evaluate("window.hold=true;window.old=card.port")
        link = self.gallery()
        link.click()
        p.wait_for_function("!!window.release")
        p.evaluate("card.onHide();window.hold=false;card.onShow();release()")
        p.wait_for_function("!!card.port && card.port!==old")
        p.evaluate(f"card.deliver(old,{REQUEST})")
        expect(self.open).to_have_count(0)
        p.wait_for_function("performance.now() > card.nextCheck")
        link.click()
        expect(self.open).to_be_visible()
        p.evaluate("peer.connection.dispatchEvent(new Event('disconnected'))")
        expect(self.open).to_have_count(0)
        self.assertEqual(self.visits, [])
