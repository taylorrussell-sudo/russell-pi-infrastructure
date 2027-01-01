// No externally_connectable, page messages, dynamic injection or webRequest.
(() => {
  "use strict";
  const site = "__WW_SITE__";
  const portName = "whitewater.lapse.1";
  const urls = new Map(["lodge","summit","raven","glory","weatherstick"].map(k =>
    [k, "https://webcams.skiwhitewater.com/webcams/time-lapse/" + k + ".gif"]));
  const valid = (s, parent) => s?.id === chrome.runtime.id && s.documentLifecycle === "active" &&
    typeof s.documentId === "string" && s.documentId.length > 0 && Number.isInteger(s.frameId) &&
    (parent ? s.frameId === 0 : s.frameId > 0) && s.url === (parent ? site.parent : site.child) &&
    s.origin === new URL(s.url).origin && Number.isInteger(s.tab?.id) && s.tab.id >= 0 &&
    s.tab.active === true && s.tab.incognito === false && (!s.tab.url || s.tab.url === site.parent);
  const exact = (m, fields) => !!m && Object.getPrototypeOf(m) === Object.prototype &&
    Object.keys(m).sort().join(" ") === fields && Object.keys(m).length === fields.split(" ").length;
  let session;
  // Tab switches do not depend on visibility events, which also occur when
  // our own GTK window covers the active tab.
  chrome.tabs.onActivated.addListener(({tabId,windowId}) => {
    if (session?.windowId === windowId && session.id !== tabId) session.stop();
  });
  chrome.tabs.onRemoved.addListener(id => { if (session?.id === id) session.stop(); });
  chrome.tabs.onUpdated.addListener((id,change) => {
    if (session?.id === id && (change.status === "loading" || change.discarded ||
        (change.url && change.url !== site.parent))) session.stop();
  });
  chrome.runtime.onConnect.addListener(child => {
    if (child.name.startsWith(portName+".")) {
      if (session?.attach(child)) return;
      return child.disconnect();
    }
    if (child.name !== portName) return;
    const sender = child.sender;
    if (session || !valid(sender, false)) return child.disconnect();
    const id = sender.tab.id;
    const token = Array.from(crypto.getRandomValues(new Uint8Array(16)),
      n => n.toString(16).padStart(2,"0")).join("");
    let top, native, key, nonce, fromTop, fromChild;
    let phase = "request";
    const timer = setTimeout(stop, 3000);
    function stop() {
      if (phase === "done") return;
      phase = "done";
      clearTimeout(timer);
      session = undefined;
      for (const p of [native, top, child]) p?.disconnect();
    }
    function lost() { void chrome.runtime.lastError; stop(); }
    async function focused() {
      const tab = await chrome.tabs.get(id);
      if (!tab.active || tab.discarded || tab.windowId !== sender.tab.windowId ||
          (tab.url && tab.url !== site.parent) || !(await chrome.windows.get(tab.windowId)).focused)
        throw Error();
    }
    async function checked(parent, answer) {
      if (phase === "bind" && parent && answer === "bound") {
        phase = "accept";
        child.postMessage("accept");
        return;
      }
      if (phase !== "verify" || answer !== "current" || (parent ? fromTop : fromChild)) return stop();
      if (parent) fromTop = true;
      else fromChild = true;
      if (fromTop && fromChild) {
        phase = "checking";
        await focused();
        if (phase !== "checking") return;
        phase = "bind";
        top.postMessage("cover");
      }
    }
    function reply(msg) {
      if (phase === "challenge" && exact(msg,"challenge") && typeof msg.challenge === "string" &&
          /^[a-f0-9]{32}$/.test(msg.challenge)) {
        nonce = msg.challenge;
        phase = "verify";
        top.postMessage("verify");
        child.postMessage("verify");
      } else if (phase === "launch" && exact(msg,"state") && msg.state === "opened") {
        clearTimeout(timer);
        phase = "playing";
      } else if (phase === "playing" && exact(msg,"state") && msg.state === "closed") {
        child.postMessage("closed");
        stop();
      } else stop();
    }
    session = {id, windowId:sender.tab.windowId, stop, attach(p) {
      if (phase !== "parent" || p.name !== portName+"."+token || !valid(p.sender,true) ||
          p.sender.tab.id !== id || p.sender.documentId === sender.documentId) return false;
      top = p;
      top.onDisconnect.addListener(lost);
      top.onMessage.addListener(msg => checked(true,msg).catch(stop));
      phase = "challenge";
      try {
        native = chrome.runtime.connectNative(site.host);
        native.onDisconnect.addListener(lost);
        native.onMessage.addListener(msg => { try { reply(msg); } catch { stop(); } });
        native.postMessage({op:"ww.lapse.v1"});
      } catch { stop(); }
      return true;
    }};
    async function request(msg) {
      if (phase === "verify") return checked(false, msg);
      if (phase === "accept" && msg === "ready") {
        phase = "launch";
        native.postMessage({op:"play", nonce, key, href:urls.get(key)});
        return;
      }
      if (phase !== "request" || !exact(msg,"href key") || !urls.has(msg.key) ||
          msg.href !== urls.get(msg.key)) return stop();
      key = msg.key;
      phase = "checking";
      await focused();
      if (phase !== "checking") return;
      phase = "parent";
      await chrome.tabs.sendMessage(id, {op:portName, token}, {frameId:0});
    }
    child.onDisconnect.addListener(lost);
    child.onMessage.addListener(msg => request(msg).catch(stop));
  });
})();
