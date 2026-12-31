import {cameras} from "./policy.mjs";
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const read = async path => (await fetch("/"+path, {cache:"no-store"})).json();

export async function run(player, stage, status) {
  const list = document.createElement("ol");
  list.id = "results";
  stage.append(list);
  const button = stage.querySelector("button");
  button.textContent = "Run checks";
  function check(condition, title) {
    if (!condition) throw Error(title);
    const li = document.createElement("li");
    li.textContent = title;
    list.append(li);
  }
  const clean = () => {
    const s = player.stats();
    return !s.active && s.blobs === 0 && s.pixels === 0;
  };
  const live = () => {
    const s = player.stats(), image = stage.querySelector("img");
    return s.active && s.blobs === 1 && s.pixels === 1 && image?.naturalWidth === 960 &&
      image.naturalHeight === 540;
  };
  button.onclick = async () => {
    button.disabled = true;
    list.replaceChildren();
    try {
      const initial = player.stats().requests;
      const before = await read("counts");
      await player.start("road");
      check(clean() && initial === player.stats().requests, "No automatic request or road GIF");
      await read("idle");
      await sleep(4500);
      await read("playing");
      await player.start("lodge");
      check(live(), "One decoded 960 × 540 image");
      await sleep(12500);
      check(live(), "Playing through two loop periods");
      player.stop();
      const closed = await read("counts");
      await read("closed");
      await sleep(6500);
      const measurements = await read("end");
      check(clean() && JSON.stringify(closed) === JSON.stringify(await read("counts")),
        "Closed beyond one loop · no image, blob URL or further media request");
      for (const fault of ["missing","denied","bad","html","slow","redirect","other","cross"]) {
        await player.start("lodge",fault,fault === "slow" ? 160 : 4000);
        check(clean() && status.textContent === (fault === "slow" ? "Timed out" : "Unavailable"),
              "Fail closed · "+fault);
      }
      const after = await read("counts");
      check(!after["/trap"] && (after["/webcams/time-lapse/raven.gif"]||0) ===
        (before["/webcams/time-lapse/raven.gif"]||0), "No follow to trap, other origin or second camera");
      let pending = player.start("summit","slow");
      await sleep(75);
      player.stop();
      await pending;
      await sleep(1250);
      check(clean(), "Close during load · late response discarded");
      pending = player.start("glory","slow");
      await sleep(60);
      await player.start("weatherstick");
      await pending;
      await sleep(1250);
      check(live() && status.textContent.includes("Snow Plot"), "Switch during load · only newest image");
      for (let i=0; i<20; i++) {
        await player.start(cameras[i%5]);
        if (!live()) throw Error("decode "+i);
        player.stop();
        if (!clean()) throw Error("cleanup "+i);
      }
      check(clean(), "20 open and close cycles across all five cameras");
      await player.start("raven");
      window.dispatchEvent(new Event("pagehide"));
      check(clean(), "Simulated pagehide clears active job");
      const final = await read("counts");
      check(!Object.keys(final).some(k=>k.startsWith("unexpected_")),
        "No cookie, authorization or referrer at media endpoints");
      const delta = player.stats().requests-initial;
      const hits = Object.keys(final).reduce((n,k)=>n+final[k]-(before[k]||0),0);
      check(delta === 33 && hits === delta, "33 explicit fixture attempts · no extras");
      status.textContent = list.children.length+" checks passed · 0 active · 0 URLs · 0 images";
      const lines = Object.entries(measurements).map(([phase,s]) =>
        phase.slice(1)+"    "+s.seconds+" s    "+s.cpu_pct_one_core+"% CPU    "+s.rss_max_mib+" MiB peak summed RSS");
      const box = document.createElement("pre");
      box.textContent = lines.join("\n");
      list.after(box);
      button.textContent = "Complete";
    } catch (error) {
      player.stop("Failed · "+error.message);
      button.disabled = false;
    }
  };
}
