"""Run synthetic transformed Lovelace cards through the actual registered entry."""

import os
import sys
from playwright.sync_api import sync_playwright, expect
from browser import ROOT, CHECK, SIZES
import migrate as m
from test_migration import bindings, dashboard

PEER = """async (views)=>{
 const settings={mode:"dark",lightStart:"07:00",darkStart:"19:00"};
 const subscribers=new Set();
 window.__russellWallThemeSettingsV1={
 get:()=>({...settings,effectiveTheme:settings.mode==="light"?"light":"dark"}),
 subscribe:fn=>{subscribers.add(fn);return ()=>subscribers.delete(fn)},
 set:p=>{Object.assign(settings,p);subscribers.forEach(fn=>fn())},
 reset(){this.set({mode:"auto",lightStart:"07:00",darkStart:"19:00"})}
 };
 window.calls=[];window.details=[];
 document.addEventListener("hass-more-info",e=>details.push(e.detail.entityId));
 await import("/production-v7.js");
 window.wall=document.createElement('russell-wall-v7');
 document.body.append(wall);
 window.currentView=views[1].cards[0];
 window.profile=currentView.card.bindings;
 window.ids=profile.ids;
 window.peer={
 user:{id:"fixture"}, connection:Object.assign(new EventTarget(),{connected:true}),
 config:{unit_system:{temperature:"°C"}}, services:{
 light:{toggle:{},turn_on:{},turn_off:{}},switch:{toggle:{}},
 climate:{set_temperature:{}},script:{turn_on:{},fixture_18:{}}},
 states:{},callService(...args){calls.push(args)}
 };
 window.update=()=>{wall.hass=peer};
 window.state=(k,state,attributes={})=>{
  peer.states[ids[k]]={state,attributes,last_updated:"2020-01-01T00:00:00Z",last_reported:new Date().toISOString()};
 };
 for(const key of ["tree","fan","patio","spark","warm","frost","christmas","departure","link"])state(key,"off");
 state("desk","on",{brightness:191});
 state("radon","on");
 state("weather","cloudy",{temperature:2,temperature_unit:"°C"});
 state("climate","heat",{min_temp:15,max_temp:25,target_temp_step:.5,temperature:17.5,
 current_temperature:21,hvac_action:"idle",hvac_modes:["off","heat"],supported_features:1});
 for(const [key,v,u] of [["indoor","20","°C"],["battery","75","%"],["range","280","km"],["power","0","W"]])
 state(key,v,{unit_of_measurement:u});
 state("charger","rest");
 window.loadCardHelpers=async()=>({createCardElement(config){
 const card=document.createElement(config.type.slice(7));card.setConfig(config);return card;
 }});
 update();await wall.setConfig(currentView);
 window.home=wall.child;
 window.attempt=(id,target,h=peer)=>{
 try{home.adapter.intent(id,target,h);return false}catch{return true}
 };
}"""


def run(pw):
    engine = os.getenv("ENGINE", "chromium")
    browser = (
        pw.webkit.launch()
        if engine == "webkit"
        else pw.chromium.launch(
            executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium")
        )
    )
    print("Integration", engine, browser.version)
    p = browser.new_page(timezone_id="UTC", has_touch=True)
    p.set_default_timeout(4500)
    p.clock.set_fixed_time("2026-12-30T18:42:00Z")
    errors = []
    p.on("pageerror", lambda err: errors.append(str(err)))
    local = "http://127.0.0.1:8123"
    public = "https://wall.example"

    def route(r):
        url = r.request.url.split("?")[0]
        for origin in [public, local]:
            if url in [
                origin + "/wall-integration-test/route_1",
                origin + "/wall-integration-test/route_4",
            ]:
                return r.fulfill(
                    content_type="text/html",
                    body='<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><body style="margin:0">',
                )
            for name in [m.MAIN, m.ENTRY]:
                if url == origin + "/" + name:
                    return r.fulfill(path=ROOT / "frontend" / name)
        errors.append("unexpected request")
        r.abort()

    p.route("**/*", route)
    p.goto(public + "/wall-integration-test/route_1")
    views = m.transform(dashboard(), bindings())["views"]
    p.evaluate(PEER, views)
    p.locator(".car").wait_for()

    def btn(k):
        return p.locator(f'[data-action="{k}"]:visible').last

    def tap(k):
        btn(k).tap()

    def run_js(code):
        p.evaluate("()=>{" + code + ";update()}")

    def size(w, h):
        p.set_viewport_size({"width": w, "height": h})
        p.wait_for_function(
            "h=>wall.style.getPropertyValue('--available')===h+'px'", arg=h
        )

    for theme in ("dark", "light"):
        run_js(f"__russellWallThemeSettingsV1.set({{mode:'{theme}'}})")
        for w, h in SIZES:
            size(w, h)
            assert not p.locator(".sauna").count()
            problems = p.evaluate(CHECK)
            assert not problems, (w, problems)
            if "--capture" in sys.argv and w in (430, 1920):
                p.screenshot(path=ROOT / "evidence" / f"bound-{w}-{theme}.png")
    size(430, 932)
    run_js("delete peer.states[ids.battery].last_reported")
    expect(btn("warm")).to_be_disabled()
    assert not p.evaluate(CHECK)
    if "--capture-qualification" in sys.argv:
        p.screenshot(path=ROOT / "evidence" / "report-unknown.png")
    run_js("state('battery','75',{unit_of_measurement:'%'})")
    assert not p.evaluate("calls")
    expect(p.locator(".heading")).to_contain_text("20°C")
    tap("info-desk")
    tap("climate")
    assert p.evaluate("details") == ["light.fixture_5", "climate.fixture_9"]
    tap("info-string")
    assert not p.evaluate("calls")
    tap("member-0")
    tap("christmas")
    tap("close")
    tap("toggle-desk")
    tap("toggle-fan")
    tap("plus")
    assert p.evaluate("calls.splice(0)") == [
        ["light", "turn_on", {"entity_id": "light.fixture_4"}],
        ["script", "turn_on", {"entity_id": "script.fixture_21"}],
        ["light", "toggle", {"entity_id": "light.fixture_5"}],
        ["switch", "toggle", {"entity_id": "switch.fixture_7"}],
        [
            "climate",
            "set_temperature",
            {"entity_id": "climate.fixture_9", "temperature": 18},
        ],
    ]
    assert p.evaluate(
        "attempt('toggle-string') && attempt('member-0') && attempt('departure') && attempt('confirm') && attempt('plus',22) && attempt('unknown')"
    )
    tap("departure")
    assert not p.evaluate("calls")
    tap("confirm")
    tap("warm")
    p.once("dialog", lambda d: d.dismiss())
    tap("frost")
    assert p.evaluate("calls.splice(0)") == [
        ["script", "turn_on", {"entity_id": "script.fixture_20"}],
        ["script", "fixture_18", {}],
    ]
    p.once("dialog", lambda d: d.accept())
    tap("frost")
    assert p.evaluate("calls.splice(0)") == [
        ["script", "turn_on", {"entity_id": "script.fixture_19"}]
    ]
    run_js(
        "peer.states[ids.climate].attributes.temperature=25; state('fan','unknown');delete peer.states[ids.desk]"
    )
    assert p.evaluate(
        "attempt('plus',25.5)&&attempt('toggle-desk')&&attempt('toggle-fan')"
    )
    expect(btn("plus")).to_be_disabled()
    run_js(
        "delete peer.states[ids.range].last_reported;delete peer.states[ids.link].last_reported"
    )
    assert p.evaluate("home.adapter.read(peer).vehicle.warm")
    run_js("delete peer.states[ids.battery].last_reported")
    assert p.evaluate("attempt('warm')")
    expect(p.locator(".car")).to_contain_text("Report time unknown")
    run_js("peer.states[ids.battery].last_reported='2020-01-01T00:00:00Z'")
    assert p.evaluate("attempt('warm')")
    expect(p.locator(".car")).to_contain_text("Stale")
    run_js("state('battery','75',{unit_of_measurement:'%'});state('charger','active')")
    expect(p.locator(".car")).to_contain_text("Conflicting")
    assert p.evaluate("attempt('warm')")
    run_js("state('link','on');state('power','7200',{unit_of_measurement:'W'})")
    expect(p.locator(".car")).to_contain_text("7.2 kW")
    run_js("state('range','unavailable')")
    assert p.evaluate("attempt('frost')")
    tap("departure")
    run_js(
        "window.previous=peer;window.peer={...peer,user:{id:'other',is_read_only:true}}"
    )
    expect(p.locator("dialog")).not_to_be_visible()
    assert p.evaluate("attempt('confirm',null,previous)&&attempt('toggle-tree')")
    expect(btn("toggle-tree")).to_be_disabled()
    assert p.evaluate(
        "home.adapter.read(peer).vehicle.battery===75 && home.adapter.read(peer).devices.tree.on===false"
    )
    run_js("window.peer=previous; delete peer.services.light.toggle")
    expect(btn("toggle-tree")).to_be_disabled()
    assert p.evaluate("attempt('toggle-tree')")
    run_js("peer.services.light.toggle={}")
    tap("departure")
    run_js(
        "peer.connection.connected=false;peer.connection.dispatchEvent(new Event('disconnected'))"
    )
    assert p.evaluate("attempt('confirm')")
    expect(btn("departure")).to_be_disabled()
    run_js(
        "peer.connection.connected=true;peer.connection.dispatchEvent(new Event('ready'));dispatchEvent(new Event('pageshow'))"
    )
    tap("display")
    tap("dark")
    p.locator("[name=light]").select_option("21:15")
    p.locator("[name=dark]").select_option("06:00")
    tap("save")
    tap("light")
    assert p.evaluate("home.adapter.preferences()") == {
        "mode": "light",
        "light": "21:15",
        "dark": "06:00",
    }
    tap("reset")
    assert p.evaluate("home.adapter.preferences()") == {
        "mode": "auto",
        "light": "07:00",
        "dark": "19:00",
    }
    tap("close")
    assert p.evaluate("""async()=>{for(const bad of ['07:00','07:12']){
 try{await home.adapter.save({mode:'auto',light:'07:00',dark:bad});return false}catch{}}
 return true}""")
    assert p.evaluate("""()=>{for(const modify of [b=>b.actions.desk='anything',b=>b.ids.desk=b.ids.tree,b=>b.members=[ids.radon]]){
 const b=structuredClone(profile);modify(b);
 try{document.createElement('russell-home-layout-v7-card').setConfig({bindings:b});return false}catch{}}
 return true}""")
    assert not p.evaluate("calls")
    assert not errors, errors
    print(
        "production entry and adapter with synthetic permissions, bindings, measurements and intents passed"
    )
    # Only the resulting bindings reach the browser, never the v6 text.
    from test_installed import migrated, IMAGE

    images = []

    def intercept_image(route):
        images.append(route.request.headers)
        # Synthetic empty response. Never fetch or substitute vehicle art.
        route.fulfill(status=404, body="", headers={"Access-Control-Allow-Origin": "*"})

    p.route(IMAGE, intercept_image)
    p.goto(public + "/wall-integration-test/route_1")
    p.evaluate(PEER, m.transform(dashboard(), migrated())["views"])
    run_js("""
    window.patches=[];
    const settings={mode:'auto',lightStart:420,darkStart:1140};
    window.__russellWallThemeSettingsV1={
      get(){return {...settings,effectiveTheme:'dark'}},
      subscribe(fn){fn(this.get());return ()=>{}},
      set(patch){patches.push(patch);if(window.rejectTheme)return false; Object.assign(settings,patch);return true},
      reset(){return this.set({mode:'auto',lightStart:420,darkStart:1140})}
    };
    for(const id of profile.members)peer.states[id]={state:'off',attributes:{}};
    state('outside','3',{unit_of_measurement:'°C'});
    state('charger','Standby');state('link','on');
    for(const v of Object.values(peer.states))delete v.last_reported;
    dispatchEvent(new Event("pageshow"))
    """)
    p.wait_for_function("()=>home.artwork?.retryAt>0")
    expect(p.locator(".car")).not_to_contain_text("Image unavailable")
    expect(p.locator(".car img, .art")).to_have_count(0)
    assert images and all("referer" not in h and "cookie" not in h for h in images)
    assert p.evaluate(
        "home.adapter.read(peer).outside===3 && home.adapter.read(peer).vehicle.warm"
    )
    expect(p.locator(".car")).to_contain_text("Connected · Idle")
    for width, height in SIZES:
        size(width, height)
        assert not p.evaluate(CHECK), (width, p.evaluate(CHECK))
    size(430, 932)
    assert not p.evaluate("calls")
    tap("info-tree")
    tap("info-spark")
    run_js("delete peer.states[ids.climate].attributes.target_temp_step")
    expect(btn("plus")).to_be_disabled()
    assert p.evaluate("attempt('plus',18)")
    tap("climate")
    assert p.evaluate("details.splice(0)") == [
        "light.fixture_4",
        "light.fixture_5",
        "climate.fixture_9",
    ]
    run_js(
        "peer.states[ids.climate].attributes.target_temp_step=.5; peer.config.unit_system.temperature='°F'"
    )
    expect(btn("minus")).to_be_disabled()
    run_js("peer.config.unit_system.temperature='°C'")
    tap("plus")
    tap("toggle-fan")
    tap("toggle-tree")
    run_js("state('spark','on',{brightness:128})")
    tap("toggle-spark")
    assert p.evaluate("calls.splice(0)") == [
        [
            "climate",
            "set_temperature",
            dict(entity_id="climate.fixture_9", temperature=18),
        ],
        ["switch", "toggle", dict(entity_id="switch.fixture_3")],
        ["light", "turn_on", dict(entity_id="light.fixture_4")],
        ["light", "turn_off", dict(entity_id="light.fixture_5")],
    ]
    run_js("peer.states[profile.members[0]].state='on'")
    expect(btn("info-string")).to_contain_text("Partial")
    tap("info-string")
    assert not p.evaluate("calls")
    tap("member-1")
    tap("christmas")
    tap("close")
    assert p.evaluate("calls.splice(0)") == [
        ["switch", "toggle", dict(entity_id="switch.fixture_7")],
        ["script", "turn_on", dict(entity_id="script.fixture_18")],
    ]
    run_js("peer.states[profile.members[1]].state='on'")
    expect(btn("info-string")).to_contain_text("On")
    for key, n in [("warm", 20), ("frost", 19), ("departure", 21)]:
        confirm = "confirm" if n == 21 else "confirm-vehicle"
        assert p.evaluate("attempt('confirm-vehicle') && attempt('confirm')")
        tap(key)
        if key == "frost" and "--capture-profile" in sys.argv:
            p.screenshot(path=ROOT / "evidence" / "frost-confirmation.png")
        tap("close")
        assert not p.evaluate("calls")
        tap(key)
        tap(confirm)
        assert p.evaluate("calls.splice(0)") == [
            ["script", "turn_on", dict(entity_id=f"script.fixture_{n}")]
        ]
        assert p.evaluate("attempt('confirm-vehicle') && attempt('confirm')")
    tap("warm")
    run_js("state('battery','unavailable')")
    expect(p.locator("dialog")).not_to_be_visible()
    expect(btn("warm")).to_be_disabled()
    run_js(
        "state('battery','75',{unit_of_measurement:'%'});state('power','37',{unit_of_measurement:'W'})"
    )
    expect(p.locator(".car")).to_contain_text("Connected · Idle")
    run_js("state('power','7200',{unit_of_measurement:'W'})")
    expect(p.locator(".car")).to_contain_text("Conflicting data")
    expect(btn("warm")).to_be_disabled()
    run_js("state('charger','Charging')")
    expect(p.locator(".car")).to_contain_text("7.2 kW")
    expect(btn("frost")).to_be_enabled()
    for command in [
        "state('link','off')",
        "state('link','on');state('charger','Fault')",
        "state('charger','unavailable')",
        "state('charger','Charging');peer.states[ids.battery].attributes.stale=true",
    ]:
        run_js(command)
        expect(btn("frost")).to_be_disabled()
    assert not p.evaluate("calls")
    tap("display")
    tap("light")
    p.locator("[name=light]").select_option("21:15")
    p.locator("[name=dark]").select_option("06:00")
    tap("save")
    assert p.evaluate("patches.splice(0)") == [
        dict(mode="light"),
        dict(lightStart=1275, darkStart=360),
    ]
    tap("reset")
    assert p.evaluate("home.adapter.preferences()") == dict(
        mode="auto", light="07:00", dark="19:00"
    )
    run_js("window.rejectTheme=true")
    for k in ("reset", "auto", "light"):
        tap(k)
        expect(p.locator("dialog")).to_contain_text("Unavailable")
        tap("close")
        tap("display")
    tap("close")
    assert p.evaluate("""()=>{for(const modify of [b=>b.art='http://images.example/x.png',b=>b.art='https://127.0.0.1/x.png',b=>b.art='https://images.example/x.png?token=x',b=>b.confirm=['departure'],b=>b.members[1]=b.ids.radon]){
      const b=structuredClone(profile);modify(b);
      try{document.createElement('russell-home-layout-v7-card').setConfig({bindings:b});return false}catch{}}
      return true}""")
    assert not p.evaluate("calls")
    assert not errors, errors
    assert len(images) == 1, "artwork retried during data updates"
    print(
        "WD-08B.4A profile, guarded actions, telemetry, thermostat fallback, minute patches and private image policy passed"
    )
    # Intercept the exact native loopback origin in Playwright. No live endpoint.
    p.goto(local + "/wall-integration-test/route_4?kiosk&cache")
    p.add_script_tag(
        path=m.ROOT.parent / "whitewater-access/frontend/russell-wall-whitewater.js",
        type="module",
    )
    p.evaluate(
        """async shell=>{
 await import('/production-v7.js');
 await customElements.whenDefined('russell-wall-whitewater');
 window.wall=document.createElement("russell-wall-v7");
 window.nativeConfig=null;
 window.loadCardHelpers=async()=>({createCardElement(config){
 if(config.type==='iframe'){
 window.nativeConfig=structuredClone(config);
 const card=document.createElement('hui-iframe-card');
 card.innerHTML='<iframe style="display:block;height:100%;width:100%;border:0"></iframe>';
 return card;
 }
 const child=document.createElement("russell-wall-whitewater");child.setConfig(config);return child;
 }});
 wall.hass={user:{id:'synthetic'}};
 document.body.append(wall);await wall.setConfig(shell);
 }""",
        views[4]["cards"][0],
    )
    p.locator("iframe").wait_for()
    assert p.evaluate("nativeConfig") == {
        **dashboard()["views"][4]["cards"][0]["cards"][0]["kiosk_card"],
        "url": "https://kiosk.example/#dock-clearance=0",
    }
    for w, h in SIZES:
        size(w, h)
        assert p.locator("main").evaluate("""main=>{
  const native=main.firstElementChild.firstElementChild;
  const frame=native.firstElementChild.getBoundingClientRect();
  return native.layout==='panel'&&!main.scrollTop&&main.scrollHeight<=main.clientHeight+1&&
    Math.abs(frame.bottom-main.getBoundingClientRect().bottom)<=1&&frame.bottom<=main.nextElementSibling.getBoundingClientRect().top;
  }""")
    for suffix, expected in [
        ("#dock-clearance=96", "#dock-clearance=0"),
        ("#other", "#other"),
    ]:
        assert p.evaluate(
            """async ([shell, suffix])=>{
          const saved=shell.card.kiosk_card;
          saved.url += suffix;
          const value=saved.url;
          await wall.setConfig(shell);
          return [saved.url===value, nativeConfig.url];
        }""",
            [views[4]["cards"][0], suffix],
        ) == [True, "https://kiosk.example/" + expected]
    assert not errors, errors
    print(
        "native Whitewater loader, preserved kiosk_card and panel iframe double passed"
    )
    browser.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        run(pw)
