import {cameras, labels, observe, literal, authorize} from "./policy.mjs";
const stage = document.querySelector("#stage");
const status = document.querySelector("#status");
const name = key => labels[cameras.indexOf(key)];
const guest = "http://localhost:" + location.port;

function kiosk() {
  stage.innerHTML = '<section id="home"></section><dialog aria-label="Enlarged camera"></dialog>';
  const home = stage.querySelector("#home"), modal = stage.querySelector("dialog");
  let selected = 0, tab = "overview", pending;
  function render(root) {
    const enlarged = root === modal;
    const key = cameras[selected];
    const area = enlarged ? "enlarged" : tab;
    root.innerHTML = `
      <div class="row"><div><small></small><h1></h1></div>
      <button id="switch"></button></div>
      <figure><img src="/still.jpg" alt="Synthetic mountain still"></figure>
      <nav aria-label="Camera"></nav>
      <div class="row"><button id="expand"></button>
      <button id="lapse" class="primary">Time-lapse</button></div>`;
    root.querySelector("small").textContent = enlarged ? "Enlarged camera" :
      tab === "overview" ? "Overview entry" : "Webcams entry";
    root.querySelector("h1").textContent = name(key);
    const change = root.querySelector("#switch");
    change.textContent = enlarged ? "Close" : tab === "overview" ? "Webcams" : "Overview";
    change.onclick = () => {
      if (enlarged) return modal.close();
      tab = tab === "overview" ? "gallery" : "overview";
      render(home);
      home.querySelector("#switch").focus();
    };
    labels.forEach((label, i) => {
      const button = document.createElement("button");
      button.textContent = label;
      button.setAttribute("aria-pressed", String(selected === i));
      button.onclick = () => {
        selected = i;
        render(root);
        root.querySelector('[aria-pressed="true"]').focus({preventScroll:true});
      };
      root.querySelector("nav").append(button);
    });
    const expand = root.querySelector("#expand");
    expand.textContent = enlarged ? "Next camera" : "Enlarge still";
    expand.onclick = () => {
      if (!enlarged) {
        render(modal);
        modal.showModal();
      } else {
        selected = (selected+1)%cameras.length;
        render(modal);
        modal.querySelector("#expand").focus();
      }
    };
    const launch = root.querySelector("#lapse");
    launch.dataset.raw = literal(key);
    launch.onclick = e => {
      // The frame and caller are simulated. Only the UI gesture is real.
      const msg = observe({wall:true, frame:true, enabled:true, selection:cameras[selected],
        area, visible:!document.hidden, trusted:e.isTrusted, primary:e.button===0},
        key, launch.dataset.raw);
      if (!authorize(true, true, msg) || pending) return;
      pending = launch;
      status.textContent = "Opening a separate test window…";
      window.open(guest + "/view/" + msg.key, "_blank", "popup,noopener,noreferrer,width=1000,height=780");
      setTimeout(() => {
        if (pending && document.hasFocus()) restore("Check window availability. No automatic retry.");
      }, 1600);
    };
  }
  function restore(message) {
    if (!pending) return;
    const target = pending;
    pending = null;
    target.focus({preventScroll:true});
    target.classList.add("restored");
    target.onblur = () => target.classList.remove("restored");
    status.textContent = document.activeElement === target ? message : "Focus lost";
  }
  window.addEventListener("focus", () => restore("Returned to the selected camera · focus restored"));
  modal.onclose = () => {
    render(home);
    home.querySelector("#expand").focus({preventScroll:true});
  };
  render(home);
}

// Disposable guest model. Fixed loopback fixtures only. No URL forwarding.
export function player(container) {
  let job = null, requests = 0, blobs = 0;
  const states = new Map(["missing","denied","slow","bad","html","redirect","other","cross"]
    .map(id => [id, "/" + id]));
  function stop(label="Stopped") {
    const old = job;
    job = null;
    if (old) {
      clearTimeout(old.timer);
      old.abort.abort();
      old.image.removeAttribute("src");
      old.image.remove();
      if (old.blob) {
        URL.revokeObjectURL(old.blob);
        blobs--;
      }
    }
    container.replaceChildren();
    status.textContent = label;
  }
  async function start(key, fault="", timeout=4000) {
    stop("Loading…");
    if (!cameras.includes(key) || document.hidden || (fault && !states.has(fault))) {
      stop("Unavailable");
      return;
    }
    const mine = job = {abort:new AbortController(), image:new Image()};
    mine.timer = setTimeout(() => {
      if (job === mine) stop("Timed out");
    }, timeout);
    try {
      requests++;
      const response = await fetch(states.get(fault) || "/webcams/time-lapse/"+key+".gif",
        {redirect:"error", credentials:"omit", referrerPolicy:"no-referrer",
         signal:mine.abort.signal, cache:"no-store"});
      if (response.status !== 200 || response.headers.get("Content-Type") !== "image/gif" ||
          !response.headers.has("Content-Length") || Number(response.headers.get("Content-Length")) > 5*1024*1024) throw Error();
      const blob = await response.blob();
      if (job !== mine) return;
      mine.blob = URL.createObjectURL(blob);
      blobs++;
      mine.image.alt = name(key) + " synthetic time-lapse";
      mine.image.src = mine.blob;
      await mine.image.decode();
      if (job !== mine) return;
      clearTimeout(mine.timer);
      container.replaceChildren(mine.image);
      status.textContent = "Playing · " + name(key) + " · synthetic GIF";
    } catch {
      if (job === mine) stop("Unavailable");
    }
  }
  window.addEventListener("pagehide", () => stop());
  document.addEventListener("visibilitychange", () => { if (document.hidden) stop(); });
  return {start, stop, stats:()=>({requests, blobs, active:!!job, pixels:container.childElementCount})};
}

function viewer(key, suite) {
  stage.innerHTML = '<div class="row"><div><small>External Viewer · simulation</small><h1></h1></div>' +
    '<button class="primary">Close & return</button></div><figure></figure>';
  stage.querySelector("h1").textContent = suite ? "Browser checks" : name(key) + " time-lapse";
  const media = player(stage.querySelector("figure"));
  const close = () => { media.stop(); window.close(); };
  stage.querySelector("button").onclick = close;
  window.addEventListener("keydown", e => { if (e.key === "Escape") close(); });
  if (suite) return import("./suite.mjs").then(m => m.run(media, stage, status));
  if (window.opener || document.referrer || !cameras.includes(key)) return media.stop("Denied");
  navigator.locks.request("single-test-viewer", {ifAvailable:true}, async lock => {
    if (!lock) return media.stop("A viewer is already open");
    const gone = new Promise(resolve => window.addEventListener("pagehide", resolve, {once:true}));
    await media.start(key);
    await gone;
  });
}

if (location.pathname === "/") kiosk();
else if (location.pathname === "/phone") import("./phone.mjs");
else if (location.pathname === "/suite") viewer(null, true);
else viewer(location.pathname.split("/").pop(), false);
