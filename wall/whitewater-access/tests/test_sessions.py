"""Chromium fault tests. Real cards and compiled frames, synthetic HA peer."""

import base64
import os
import subprocess
import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from served import BASE, EXPERT, OVERVIEW, FROZEN, entities
from test_renderer import BRIDGE, REPO, view

ACCESS = Path(__file__).resolve().parents[1]


class Sessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.templates = [
            view.compile_view(*entities(REPO, rev)["off"], BRIDGE)
            for rev in (BASE, EXPERT, OVERVIEW)
        ]
        cls.png = base64.b64encode(
            subprocess.check_output(
                [
                    "git",
                    "-C",
                    REPO,
                    "show",
                    FROZEN + ":review/v0.6.0/sherpa-synthetic.png",
                ]
            )
        ).decode()
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(
            executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium")
        )
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        p = self.p = self.browser.new_page(service_workers="block")
        self.addCleanup(p.close)
        self.blocked = []

        def route(r):
            if r.request.url == "https://wall.test/":
                r.fulfill(content_type="text/html", body="<body></body>")
            else:
                self.blocked.append(r.request.resource_type)
                r.abort()

        p.route("**/*", route)
        p.goto("https://wall.test/")
        p.add_script_tag(
            path=ACCESS / "frontend/russell-wall-whitewater.js", type="module"
        )
        p.evaluate(
            """([views,png])=>{
          window.card=document.createElement('russell-wall-whitewater');
          window.ops=[]; window.http=[]; window.version=2;
          const connection=Object.assign(new EventTarget(),{connected:true});
          window.peer={connection,user:{id:'fixture'},async callWS({type,operation}){
            if(type==='russell_wall_calendar/view')return '<body>Calendar fixture</body>';
            ops.push(operation);
            if(operation==='view'){
              if(window.hold)return new Promise(resolve=>window.resume=()=>resolve(views[0]));
              if(window.fault)throw {code:'unavailable'};
              return views[version];
            }
            return {status:503};
          },async fetchWithAuth(path,options){
            const product=path.split('/').at(-1);
            http.push([product,options.cache,options.redirect]);
            if(window.denial)return {status:denial};
            const data={cycle_at:'2026-01-01T00:00:00Z',file_updated_at:'2026-01-01T01:00:00Z',
              image:'/v1/backcountry/sherpa/1767225600.png'};
            const body=product==='bulletin'?{status:'disabled'}:{
              as_of:data.cycle_at,cache_until:'2026-01-01T00:00:02Z',data};
            const graphic={mime:'image/png',data:window.bad?'AAAA':png};
            return {ok:true,status:200,json:async()=>product.endsWith('.png')?graphic:{status:200,body}};
          }};
          card.setConfig({});card.hass=peer;
        }""",
            [self.templates, self.png],
        )
        self.frame = p.frame_locator('iframe[title="Whitewater Mountain"]')

    def tearDown(self):
        self.assertEqual(self.blocked, [])

    def mount(self):
        self.p.evaluate("document.body.append(card)")
        self.p.wait_for_function("card.port && ops.includes('weather')")

    def test_logout_while_loading(self):
        self.p.evaluate("window.hold=true; document.body.append(card)")
        self.p.evaluate("card.hass={...peer,user:null}; resume()")
        self.assertTrue(self.p.evaluate("!card.frame && !card.port && ops.length===1"))

    def test_reconnect_and_rollback(self):
        p = self.p
        p.evaluate("window.hold=true; document.body.append(card)")
        p.evaluate("""peer.connection.connected=false;
          peer.connection.dispatchEvent(new Event('disconnected'));
          window.hold=false;peer.connection.connected=true;
          peer.connection.dispatchEvent(new Event('ready'))""")
        p.wait_for_function("card.port && ops.includes('weather')")
        p.evaluate("window.fresh=card.frame; window.first=card.nonce; resume()")
        self.assertTrue(p.evaluate("card.frame===fresh && card.nonce===first"))
        self.frame.locator('[data-tab="forecast"]').click()
        p.wait_for_function("card.preference('tab')==='forecast'")
        p.evaluate("""window.old=card.port; window.version=0; window.fault=true;
          dispatchEvent(new PageTransitionEvent('pagehide'));
          dispatchEvent(new PageTransitionEvent('pageshow'))""")
        expect(p.locator("iframe")).to_have_count(0)
        p.evaluate("window.fault=false")
        p.get_by_text("Retry", exact=True).click()
        expect(self.frame.locator('[data-tab="forecast"]')).to_have_attribute(
            "aria-current", "page"
        )
        p.wait_for_function("ops.filter(x=>x==='weather').length===2")
        p.evaluate("card.deliver(old,{op:'refresh',id:1})")
        self.assertTrue(
            p.evaluate("""card.nonce!==first && old!==card.port && !ops.includes('refresh')
          && ops.filter(x=>x==='view').length===4 && !card.frame.srcdoc.includes('id="report-tier"')""")
        )

    def test_handshake(self):
        p = self.p
        self.mount()
        self.assertTrue(
            p.evaluate("""()=>{
          const port=card.port;
          const msg={origin:'null',source:card.frame.contentWindow,ports:[new MessageChannel().port1],
                     data:{type:'mountain-connect',nonce:card.nonce}};
          card.onMessage(msg);
          if(card.port!==port)return false;
          card.port=null;
          for(const bad of [{origin:location.origin},{source:window},{ports:[]},
            {ports:[...msg.ports,...msg.ports]},{data:{...msg.data,nonce:'stale'}}]){
            card.onMessage({...msg,...bad}); if(card.port)return false;
          }
          card.port=port;return card.frame.contentDocument===null;
        }""")
        )

    def test_calendar_navigation(self):
        p = self.p
        self.mount()
        p.add_script_tag(
            path=ACCESS.parent / "calendar-access/frontend/russell-wall-calendar.js",
            type="module",
        )
        p.evaluate("""window.calendar=document.createElement('russell-wall-calendar');
          calendar.setConfig({});calendar.hass=peer;document.body.replaceChildren(calendar)""")
        expect(p.frame_locator("iframe").locator("body")).to_have_text(
            "Calendar fixture"
        )
        self.assertTrue(p.evaluate("!card.port && !card.frame"))
        p.evaluate("document.body.replaceChildren(card)")
        p.wait_for_function("card.port && !calendar.frame")

    def test_expired_or_forbidden(self):
        # This peer returns weather 503. Mountain 0.8 suppresses bulletin reads while unhealthy.
        self.p.evaluate("window.version=1")
        self.mount()
        for denial in (401, 403):
            self.p.evaluate("n=>window.denial=n", denial)
            self.frame.locator('[data-tab="avalanche"]').click()
            expect(self.p.get_by_text("Whitewater access denied")).to_be_visible()
            self.assertTrue(self.p.evaluate("!card.port && !card.frame"))
            if denial == 401:
                self.p.evaluate("window.denial=0")
                self.p.get_by_text("Retry", exact=True).click()
                self.frame.locator('[data-tab="overview"]').click()

    def test_sherpa_decode_retry_and_expiry(self):
        self.mount()
        expect(self.frame.locator('a[href$=".gif"]')).to_have_count(0)
        self.p.evaluate("window.bad=true")
        self.frame.locator('[data-tab="avalanche"]').click()
        self.frame.locator("#sherpa-open").click()
        expect(self.frame.locator("#sherpa-status")).to_contain_text("Retrying")
        self.frame.locator("#sherpa-detail [data-close-detail]").click()
        self.p.evaluate("window.bad=false")
        self.frame.locator("#sherpa-open").click()
        canvas = self.frame.locator("#sherpa-image")
        expect(canvas).to_be_visible()
        expect(self.frame.locator("#sherpa-status")).to_contain_text("Expired")
        self.assertTrue(canvas.evaluate("e=>e.hidden && !e.width && !e.height"))
        self.assertTrue(
            self.p.evaluate("""http.every(([,c,r])=>c==='no-store' && r==='error')
          && http.filter(([key])=>key==='1767225600.png').length===2
          && ops.every(op=>['view','weather','refresh_status','image'].includes(op))""")
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
