// Synthetic HA panel. All custom applications are read from pinned local sources.
async ({ views, calendar, mountain, forecast, events, weather, kiosk }) => {
  const lit = await import("/lit.js");
  class Host extends lit.LitElement {}
  Object.assign(Host.prototype, { html: lit.html, css: lit.css });
  customElements.define("hui-masonry-view", class extends Host {});
  for (const file of [
    "calendar",
    "whitewater",
    "music",
    "russell-chores-family",
  ])
    await import("/" + file + ".js");
  const settings = window.__russellWallThemeSettingsV1;
  const chrome = document.createElement("div");
  document.body.prepend(chrome);
  const sheet = document.createElement("style");
  sheet.textContent = `
    body {box-sizing:border-box;min-height:100vh;background:#111b23;color:#fafafa;
      --header-height:56px;font:16px system-ui;
      padding:0 var(--view-container-inset-right) var(--view-container-inset-bottom) var(--view-container-inset-left)}
    #toolbar {box-sizing:content-box; display:flex;align-items:center;justify-content:space-between;
      font-weight:550;font-size:19px;background:#1c2831;height:var(--header-height);padding:var(--safe-top) 18px 0}
    #toolbar[hidden] {display:none}
    #toolbar span {font-size:25px}
  `;
  document.head.append(sheet);
  chrome.id = "toolbar";
  chrome.hidden = kiosk;
  const style = document.body.style;
  window.layout = (top, bottom, side, reserved) => {
    for (const [name, value] of Object.entries({
      "--safe": bottom,
      "--safe-top": top,
      "--safe-area-inset-left": side,
      "--safe-area-inset-right": side,
      "--view-container-inset-bottom": reserved ? bottom : 0,
      "--view-container-inset-right": reserved ? side : 0,
      "--view-container-inset-left": reserved ? side : 0,
    }))
      style.setProperty(name, value + "px");
  };
  window.layout(0, 0, 0, false);
  peer.config.time_zone = "UTC";
  peer.fetchWithAuth = async () => ({ ok: false, status: 503 });
  peer.callWS = async ({ type, operation }) => {
    if (type === "russell_wall_calendar/view") return calendar;
    if (type === "russell_wall_calendar/events") return events;
    if (type === "russell_wall_calendar/weather") return weather;
    if (type === "russell_wall_whitewater/request") {
      if (operation === "view") return mountain;
      if (operation === "weather") return { status: 200, body: forecast };
      return { status: 503 };
    }
    calls.push(type);
  };
  window.fill = (count) => {
    const players = Array.from({ length: count }, (_, i) => ({
      entity: "media_player.fixture_" + i,
      name: ["Studio", "Lounge", "Garden", "Kitchen"][i] || "Room " + (i + 1),
    }));
    for (const { entity, name } of players)
      peer.states[entity] = {
        state: "idle",
        attributes: {
          friendly_name: name,
          volume_level: 0.3,
          is_volume_muted: false,
        },
      };
    views[2].cards[0].card.players = players;
    const children = [
      { id: "a", name: "Alex", color: "#357ba7" },
      { id: "b", name: "Sam", color: "#518e69" },
    ];
    const chores = players.map((_, i) => ({
      id: String(i),
      name:
        ["Water plants", "Sort recycling", "Tidy desk", "Feed fish"][i] ||
        "Task " + (i + 1),
      enabled: true,
    }));
    const set = (key, attributes) =>
      (peer.states["sensor.test_" + key] = { state: "ok", attributes });
    set("board", {
      children,
      companion_entities: {
        chore_board: "sensor.test_rows",
        chores: "sensor.test_chores",
      },
    });
    set("chores", { chores, todays_completions: [] });
    set("rows", {
      chore_board: {
        board: {
          date: new Date().toISOString().slice(0, 10),
          children: children.map((c) => ({
            child_id: c.id,
            chores: chores.map(({ id }) => ({ chore_id: id, status: "todo" })),
          })),
        },
      },
    });
  };
  fill(4);
  const helpers = await loadCardHelpers();
  window.loadCardHelpers = async () => ({
    createCardElement(config) {
      if (config.type !== "iframe") return helpers.createCardElement(config);
      const card = document.createElement("hui-iframe-card");
      const frame = document.createElement("iframe");
      frame.title = "Synthetic panel";
      frame.style.cssText = "display:block;border:0;width:100%;height:100%";
      frame.src = config.url;
      card.append(frame);
      return card;
    },
  });
  window.mode = (mode) => {
    settings.set({ mode });
    const dark = mode === "dark";
    peer.themes = { darkMode: dark };
    for (const [key, value] of Object.entries({
      "--primary-background-color": dark ? "#111111" : "#fafafa",
      "--card-background-color": dark ? "#1c1c1c" : "#ffffff",
      "--divider-color": dark ? "#363636" : "#dddddd",
      "--primary-text-color": dark ? "#e1e1e1" : "#212121",
      "--secondary-text-color": dark ? "#bdbdbd" : "#606060",
    }))
      style.setProperty(key, value);
    update();
  };
  mode("dark");
  window.render = async () => {
    const i = views.findIndex((view) =>
      location.pathname.endsWith("/" + view.path),
    );
    chrome.innerHTML =
      "<span>" +
      (i ? "←" : "☰") +
      "</span>" +
      ["Calendar", "Home", "Music", "Spotify", "Whitewater", "Chores"][i] +
      "<span>⋮</span>";
    if (i !== 1 || wall.child !== home) await wall.setConfig(views[i].cards[0]);
    wall.refresh();
  };
  for (const name of ["location-changed", "popstate"])
    addEventListener(name, render);
  await render();
};
