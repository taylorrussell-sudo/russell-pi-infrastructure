// Only reviewed local adapter code can supply a model and handle user intent.
let adapter;
export function installAdapter(value) {
  if (adapter) throw Error("Adapter already installed");
  adapter = value;
}
const labels = ["Calendar", "Home", "Music", "Spotify", "wH2O", "Chores"];
const paths = {
  Calendar: "M4 5h16v16H4z M8 3v4m8-4v4M4 10h16m-12 4h2m4 0h2m-8 3h2",
  Home: "M3 10l9-8 9 8v11h-6v-8H9v8H3z",
  Music:
    "M10 18V6l10-3v13M10 18a3.5 2.6 0 1 1-7 0 3.5 2.6 0 1 1 7 0M20 16a3 2.5 0 1 1-6 0 3 2.5 0 1 1 6 0",
  Spotify:
    "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M6 9q7-2 12 1M7 12q5-1.5 10 1M8 15q4-1 8 1",
  Chores: "M9 4H5v17h14V4h-4M9 2h6v4H9zM8 13l3 3 5-6",
  desk: "M5 21h12M9 21l-5-10 7-6 3 2m-4 4 7-7 4 8-3 3zM15 16l-1 2m6-1 1 2",
  patio: "M3 3v18M3 6h11v3m-5 3 3-3h4l3 3-1 8h-8zM9 12h10m-5 3v2",
  fan: "M14 11C21 1 8-1 10 10 0 3-2 16 10 14c-7 10 6 12 4 0 10 7 12-6 0-3ZM14 12a2 2 0 1 0-4 0 2 2 0 1 0 4 0",
  string:
    "M2 4Q12 14 22 4M5 7v3m7-1v5m7-7v3M7 13a2 3 0 1 1-4 0 2 3 0 1 1 4 0M14 17a2 3 0 1 1-4 0 2 3 0 1 1 4 0M21 13a2 3 0 1 1-4 0 2 3 0 1 1 4 0",
  tree: "M12 2 6 10h3l-5 5h4l-5 4h18l-5-4h4l-5-5h3zM12 19v3",
  spark:
    "M9 4q1 8 7 9-6 1-7 8-1-7-7-8 6-1 7-9ZM18 2v7m-3-3.5h6M19 16v5m-2.5-2.5h5",
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5",
  cloud: "M6 19a4 4 0 0 1 0-8 6 6 0 0 1 12 1 3.5 3.5 0 0 1 0 7z",
  systems: "M2 12h5l3-8 4 16 3-8h5",
  heat: "M6 20C12 14 0 10 7 4M12 20C18 14 6 10 13 4M18 20C24 14 12 10 19 4",
  leave: "M11 3H4v18h7M9 12h12m-5-5 5 5-5 5",
  snow: "M12 2v20M3 7l18 10M3 17 21 7M9 4l3 3 3-3M9 20l3-3 3 3",
  plug: "M8 3v5m8-5v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v5",
  more: "M3 12h1m7.5 0h1m7.5 0h1",
};
function icon(key) {
  if (key === "wH2O")
    return `<svg viewBox="0 0 60 60" aria-hidden="true">
  <path d="M4 48 21 23 29 35 41 9 57 48Z" fill="none" stroke="currentColor" stroke-width="2.7" stroke-linejoin="round"/>
  <path d="m34 24 7-15 7 17-7-5Z" fill="currentColor"/>
  <path d="M6 53h49" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
</svg>`;
  return `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${key === "more" ? 3 : 1.7}" stroke-linejoin="round" stroke-linecap="round"><path d="${paths[key] || paths.cloud}"/></svg>`;
}
const base = /* css */ `
  :host {
    display: block;
    color-scheme: dark;
    --page: #17231f;
    --text: #f7f7ee;
    --card: #24332e;
    --tile: #32453e;
    --muted: #bacbc3;
    --accent: #a6dcbe;
    --on: #486651;
    --gold: #ffda88;
    --edge: #ffffff1a;
    --dock: #202d29;
    --size: clamp(14px, 1.06vw, 20px);
  }
  :host([light]) {
    color-scheme: light;
    --page: #f4f1e9;
    --text: #273c36;
    --card: #fffcf6;
    --tile: #e9ebe3;
    --muted: #556961;
    --accent: #316653;
    --on: #f7dfac;
    --gold: #8b4d12;
    --edge: #2446381c;
    --dock: #fffcf6;
  }
  * {
    box-sizing: border-box;
    min-width: 0;
  }
  svg {
    width: 1.45em;
    height: 1.45em;
    flex: none;
  }
  button,
  a {
    font: inherit;
    color: inherit;
    cursor: pointer;
    min-height: 44px;
    min-width: 44px;
    border: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0.55em;
    background: var(--tile);
    border-radius: 0.85em;
    padding: 0.55em 0.85em;
    text-decoration: none;
    touch-action: manipulation;
  }
  :focus-visible {
    outline: 3px solid currentColor;
    outline-offset: -4px;
  }
  button:disabled {
    cursor: default;
    opacity: 0.65;
  }
  button:active:not(:disabled),
  a:active {
    filter: brightness(0.9);
  }
`;
function watchTheme(card) {
  const authority = window.__russellWallThemeSettingsV1;
  if (card.authority === authority) return;
  card.stop?.();
  card.authority = authority;
  card.stop = authority?.subscribe?.(card.refresh);
}
// Preserve only the two known bare kiosk flags across dashboard navigation.
function dockURL(path) {
  const query = new URLSearchParams(location.search);
  const flags = ["kiosk", "cache"].filter((key) => query.get(key) === "");
  return flags.length ? path + "?" + flags.join("&") : path;
}

// These two first-party cards calculate viewport height for the legacy dock.
// Bound only their direct frame to the actual V7 content row. A scoped sheet
// also covers replacement frames after a reconnect, without touching srcdoc.
const frameBounds = new CSSStyleSheet();
frameBounds.replaceSync(":host > iframe { max-height: 100%; }");
// Mountain's documented overlay inset is for a dock *inside* the frame.
// Only the loopback loader delegates to the saved HA iframe. Keep the stored
// configuration, any unrelated fragment, and all navigation options intact.
function panelCard(card) {
  if (
    location.origin !== "http://127.0.0.1:8123" ||
    card.type !== "custom:russell-wall-whitewater" ||
    card.kiosk_card?.type !== "iframe"
  )
    return card;
  const kiosk = card.kiosk_card;
  if (
    typeof kiosk.url !== "string" ||
    !kiosk.url ||
    /#(?!$|dock-clearance=\d{1,3}$)/.test(kiosk.url)
  )
    return card;
  const url = kiosk.url.split("#")[0] + "#dock-clearance=0";
  return { ...card, kiosk_card: { ...kiosk, url } };
}

class Wall extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.refresh = () => {
      if (!this.isConnected) return;
      watchTheme(this);
      const theme =
        window.__russellWallThemeSettingsV1?.get?.()?.effectiveTheme;
      this.toggleAttribute("light", theme === "light");
      // DOMRects and visualViewport offsets share layout viewport coordinates.
      // HA may already have padded its view for the toolbar and safe areas.
      const box = this.getBoundingClientRect();
      const vp = window.visualViewport;
      const y = vp?.offsetTop ?? 0;
      const height = vp?.height ?? innerHeight;
      if (!height || !box.width) return;
      const top = box.top - y;
      const home = this.child?.matches("russell-home-layout-v7-card");
      if (home) {
        const style = getComputedStyle(this);
        const header = parseFloat(style.getPropertyValue("--header-height"));
        const safe =
          parseFloat(
            style.getPropertyValue("--safe-top") ||
              style.getPropertyValue("--safe-area-inset-top"),
          ) || 0;
        this.child.toggleAttribute(
          "native-title",
          header > 0 && box.top >= safe + header,
        );
      }
      const px = (name, n) => {
        const value = n + "px";
        if (this.style.getPropertyValue(name) !== value)
          this.style.setProperty(name, value);
      };
      px("--available", Math.max(0, Math.floor(height - top)));
      px("--covered-top", top);
      px("--covered-left", Math.max(0, box.left));
      px("--covered-right", Math.max(0, innerWidth - box.right));
      for (const link of this.shadowRoot.querySelectorAll("a")) {
        if (link.pathname === location.pathname) {
          if (!link.hasAttribute("aria-current"))
            link.setAttribute("aria-current", "page");
        } else link.removeAttribute("aria-current");
      }
    };
  }
  boundFrame() {
    const child = this.child;
    if (!child?.matches("russell-wall-calendar,russell-wall-whitewater"))
      return;
    const root = child.shadowRoot;
    if (!root) {
      if (!customElements.get(child.localName))
        customElements.whenDefined(child.localName).then(() => {
          if (this.isConnected && this.child === child) this.boundFrame();
        });
      return;
    }
    if (!root.adoptedStyleSheets.includes(frameBounds))
      root.adoptedStyleSheets = [...root.adoptedStyleSheets, frameBounds];
    // Whitewater delegates the native loopback view to HA in its light DOM.
    // Only the transient panel copy is adjusted. HA owns the actual iframe.
    let nativeObserver;
    if (
      child.matches("russell-wall-whitewater") &&
      location.origin === "http://127.0.0.1:8123"
    ) {
      const fitNative = () => {
        const frame = child.querySelector(":scope > hui-iframe-card");
        if (frame) frame.layout = "panel";
      };
      nativeObserver = new MutationObserver(fitNative);
      nativeObserver.observe(child, { childList: true });
      fitNative();
    }
    this.releaseBounds = () => {
      nativeObserver?.disconnect();
      root.adoptedStyleSheets = root.adoptedStyleSheets.filter(
        (s) => s !== frameBounds,
      );
    };
  }
  setConfig({ routes, card }) {
    if (
      !Array.isArray(routes) ||
      routes.length !== 6 ||
      new Set(routes).size !== 6 ||
      !routes.every((route) =>
        /^\/wall-integration-test\/[a-zA-Z0-9_-]+$/.test(route),
      ) ||
      !card
    )
      throw Error("Supply six reviewed paths and one content card");
    return this.mount(routes, card);
  }
  async mount(routes, card) {
    const token = (this.token = Symbol());
    const helpers = await window.loadCardHelpers();
    if (token !== this.token) return;
    this.releaseBounds?.();
    this.releaseBounds = null;
    this.shadowRoot.innerHTML = `<style>${base}

  .shell {
    display: grid;
    grid-template-rows: minmax(0, 1fr) auto;
    --top: var(--safe-top, var(--safe-area-inset-top, env(safe-area-inset-top, 0px)));
    --bottom: var(--safe, var(--safe-area-inset-bottom, env(safe-area-inset-bottom, 0px)));
    --reserved: var(--view-container-inset-bottom, 0px);
    /* Paint through HA's reserved safe area without adding to its layout. */
    --left: min(var(--covered-left, 0px), var(--view-container-inset-left, 0px));
    --right: min(var(--covered-right, 0px), var(--view-container-inset-right, 0px));
    margin: 0 calc(-1 * var(--right)) calc(-1 * var(--reserved)) calc(-1 * var(--left));
    height: max(0px, calc(var(--available, 100dvh) - var(--view-container-padding-bottom, 0px)));
    padding-top: max(0px, var(--top) - var(--covered-top, 0px));
    padding-bottom: max(var(--bottom), var(--reserved));
    padding-left: calc(var(--left) + max(0px, var(--safe-area-inset-left, env(safe-area-inset-left, 0px)) - var(--covered-left, 0px)));
    padding-right: calc(var(--right) + max(0px, var(--safe-area-inset-right, env(safe-area-inset-right, 0px)) - var(--covered-right, 0px)));
    background: var(--wall-surround, var(--page));
  }
  /* Select by mounted card, independent of private route names. Only the
     shell and dock consume these colours. No frame reads or theme writes. */
  .shell:has(> main > russell-wall-whitewater) {
    --wall-surround: #0d1b28;
    --wall-dock: #15283a;
    --wall-line: #324d63;
    --wall-muted: #b5cadd;
    --wall-active: #89d9ff;
    --wall-label: #0e1e30;
  }
  :host([light]) .shell:has(> main > russell-wall-whitewater) {
    --wall-surround: #eaf1f6;
    --wall-dock: #fff;
    --wall-line: #ccdce7;
    --wall-muted: #455f74;
    --wall-active: #00668f;
    --wall-label: #fff;
  }
  .shell:has(> main > :is(russell-music-v01-card, russell-music-v02-card)) {
    --wall-surround: #191e19;
    --wall-dock: #222922;
    --wall-line: #39443a;
    --wall-muted: #bfc8b8;
    --wall-active: #becfae;
    --wall-label: #1d2e1c;
  }
  .shell:has(> main > :is(russell-music-v01-card, russell-music-v02-card)[data-resolved-theme="light"]) {
    --wall-surround: #f2f0e9;
    --wall-dock: #fbfaf5;
    --wall-line: #dedfd3;
    --wall-muted: #575f52;
    --wall-active: #40593d;
    --wall-label: #fffdf5;
  }
  .shell:has(> main > hui-iframe-card) {
    --wall-surround: #101010;
    --wall-dock: #202020;
    --wall-line: #383838;
    --wall-muted: #bfbfbf;
    --wall-active: #e4e4e4;
    --wall-label: #101010;
  }
  .shell:has(> main > russell-chores-family) {
    --wall-surround: var(--primary-background-color, #f4f5f1);
    --wall-dock: var(--card-background-color, #fff);
    --wall-line: var(--divider-color, #dce2da);
    --wall-active: var(--primary-text-color, #202721);
    --wall-muted: color-mix(in srgb, var(--wall-active) 80%, var(--wall-dock));
    --wall-label: var(--wall-dock);
  }
  main {
    overflow: auto;
    contain: paint;
    container-type: size;
    overscroll-behavior: contain;
  }
  /* Both applications expose their own viewport hooks. The dock occupies
     a separate grid row, so neither needs any internal dock clearance. */
  main > :is(russell-music-v01-card, russell-music-v02-card) {
    --russell-music-host-inset: calc(100svh - 100cqh);
    --russell-music-dock-clearance: 0px;
  }
  main > russell-chores-family {
    --russell-chores-viewport-height: 100cqh;
    --russell-dock-clearance: 0px;
  }
  main > :is(russell-wall-calendar, russell-wall-whitewater) {
    height: 100%;
  }
  main > hui-iframe-card, main > russell-wall-whitewater > hui-iframe-card {
    display:block;
    height:100%;
    max-height:100%;
  }
  nav {
    display: flex;
    justify-self: center;
    width: min(100%, 60em);
    margin: 1em auto 1.5em;
    padding: 0.48em;
    border-radius: 1.65em;
    background: var(--wall-dock, var(--dock));
    color: var(--wall-muted, var(--muted));
    box-shadow:
      0 6px 22px #0002,
      inset 0 0 0 1px var(--wall-line, var(--edge));
    font:
      500 clamp(14px, 0.95vw, 18px) / 1.2 Inter,
      system-ui,
      sans-serif;
  }
  a {
    flex: 1;
    flex-direction: column;
    background: none;
    gap: 0.28em;
    padding: 0.54em 0.1em;
    border-radius: 1.2em;
  }
  a[aria-current] {
    background: var(--wall-active, var(--on));
    color: var(--wall-label, var(--text));
  }
  :host([light]) a[aria-current] {
    background: var(--wall-active, #cce5d4);
  }
  @media (max-width: 950px), (max-height: 640px) {
    nav {
      margin: 6px auto;
      padding: 4px;
      font-size: clamp(10px, 2.8vw, 13px);
    }
    a {
      padding: 5px 0;
    }
    svg {
      width: 22px;
      height: 22px;
    }
  }
</style><div class="shell"><main></main><nav aria-label="Wall">${labels.map((name, i) => `<a href="${dockURL(routes[i])}">${icon(name)}${name}</a>`).join("")}</nav></div>`;
    this.child = helpers.createCardElement(panelCard(card));
    if (this.child.matches("hui-iframe-card")) this.child.layout = "panel";
    if (this.current) this.child.hass = this.current;
    this.shadowRoot.querySelector("main").append(this.child);
    if (this.isConnected) this.boundFrame();
    this.shadowRoot.querySelector("nav").onclick = (e) => {
      const link = e.target.closest("a");
      if (!link || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      if (location.pathname !== link.pathname) {
        history.pushState(null, "", dockURL(link.pathname));
        window.dispatchEvent(new Event("location-changed"));
      }
    };
    this.refresh();
  }
  set hass(hass) {
    this.current = hass;
    if (this.child) this.child.hass = hass;
  }
  connectedCallback() {
    this.boundFrame();
    this.events = new AbortController();
    const schedule = () => {
      if (this.frameRequest) return;
      this.frameRequest = requestAnimationFrame(() => {
        this.frameRequest = 0;
        this.refresh();
      });
    };
    // Responsive panel reflow can move the shell without a window resize.
    this.resize = new ResizeObserver(schedule);
    const parent = this.parentElement ?? this.getRootNode().host;
    if (parent) this.resize.observe(parent);
    for (const [node, event] of [
      [window, "resize"],
      [window, "pageshow"],
      [window, "location-changed"],
      [window, "popstate"],
      [document, "visibilitychange"],
      [window.visualViewport, "resize"],
      [window.visualViewport, "scroll"],
    ])
      node?.addEventListener(event, schedule, {
        signal: this.events.signal,
      });
    watchTheme(this);
    schedule();
  }
  disconnectedCallback() {
    this.stop?.();
    this.stop = this.authority = null;
    this.releaseBounds?.();
    this.releaseBounds = null;
    this.events.abort();
    this.resize.disconnect();
    cancelAnimationFrame(this.frameRequest);
    this.frameRequest = 0;
  }
}
customElements.define("russell-wall-v7", Wall);
const devices = [
  ["desk", "Desk Lights"],
  ["patio", "Patio Lights"],
  ["fan", "Bathroom Fan"],
  ["string", "Christmas Lights"],
  ["tree", "Christmas Tree"],
  ["spark", "Kids Twinkly"],
];
const escape = (value) =>
  String(value ?? "Unavailable")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const number = (value, unit = "") =>
  Number.isFinite(value) ? value + unit : "—";
function button(id, label, content, enabled = true, css = "") {
  return `<button type="button" class="${css}" data-action="${id}" aria-label="${escape(label)}" ${enabled ? "" : "disabled"}>${content}</button>`;
}
function tile([key, name], state) {
  const known = typeof state?.on === "boolean" && !state.stale;
  const status = state?.partial
    ? "Partial"
    : known
      ? state.on
        ? "On" +
          (Number.isFinite(state.percent) ? " · " + state.percent + "%" : "")
        : "Off"
      : state?.stale
        ? "Stale"
        : "Unavailable";
  if (key === "string") {
    const manage = !!state?.details && known;
    const hint = manage ? " · Manage" : "";
    return `<div class="tile ${known && state.on ? "on" : ""}">
      ${button(
        "info-string",
        name + " " + status + hint,
        icon(key) + `<span>${name}<small>${status}${hint}</small></span>`,
        manage,
        "toggle",
      )}</div>`;
  }
  return `<div class="tile ${known && state.on ? "on" : ""}">
 ${button("toggle-" + key, name + " " + status, icon(key) + `<span>${name}<small>${status}</small></span>`, known && state.enabled !== false, "toggle")}
 ${state?.details ? button("info-" + key, name + " details", icon("more"), true, "plain") : ""}</div>`;
}
function sauna(s) {
  if (!s) return "";
  const active = ["Heating", "Target reached"].includes(s.state);
  const valid = active || s.state === "Off";
  const progress =
    active &&
    Number.isFinite(s.temperature) &&
    Number.isFinite(s.target) &&
    s.target > 0;
  return `<section class="sauna ${active ? "hot" : ""}">
 <div class="row"><h2>${icon("heat")} Sauna</h2><strong>${escape(s.state)}</strong></div>
 <div class="row">${valid ? `<b>${number(s.temperature, "°C")}</b>` : ""}
 ${progress ? `<progress aria-label="Temperature relative to target" value="${s.temperature}" max="${s.target}"></progress>` : ""}
 <span>${active ? "Target " + number(s.target, "°C") : valid ? "Heater off" : "Check details"}</span>
 ${button("sauna", "Sauna details", "Details")}</div></section>`;
}
function next(c, direction) {
  if (
    ![c.target, c.step, c.min, c.max].every(Number.isFinite) ||
    c.step <= 0 ||
    c.target < c.min ||
    c.target > c.max ||
    c.stale ||
    c.adjustable === false
  )
    return;
  const value = Number((c.target + c.step * direction).toFixed(6));
  if (value >= c.min && value <= c.max) return value;
}
function climate(c) {
  const indoor = number(c.indoor, "°C"),
    mode = escape(c.status);
  const target = number(c.target, "°");
  return `<section class="climate">
 ${button("climate", `Thermostat details, indoors ${indoor}, ${c.status ?? "Unavailable"}, target ${target}`, `<span class="heading">Climate<span class="phone"> · ${indoor}</span></span><small><span class="phone">Indoors · </span>${mode}</small>`, !!c.details, "plain")}
 <div class="thermostat"><div class="dial"><svg viewBox="0 0 200 160" aria-hidden="true"><path d="M26 152 A90 90 0 1 1 174 152" fill="none" stroke="var(--tile)" stroke-width="10" stroke-linecap="round"/><path d="M26 152 A90 90 0 0 1 126 14" fill="none" stroke="var(--gold)" stroke-width="10" stroke-linecap="round"/></svg><b>${indoor}</b><small>Indoors</small></div>
 <div class="set"><small>Target</small><div class="row">
 ${button("minus", "Decrease target", "−", next(c, -1) != null)}<b aria-live="polite">${target}</b>${button("plus", "Increase target", "+", next(c, 1) != null)}</div></div></div></section>`;
}
function vehicle(v, charger, art) {
  const bad = v.stale || v.conflict || !v.status;
  const battery =
    !bad && Number.isFinite(v.battery) && v.battery >= 0 && v.battery <= 100
      ? v.battery
      : null;
  const status = v.conflict
    ? "Conflicting data"
    : v.stale
      ? "Stale data"
      : escape(v.status);
  const image =
    !v.originalImage &&
    typeof art === "string" &&
    /^\/local\/[\w/-]+\.(png|webp|jpg)$/i.test(art)
      ? `<img alt="Black IONIQ 5" src="${art}">`
      : "";
  return `<section class="car">
 <div class="row"><h2>IONIQ 5</h2><span>${status}</span></div>
 <div class="metrics"><div><div class="readout"><b>${number(battery, "%")}</b> ${bad ? "—" : number(v.range, " km")}</div>
 <div class="track"><div style="width:${battery ?? 0}%"></div></div></div>${image}</div>
 <div class="charger">${icon("plug")} Grizzl-E · ${charger.conflict ? "Conflicting data" : charger.stale ? "Stale data" : escape(charger.status) + " · " + number(charger.power, " kW")}</div>
 <div class="actions">${button("warm", "Warm cabin", icon("heat") + "Warm cabin", !!v.warm && !bad)}${button("frost", "Frost trial", icon("snow") + "Frost trial", !!v.frost && !bad)}</div></section>`;
}
function clock() {
  const now = new Date();
  return (
    now.toLocaleDateString("en-US", {
      weekday: "long",
      month: "long",
      day: "numeric",
    }) +
    " · " +
    now
      .toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })
      .toLowerCase()
  );
}
function view(m) {
  const warning = m.radon?.abnormal === true && !m.radon.stale;
  return `<header><h1>Home</h1><time>${clock()}</time>
 <div class="outside">${Number.isFinite(m.outside) ? icon(m.sunny ? "sun" : "cloud") : ""}${number(m.outside, "°C")}<span>outside</span></div>
 ${button("display", "Display settings", icon("sun") + "<span>Display</span>" + (warning ? '<i class="phone">!</i>' : ""))}
 ${button("systems", "Systems", icon("systems") + (warning ? "Check fan" : "Systems"))}</header>
 <article class="${m.sauna ? "" : "hiddenSauna"}">
 <section class="favourites"><h2>Favourites</h2>
 <div class="tiles">${devices.map((d) => tile(d, m.devices?.[d[0]])).join("")}</div>
 ${button("departure", "Morning Departure", icon("leave") + "Morning Departure", !!m.departure, "primary")}</section>
 ${sauna(m.sauna)}
 ${climate(m.climate?.stale ? { status: "Stale data" } : (m.climate ?? {}))}
 ${vehicle(m.vehicle ?? {}, m.charger ?? {}, m.art)}</article>`;
}
function scheduleField(name, label, value) {
  return `<label>${label}<select name="${name}">${Array.from(
    { length: 96 },
    (_, i) => {
      const time =
        String(Math.floor(i / 4)).padStart(2, "0") +
        ":" +
        String((i % 4) * 15).padStart(2, "0");
      return `<option ${time === value ? "selected" : ""}>${time}</option>`;
    },
  ).join("")}</select></label>`;
}
class Home extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>${base}${styles}</style><div class="page"></div><dialog aria-labelledby="title"></dialog>`;
    this.page = this.shadowRoot.querySelector(".page");
    this.resumeArt = () => {
      const art = this.artwork;
      if (
        art?.retryAt &&
        Date.now() >= art.retryAt &&
        !document.hidden &&
        this.isConnected &&
        this.model.art === art.src
      )
        this.loadArtwork(art);
    };
    this.dialog = this.shadowRoot.querySelector("dialog");
    this.dialog.addEventListener("cancel", () => {
      this.panel = null;
    });
    this.shadowRoot.addEventListener("click", (e) => {
      const el = e.target.closest("button");
      if (el && !el.disabled && e.isTrusted)
        this.clickAction(el.dataset.action);
    });
    this.refresh = () => {
      clearTimeout(this.timer);
      if (
        document.hidden &&
        ["departure", "group", "warm", "frost"].includes(this.panel)
      )
        this.dialog.close();
      if (!this.isConnected || document.hidden) return;
      watchTheme(this);
      this.toggleAttribute(
        "light",
        window.__russellWallThemeSettingsV1?.get?.()?.effectiveTheme ===
          "light",
      );
      this.update();
      this.timer = setTimeout(this.refresh, 60000 - (Date.now() % 60000));
    };
  }
  setConfig(config) {
    this.dialog.close();
    this.clearArtwork();
    this.binding = undefined;
    if (this.isConnected) this.update();
    if (typeof adapter === "function")
      this.binding = adapter(config.bindings, this);
    this.snapshot = null;
    if (this.isConnected) this.update();
  }
  get adapter() {
    return typeof adapter === "function" ? this.binding : adapter;
  }
  listen() {
    const next = this.current?.connection;
    if (next === this.channel) return;
    this.channel?.removeEventListener?.("disconnected", this.refresh);
    this.channel?.removeEventListener?.("ready", this.refresh);
    this.channel = next;
    next?.addEventListener?.("disconnected", this.refresh);
    next?.addEventListener?.("ready", this.refresh);
  }
  connectedCallback() {
    this.listen();
    watchTheme(this);
    document.addEventListener("visibilitychange", this.refresh);
    window.addEventListener("pageshow", this.refresh);
    window.addEventListener("online", this.resumeArt);
    window.addEventListener("pageshow", this.resumeArt);
    document.addEventListener("visibilitychange", this.resumeArt);
    this.refresh();
    this.resumeArt();
  }
  disconnectedCallback() {
    this.dialog.close();
    this.channel?.removeEventListener?.("disconnected", this.refresh);
    this.channel?.removeEventListener?.("ready", this.refresh);
    this.channel = null;
    clearTimeout(this.timer);
    this.stop?.();
    this.stop = this.authority = null;
    document.removeEventListener("visibilitychange", this.refresh);
    window.removeEventListener("pageshow", this.refresh);
    window.removeEventListener("online", this.resumeArt);
    window.removeEventListener("pageshow", this.resumeArt);
    document.removeEventListener("visibilitychange", this.resumeArt);
    clearTimeout(this.artTimer);
  }
  set hass(value) {
    if (
      this.current?.user !== value.user ||
      (this.binding && !value.connection?.connected) ||
      this.current?.connection !== value.connection
    )
      this.dialog.close();
    this.current = value;
    if (this.isConnected) {
      this.listen();
      this.update();
    }
  }
  update() {
    // Never leave last-known controls enabled if the input projection fails.
    this.model = {};
    if (this.current?.user && this.current.connection?.connected !== false) {
      try {
        this.model = this.adapter?.read(this.current) ?? {};
      } catch {
        this.dialog.close();
      }
    }
    if (
      (["warm", "frost"].includes(this.panel) &&
        !this.model.vehicle?.[this.panel]) ||
      (this.panel === "departure" && !this.model.departure) ||
      (this.panel === "group" && !this.model.group)
    )
      this.dialog.close();
    const snapshot =
      JSON.stringify(this.model) + Math.floor(Date.now() / 60000);
    if (snapshot === this.snapshot) return;
    this.snapshot = snapshot;
    const html = view(this.model);
    if (this.dialog.open && ["systems", "sauna", "group"].includes(this.panel))
      this.open(this.panel);
    if (html === this.last && this.lastArt === this.model.art) return;
    const hadSource = this.lastArt;
    this.lastArt = this.model.art;
    this.last = html;
    const focus = this.shadowRoot.activeElement?.dataset.action;
    this.page.innerHTML = html;
    const src = this.model.vehicle?.originalImage && this.model.art;
    // A temporary loss of HA state clears the rendered view, but must not
    // reset a failed request's cooldown or start a second in-flight request.
    if (src && this.artwork && this.artwork.src !== src) this.clearArtwork();
    if (src) {
      if (!this.artwork) {
        this.artwork = { src, attempts: 0 };
        this.loadArtwork(this.artwork);
      } else if (this.artwork.ready) this.placeArtwork(this.artwork.image);
      else if (!hadSource) this.resumeArt();
    } else {
      const local = this.page.querySelector(".metrics img");
      local?.addEventListener("error", () => local.remove(), { once: true });
    }
    if (focus && !this.dialog.open)
      this.page
        .querySelector(`[data-action="${focus}"]`)
        ?.focus({ preventScroll: true });
  }
  clearArtwork() {
    clearTimeout(this.artTimer);
    this.artwork = null;
  }
  placeArtwork(image) {
    const slot = document.createElement("span");
    slot.className = "art";
    slot.append(image);
    this.page.querySelector(".metrics").append(slot);
  }
  loadArtwork(art) {
    clearTimeout(this.artTimer);
    art.retryAt = 0;
    art.attempts++;
    const image = new Image();
    art.image = image;
    image.alt = "Black IONIQ 5";
    image.crossOrigin = "anonymous";
    image.referrerPolicy = "no-referrer";
    const failed = () => {
      if (art !== this.artwork || image !== art.image) return;
      art.image = null;
      // One delayed retry. Further attempts require a real lifecycle event
      // after cooldown. A sensor change or minute tick never retries.
      const delay = art.attempts === 1 ? 30000 : 300000;
      art.retryAt = Date.now() + delay;
      if (art.attempts === 1 && this.isConnected)
        this.artTimer = setTimeout(this.resumeArt, delay);
    };
    image.onerror = failed;
    image.onload = async () => {
      try {
        await image.decode();
      } catch {
        failed();
        return;
      }
      if (art !== this.artwork || image !== art.image) return;
      if (!image.naturalWidth || !image.naturalHeight) return failed();
      art.ready = true;
      if (this.model.art === art.src) this.placeArtwork(image);
    };
    image.src = art.src;
  }
  open(id) {
    const m = this.model;
    const prefs = id === "display" ? this.adapter?.preferences?.() : null;
    const vehiclePrompt = ["warm", "frost"].includes(id)
      ? [
          id === "warm" ? "Warm cabin" : "Frost trial",
          '<p>Run vehicle preconditioning? Vehicle operation is unverified.</p><div class="actions">' +
            button("close", "Cancel", "Cancel") +
            button(
              "confirm-vehicle",
              "Confirm vehicle request",
              "Confirm",
              !!m.vehicle?.[id],
              "primary",
            ) +
            "</div>",
        ]
      : null;
    const content =
      vehiclePrompt ??
      {
        group: [
          "Christmas Lights",
          (m.group ?? [])
            .map(
              (item, i) =>
                `<p>${button("member-" + i, item.label, escape(item.label) + " · " + item.status, item.enabled)}</p>`,
            )
            .join("") +
            button(
              "christmas",
              "Run Christmas Lights",
              "Run Christmas Lights",
              m.christmas === true,
            ),
        ],
        departure: [
          "Morning Departure",
          `<p>Run the morning routine? Vehicle preconditioning is unverified. Check the vehicle before leaving.</p><div class="actions">${button("close", "Cancel", "Cancel")}${button("confirm", "Confirm departure", "Confirm", !!m.departure, "primary")}</div>`,
        ],
        sauna: [
          "Sauna",
          `<p>${escape(m.sauna?.state)}</p><p>${escape(m.sauna?.detail)}</p><p>Read only · No heater controls</p>`,
        ],
        systems: [
          "Systems",
          `<p>Radon fan · ${m.radon?.stale ? "Stale data" : escape(m.radon?.status)}</p>`,
        ],
        display: [
          "Display",
          `<p>Appearance on this browser</p>
 ${
   prefs
     ? `<div class="actions">${["light", "dark", "auto"].map((mode) => button(mode, mode, mode[0].toUpperCase() + mode.slice(1), true, prefs.mode === mode ? "primary" : "")).join("")}</div>
 <h3>Auto schedule</h3>
 <form>${scheduleField("light", "Light starts", prefs.light)}${scheduleField("dark", "Dark starts", prefs.dark)}
 <p role="alert"></p><div class="actions">${button("reset", "Reset defaults", "Reset defaults")}${button("save", "Save schedule", "Save", true, "primary")}</div></form>`
     : "Theme settings unavailable"
 }
 <p>These preferences don’t change the physical wall monitor or its sleep schedule.</p>
 ${button("systems", "Systems", "Systems" + (m.radon?.abnormal && !m.radon.stale ? " · Check fan" : ""))}`,
        ],
        error: [
          "Unavailable",
          "<p>Couldn’t complete this action. Check the current state before trying again.</p>",
        ],
      }[id];
    this.panel = id;
    this.dialog.innerHTML = `<div class="row"><h2 id="title">${content[0]}</h2>${button("close", "Close", "×")}</div>${content[1]}`;
    if (!this.dialog.open) this.dialog.showModal();
    else this.dialog.querySelector("button").focus();
  }
  async clickAction(id) {
    if (id === "close") {
      this.panel = null;
      return this.dialog.close();
    }
    if (id === "info-string" && this.model.group) return this.open("group");
    if (["display", "departure", "sauna", "systems"].includes(id))
      return this.open(id);
    if (this.pending || !this.adapter || !this.isConnected || document.hidden)
      return;
    if (this.adapter.vehiclePanel && ["warm", "frost"].includes(id)) {
      if (!this.dialog.open && this.model.vehicle?.[id]) this.open(id);
      return;
    }
    this.pending = true;
    try {
      if (["light", "dark", "auto", "reset", "save"].includes(id)) {
        const prefs = this.adapter.preferences();
        if (id === "save") {
          const form = this.dialog.querySelector("form");
          const { light, dark } = Object.fromEntries(new FormData(form));
          if (light === dark) {
            this.dialog.querySelector("[role=alert]").textContent =
              "Choose different start times.";
            return;
          }
          await this.adapter.save({ ...prefs, light, dark });
        } else
          await this.adapter.save(
            id === "reset" ? null : { ...prefs, mode: id },
          );
        this.open("display");
        return;
      }
      let target;
      if (id === "confirm") {
        if (
          !this.dialog.open ||
          this.panel !== "departure" ||
          !this.model.departure
        )
          return;
      } else if (id === "minus" || id === "plus") {
        target = next(this.model.climate ?? {}, id === "plus" ? 1 : -1);
        if (target == null) return;
      }
      const operation = this.adapter.intent(id, target, this.current);
      if (id === "confirm") this.dialog.close();
      await operation;
      this.update();
    } catch {
      if (this.isConnected) this.open("error");
    } finally {
      this.pending = false;
    }
  }
}
const styles = /* css */ `
  :host {
    height: 100%;
    container: home / size;
    background: var(--page);
    color: var(--text);
    font:
      500 max(min(var(--size), 1.9vh), 0.875rem) / 1.25 Inter,
      system-ui,
      sans-serif;
  }
  .page {
    --gap: min(1.1cqw, 2.2cqh);
    --pad: min(1.5cqw, 3cqh);
    display: flex;
    flex-direction: column;
    gap: var(--gap);
    height: 100%;
    padding: min(32px, 3.4cqh) 2.08cqw 0;
  }
  header,
  .row,
  .outside,
  .actions,
  h2,
  .charger,
  .readout,
  .metrics {
    display: flex;
    align-items: center;
    gap: 0.75em;
  }
  header {
    gap: 1em;
  }
  .row,
  .metrics {
    justify-content: space-between;
  }
  h1,
  h2,
  h3 {
    margin: 0;
    font-weight: 650;
    letter-spacing: -0.025em;
  }
  h1 {
    margin-right: auto;
    font-size: 2.1em;
  }
  h2,
  .heading {
    font-size: 1.35em;
    font-weight: 650;
    gap: 0.5em;
  }
  small {
    display: block;
    color: var(--muted);
    font-size: 0.96em;
    font-weight: 450;
  }
  time {
    color: var(--muted);
  }
  .outside {
    gap: 0.3em;
    margin: 0 0.5em;
  }
  header button {
    background: var(--card);
  }
  article {
    flex: 1;
    display: grid;
    gap: var(--gap);
    grid-template-columns: 1.18fr 1fr;
    grid-template-rows: minmax(13em, 350fr) minmax(7em, 226fr) minmax(8em, 185fr);
    grid-template-areas: "f c" "f v" "s v";
  }
  .hiddenSauna {
    grid-template-areas: "f c" "f v" "f v";
  }
  section {
    background: var(--card);
    border-radius: 1.4em;
    padding: var(--pad);
    box-shadow: 0 5px 16px #0000000a;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }
  .favourites {
    grid-area: f;
    gap: var(--gap);
  }
  .tiles {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    grid-auto-rows: 1fr;
    gap: 0.8em;
    flex: 1;
  }
  .tile {
    display: flex;
    align-items: center;
    background: var(--tile);
    border-radius: 0.95em;
  }
  .on {
    background: var(--on);
  }
  .on svg,
  .dial path:last-child {
    color: var(--gold);
  }
  .on small {
    color: inherit;
  }
  .plain,
  .toggle {
    background: none;
    padding: 0;
  }
  .toggle {
    flex: 1;
    height: 100%;
    padding: 0.6em 0 0.6em 1em;
    justify-content: flex-start;
    text-align: left;
    gap: 0.85em;
    font-size: 1.33em;
    font-weight: 600;
    letter-spacing: -0.02em;
  }
  .toggle small {
    font-size: 0.76em;
    margin-top: 0.18em;
  }
  .toggle svg {
    color: var(--accent);
  }
  .on .toggle svg {
    color: var(--gold);
  }
  .tile .plain {
    width: 3em;
    height: 100%;
  }
  .primary {
    background: var(--accent);
    color: var(--page);
    font-weight: 650;
  }
  .favourites .primary {
    min-height: 3.1em;
    font-size: 1.2em;
  }
  .sauna {
    grid-area: s;
    background: #33312a;
    border: 1px solid #65533f;
    color: #e0c8ac;
  }
  .hot {
    background: linear-gradient(110deg, #463729, #392e26);
    border-color: #9b7349;
  }
  .sauna strong,
  .sauna svg {
    color: #ffce96;
  }
  .sauna h2,
  .sauna b {
    color: var(--text);
  }
  .sauna .row {
    padding-bottom: 4px;
  }
  .sauna button {
    background: #ffffff0f;
    box-shadow: inset 0 0 0 1px currentColor;
  }
  progress {
    width: auto;
    flex: 1;
    height: 10px;
    appearance: none;
    border: 0;
    background: #a47c5444;
    border-radius: 1em;
    overflow: hidden;
  }
  progress::-webkit-progress-bar {
    background: transparent;
  }
  progress::-webkit-progress-value {
    background: #efb36f;
  }
  progress::-moz-progress-bar {
    background: #efb36f;
  }
  :host([light]) .sauna {
    background: #f8ebd9;
    color: #764418;
    border-color: #dfc49f;
  }
  :host([light]) .hot {
    background: linear-gradient(110deg, #ffebcc, #ffdfb5);
  }
  :host([light]) .sauna :is(strong, svg) {
    color: #854309;
  }
  b {
    font-size: 2.6em;
    font-weight: 600;
    letter-spacing: -0.04em;
  }
  .climate {
    grid-area: c;
  }
  .climate > .plain {
    justify-content: space-between;
    text-align: left;
  }
  .thermostat {
    display: flex;
    align-items: center;
    justify-content: space-around;
    flex: 1;
  }
  .dial {
    position: relative;
    display: grid;
    align-content: center;
    text-align: center;
    width: 45%;
    height: 100%;
    padding-top: 1em;
  }
  .dial svg {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
  }
  .set {
    text-align: center;
  }
  .set .row {
    margin-top: 0.7em;
  }
  .set button {
    font-size: 1.8em;
    width: 1.95em;
    height: 1.95em;
    padding: 0;
    border-radius: 50%;
    color: var(--accent);
  }
  .car {
    grid-area: v;
    background: #3c5647;
    color: #f9faf5;
    --muted: #d9e6dc;
    --tile: #283d33;
    --fill: #b4e7c5;
  }
  :host([light]) .car {
    background: #dae8db;
    color: #213e32;
    --muted: #355642;
    --tile: #f2f8ef;
    --fill: #347254;
  }
  .car span,
  .charger {
    color: var(--muted);
  }
  .metrics > div,
  .actions button {
    flex: 1;
  }
  img {
    width: 42%;
    max-height: 7em;
    object-fit: contain;
  }
  .metrics:has(.art) {
    flex: 1;
    margin-block: 0.7em;
  }
  .metrics:has(.art) + .charger {
    margin-bottom: min(1.5em, 3cqh);
  }
  .art {
    position: relative;
    align-self: stretch;
    width: 52%;
  }
  .art img {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    max-height: none;
  }
  .readout {
    align-items: baseline;
  }
  .track {
    height: 0.55em;
    background: var(--tile);
    border-radius: 2em;
    margin-top: 0.65em;
  }
  .track div {
    height: 100%;
    background: var(--fill);
    border-radius: inherit;
  }
  .charger {
    gap: 0.4em;
  }
  .actions button {
    min-height: max(44px, 3em);
  }
  .phone {
    display: none;
  }
  .sauna strong,
  .car span,
  .charger {
    overflow-wrap: anywhere;
  }
  dialog {
    width: min(94%, 26em);
    max-height: 90dvh;
    border: 1px solid var(--edge);
    border-radius: 1.3em;
    background: var(--card);
    padding: 1.25em;
    color: var(--text);
    overscroll-behavior: contain;
  }
  dialog::backdrop {
    background: #081411ad;
  }
  dialog p {
    color: var(--muted);
  }
  dialog h3 {
    margin: 1.3em 0 0.5em;
  }
  label {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin: 0.5em 0;
  }
  select {
    font: inherit;
    color: inherit;
    background: var(--tile);
    border: none;
    border-radius: 0.7em;
    min-height: 44px;
    padding: 0 0.7em;
  }
  @container home (max-width:1200px) {
    .toggle {
      font-size: 1.16em;
    }
    .set b {
      font-size: 2em;
    }
  }
  @container home (max-width:950px) or (max-height:530px) or (width < 62rem) {
    .page {
      height: auto;
      min-height: min(100%, 880px);
      max-width: 680px;
      padding: 8px 16px 10px;
      margin: auto;
      --gap: 10px;
      --pad: 15px;
      font-size: max(14px, 0.875rem);
      gap: 8px;
    }
    header {
      gap: 8px;
    }
    h1 {
      font-size: 2em;
    }
    :host([native-title]) h1 {
      position: absolute;
      width: 1px;
      height: 1px;
      clip-path: inset(50%);
      overflow: hidden;
    }
    :host([native-title]) .outside {
      margin-left: 0;
      margin-right: auto;
    }
    time,
    header button span,
    header [data-action="systems"],
    .outside span,
    .dial,
    .set > small {
      display: none;
    }
    .phone {
      display: inline;
    }
    .outside {
      font-size: 1.13em;
    }
    article,
    .hiddenSauna {
      display: flex;
      flex-direction: column;
    }
    section {
      border-radius: 22px;
      gap: 10px;
    }
    h2,
    .heading {
      font-size: 1.29em;
    }
    .favourites {
      flex: auto;
    }
    .tiles,
    .actions,
    .row {
      gap: 8px;
    }
    .toggle {
      font-size: 1em;
      padding: 7px 0 7px 9px;
      gap: 6px;
      min-height: 60px;
      overflow-wrap: anywhere;
    }
    .toggle small {
      font-size: 0.88em;
    }
    .tile .plain {
      width: 44px;
    }
    .tile:has(.plain) .toggle {
      padding-right: 0;
    }
    .tile .plain svg {
      width: 18px;
    }
    .favourites .primary {
      min-height: 44px;
      font-size: 1.08em;
    }
    b {
      font-size: 1.86em;
    }
    .sauna .row {
      padding-bottom: 4px;
    }
    .sauna button {
      padding: 0 0.75em;
    }
    .climate {
      flex-direction: row;
      align-items: center;
    }
    .climate > .plain {
      overflow-wrap: anywhere;
      flex-direction: column;
      align-items: flex-start;
      gap: 4px;
    }
    .thermostat {
      flex: none;
    }
    .set .row {
      margin: 0;
    }
    .set b {
      font-size: 1.55em;
    }
    .set button {
      width: 44px;
      height: 44px;
      font-size: 1.6em;
    }
    .track {
      margin-top: 4px;
      height: 6px;
    }
    .metrics:has(.art) {
      flex: none;
      margin: 0;
    }
    .metrics:has(.art) + .charger {
      margin-bottom: 0;
    }
    .art {
      width: 42%;
      height: 52px;
      align-self: center;
    }
    .metrics img {
      max-height: 52px;
    }
    .actions button {
      padding: 0 5px;
    }
  }
  @container home (max-height:800px) and (max-width:500px) {
    .page {
      --pad: 11px;
      --gap: 8px;
    }
    section {
      gap: 7px;
    }
    .toggle {
      min-height: 56px;
    }
  }
  @container home (max-width:405px) {
    .page {
      --pad: 11px;
      padding-inline: 10px;
    }
    .tile:has(.plain) .toggle svg {
      display: none;
    }
    .heading {
      font-size: 1.1em;
    }
    .set .row {
      gap: 4px;
    }
    .set b {
      font-size: 1.3em;
    }
  }
  @container home (width < 23rem) {
    .climate {
      flex-wrap: wrap;
    }
    .tile .toggle svg {
      display: none;
    }
    .actions {
      flex-wrap: wrap;
    }
    .actions button {
      flex-basis: 105px;
    }
    .sauna .row,
    .car .row {
      flex-wrap: wrap;
    }
    .sauna progress {
      order: 4;
      flex-basis: 100%;
    }
    .car .row,
    .sauna .row,
    .readout {
      overflow-wrap: anywhere;
    }
  }
`;
customElements.define("russell-home-layout-v7-card", Home);
