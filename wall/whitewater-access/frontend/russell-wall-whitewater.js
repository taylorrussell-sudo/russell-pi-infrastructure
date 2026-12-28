// Generic HA resource. The renderer and household data arrive only after authorization.
const COMMAND = "russell_wall_whitewater/request";
const nativeWall = location.origin === "http://127.0.0.1:8123";
const cameraNames = ["lodge", "summit", "raven", "glory", "weatherstick"];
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
    this.onHide = () => this.clear();
    this.onShow = () => this.start();
    this.visibility = () => document.hidden ? this.clear() : this.start();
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
    c.addEventListener("disconnected", this.onHide);
    c.addEventListener("ready", this.onShow);
  }

  detach() {
    this.subscribed?.removeEventListener("disconnected", this.onHide);
    this.subscribed?.removeEventListener("ready", this.onShow);
    this.subscribed = null;
  }

  clear() {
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

  async deliver(port, msg) {
    if (port !== this.port || !msg) return;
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
      const session = encodeURIComponent(JSON.stringify({nonce:this.nonce,origin:location.origin,preferences:values}));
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
