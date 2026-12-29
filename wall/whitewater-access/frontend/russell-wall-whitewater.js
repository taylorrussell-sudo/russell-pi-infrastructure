// Generic HA resource. The renderer and household data arrive only after authorization.
const COMMAND = "russell_wall_whitewater/request";
const nativeWall = location.origin === "http://127.0.0.1:8123";
const cameraNames = ["lodge", "summit", "raven", "glory", "weatherstick"];
const lapses = new Map([
  ["lodge", ["Lodge", "https://webcams.skiwhitewater.com/webcams/time-lapse/lodge.gif"]],
  ["summit", ["Summit", "https://webcams.skiwhitewater.com/webcams/time-lapse/summit.gif"]],
  ["raven", ["Raven", "https://webcams.skiwhitewater.com/webcams/time-lapse/raven.gif"]],
  ["glory", ["Glory", "https://webcams.skiwhitewater.com/webcams/time-lapse/glory.gif"]],
  ["weatherstick", ["Snow Plot", "https://webcams.skiwhitewater.com/webcams/time-lapse/weatherstick.gif"]],
]);
const preferences = new Map([
  ["tab", /^(overview|forecast|webcams|avalanche|sources)$/],
  ["whitewater-mountain-theme-v1", /^(auto|light|dark)$/],
  ["whitewater.camera", /^[0-5]$/], ["whitewater.camera.gallery", /^[0-4]$/],
  ...cameraNames.map(name => ["mountain.whitewater.webcam-check." + name, /^\d{13}$/]),
]);
const operations = new Set(["weather", "refresh_status", "refresh", "bulletin", "sherpa", "image"]);

class WhitewaterCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:"open"});
    this.sequence = 0;
    this.onHide = () => this.clear(true);
    this.disconnected = () => this.clear();
    this.onShow = () => this.start();
    this.visibility = () => document.hidden ? this.onHide() : this.start();
    this.message = event => this.onMessage(event);
    this.resize = () => this.sizeFrame();
  }

  setConfig(config) {
    if (nativeWall && (config.kiosk_card?.type !== "iframe" || !config.kiosk_card.url)) {
      throw new Error("Whitewater needs the saved native kiosk iframe configuration");
    }
    this.config = config;
    if (this.nativeCard) this.nativeCard.setConfig(config.kiosk_card);
    this.start();
  }

  set hass(hass) {
    if (this.current?.connection !== hass.connection || this.current?.user?.id !== hass.user?.id) {
      this.detach();
      this.clear();
    }
    this.current = hass;
    if (this.nativeCard) this.nativeCard.hass = hass;
    if (this.isConnected) {
      this.attach();
      this.start();
    }
  }

  connectedCallback() {
    this.style.display = "block";
    if (!nativeWall) {
      window.addEventListener("message", this.message);
      window.addEventListener("pageshow", this.onShow);
      window.addEventListener("pagehide", this.onHide);
      document.addEventListener("visibilitychange", this.visibility);
      window.addEventListener("resize", this.resize);
      window.visualViewport?.addEventListener("resize", this.resize);
      this.observer = new ResizeObserver(this.resize);
      this.observer.observe(this);
      const sibling = this.parentElement?.nextElementSibling;
      if (sibling) {
        this.dockObserver = new MutationObserver(this.resize);
        this.dockObserver.observe(sibling, {childList:true, subtree:true});
        customElements.whenDefined("navbar-card").then(() => {
          if (this.isConnected) requestAnimationFrame(this.resize);
        });
      }
    }
    this.attach();
    this.start();
  }

  disconnectedCallback() {
    this.detach();
    this.clear();
    window.removeEventListener("message", this.message);
    window.removeEventListener("pageshow", this.onShow);
    window.removeEventListener("pagehide", this.onHide);
    document.removeEventListener("visibilitychange", this.visibility);
    window.removeEventListener("resize", this.resize);
    window.visualViewport?.removeEventListener("resize", this.resize);
    this.observer?.disconnect();
    this.dockObserver?.disconnect();
    this.dock = null;
  }

  attach() {
    const c = this.current?.connection;
    if (!c || nativeWall || this.subscribed === c) return;
    this.subscribed = c;
    c.addEventListener("disconnected", this.disconnected);
    c.addEventListener("ready", this.onShow);
  }

  detach() {
    this.subscribed?.removeEventListener("disconnected", this.disconnected);
    this.subscribed?.removeEventListener("ready", this.onShow);
    this.subscribed = null;
  }

  clear(hidden = false) {
    // Preserve only an enlarged selection across visibility teardown, never
    // the authorization, port, prompt or navigation itself.
    const resume = hidden ? this.returnCamera : undefined;
    this.endLapse();
    this.returnCamera = resume;
    this.lapseTemplate = null;
    this.checking = false;
    this.sequence++;
    this.port?.close();
    this.port = null;
    this.unsubscribe?.();
    this.unsubscribe = null;
    this.authority = null;
    this.themeSession = null;
    this.frame = null;
    this.nativeCard = null;
    this.phase = null;
    this.shadowRoot.replaceChildren();
    this.replaceChildren();
  }

  sizeFrame() {
    if (!this.frame) return;
    const vp = window.visualViewport;
    const bottom = (vp?.height ?? innerHeight) + (vp?.offsetTop ?? 0);
    const navbar = this.parentElement?.nextElementSibling?.querySelector("navbar-card");
    const dock = navbar?.shadowRoot?.querySelector(".navbar, ha-card");
    if (dock !== this.dock) {
      if (this.dock) this.observer.unobserve(this.dock);
      if (dock) this.observer.observe(dock);
      this.dock = dock;
    }
    const box = dock?.getBoundingClientRect();
    const edge = box?.height && box.top > bottom/2 && box.top < bottom ? box.top - 4 : bottom;
    this.frame.style.height = Math.max(1, Math.floor(edge - this.getBoundingClientRect().top)) + "px";
  }

  preference(key, value) {
    const rule = preferences.get(key);
    if (!rule) return null;
    const storageKey = "russell-whitewater:" + this.current.user.id + ":" + key;
    try {
      const storage = key.startsWith("mountain.") || key === "tab" ? sessionStorage : localStorage;
      if (value === undefined) {
        const saved = storage.getItem(storageKey);
        return saved && rule.test(saved) ? saved : null;
      }
      if (typeof value === "string" && rule.test(value)) storage.setItem(storageKey, value);
    } catch { /* View remains usable without browser storage. */ }
    return null;
  }

  onMessage(event) {
    if (!this.frame || event.source !== this.frame.contentWindow || event.origin !== "null") return;
    const msg = event.data;
    if (msg?.type === "mountain-connect" && msg.nonce === this.nonce && !this.port && event.ports.length === 1) {
      const port = this.port = event.ports[0];
      port.onmessage = e => this.deliver(port, e.data);
    }
    if (msg?.type === "russell-wall-theme-ready" && msg.version === 1 && /^[a-f0-9]{32}$/.test(msg.sessionId)) {
      this.themeSession = msg.sessionId;
      const authority = window.__russellWallThemeSettingsV1;
      if (authority !== this.authority) {
        this.unsubscribe?.();
        this.authority = authority;
        this.unsubscribe = authority?.subscribe?.(() => this.sendTheme());
      }
      this.sendTheme();
    }
  }

  sendTheme() {
    const mode = this.authority?.get?.()?.effectiveTheme;
    if (this.frame && this.themeSession && ["light","dark"].includes(mode)) {
      // Opaque sandbox origin. Only nonprivate theme state goes to this window.
      this.frame.contentWindow.postMessage({type:"russell-wall-theme-state",version:1,
        sessionId:this.themeSession,effectiveTheme:mode}, "*");
    }
  }

  endLapse() {
    clearTimeout(this.expiry);
    this.offer?.dialog?.remove();
    this.offer = null;
    this.returnCamera = undefined;
  }

  active(port) {
    return !nativeWall && port && this.port === port && this.phase === "ready" &&
      this.isConnected && !document.hidden && this.current?.connection.connected &&
      this.current.user && this.lapseTemplate;
  }

  async timeLapse(port, msg) {
    const destination = lapses.get(msg.key);
    if (!destination || typeof msg.enlarged !== "boolean" || Object.keys(msg).length !== 3 ||
        !this.active(port) || this.offer || this.checking || performance.now() < this.nextCheck) return;
    // Recheck access and opt-in through the existing bounded, authenticated
    // view operation. A delayed reply must never revive a dismissed offer.
    const offer = this.offer = {};
    this.checking = true;
    this.nextCheck = performance.now() + 1000;
    try {
      const current = await this.current.callWS({type:COMMAND, operation:"view"});
      if (this.port !== port) return;
      if (current !== this.lapseTemplate) {
        this.clear();
        this.start();
        return;
      }
    } catch (err) {
      if (this.port === port && err?.code === "unauthorized") this.fail(true);
      if (this.offer === offer) this.endLapse();
      return;
    } finally {
      if (this.port === port) this.checking = false;
    }
    if (this.offer !== offer || !this.active(port)) return;
    const dialog = offer.dialog = document.createElement("dialog");
    if (!dialog.showModal) return this.endLapse();
    const [label, url] = destination;
    dialog.setAttribute("aria-labelledby","lapse-title");
    dialog.innerHTML = `
      <style>
        dialog {box-sizing:border-box;width:min(360px,92vw);border:1px solid #8595a455;
          border-radius:18px;padding:22px;background:var(--card-background-color,#fff);
          color:var(--primary-text-color,#182933);font:16px/1.45 system-ui,sans-serif}
        dialog::backdrop {background:#0b1826d9;backdrop-filter:blur(8px)}
        h2 {font-size:22px;margin:0}
        p {margin:6px 0 18px;overflow-wrap:anywhere}
        button {background:none;color:inherit;border:none;border-radius:10px;
          min-height:46px;padding:8px;font:inherit;cursor:pointer}
        #open-lapse {background:#11628a;color:white;font-weight:600;width:100%}
        footer {display:flex;flex-wrap:wrap;justify-content:space-between;margin-top:8px}
      </style>
      <h2 id="lapse-title"></h2>
      <p>Opens webcams.skiwhitewater.com outside Home Assistant.</p>
      <button id="open-lapse">Open time-lapse</button>
      <footer><button id="copy-lapse">Copy link instead</button>
        <button id="cancel-lapse" autofocus>Cancel</button></footer>`;
    dialog.querySelector("h2").textContent = label + " time-lapse";
    const cancel = () => {
      if (this.offer !== offer) return;
      this.endLapse();
      port.postMessage({op:"lapse-cancel"});
    };
    dialog.oncancel = cancel;
    dialog.querySelector("#cancel-lapse").onclick = cancel;
    dialog.querySelector("#copy-lapse").onclick = () => this.endLapse();
    const deadline = performance.now() + 20000;
    this.expiry = setTimeout(() => this.endLapse(), 20000);
    dialog.querySelector("#open-lapse").onclick = event => {
      if (!event.isTrusted || !dialog.open || this.offer !== offer ||
          !this.active(port) || performance.now() >= deadline) return;
      this.endLapse();
      // Keep the original manual fallback available even if a browser silently
      // suppresses new windows. Only a real host click creates this anchor.
      if (msg.enlarged) this.returnCamera = msg.key;
      const link = document.createElement("a");
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.referrerPolicy = "no-referrer";
      link.href = url;
      link.click();
    };
    this.shadowRoot.append(dialog);
    dialog.showModal();
  }

  async deliver(port, msg) {
    if (!port || port !== this.port || !msg) return;
    if (msg.op === "time-lapse") return this.timeLapse(port, msg);
    if (msg.op === "lapse-end") {
      this.endLapse();
      return;
    }
    if (msg.op === "preference") {
      this.preference(msg.key, msg.value);
      return;
    }
    if (!Number.isSafeInteger(msg.id) || !operations.has(msg.op)) return;
    const request = {type:COMMAND, operation:msg.op};
    if (msg.op === "image") request.key = msg.key;
    try {
      let result;
      const graphic = msg.op === "image" && typeof msg.key === "string"
        ? msg.key.match(/^\/v1\/backcountry\/sherpa\/([0-9]{1,11}\.png)$/) : null;
      if (graphic || msg.op === "bulletin" || msg.op === "sherpa") {
        const product = graphic ? graphic[1] : msg.op;
        const response = await this.current.fetchWithAuth(
          "/api/russell_wall_whitewater/guidance/" + product,
          {cache:"no-store", redirect:"error", signal:AbortSignal.timeout(10000)}
        );
        if (response.status === 401 || response.status === 403) {
          if (this.port === port) this.fail(true);
          return;
        }
        if (!response.ok) throw new Error("Guidance unavailable");
        result = await response.json();
      } else {
        result = await this.current.callWS(request);
      }
      if (this.port === port) port.postMessage({id:msg.id, result});
    } catch (err) {
      if (this.port !== port) return;
      port.postMessage({id:msg.id, error:true});
      if (err?.code === "unauthorized") this.fail(true);
    }
  }

  fail(denied) {
    this.clear();
    this.phase = "error";
    const status = document.createElement("p");
    status.setAttribute("role","status");
    status.textContent = denied ? "Whitewater access denied" : "Whitewater unavailable";
    const retry = document.createElement("button");
    retry.textContent = "Retry";
    retry.onclick = () => { this.clear(); this.start(); };
    this.shadowRoot.replaceChildren(status, retry);
  }

  async start() {
    if (!this.config || !this.isConnected || !this.current?.user || this.phase) return;
    if (!nativeWall && (document.hidden || !this.current.connection.connected)) return;
    this.phase = "loading";
    const sequence = this.sequence;
    try {
      if (nativeWall) {
        const helpers = await window.loadCardHelpers();
        if (sequence !== this.sequence) return;
        this.nativeCard = helpers.createCardElement(this.config.kiosk_card);
        this.nativeCard.hass = this.current;
        this.shadowRoot.replaceChildren(document.createElement("slot"));
        this.replaceChildren(this.nativeCard);
        this.phase = "ready";
        return;
      }
      const loading = document.createElement("p");
      loading.setAttribute("role","status");
      loading.textContent = "Loading Whitewater…";
      this.shadowRoot.replaceChildren(loading);
      const template = await this.current.callWS({type:COMMAND, operation:"view"});
      if (sequence !== this.sequence) return;
      this.nonce = Array.from(crypto.getRandomValues(new Uint8Array(16)), x=>x.toString(16).padStart(2,"0")).join("");
      const values = Array.from(preferences.keys(), k=>[k,this.preference(k)]).filter(([,v])=>v !== null);
      if (template.includes('<meta name="mountain-time-lapse" content="1">') &&
          template.includes('<body data-live data-whitewater-webcams>')) this.lapseTemplate = template;
      const session = encodeURIComponent(JSON.stringify({nonce:this.nonce, origin:location.origin,
        preferences:values, returnCamera:this.lapseTemplate ? this.returnCamera : undefined}));
      this.returnCamera = undefined;
      const frame = this.frame = document.createElement("iframe");
      frame.title = "Whitewater Mountain";
      frame.setAttribute("sandbox","allow-scripts");
      frame.referrerPolicy = "no-referrer";
      frame.style.cssText = "display:block;width:100%;border:0";
      frame.srcdoc = template.replace("@@MOUNTAIN_SESSION@@",session);
      this.shadowRoot.replaceChildren(frame);
      this.phase = "ready";
      this.sizeFrame();
      requestAnimationFrame(this.resize);
    } catch (err) {
      if (sequence === this.sequence) this.fail(err?.code === "unauthorized");
    }
  }
}
if (!customElements.get("russell-wall-whitewater")) customElements.define("russell-wall-whitewater", WhitewaterCard);
