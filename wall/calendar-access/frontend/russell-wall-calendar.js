// Only this generic loader belongs in /local. The private renderer comes from Core.
const DOMAIN = "russell_wall_calendar";

class RussellWallCalendar extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode: "open"});
    this.revision = 0;
    this.epoch = null;
    this.onDisconnected = () => this.clear(true);
    this.onReady = () => this.start();
    this.onDocumentVisibility = () => document.hidden ? this.clear(true) : this.start();
    this.resume = () => this.start();
    this.pause = () => this.clear(true);
    this.themeMessage = event => {
      if (!this.frame || event.origin !== location.origin || event.source !== this.frame.contentWindow) return;
      const msg = event.data;
      if (msg?.type !== "russell-wall-theme-ready" || msg.version !== 1 ||
          typeof msg.sessionId !== "string" || !/^[0-9a-f]{32}$/.test(msg.sessionId)) return;
      this.epoch = msg.sessionId;
      this.watchTheme();
      this.sendTheme(true);
    };
    this.resizeCalendarFrame = () => {
      if (!this.frame) return;
      const vp = window.visualViewport;
      const bottom = (vp?.height ?? window.innerHeight) + (vp?.offsetTop ?? 0);
      const top = Math.max(0, this.getBoundingClientRect().top + window.scrollY);
      let usableBottom = bottom - this.clearance;
      const dock = this.parentElement?.nextElementSibling?.querySelector("navbar-card");
      // A floating navbar has no reserved flow height. Measure its visible surface
      // inside the existing sibling card. Never change another card's DOM or CSS.
      const surface = dock?.shadowRoot?.querySelector(".navbar") ?? dock?.shadowRoot?.querySelector("ha-card");
      if (surface !== this.dockSurface) {
        if (this.dockSurface) this.observer?.unobserve(this.dockSurface);
        this.dockSurface = surface;
        if (surface) this.observer?.observe(surface);
      }
      const rect = surface?.getBoundingClientRect();
      if (rect && rect.width > 0 && rect.height > 0 && rect.top > bottom / 2 && rect.top < bottom) {
        usableBottom = Math.min(usableBottom, rect.top - 4);
      }
      const height = Math.max(1, Math.floor(usableBottom - top));
      this.frame.style.height = height + "px";
    };
  }

  setConfig(config) {
    const clearance = config.bottom_clearance ?? 0;
    if (!Number.isFinite(clearance) || clearance < 0 || clearance > 300) throw new Error("Invalid dock clearance");
    this.clearance = clearance;
    this.resizeCalendarFrame();
  }

  set hass(next) {
    const change = next.connection !== this.current?.connection || next.user?.id !== this.current?.user?.id;
    if (change) {
      this.detachConnection();
      this.clear();
    }
    this.current = next;
    if (this.isConnected) {
      this.attachConnection();
      if (!next.connection.connected) this.clear(true);
      else this.start();
    }
  }

  attachConnection() {
    const c = this.current?.connection;
    if (!c || this.connection === c) return;
    this.connection = c;
    c.addEventListener("disconnected", this.onDisconnected);
    c.addEventListener("ready", this.onReady);
  }

  detachConnection() {
    this.connection?.removeEventListener("disconnected", this.onDisconnected);
    this.connection?.removeEventListener("ready", this.onReady);
    this.connection = null;
  }

  connectedCallback() {
    this.style.display = "block";
    window.addEventListener("message", this.themeMessage);
    window.addEventListener("resize", this.resizeCalendarFrame);
    window.visualViewport?.addEventListener("resize", this.resizeCalendarFrame);
    window.addEventListener("pagehide", this.pause);
    window.addEventListener("pageshow", this.resume);
    document.addEventListener("visibilitychange", this.onDocumentVisibility);
    this.observer = new ResizeObserver(this.resizeCalendarFrame);
    this.observer.observe(this);
    if (this.parentElement?.nextElementSibling) {
      this.dockObserver = new MutationObserver(this.resizeCalendarFrame);
      this.dockObserver.observe(this.parentElement.nextElementSibling, {childList:true, subtree:true});
      customElements.whenDefined("navbar-card").then(() => {
        if (this.isConnected) requestAnimationFrame(this.resizeCalendarFrame);
      });
    }
    this.watchTheme();
    this.attachConnection();
    this.start();
  }

  disconnectedCallback() {
    this.detachConnection();
    this.clear();
    this.observer?.disconnect();
    this.dockObserver?.disconnect();
    this.dockSurface = null;
    this.unwatchTheme?.();
    this.unwatchTheme = null;
    this.authority = null;
    window.removeEventListener("message", this.themeMessage);
    window.removeEventListener("resize", this.resizeCalendarFrame);
    window.visualViewport?.removeEventListener("resize", this.resizeCalendarFrame);
    window.removeEventListener("pagehide", this.pause);
    window.removeEventListener("pageshow", this.resume);
    document.removeEventListener("visibilitychange", this.onDocumentVisibility);
  }

  clear(keepDate = false) {
    if (!keepDate) this.resumeDate = null;
    this.revision++;
    this.frame = null;
    this.phase = null;
    this.epoch = null;
    this.lastTheme = null;
    this.shadowRoot.replaceChildren();
  }

  watchTheme() {
    const authority = window.__russellWallThemeSettingsV1;
    if (authority === this.authority) return;
    this.unwatchTheme?.();
    this.unwatchTheme = null;
    this.authority = authority;
    if (typeof authority?.subscribe === "function") {
      this.unwatchTheme = authority.subscribe(() => this.sendTheme(false));
    }
  }

  sendTheme(force) {
    if (!this.frame || !this.epoch || document.hidden || !this.offsetWidth) return;
    const prefs = window.__russellWallThemeSettingsV1;
    // Consume only an effective two-value result from the Home Display authority.
    // Missing authority leaves the existing Calendar controls and lease in charge.
    const effective = prefs?.get?.()?.effectiveTheme;
    if (effective !== "light" && effective !== "dark") return;
    if (!force && this.lastTheme === effective) return;
    this.lastTheme = effective;
    this.frame.contentWindow.postMessage({type:"russell-wall-theme-state",version:1,
      sessionId:this.epoch,effectiveTheme:effective},location.origin);
  }

  fail(denied) {
    this.clear();
    this.phase = "error";
    const label = document.createElement("p");
    label.setAttribute("role", "status");
    label.textContent = denied ? "Calendar access denied" : "Calendar unavailable";
    const retry = document.createElement("button");
    retry.textContent = "Retry";
    retry.onclick = () => { this.clear(); this.start(); };
    this.shadowRoot.replaceChildren(label, retry);
  }

  async start() {
    if (this.phase || !this.isConnected || document.hidden || !this.current?.user || !this.current.connection.connected) return;
    this.phase = "loading";
    const seq = this.revision;
    const status = document.createElement("p");
    status.setAttribute("role", "status");
    status.textContent = "Loading Calendar…";
    this.shadowRoot.replaceChildren(status);
    try {
      const html = await this.current.callWS({type: DOMAIN + "/view"});
      if (seq !== this.revision) return;
      const frame = document.createElement("iframe");
      frame.title = "Calendar";
      frame.style.cssText = "display:block;width:100%;border:0";
      frame.referrerPolicy = "no-referrer";
      frame.calendarInitialDate = this.resumeDate;
      frame.calendarRememberDate = (day, today) => {
        if (seq === this.revision && frame === this.frame) {
          this.resumeDate = day === today ? null : day;
        }
      };
      frame.calendarRead = async (kind, range = {}) => {
        if (seq !== this.revision || frame !== this.frame || !this.current.connection.connected) throw new Error("Session ended");
        const command = {type: DOMAIN + "/" + kind};
        if (kind === "events") Object.assign(command,{start:range.start,end:range.end});
        else if (kind !== "weather") throw new Error("Unknown Calendar read");
        try {
          const data = await this.current.callWS(command);
          if (seq !== this.revision) throw new Error("Session ended");
          return data;
        } catch (err) {
          if (seq === this.revision && err.code === "unauthorized") this.fail(true);
          throw err;
        }
      };
      this.frame = frame;
      this.phase = "ready";
      // Core builds this document only from a release matching the compiled-in digest.
      frame.srcdoc = html;
      this.shadowRoot.replaceChildren(frame);
      this.resizeCalendarFrame();
    } catch (err) {
      if (seq === this.revision) this.fail(err.code === "unauthorized");
    }
  }
}

if (!customElements.get("russell-wall-calendar")) customElements.define("russell-wall-calendar", RussellWallCalendar);
