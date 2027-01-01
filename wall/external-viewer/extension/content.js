// Prepend once, in the isolated world at document_start, before legacy listeners.
(() => {
  "use strict";
  const site = "__WW_SITE__";
  const wall = "http://127.0.0.1:8123";
  const portName = "whitewater.lapse.1";
  // Only an already verified transfer may cover the wall. Page retirement,
  // changed frames, opt-out and selection changes remain terminal while covered.
  const live = covered => (!document.hidden || covered === true) && !document.prerendering;
  const primary = e => e.isTrusted && e.button === 0 && !e.defaultPrevented &&
    !e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey;
  const visible = node => node?.isConnected && node.checkVisibility({
    opacityProperty:true, visibilityProperty:true, contentVisibilityAuto:true
  }) && node.getBoundingClientRect().width > 0 && node.getBoundingClientRect().height > 0;

  if (self === top) {
    if (location.origin !== wall) return;
    function activeFrame() {
      let node = document.activeElement;
      while (node?.shadowRoot?.activeElement) node = node.shadowRoot.activeElement;
      return node;
    }
    chrome.runtime.onMessage.addListener((msg, sender, respond) => {
      const frame = activeFrame();
      let covered = false;
      const current = () => location.href === site.parent && live(covered) &&
        frame instanceof HTMLIFrameElement && visible(frame) && frame.src === site.child &&
        !frame.hasAttribute("srcdoc") && (covered || frame === activeFrame());
      if (sender.id !== chrome.runtime.id || sender.tab || msg?.op !== portName ||
          typeof msg.token !== "string" || !/^[a-f0-9]{32}$/.test(msg.token) ||
          !current() || !document.hasFocus()) return;
      const port = chrome.runtime.connect({name:portName + "." + msg.token});
      respond(true);
      const stop = () => {
        clearInterval(timer);
        removeEventListener("pagehide", stop);
        document.removeEventListener("visibilitychange", check);
        document.removeEventListener("freeze", stop);
        removeEventListener("popstate", check);
        observer.disconnect();
        port.disconnect();
      };
      const check = () => { if (!current()) stop(); };
      const timer = setInterval(check, 250);
      const observer = new MutationObserver(check);
      observer.observe(frame, {attributes:true, attributeFilter:["src","srcdoc","hidden"]});
      addEventListener("pagehide", stop);
      addEventListener("popstate", check);
      document.addEventListener("visibilitychange", check);
      document.addEventListener("freeze", stop);
      port.onDisconnect.addListener(stop);
      port.onMessage.addListener(msg => {
        if (covered || !current() || !document.hasFocus()) return stop();
        if (msg === "verify") port.postMessage("current");
        else if (msg === "cover") {
          covered = true;
          port.postMessage("bound");
        } else stop();
      });
    });
    return;
  }

  const source = covered => self !== top && parent === top && location.href === site.child &&
    location.ancestorOrigins.length === 1 && location.ancestorOrigins[0] === wall &&
    live(covered) && document.body?.hasAttribute("data-live") &&
    document.body.hasAttribute("data-whitewater-webcams") &&
    !document.body.hasAttribute("data-resort-stills-demo");
  if (parent !== top || location.href !== site.child) return;
  const keys = ["lodge","summit","raven","glory","weatherstick"];
  const byId = id => document.getElementById(id);
  function selection(a, covered = false) {
    if (!source(covered) || !visible(a) || a.target !== "_blank" || a.rel !== "noopener noreferrer" ||
        a.hasAttribute("download") || a.hasAttribute("ping") || byId("external-link-dialog")?.open)
      return;
    const index = a.dataset.lapse;
    if (typeof index !== "string" || !/^[0-4]$/.test(index)) return;
    const key = keys[Number(index)];
    const href = "https://webcams.skiwhitewater.com/webcams/time-lapse/" + key + ".gif";
    if (a.getAttribute("href") !== href || a.href !== href) return;
    const enlarged = byId("camera-dialog")?.open;
    const tab = document.querySelector('button[data-tab][aria-current="page"]')?.dataset.tab;
    if (!["overview","webcams"].includes(tab) || !byId(tab)?.classList.contains("active")) return;
    const [holder, group, attr] = enlarged ? ["dialog-camera-links","dialog-chips","dialog-cam"] :
      tab === "overview" ? ["camlink","camchips","cam"] : ["gallery-history","gallery-chips","gallery-cam"];
    if (a.parentElement !== byId(holder) || !a.closest(enlarged ? "#camera-dialog" : "#"+tab) ||
        byId(holder).querySelectorAll("a[data-lapse]").length !== 1) return;
    const chips = byId(group);
    const select = attr === "cam" && chips?.querySelector("select#camera-select");
    const pressed = chips?.querySelectorAll('button[aria-pressed="true"]');
    if (attr === "cam" && byId(holder).dataset.camera !== index) return;
    if (select ? select.value !== index :
        pressed?.length !== 1 || pressed[0].getAttribute("data-"+attr) !== index) return;
    return {key, href, holder, control:select || pressed[0]};
  }

  function notice(a, text, copy) {
    if (!live()) return;
    const dialog = byId("external-link-dialog");
    if (copy && selection(a) && dialog && byId("external-link-address") && byId("external-link-status")) {
      byId("external-link-title").textContent = "Time-lapse unavailable";
      byId("external-link-address").value = a.getAttribute("href");
      byId("external-link-status").textContent = text;
      dialog.addEventListener("close", () => a.focus({preventScroll:true}), {once:true});
      dialog.showModal();
      return;
    }
    const box = document.createElement("dialog");
    const label = document.createElement("p");
    label.textContent = text;
    const close = document.createElement("button");
    close.textContent = "Close & return";
    close.addEventListener("click", () => box.close());
    box.addEventListener("close", () => { box.remove(); a.focus({preventScroll:true}); });
    box.append(label, close);
    // The Mountain CSP may forbid inline styles. Its native button styles still apply.
    box.style.cssText = "background:#10232e;color:white;border:1px solid #567383;border-radius:16px;padding:28px;font:22px system-ui";
    close.style.cssText = "background:#a3f0dc;color:#092b33;border:0;border-radius:12px;min-height:58px;padding:0 25px;font:bold 20px system-ui";
    document.body.append(box);
    box.showModal();
  }

  let active = false;
  function intercept(e) {
    const a = e.target.closest?.("a[data-lapse]");
    if (!a) return; // All other actions continue through r05 untouched.
    const trusted = primary(e) && document.hasFocus() && e.type === "click";
    e.preventDefault();
    e.stopImmediatePropagation();
    if (!trusted || active) return;
    const choice = selection(a);
    if (!choice) return notice(a, "This time-lapse is not approved.", false);
    const started = performance.now();
    const current = () => selection(a, accepted)?.href === choice.href;
    const fresh = () => current() && document.hasFocus() && performance.now()-started < 3000;
    let port, timer, observer, accepted = false, finished = false;
    active = true;
    function end(result) {
      if (finished) return;
      finished = true;
      active = false;
      clearInterval(timer);
      removeEventListener("pagehide", cancel);
      removeEventListener("blur", blur);
      document.removeEventListener("visibilitychange", visibility);
      document.removeEventListener("freeze", cancel);
      observer?.disconnect();
      port?.disconnect();
      if (result === "cancel") return;
      const restore = () => {
        if (!live() || !source() || active) return;
        if (result !== "closed" && current()) {
          notice(a, accepted ? "Playback stopped unexpectedly." : "Could not open the viewer.", true);
        } else {
          const replacement = byId(choice.holder)?.querySelector("a[data-lapse]");
          const target = selection(replacement)?.key === choice.key ? replacement : choice.control;
          if (visible(target)) target.focus({preventScroll:true});
        }
      };
      if (live()) restore();
      else document.addEventListener("visibilitychange", restore, {once:true});
    }
    const cancel = () => end("cancel");
    const visibility = () => { if (!current()) cancel(); };
    const blur = () => { if (!accepted) cancel(); };
    try {
      port = chrome.runtime.connect({name:portName});
      port.onDisconnect.addListener(() => { void chrome.runtime.lastError; end("failed"); });
      port.onMessage.addListener(message => {
        if (message === "verify" && !accepted && fresh()) {
          port.postMessage("current");
        } else if (message === "accept" && !accepted && fresh()) {
          accepted = true;
          port.postMessage("ready");
        } else if (message === "closed" && accepted) end("closed");
        else end("failed");
      });
      timer = setInterval(() => {
        if (!current()) cancel();
        else if (!accepted && !fresh()) end("failed");
      }, 200);
      addEventListener("pagehide", cancel);
      addEventListener("blur", blur);
      document.addEventListener("visibilitychange", visibility);
      document.addEventListener("freeze", cancel);
      observer = new MutationObserver(visibility);
      observer.observe(document.body, {attributes:true, subtree:true, childList:true,
        attributeFilter:["data-live","data-whitewater-webcams","data-resort-stills-demo","href",
          "open","aria-current","aria-pressed","data-camera","data-lapse","hidden"]});
      port.postMessage({key:choice.key, href:choice.href});
    } catch { end("failed"); }
  }
  for (const event of ["click","auxclick"]) addEventListener(event, intercept, true);
})();
