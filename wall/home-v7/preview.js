import { installAdapter } from "./frontend/russell-wall-v7.js";
const query = new URLSearchParams(location.search);
const defaults = { mode: "auto", light: "07:00", dark: "19:00" };
const storage = "synthetic-wall-v7";
let prefs = JSON.parse(localStorage.getItem(storage) ?? "null") ?? defaults;
if (["light", "dark", "auto"].includes(query.get("theme")))
  prefs = { ...prefs, mode: query.get("theme") };
const listeners = new Set();
export function effective({ mode, light, dark }, time) {
  if (mode !== "auto") return mode;
  const day =
    light < dark ? time >= light && time < dark : time >= light || time < dark;
  return day ? "light" : "dark";
}
window.__russellWallThemeSettingsV1 = {
  get: () => ({
    effectiveTheme: effective(prefs, new Date().toTimeString().slice(0, 5)),
  }),
  subscribe(fn) {
    listeners.add(fn);
    return () => listeners.delete(fn);
  },
};
const notify = () => listeners.forEach((fn) => fn());
setInterval(notify, 60000);
const sauna = {
  off: { state: "Off", temperature: 18, detail: "Heater off" },
  heating: {
    state: "Heating",
    temperature: 62,
    target: 80,
    detail: "Warming up",
  },
  reached: {
    state: "Target reached",
    temperature: 80,
    target: 80,
    detail: "At target",
  },
  fault: { state: "Fault", detail: "Inspect the controller locally." },
  unavailable: { state: "Unavailable", detail: "No current reading" },
  unconfigured: { state: "Not configured", detail: "Integration pending" },
};
const charging = query.has("charging");
const model = (window.model = {
  outside: 2,
  departure: true,
  radon: { status: "Normal" },
  devices: {
    desk: { on: true, percent: 75, details: true },
    patio: { on: false },
    fan: { on: false },
    string: { on: true, details: true },
    tree: { on: true },
    spark: { on: false, details: true },
  },
  sauna: sauna[query.get("sauna") ?? "off"],
  climate: {
    indoor: 20,
    target: 17.5,
    step: 0.5,
    min: 15,
    max: 25,
    status: "Heat · Idle",
    details: true,
  },
  vehicle: {
    battery: 75,
    range: 280,
    status: charging ? "Charging" : "Not charging",
    warm: true,
    frost: true,
  },
  charger: {
    status: charging ? "Charging" : "Standby",
    power: charging ? 7.2 : 0,
  },
});
const group = new Set(["A"]);
function details(key) {
  const dialog = document.createElement("dialog");
  const controls =
    key === "string"
      ? `<legend>Christmas Lights · Demo members</legend>${["A", "B"].map((id) => `<label><input type="checkbox" name="members" value="${id}" ${group.has(id) ? "checked" : ""}> Fixture ${id}</label>`).join("")}`
      : key === "climate"
        ? `<legend>Simulated thermostat</legend><label>Mode <select name="mode"><option>Heat</option><option>Off</option></select></label>`
        : `<legend>Simulated brightness</legend><input aria-label="Brightness" type="range" name="brightness" min="1" max="100" value="${model.devices[key].percent ?? 100}">`;
  dialog.innerHTML = `<form method="dialog"><fieldset>${controls}</fieldset><button value="cancel">Cancel</button> <button value="save">Apply</button></form>`;
  document.body.append(dialog);
  const form = dialog.querySelector("form");
  if (key === "climate")
    form.elements.mode.value = model.climate.status.split(" ")[0];
  dialog.onclose = () => {
    if (dialog.returnValue === "save") {
      const data = new FormData(form);
      if (key === "string") {
        group.clear();
        for (const id of data.getAll("members")) group.add(id);
      } else if (key === "climate") {
        model.climate.adjustable = data.get("mode") === "Heat";
        model.climate.status = model.climate.adjustable ? "Heat · Idle" : "Off";
      } else model.devices[key].percent = Number(data.get("brightness"));
      notify();
    }
    dialog.remove();
  };
  dialog.showModal();
}
window.intents = [];
installAdapter({
  read: () => model,
  preferences: () => prefs,
  save(value) {
    prefs = value ?? defaults;
    localStorage.setItem(storage, JSON.stringify(prefs));
    notify();
  },
  intent(id, value) {
    window.intents.push(id);
    const [action, key] = id.split("-");
    if (action === "toggle") model.devices[key].on = !model.devices[key].on;
    else if (value != null) model.climate.target = value;
    else if (action === "info" || id === "climate") {
      details(key ?? id);
    }
  },
});
const routes = [
  "calendar",
  "home",
  "music",
  "spotify",
  "whitewater",
  "chores",
].map((s) => "/wall-integration-test/" + s);
const wall = document.querySelector("russell-wall-v7");
wall.hass = {
  user: { id: "synthetic" },
  callService() {
    throw Error("No services in preview");
  },
};
if (query.has("safe")) wall.style.setProperty("--safe", "34px");
if (query.has("safe")) wall.style.setProperty("--safe-top", "47px");
window.loadCardHelpers = async () => ({
  createCardElement({ type }) {
    if (type === "home")
      return document.createElement("russell-home-layout-v7-card");
    const stub = document.createElement("div");
    stub.style =
      "height:130vh;padding:32px;font:24px system-ui;background:#344a40;color:white";
    stub.textContent = "Synthetic destination · " + type;
    return stub;
  },
});
function route() {
  const type = location.pathname.split("/").pop();
  wall.setConfig({ routes, card: { type } });
}
window.addEventListener("location-changed", route);
window.addEventListener("popstate", route);
history.replaceState(null, "", routes[1] + location.search);
route();
