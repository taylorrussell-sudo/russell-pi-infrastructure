# WW-12B · Cloud evidence and reproduction

31 December 2026 · Debian 13 x86-64 · Chromium 156.0.8078.79 · Node 24.22.3 · Python 3.12.14 · Pillow 13.0.0 · psutil 7.2.2. All imagery is generated locally. No resort imagery, HA session, live kiosk, provider test or installed extension involved.

## What the demonstration shows

[Overview entry](evidence/overview.jpg) → [Lodge frame 17](evidence/lodge.jpg) → [frame 1 on the next pass](evidence/lodge2.jpg) → [same focus on return](evidence/return.jpg). Also [Snow Plot](evidence/plot.jpg) → [enlarged dialog retained](evidence/enlarged.jpg) → [Webcams selection](evidence/gallery.jpg). The UI is a test surface for those actions. It proposes no changes to Overview.

![Synthetic guest playback](evidence/lodge.jpg)

| Check | Observed |
|---|---|
| Native mouse and keyboard in Cloud Chromium | Initial still and reload yielded zero media hits on the lab counter. One trusted click opened the Lodge viewer. Click Close & return brought back the same focused control. In Webcams, enlarged Lodge, selected Snow Plot and tapped Time-lapse. Observed the weatherstick window. Escape returned to the same open dialog, selection and focus. Closed enlargement and opened again from Webcams. Three launches, one Lodge and two Snow Plot media hits. One browser window left after each close. |
| [390 px household host](evidence/phone.jpg) | Shipped frontend with only the five target origins replaced in memory, a synthetic HA object and a hash-pinned toy peer in the card's opaque sandbox. Snow Plot offered the separate host confirmation. [Cancel](evidence/cancel.jpg) returned to the peer with zero media hits. Repeat and Open loaded the [raw synthetic GIF](evidence/topgif.jpg) as a new top-level tab. Closing the tab returned to Snow Plot. The host's displayed explanatory text is unchanged. The harness checks the target origin replacement separately. No actual iOS, HA authorization or WKWebView exercise. |
| [Policy](policy.test.mjs) | 4 Node tests passed. Five camera keys × three entry areas, 47 altered destinations, missing context, invalid messages, caller and stale-session rejection. The example host is a string only. No unapproved string is navigated to. |
| [Lab guards](test_lab.py) | 4 passed. Animated frame identity, host and path isolation, frontend pin and substitution, read-only frozen Mountain interface comparison. |
| Existing [renderer](../../wall/whitewater-access/tests/test_renderer.py) and [session](../../wall/whitewater-access/tests/test_sessions.py) suites | 10 + 6 passed, including 0.7.2 contract, crossed inputs, drift, lifecycle and rollback. Local archives and test peers only. Prior WW-11C real-Core and WebKit results remain historical. |
| [In-browser checks](suite.mjs) | 19 passed twice. 33 explicit media attempts per run. No extra loads. 20 sequential open/stop cycles across all five, no road GIF, one image during playback, close and switch during slow load, stale result suppression, simulated pagehide and no retained image, object URL or job. No media requests during 6.5 seconds after stop. |
| Failure isolation | Missing 404, 503, corrupt GIF, incorrect HTML MIME and a 160 ms test deadline against 1.2 s delay left an empty player. Fetch rejected 302 to another path, a second eligible camera and the other loopback origin. No redirect-target hits. No Referer, Cookie or Authorization observed at fixture media endpoints. |

![Browser assertions and second resource sample](evidence/suite.jpg)

## Resource observations

[Machine-readable samples and counts](evidence/measurements.json). The 3,075,148-byte (2.93 MiB) GIF has 36 full 960 × 540 frames at 160 ms each, a 5.76 s cycle. The two saved Lodge frames visibly differ. Dimensions, motion, frame count, server behavior and compression are synthetic. The historical sample size motivated the scale.

| Run and phase | Seconds | CPU, % of one core | Peak summed RSS, MiB | Ending summed RSS, MiB |
|---|---:|---:|---:|---:|
| A idle | 4.56 | 2.4 | 781.7 | 777.5 |
| A load and play | 12.62 | 18.3 | 863.7 | 861.4 |
| A closed | 6.55 | 1.7 | 861.5 | 851.5 |
| B idle | 4.53 | 3.1 | 872.5 | 857.4 |
| B load and play | 12.63 | 22.4 | 948.7 | 941.5 |
| B closed | 6.55 | 2.3 | 941.5 | 931.4 |

The sampler uses CPU time deltas of surviving Chromium processes and sums visible Chromium RSS roughly every 250 ms plus phase boundaries, excluding the fixture server. Runs used the same browser, 17 then 18 processes at phase ends. This measures the instrumented viewer in the suite before the 20-cycle stress case. It includes browser background work, misses some process churn and double-counts shared pages. It does not measure a separate Pi guest startup, GPU allocations, PSS or sustained thermal performance.

CPU returned close to idle. About 74 MiB above pre-load ending RSS remained at the end of each short post-stop interval. Releasing JS handles does not force immediate browser reclamation. Neither a leak nor a stable long-run ceiling follows. One width × height × 4 pixel surface is 1.98 MiB here, 71.2 MiB if all 36 were simultaneously expanded, before compositing, additional buffers and compressed bytes. At hypothetical 1920 × 1080 × 36 the corresponding figures are 7.91 and 284.8 MiB. Browser frame caching varies. Scaling with CSS does not bound decode cost. A Pi sharing 4 GB with Core and other services needs its own sustained test.

## Repeat on a disposable offline workstation

Use a fresh browser with no household credentials or active services, loopback only. Have dependencies and the Mountain object store available beforehand. From this directory run the following with the path adjusted to the read-only clone. The optional comparison skips without MOUNTAIN. The historical renderer tests require the older commits too.

```sh
export MOUNTAIN=/path/to/whitewater-mountain
node --test policy.test.mjs
python -B -m unittest -v test_lab
(cd ../../wall/whitewater-access/tests && python -B -m unittest -v test_renderer test_sessions)
python -B lab.py
```

1. Wait for generation in memory. Use the three printed loopback addresses on this machine. The disposable server binds only IPv4 loopback at an ephemeral port. It has a closed list of fixtures, no upstream client and no file browser. Use a normal browser with default protections. No remote debugging, external site or kiosk flags are needed.
2. Open Wall. Check the Tests origin's `/counts` before the first action. Repeat the three entry sequences above, verifying selected controls and the visible frame counter. Close each guest before continuing. Use the Phone address and follow the household row. The synthetic host requires the exact shipped card bytes. Hardware touch testing remains separate.
3. Open Tests and press **Run checks** once. Keep that window foregrounded without other fixture activity for about 30 seconds. Verify the success count, counters, CPU and RSS table and the terminal's aggregate JSON. This mode deliberately exercises multiple local loads on request. For another run reload Tests. Stop the lab with Ctrl+C, close the disposable windows and check the loopback listener has exited.
4. Keep raw screenshots and process data private. The committed images are reviewed, cropped synthetic excerpts with browser chrome removed. No renderer images are stored by the application.

### What is simulated

[Event and host decisions](policy.mjs) take synthetic context booleans. [The UI](ui.mjs) uses a second top-level popup on a different loopback origin with no opener or referrer. Chromium provides a separate window, **not** a separate authenticated OS user or real guest profile. A Web Lock limits the interactive viewer to one per guest origin, and the controller cancels old work and revokes object URLs. The controlled fixture mimics the outer close control and uses an instrumented same-origin fetch plus Blob image for local fault injection. This cannot establish pre-request blocking in a native guest navigation. A top-level raw GIF cannot supply its own trusted return controls. No part of the fixture should be copied into Mountain or used as an external loader. Its synthetic 5 MiB header check is not a production download limit.

The headless command environment could not start sandboxed Chromium or a usable Firefox content process. Tests used the normal Cloud desktop Chromium launcher and native input without attaching a debugger or supplying security overrides. The first synthetic phone peer used an external script in an opaque frame and failed to respond. Inlining that fixture under a specific CSP hash restored the handshake. No HA changes. Run B includes that fix and the improved result list. Subsequent lab-only guards pin the substituted card source and cap abandoned sampling. They were checked in Python, without another browser run.
