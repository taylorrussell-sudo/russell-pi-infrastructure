// Registered entry only. Per-card bindings come from authenticated Lovelace.
import { installAdapter } from "./russell-wall-v7.js?v=1ddb3544e502";

const roles = {
  desk: "light",
  patio: "light",
  fan: "switch",
  tree: "light",
  spark: "light",
  weather: "weather",
  climate: "climate",
  battery: "sensor",
  range: "sensor",
  power: "sensor",
  link: "binary_sensor",
  charger: "sensor",
  radon: "switch",
  christmas: "script",
  warm: "script",
  frost: "script",
  departure: "script",
};
const scripts = ["christmas", "warm", "frost", "departure"];
const tiles = ["desk", "patio", "fan", "tree", "spark"];
const clock = /^(?:[01]\d|2[0-3]):(?:00|15|30|45)$/;
function requireValue(condition) {
  if (!condition) throw Error("Unavailable or unverified Wall action");
}
function preferencesValid(p) {
  return (
    ["auto", "light", "dark"].includes(p.mode) &&
    clock.test(p.light) &&
    clock.test(p.dark) &&
    p.light !== p.dark
  );
}
function theme(format) {
  const api = () => window.__russellWallThemeSettingsV1;
  const decode = (v) =>
    format === "minutes" && Number.isInteger(v)
      ? [Math.floor(v / 60), v % 60]
          .map((x) => String(x).padStart(2, "0"))
          .join(":")
      : v;
  const encode = (v) =>
    format === "minutes" ? 60 * Number(v.slice(0, 2)) + Number(v.slice(3)) : v;
  function preferences() {
    const a = api();
    if (
      !a ||
      !["get", "set", "reset", "subscribe"].every(
        (k) => typeof a[k] === "function",
      )
    )
      return null;
    const state = a.get();
    if (!["dark", "light"].includes(state?.effectiveTheme)) return null;
    const p = {
      mode: state.mode,
      light: decode(state.lightStart),
      dark: decode(state.darkStart),
    };
    return preferencesValid(p) &&
      encode(p.light) === state.lightStart &&
      encode(p.dark) === state.darkStart
      ? p
      : null;
  }
  return {
    preferences,
    async save(p) {
      const current = preferences();
      requireValue(current);
      if (p === null) requireValue((await api().reset()) !== false);
      else {
        requireValue(preferencesValid(p));
        const patch = {};
        if (current.mode !== p.mode) patch.mode = p.mode;
        if (current.light !== p.light) patch.lightStart = encode(p.light);
        if (current.dark !== p.dark) patch.darkStart = encode(p.dark);
        requireValue((await api().set(patch)) !== false);
      }
      const result = preferences();
      requireValue(
        result &&
          (p
            ? result.mode === p.mode &&
              result.light === p.light &&
              result.dark === p.dark
            : result.mode === "auto" &&
              result.light === "07:00" &&
              result.dark === "19:00"),
      );
    },
  };
}
function numeric(value) {
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  return typeof value === "string" &&
    /^-?\d+(?:\.\d+)?$/.test(value) &&
    Number.isFinite(Number(value))
    ? Number(value)
    : null;
}
function available(s) {
  return (
    typeof s?.state === "string" &&
    !["unknown", "unavailable", ""].includes(s.state)
  );
}
function binary(s) {
  return ["on", "off"].includes(s?.state) ? s.state === "on" : null;
}
function measurement(s, unit) {
  return available(s) && s.attributes?.unit_of_measurement === unit
    ? numeric(s.state)
    : null;
}
function current(s, seconds) {
  // A value can stay unchanged across many reports. Never use change time.
  const age = Date.now() - Date.parse(s?.last_reported);
  return Number.isFinite(age) && age >= 0 ? age <= seconds * 1000 : null;
}
function readable(h) {
  // HA remains the authorization boundary. Never retry a denied service.
  return (
    h?.connection?.connected === true &&
    h.user?.id &&
    h.user.is_active !== false &&
    h.states
  );
}
function permitted(h) {
  return (
    readable(h) &&
    typeof h.callService === "function" &&
    !h.user.is_read_only &&
    !h.user.group_ids?.includes("system-read-only")
  );
}
// The owner authorizes exactly the original reference at private staging.
// Treat the dashboard value as untrusted even after source verification.
function originalImage(src) {
  if (
    typeof src !== "string" ||
    src.length > 2048 ||
    !/^https:\/\/(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z]{2,63}\/(?:[a-z0-9_./~+-]|%20)+\.(?:png|jpe?g|webp)$/i.test(
      src,
    )
  )
    return false;
  const url = new URL(src);
  return (
    !/\.(local|internal|localhost|lan|home|localdomain|arpa)$/.test(
      url.hostname,
    ) &&
    src.slice(src.indexOf("/", 8)) === url.pathname &&
    !url.pathname.includes("//")
  );
}
function validate(p) {
  requireValue(
    [1, 2].includes(p?.version) && ["clock", "minutes"].includes(p.theme),
  );
  const ids = p.ids;
  requireValue(
    Object.keys(ids).every(
      (k) =>
        Object.hasOwn(roles, k) ||
        k === "indoor" ||
        (p.version === 2 && k === "outside"),
    ),
  );
  for (const [key, domain] of Object.entries(roles))
    requireValue(new RegExp("^" + domain + "\\.[a-z0-9_]+$").test(ids[key]));
  requireValue(new Set(Object.values(ids)).size === Object.keys(ids).length);
  requireValue(!ids.indoor || /^sensor\.[a-z0-9_]+$/.test(ids.indoor));
  requireValue(
    Array.isArray(p.members) &&
      p.members.length > 0 &&
      new Set(p.members).size === p.members.length &&
      p.members.every(
        (v) =>
          /^(light|switch)\.[a-z0-9_]+$/.test(v) &&
          ![ids.fan, ids.radon].includes(v),
      ),
  );
  if (p.version === 2) {
    const t = p.threshold;
    requireValue(
      p.theme === "minutes" &&
        ids.indoor &&
        (!Object.hasOwn(ids, "outside") ||
          /^sensor\.[a-z0-9_]+$/.test(ids.outside)) &&
        p.members.length === 2 &&
        p.members.every((x) => x.startsWith("switch.")) &&
        p.group === "all" &&
        ["indicator", "connected"].includes(p.link) &&
        p.positive === "on" &&
        [">", ">="].includes(t?.operator) &&
        Number.isFinite(t.value) &&
        (t.value > 0 || (t.value === 0 && t.operator === ">")) &&
        originalImage(p.art) &&
        scripts.every((k) => p.actions[k] === "start") &&
        ["warm", "frost", "departure"].every((k) => p.confirm.includes(k)) &&
        p.confirm.length === 3 &&
        ["desk", "patio", "fan", "members"].every(
          (k) => p.actions[k] === "toggle",
        ) &&
        ["tree", "spark"].every(
          (k) => p.details.includes(k) && p.actions[k] === "explicit",
        ),
    );
  } else {
    requireValue(["any", "all"].includes(p.group));
    requireValue(
      ["connected", "charging"].includes(p.link) &&
        ["on", "off"].includes(p.positive),
    );
    requireValue(
      Object.values(p.states).length &&
        Object.values(p.states).every((v) =>
          ["Standby", "Charging", "Disconnected", "Fault", "Idle"].includes(v),
        ),
    );
    requireValue(
      ["vehicle", "charger"].every(
        (k) => Number.isInteger(p.age[k]) && p.age[k] > 0,
      ),
    );
  }
  requireValue(p.details.every((k) => tiles.includes(k)));
  for (const k of scripts) {
    requireValue(["start", "direct"].includes(p.actions[k]));
    // A direct call can only name the reviewed script entity itself.
    requireValue(
      !["turn_on", "turn_off", "toggle", "reload"].includes(ids[k].slice(7)),
    );
  }
  for (const k of [...tiles, "members"])
    requireValue(["toggle", "explicit"].includes(p.actions[k]));
  requireValue(
    p.confirm.every((k) => scripts.includes(k)) &&
      p.confirm.includes("departure"),
  );
  requireValue(
    p.version === 2 ||
      !p.art ||
      /^\/local\/[\w/-]+\.(png|webp|jpg)$/i.test(p.art),
  );
}
function installedCharge(p, entity, battery, range, power) {
  const raw = entity("charger");
  const status = available(raw) ? raw.state.trim() : null;
  const flag = binary(entity("link"));
  // Apply the v6 threshold to the original E10 number, before display
  // conversion. A connection by itself never establishes energy flow.
  const measured = power == null ? null : numeric(entity("power").state);
  const active =
    measured != null &&
    (p.threshold.operator === ">"
      ? measured > p.threshold.value
      : measured >= p.threshold.value);
  const normalized = (status ?? "").replaceAll("_", " ").toLowerCase();
  const failed =
    /\b(fault\w*|error\w*|alarm|tripped|offline|disabled|unavailable|unknown)\b/.test(
      normalized,
    );
  const conflict =
    measured != null &&
    (measured < 0 ||
      (active &&
        (flag === false ||
          /^(idle|standby|disconnected|unplugged|not charging)$/.test(
            normalized,
          ))) ||
      (!active && normalized === "charging") ||
      (p.link === "connected" &&
        ((flag === true && /^(disconnected|unplugged)$/.test(normalized)) ||
          (flag === false && /^(connected|plugged in)$/.test(normalized)))));
  const stale = (...keys) =>
    keys.some((k) => entity(k)?.attributes?.stale === true);
  const chargerOld = stale("power", "link", "charger");
  const old = stale("battery", "range");
  const reliable =
    !!status &&
    !failed &&
    !chargerOld &&
    !conflict &&
    flag != null &&
    measured != null;
  const ok =
    reliable &&
    !old &&
    battery != null &&
    battery >= 0 &&
    battery <= 100 &&
    range != null &&
    range >= 0;
  const label = !reliable
    ? "Charging unknown"
    : active
      ? "Charger active"
      : p.link === "connected"
        ? flag
          ? "Connected · Idle"
          : "Disconnected"
        : "Charger idle";
  return {
    charger: {
      status: status || null,
      power: power != null && power >= 0 ? power : null,
      stale: chargerOld,
      conflict,
    },
    vehicle: {
      battery,
      range: range != null && range >= 0 ? Math.round(range) : null,
      stale: old,
      conflict,
      status: label,
    },
    ok,
  };
}
function bind(input, card) {
  const p = structuredClone(input);
  validate(p);
  const ids = p.ids;
  const domain = (id) => id.split(".")[0];
  const has = (h, d, s) =>
    !!permitted(h) && !!h.services?.[d] && Object.hasOwn(h.services[d], s);
  const scriptName = (k) =>
    p.actions[k] === "direct" ? ids[k].slice(7) : "turn_on";
  function scriptReady(h, k) {
    return h.states[ids[k]]?.state === "off" && has(h, "script", scriptName(k));
  }
  function switchService(key, on) {
    return p.actions[key] === "toggle" ? "toggle" : on ? "turn_off" : "turn_on";
  }
  function project(h) {
    if (!readable(h)) return {};
    const entity = (k) => h.states[ids[k]];
    const weather = entity("weather");
    const devices = {};
    for (const key of tiles) {
      const s = entity(key);
      const level = numeric(s?.attributes?.brightness);
      devices[key] = {
        on: binary(s),
        enabled: has(h, domain(ids[key]), switchService(key, binary(s))),
        details: p.details.includes(key) && binary(s) != null,
        percent:
          domain(ids[key]) === "light" &&
          level != null &&
          level >= 0 &&
          level <= 255
            ? Math.round((100 * level) / 255)
            : null,
      };
    }
    const group = p.members.map((id, i) => {
      const s = h.states[id],
        on = binary(s);
      return {
        label: s?.attributes?.friendly_name || "Member " + (i + 1),
        status: on == null ? "Unavailable" : on ? "On" : "Off",
        enabled: on != null && has(h, domain(id), switchService("members", on)),
      };
    });
    const levels = p.members.map((id) => binary(h.states[id]));
    const mixedUnknown = levels.includes(null);
    devices.string = {
      on: p.group === "all" ? levels.every(Boolean) : levels.some(Boolean),
      details: true,
      partial:
        mixedUnknown ||
        (p.version === 2 && levels.some(Boolean) && !levels.every(Boolean)),
    };
    const c = entity("climate");
    const a = c?.attributes ?? {};
    const valid =
      available(c) &&
      (a.temperature_unit ?? h.config?.unit_system?.temperature) === "°C";
    const action = a.hvac_action;
    const climate = valid
      ? {
          indoor: ids.indoor
            ? measurement(entity("indoor"), "°C")
            : numeric(a.current_temperature),
          target: numeric(a.temperature),
          min: numeric(a.min_temp),
          max: numeric(a.max_temp),
          step: numeric(a.target_temp_step),
          status: [c.state, action]
            .filter((v) => v && !["unknown", "unavailable"].includes(v))
            .map((v) => v[0].toUpperCase() + v.slice(1))
            .join(" · "),
          details: true,
          adjustable:
            !!(a.supported_features & 1) &&
            a.hvac_modes?.includes(c.state) &&
            c.state !== "off" &&
            has(h, "climate", "set_temperature"),
        }
      : {
          details: available(c),
          indoor: ids.indoor ? measurement(entity("indoor"), "°C") : null,
        };
    const battery = measurement(entity("battery"), "%"),
      range = measurement(entity("range"), "km");
    const watts = measurement(entity("power"), "W");
    const power =
      watts == null ? measurement(entity("power"), "kW") : watts / 1000;
    const projected =
      p.version === 2
        ? installedCharge(p, entity, battery, range, power)
        : legacyCharge();
    function legacyCharge() {
      const raw = entity("charger")?.state;
      const status =
        available(entity("charger")) && Object.hasOwn(p.states, raw)
          ? p.states[raw]
          : null;
      const flag = binary(entity("link"));
      const positive = flag == null ? null : flag === (p.positive === "on");
      const charging = status === "Charging";
      const conflict =
        !!status &&
        ((positive != null &&
          (p.link === "charging"
            ? positive !== charging
            : (!positive && charging) ||
              (positive && status === "Disconnected"))) ||
          (power != null && (power < 0 || charging !== power > 0)));
      // Apply only the two cutoffs traced to their actual source fields.
      // Never assign the battery's reporting cadence to the range sensor.
      const chargerReport = current(entity("charger"), p.age.charger);
      const batteryReport = current(entity("battery"), p.age.vehicle);
      const stale = chargerReport === false;
      const old = batteryReport === false;
      const reliable =
        status &&
        positive != null &&
        power != null &&
        status !== "Fault" &&
        chargerReport === true &&
        !conflict;
      const ok =
        reliable &&
        batteryReport === true &&
        battery != null &&
        battery >= 0 &&
        battery <= 100 &&
        range != null &&
        range >= 0;
      return {
        ok,
        charger: {
          status: chargerReport === null ? "Report time unknown" : status,
          power: chargerReport && power >= 0 ? power : null,
          stale,
          conflict,
        },
        vehicle: {
          battery,
          range: range >= 0 ? range : null,
          stale: old,
          conflict,
          status:
            batteryReport === null
              ? "Report time unknown"
              : reliable
                ? charging
                  ? "Charger active"
                  : "Charger idle"
                : "Charging unknown",
        },
      };
    }
    const fan = binary(entity("radon"));
    return {
      devices,
      group,
      christmas: !mixedUnknown && scriptReady(h, "christmas"),
      climate,
      art: p.art,
      outside: ids.outside
        ? measurement(entity("outside"), "°C")
        : available(weather) && weather.attributes?.temperature_unit === "°C"
          ? numeric(weather.attributes.temperature)
          : null,
      sunny: weather?.state === "sunny",
      departure: scriptReady(h, "departure"),
      radon: { status: fan == null ? null : fan ? "On" : "Off" },
      charger: projected.charger,
      vehicle: {
        ...projected.vehicle,
        originalImage: p.version === 2,
        warm: projected.ok && scriptReady(h, "warm"),
        frost: projected.ok && scriptReady(h, "frost"),
      },
    };
  }
  function allowed(h, readOnly = false) {
    requireValue(
      card.current === h &&
        card.binding === binding &&
        card.isConnected &&
        !document.hidden &&
        (readOnly ? readable(h) : permitted(h)),
    );
  }
  function intent(id, target, h) {
    allowed(h, id === "climate" || id.startsWith("info-"));
    const model = project(h);
    const command = (d, s, data) => {
      allowed(h);
      requireValue(has(h, d, s));
      return h.callService(d, s, data);
    };
    const details = (key) => {
      requireValue(
        key === "climate" ? model.climate.details : model.devices[key]?.details,
      );
      card.dispatchEvent(
        new CustomEvent("hass-more-info", {
          bubbles: true,
          composed: true,
          detail: { entityId: ids[key] },
        }),
      );
    };
    if (id === "climate") return details("climate");
    if (id === "plus" || id === "minus") {
      const c = model.climate;
      requireValue(
        c.adjustable &&
          [c.step, c.target, c.min, c.max, target].every(Number.isFinite) &&
          c.step > 0 &&
          c.target >= c.min &&
          c.target <= c.max &&
          target >= c.min &&
          target <= c.max &&
          target ===
            Number((c.target + (id === "plus" ? 1 : -1) * c.step).toFixed(6)),
      );
      return command("climate", "set_temperature", {
        entity_id: ids.climate,
        temperature: target,
      });
    }
    const groupOpen = card.dialog.open && card.panel === "group";
    const change = (key, entity) => {
      const on = binary(h.states[entity]);
      requireValue(on !== null);
      return command(domain(entity), switchService(key, on), {
        entity_id: entity,
      });
    };
    if (/^member-\d+$/.test(id)) {
      const index = Number(id.slice(7));
      requireValue(groupOpen && model.group[index]?.enabled);
      return change("members", p.members[index]);
    }
    for (const k of tiles) {
      if (id === "info-" + k) return details(k);
      if (id === "toggle-" + k) return change(k, ids[k]);
    }
    const vehicleConfirm = p.version === 2 && id === "confirm-vehicle";
    const k = id === "confirm" ? "departure" : vehicleConfirm ? card.panel : id;
    if (vehicleConfirm)
      requireValue(["warm", "frost"].includes(k) && card.dialog.open);
    requireValue(scripts.includes(k) && scriptReady(h, k));
    if (k === "departure")
      requireValue(
        id === "confirm" && card.dialog.open && card.panel === "departure",
      );
    else {
      requireValue(
        k === "christmas" ? groupOpen && model.christmas : model.vehicle[k],
      );
      if (p.version === 2 && ["warm", "frost"].includes(k)) {
        requireValue(vehicleConfirm);
        card.panel = null;
        card.dialog.close();
      } else if (
        p.confirm.includes(k) &&
        !window.confirm(
          {
            christmas: "Run Christmas Lights?",
            warm: "Warm cabin?",
            frost: "Run Frost trial?",
          }[k],
        )
      )
        return;
    }
    allowed(h);
    const latest = project(h);
    requireValue(
      k === "christmas"
        ? latest.christmas
        : k === "departure"
          ? latest.departure
          : latest.vehicle[k],
    );
    return command(
      "script",
      scriptName(k),
      p.actions[k] === "direct" ? {} : { entity_id: ids[k] },
    );
  }
  const binding = {
    vehiclePanel: p.version === 2,
    read: project,
    intent,
    ...theme(p.theme),
  };
  return binding;
}
installAdapter(bind);
