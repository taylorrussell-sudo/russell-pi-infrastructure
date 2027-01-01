"""Synthetic browser qualification. All requests are fulfilled locally or blocked."""

import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent
FILES = {
    "/": ROOT / "index.html",
    "/preview.js": ROOT / "preview.js",
    "/frontend/russell-wall-v7.js": ROOT / "frontend/russell-wall-v7.js",
}
SIZES = [
    (1920, 1080),
    (1366, 768),
    (1024, 768),
    (430, 932),
    (390, 844),
    (375, 812),
    (320, 640),
    (844, 390),
]
CHECK = """() => {
 const wall=document.querySelector("russell-wall-v7").shadowRoot;
 const main=wall.querySelector("main"), dock=wall.querySelector("nav");
 const home=main.firstElementChild.shadowRoot;
 const errors=[];
 const rect=e=>e.getBoundingClientRect();
 const check=(ok,name)=>{if(!ok)errors.push(name)};
 check(document.documentElement.scrollWidth<=innerWidth && main.scrollWidth<=main.clientWidth,"horizontal");
 check(document.documentElement.scrollHeight<=innerHeight,"outer scroll");
 check(rect(main).bottom<=rect(dock).top && rect(dock).bottom<=innerHeight,"overlap");
 if(innerWidth>=1024 || innerWidth===430 && document.documentElement.style.fontSize===""){
 check(main.scrollHeight<=main.clientHeight+1,"fit "+main.scrollHeight+"/"+main.clientHeight);
 }
 for(const e of [...wall.querySelectorAll("a"),...home.querySelectorAll("button,select,.tile,section,.row,.actions,.set,.toggle span")]){
 const {width,height,left,right}=rect(e);
 if(!width)continue;
 const name=e.dataset.action||e.className||e.textContent;
 if(e.matches("button,a,select"))check(width>=43.99&&height>=43.99,"target "+name+" "+width+"x"+height);
 check(left>=0&&right<=innerWidth+.5&&e.scrollWidth<=e.clientWidth+1&&e.scrollHeight<=e.clientHeight+1,"clip "+name+" "+e.textContent+" "+[e.scrollHeight,e.clientHeight,e.scrollWidth,e.clientWidth]);
 }
 return errors;
}"""


def exercise(pw):
    engine = os.getenv("ENGINE", "chromium")
    browser = (
        pw.webkit.launch()
        if engine == "webkit"
        else pw.chromium.launch(
            executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium")
        )
    )
    print(engine, browser.version)
    p = browser.new_page(timezone_id="UTC", has_touch=True)
    p.set_default_timeout(3500)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))

    def local(route):
        url = urlsplit(route.request.url)
        if url.netloc == "wall.example" and url.path in FILES:
            route.fulfill(path=FILES[url.path])
        else:
            errors.append(url.path)
            route.abort()

    p.route("**/*", local)
    p.clock.set_fixed_time("2026-12-30T18:42:00Z")

    def size(w, h):
        p.set_viewport_size({"width": w, "height": h})
        p.wait_for_function(
            "h=>document.querySelector('russell-wall-v7').style.getPropertyValue('--available')===h+'px'",
            arg=h,
        )
        p.evaluate(
            "()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))"
        )

    def open_home(query):
        p.goto("https://wall.example/?" + query)
        p.locator(".car").wait_for()

    def check():
        problems = p.evaluate(CHECK)
        if problems:
            print(
                p.evaluate(
                    "()=>[innerHeight,innerWidth,visualViewport.height,document.querySelector('russell-wall-v7').style.cssText]"
                )
            )
        assert not problems, (p.viewport_size, problems)
        assert not errors, errors

    def shot(name):
        check()
        if "--capture" in sys.argv:
            p.screenshot(path=ROOT / "evidence" / (name + ".png"))

    def button(name):
        return p.locator(f'[data-action="{name}"]:visible').last

    def change(code):
        p.evaluate(
            "()=>{"
            + code
            + ";document.querySelector('russell-wall-v7').child.refresh()}"
        )

    for theme in ("dark", "light"):
        open_home(
            "theme="
            + theme
            + "&sauna="
            + ("heating" if theme == "dark" else "off&charging")
        )
        for w, h in SIZES:
            size(w, h)
            check()
            assert p.locator("russell-wall-v7").evaluate(
                "e=>e.hasAttribute('light')"
            ) == (theme == "light")
            if w in (1920, 430):
                shot(("wall" if w == 1920 else "mobile") + "-" + theme)
            if w in (1024, 1366, 844) and theme == "dark":
                shot(f"layout-{w}")
            if w == 844:
                button("departure").tap()
                check()
                button("confirm").scroll_into_view_if_needed()
                expect(button("confirm")).to_be_in_viewport()
                button("close").tap()
                button("display").tap()
                button("save").scroll_into_view_if_needed()
                expect(button("save")).to_be_in_viewport()
                p.keyboard.press("Escape")
        assert p.evaluate("intents") == []
    print("16 viewport/theme layouts, landscape dialogs and rotation passed")
    size(430, 932)
    open_home("theme=dark&safe")
    shot("safe-area")
    assert (
        p.locator("nav").bounding_box()["y"] + p.locator("nav").bounding_box()["height"]
        <= 898
    )
    button("departure").tap()
    shot("confirmation")
    assert p.evaluate("intents") == []
    button("confirm").tap()
    assert p.locator('[data-action="toggle-string"]').count() == 0
    expect(button("info-string")).to_contain_text("Manage")
    button("info-string").tap()
    assert p.evaluate("intents") == ["confirm", "info-string"]
    p.get_by_label("Fixture B").check()
    p.get_by_text("Apply", exact=True).tap()
    button("info-string").tap()
    expect(p.get_by_label("Fixture B")).to_be_checked()
    p.keyboard.press("Escape")
    button("toggle-tree").tap()
    button("toggle-spark").tap()
    button("plus").tap()
    assert p.evaluate("model.climate.target") == 18
    shot("adjusted")
    button("minus").tap()
    button("climate").tap()
    p.keyboard.press("Escape")
    assert p.evaluate("intents.slice(2)") == [
        "info-string",
        "toggle-tree",
        "toggle-spark",
        "plus",
        "minus",
        "climate",
    ]
    button("info-desk").tap()
    p.get_by_label("Brightness").fill("42")
    p.get_by_text("Apply", exact=True).tap()
    expect(button("toggle-desk")).to_contain_text("42%")
    change("model.climate.target=25")
    expect(button("plus")).to_be_disabled()
    change("model.climate.target=15")
    expect(button("minus")).to_be_disabled()
    change(
        "model.climate.step=null;model.devices.fan=null;model.vehicle.stale=true;model.charger.stale=true"
    )
    for name in ("plus", "toggle-fan", "warm", "frost"):
        expect(button(name)).to_be_disabled()
    assert "75%" not in p.locator(".car").inner_text()
    change(
        "model.vehicle.conflict=true;model.radon.abnormal=true;model.radon.status='Check fan'"
    )
    expect(p.locator(".car")).to_contain_text("Conflicting")
    button("display").tap()
    button("systems").tap()
    expect(p.locator("dialog")).to_contain_text("Check fan")
    button("close").tap()
    open_home("theme=dark")
    button("display").tap()
    shot("display")
    button("light").tap()
    for tag in ("russell-wall-v7", "russell-home-layout-v7-card"):
        assert p.locator(tag).evaluate("e=>e.hasAttribute('light')")
    assert p.locator("select").first.locator("option").count() == 96
    p.locator("[name=light]").select_option("19:00")
    button("save").tap()
    expect(p.locator("[role=alert]")).to_contain_text("different")
    p.locator("[name=dark]").select_option("07:00")
    button("save").tap()
    button("auto").tap()
    open_home("")
    assert p.evaluate("__russellWallThemeSettingsV1.get().effectiveTheme") == "dark"
    assert p.evaluate("""async()=>{const {effective}=await import('/preview.js');
     const prefs=JSON.parse(localStorage.getItem('synthetic-wall-v7'));
     return ['19:00','00:15','07:00','18:45'].map(t=>effective(prefs,t))}""") == [
        "light",
        "light",
        "dark",
        "dark",
    ]
    button("display").tap()
    button("reset").tap()
    assert p.locator("[name=light]").input_value() == "07:00"
    button("close").tap()
    for state in ("hidden", "unavailable", "fault", "reached", "unconfigured"):
        open_home("theme=dark&sauna=" + state)
        check()
        if state in ("hidden", "unavailable"):
            shot(state)
        if state == "hidden":
            assert not p.locator(".sauna").count()
            size(1920, 1080)
            shot("wall-hidden")
            size(430, 932)
        else:
            button("sauna").tap()
            expect(p.locator("dialog")).to_contain_text("Read only")
            button("close").tap()
    print(
        "controls, confirmation, limits, stale/conflict, local schedule and sauna passed"
    )
    size(320, 640)
    p.evaluate("document.documentElement.style.fontSize='20px'")
    check()
    p.evaluate("document.documentElement.style.fontSize=''")
    change(
        "model.devices={};model.climate={};model.vehicle={};model.charger={};model.art='https://example.org/blocked.png'"
    )
    check()
    assert not p.locator(".car img").count()
    expect(button("toggle-desk")).to_be_disabled()
    expect(button("warm")).to_be_disabled()
    button("departure").tap()
    p.evaluate("""()=>{
      Object.defineProperty(document,'hidden',{value:true,configurable:true});
      document.dispatchEvent(new Event('visibilitychange'));
      model.outside=11;
      delete document.hidden;
      document.dispatchEvent(new Event('visibilitychange'));
      dispatchEvent(new Event('pageshow'));
    }""")
    expect(p.locator("dialog")).not_to_be_visible()
    expect(p.locator(".outside")).to_contain_text("11°C")
    expect(p.locator("a")).to_have_text(
        ["Calendar", "Home", "Music", "Spotify", "wH2O", "Chores"]
    )
    for label in ("Calendar", "Music", "Spotify", "wH2O", "Chores", "Home"):
        p.get_by_role("link", name=label).tap()
        expect(p.locator("a[aria-current]")).to_have_text(label)
        if label == "wH2O":
            if "--capture" in sys.argv:
                p.locator("nav").screenshot(path=ROOT / "evidence" / "mountain.png")
            assert (
                p.locator("a[aria-current] path").first.get_attribute("d")
                == "M4 48 21 23 29 35 41 9 57 48Z"
            )
    p.go_back()
    expect(p.locator("a[aria-current]")).to_have_text("Chores")
    p.go_forward()
    expect(p.locator("a[aria-current]")).to_have_text("Home")
    assert p.evaluate("intents") == []
    check()
    print("larger text, resume, dock, history and zero incidental intents passed")
    p.evaluate("""()=>{
      const wall=document.querySelector('russell-wall-v7');
      wall.hass={user:{id:"synthetic"},connection:{connected:false}};
    }""")
    expect(button("departure")).to_be_disabled()
    expect(p.locator(".sauna")).to_have_count(0)
    open_home("kiosk&cache&unrelated=drop#discard")
    for label in ("Music", "Spotify", "Chores", "Home"):
        link = p.get_by_role("link", name=label)
        assert link.get_attribute("href").endswith("?kiosk&cache")
        link.tap()
        assert p.url.endswith("?kiosk&cache")
    p.go_back()
    expect(p.locator("a[aria-current]")).to_have_text("Chores")
    p.go_forward()
    expect(p.locator("a[aria-current]")).to_have_text("Home")
    change("model.devices.string.stale=true")
    expect(button("info-string")).to_be_disabled()
    assert p.evaluate("intents") == []
    open_home("theme=dark")
    household(p)
    assert not errors, errors
    browser.close()


def household(p):
    """Unchanged HA resource modules. Only fixture markup crosses the fake WS."""
    p.evaluate("""()=>{
      const wall=document.querySelector('russell-wall-v7');
      const routes=[...wall.shadowRoot.querySelectorAll("a")].map(a=>a.pathname);
      for(const bad of ["https://example.org","/other/home","/wall-integration-test/..",routes[2]]) {
        try {wall.setConfig({routes:[bad,...routes.slice(1)],card:{}})}
        catch {continue}
        throw Error("Accepted invalid route")
      }
      window.requests=[];
      wall.hass={user:{id:"synthetic"},connection:Object.assign(new EventTarget(),{connected:true}),
        async callWS(message){requests.push(message);return '<p>Fixture</p>'}};
      window.loadCardHelpers=async()=>({createCardElement({type}){
        const card=document.createElement("russell-wall-"+type);
        card.setConfig({});
        return card;
      }});
    }""")
    for name in ("calendar", "whitewater"):
        path = ROOT.parent / f"{name}-access" / "frontend" / f"russell-wall-{name}.js"
        p.add_script_tag(path=path, type="module")
        p.evaluate(
            "n=>customElements.whenDefined('russell-wall-'+n).then(()=>true)", name
        )
        p.locator(f'a[href$="/{name}"]').tap()
        frame = p.locator("iframe")
        expect(frame).to_be_visible()
        assert frame.get_attribute("referrerpolicy") == "no-referrer"
        if name == "whitewater":
            assert frame.get_attribute("sandbox") == "allow-scripts"
        for w, h in SIZES:
            p.set_viewport_size({"width": w, "height": h})
            p.wait_for_function(
                "h=>document.querySelector('russell-wall-v7').style.getPropertyValue('--available')===h+'px'",
                arg=h,
            )
            assert p.locator("main").evaluate("""main=>{
              if (main.scrollTop || main.scrollHeight > main.clientHeight+1) return false;
              const dock=main.nextElementSibling;
              const box=main.firstElementChild.shadowRoot.querySelector("iframe").getBoundingClientRect();
              return box.top>=main.getBoundingClientRect().top-1 &&
                Math.abs(box.bottom-main.getBoundingClientRect().bottom)<=1 &&
                box.bottom<=dock.getBoundingClientRect().top+1 &&
                main.getBoundingClientRect().bottom<=dock.getBoundingClientRect().top;
            }""")
    assert p.evaluate("requests") == [
        {"type": "russell_wall_calendar/view"},
        {"type": "russell_wall_whitewater/request", "operation": "view"},
    ]
    assert p.evaluate("intents") == []
    print("validated routes and unchanged household loaders passed")


if __name__ == "__main__":
    with sync_playwright() as pw:
        exercise(pw)
