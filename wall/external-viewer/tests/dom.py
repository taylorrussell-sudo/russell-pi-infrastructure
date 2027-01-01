"""Cloud HTML-only fallback for machines that cannot load an unpacked extension.

Mouse and key input, renderer markup, selection and focus are real. A closed
in-memory event double replaces chrome.runtime. There is no native launcher.
"""
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import time

import wall
import native_lab
from fixture import ROOT, PARENT

MOCK = """
(() => {
  const deliveries = [];
  const chrome = {runtime:{connect() {
    let on, completed=false, covered=false;
    function closed() { completed=true; on("closed"); }
    return {
      disconnect(){if(!completed)document.body.dataset.abandoned="yes";},onDisconnect:{addListener(){}},onMessage:{addListener(callback){on=callback;}},
      postMessage(msg){
        if (msg.key) {
          deliveries.push(msg.key);
          setTimeout(()=>on("verify"),20);
        } else if (msg==="current") on("accept");
        else if (msg==="ready") {
          if (deliveries.length===2 && document.querySelector("#camera-dialog").open) {
            addEventListener("blur",()=>{ document.body.dataset.blurred="yes"; covered=true; },{once:true});
            addEventListener("focus",()=>{if(covered)closed();},{once:true});
          } else setTimeout(closed,260);
        }
      }
    }
  }}};
  __SCRIPT__
  document.addEventListener("DOMContentLoaded",()=>{
    setInterval(()=> {
      document.body.dataset.calls = deliveries.join(",");
      document.body.dataset.reject = !!document.querySelector("dialog[open]:not([id])");
    },40);
  });
})();
"""


def page(rev):
    config = json.dumps(dict(parent=PARENT,child=wall.Peer.child,host="example.viewer"))
    script = (ROOT/"extension/content.js").read_text().replace('"__WW_SITE__"',config)
    mock = MOCK.replace("__SCRIPT__",script)
    src = wall.mountain(rev).decode().replace("<head>", "<head><script>"+mock+"</script>",1)
    assert mock in src
    src = src.replace('const obs = {width:innerWidth,focus:', '''const obs = {width:innerWidth,
        abandoned:document.body.dataset.abandoned,blurred:document.body.dataset.blurred,calls:document.body.dataset.calls,
        reject:document.body.dataset.reject,focus:''')
    # Select the real gallery rather than showing empty live weather panels.
    src = src.replace('// Synthetic actions', '''show("webcams");
      document.querySelector("#gallery-history a[data-lapse]")?.click();
      // Synthetic actions''')
    src = src.replace('if (e.key === "j") document.querySelector("#camlink a[data-lapse]")',
                      'if (e.key === "j") document.querySelector("#gallery-history a[data-lapse]")')
    return src.encode()


def cameras(rev,root):
    obs = lambda: wall.Peer.obs
    wait, tap, shot = wall.wait, wall.tap, wall.shot
    wait(lambda:"history" in obs() and "enlargeGallery" in obs(),15)
    time.sleep(.6)
    image = wall.display.grab()
    markers = [(x,y) for y in range(180) for x in range(60)
               if image.getpixel((x,y))[:3] == (103,205,169)]
    if markers:
        wall.OFFSET = markers[0]
    print("Gallery",obs(),wall.OFFSET,flush=True)
    assert obs()["calls"] == "" and not obs()["fallback"]
    if rev == wall.NEW:
        tap("overview")
        wait(lambda:"current" in obs())
        shot("01-overview")
        for i,key in enumerate(wall.CAMERAS):
            if i:
                tap("next")
            wait(lambda:obs()["selected"]==str(i))
            tap("refresh")
            if i == 0:
                wall.display.key("m")
                wall.display.key("Return")
            else:
                tap("open")
            wait(lambda:obs()["calls"].endswith(key))
            time.sleep(.48)
            assert obs()["focus"]==str(i)
        tap("next")
        wait(lambda:obs()["selected"]=="5")
        assert "open" not in obs()
        print("Compact selector, refresh and keyboard accepted",flush=True)
        return
    shot("01-preview")
    y=obs()["scroll"]
    tap("history")
    wait(lambda:obs()["calls"]=="lodge")
    time.sleep(.5)
    assert obs()["scroll"]==y and obs()["focus"]=="0" and not obs()["fallback"]
    tap("enlargeGallery")
    tap("plot")
    wait(lambda:obs()["modal"])
    time.sleep(.3)
    shot("02-enlarged")
    tap("enlarged")
    wait(lambda:obs()["calls"]=="lodge,weatherstick")
    with native_lab.start(root,"weatherstick") as guest:
        wait(wall.active)
        time.sleep(1.6)
        assert wall.active()
        wall.shot("covered")
        native_lab.close(guest)
    time.sleep(.7)
    shot("06-return")
    assert obs().get("blurred")=="yes" and "abandoned" not in obs()
    print("Return",obs(),flush=True)
    assert obs()["calls"]=="lodge,weatherstick" and obs()["modal"] and obs()["focus"]=="4"
    assert not obs()["fallback"]
    shot("06-return")
    tap("close")
    for i in range(5):
        tap("cam"+str(i))
        tap("history")
        time.sleep(.4)
        assert obs()["focus"]==str(i)
    wall.display.key("j")
    tap("history")
    time.sleep(.4)
    shot("08-rejected")
    assert obs()["reject"]=="true"
    assert obs()["calls"].split(",")==["lodge","weatherstick",*wall.CAMERAS]
    wall.display.key("Escape")
    tap("overview")
    shot("old-overview")
    for i,key in enumerate(wall.CAMERAS):
        tap("chip"+str(i))
        tap("refresh")
        tap("open")
        time.sleep(.48)
        assert obs()["calls"].endswith(","+key)
    tap("still")
    wait(lambda:obs()["fallback"])
    tap("cancel")
    tap("road")
    wait(lambda:obs()["selected"]=="5")
    assert "open" not in obs()
    print("Three areas, five keys, rejected link and focus passed",flush=True)


def run(root):
    from functools import partial
    def calendar():
        time.sleep(3)
        wall.display.key("Return")
        time.sleep(.4)
        wall.shot("09-calendar")
        assert wall.Peer.obs.get("legacy")

    def phone():
        time.sleep(3)
        wall.display.key("Return")
        time.sleep(.7)
        if not wall.Peer.obs.get("offer"):
            image = wall.display.grab()
            pixels = [(x,y) for x in range(10,1920,4) for y in range(60,700,4)
                      if image.getpixel((x,y))[:3]==(146,234,212)]
            if pixels:
                wall.display.click(*pixels[len(pixels)//2])
            time.sleep(.6)
        wall.shot("10-mobile")
        assert wall.Peer.obs.get("offer")

    failures = []
    for path, action in [("calendar",calendar),("phone",phone),
                         ("old",partial(cameras,wall.OLD,root)),("compact",partial(cameras,wall.NEW,root))]:
        print("DOM fixture",path,flush=True)
        case = root/path
        case.mkdir()
        wall.Peer.obs = {}
        address = wall.Peer.local+"/"+path
        if path in ("old","compact"):
            wall.Peer.page = page(wall.OLD if path=="old" else wall.NEW)
            address = PARENT
        browser = wall.chrome(case, address, extension=False)
        try:
            time.sleep(3)
            if wall.display.grab().getpixel((35,18))[0] > 135:
                wall.display.key("F11")
                time.sleep(1)
            action()
        except Exception as exc:
            wall.shot("inspect-"+path)
            print(type(exc).__name__,str(exc),wall.Peer.obs,flush=True)
            failures.append(path)
        finally:
            wall.stop(browser)
    assert wall.Peer.media == [wall.PATHS[4]] and not failures, failures


if __name__=="__main__":
    wall.still, wall.loop = wall.scene()
    with ExitStack() as stack:
        root = Path(stack.enter_context(TemporaryDirectory()))
        port = wall.start(stack,0)
        wall.Peer.local = f"http://127.0.0.1:{port}"
        wall.Peer.child = wall.Peer.local+"/mountain/"
        wall.start(stack,8123)
        wall.prepare(root,port)
        legacy = root/"bundle/legacy.js"
        wall.Peer.mock = "<script>"+legacy.read_text()+"</script>"
        run(root)
