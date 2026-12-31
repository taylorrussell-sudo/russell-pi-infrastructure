// Host-card smoke test only. The sandbox peer below is synthetic.
(async function () {
  if (window === top) {
    const stage = document.querySelector("#stage");
    stage.innerHTML = '<iframe id="phone" title="390 pixel household fixture" src="/phone"></iframe>';
    document.querySelector("#status").textContent = "Household card · 390 px fixture · all destinations replaced with loopback";
    return;
  }
  await import("/card.js");
  document.body.replaceChildren();
  const card = document.createElement("russell-wall-whitewater");
  const peer = await (await fetch("/peer.js")).text();
  const template = `<!doctype html><meta name="mountain-session" content="@@MOUNTAIN_SESSION@@">
    <meta name="mountain-time-lapse" content="1"><body data-live data-whitewater-webcams>
    <style>body{font:18px system-ui;color:white;background:#203747;padding:15px}
    button{background:#92ead4;padding:16px 20px;border:0;border-radius:10px;font:bold 17px system-ui}
    p{font-size:16px}</style><h2>Snow Plot</h2>
    <button>Time-lapse</button><p>Simulated Mountain peer</p>
    <script>${peer}</script>`;
  card.setConfig({});
  card.hass = {user:{id:"synthetic"},connection:Object.assign(new EventTarget(),{connected:true}),
    async callWS({operation}) {
      if (operation !== "view") throw Error();
      return template;
    }};
  document.body.append(card);
})();
