// Offline model only. The strings below are inert test data, never network targets.
export const cameras = Object.freeze(["lodge", "summit", "raven", "glory", "weatherstick"]);
export const labels = Object.freeze(["Lodge", "Summit", "Raven", "Glory", "Snow Plot"]);
const destinations = new Map(cameras.map(key =>
  [key, "https://camera.example/webcams/time-lapse/" + key + ".gif"]));

export const literal = key => destinations.get(key);

// Context represents independent, trusted observations, never message fields.
export function observe(context, key, raw) {
  if (context.wall !== true || context.frame !== true || context.enabled !== true ||
      context.primary !== true || context.trusted !== true || context.visible !== true ||
      context.selection !== key || !["overview", "gallery", "enlarged"].includes(context.area) ||
      !destinations.has(key) || raw !== literal(key)) return null;
  return {op: "lapse", key};
}

export function authorize(callerOK, current, message) {
  if (callerOK !== true || current !== true || !message || Object.getPrototypeOf(message) !== Object.prototype ||
      Object.keys(message).sort().join(",") !== "key,op" ||
      message.op !== "lapse" || !destinations.has(message.key)) return null;
  return literal(message.key);
}
