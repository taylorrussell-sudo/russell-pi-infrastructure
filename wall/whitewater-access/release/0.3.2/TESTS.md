# WW-12C qualification · 2027-01-01 UTC

**125 automated tests passed**, plus the Core scenarios and artifact comparisons below. All identities, data, images, permissions and connections were disposable fixtures. Real Core 2026.10.2, frontend 20260930.4, Lovelace, candidate integration and Mountain release bytes ran on loopback on Debian 13 x86-64. The dock and theme authority were simulated. No installed HA, Pi, live provider, backup operation or deployment. Synthetic configuration validation and package reversal do not establish encrypted recovery.

| Suite | Pass |
|---|---:|
| Access renderer, session and navigation | 29 |
| Mountain WW-12A.2 offline host against baseline | 2 |
| Mountain native dashboard | 63 |
| Mountain backcountry service | 8 |
| Mountain Node decisions | 23 |

## What passed

* Rebuilt the old tar and release manifest before editing. Independently served HTTP identity bodies from isolated Git archives using LocalAPI without collection. Required 200, correct media type, length, no-store and identity encoding. Compared both raw hashes before decoding. An offline probe observed the baseline compiler's computed template digests at its final check with only candidate raw pairs supplied in memory. Both matched HOST.md. The actual candidate then compiled both using full verification. Mountain's own offline host, manifest and clean stage/reversal records agreed. The [release generator](../../tests/release.py) verifies the prior compiler, compares all eight retained outputs byte for byte, verifies the new denials under 0.3.1 and checks five ordered script hashes per result.
* [Core](../../tests/lab.py) passed configuration validation and signed-in HTTP and TLS runs for **both** 0.7.2 and 0.8.0. Each replayed all ten pairs and mixed reads on one authenticated socket through upgrade and reversal. Altered, superseded, crossed and unknown bodies, bridge drift, wrong template and preference inventories, wrong HTML and JS MIME, redirects and oversized inputs failed closed. The same release shares one script across webcam states. The ceilings remain 300000 HTML and 120000 script bytes. Exact fixed image paths and media limits remain. Six held requests saturated the shared slots and timed out. No HA cookie or authorization reached Mountain.
* [Overview driver](../../tests/overview.py) used two simultaneous browser contexts with separate refresh tokens for one permitted non-admin. Cold Overview, second client, retry and wake shared one synthetic point fetch. No early Sherpa demand. A settled authenticated bulletin had private no-store, checking false and future next_check_at. Removing both scheduling fields forced explicit fallback. With the automatic switch off, Overview issued zero bulletin reads before Discussion. Disabled mode made no synthetic fetch. A four-second edition expired in place, cleared prose and restored the map. The bridge retained the fixed GET, guidance header and local scheduling. Oversize JSON, incorrect MIME and redirect returned 502. The automatic and explicit cases used separate synthetic feeds. No production opt-in.
* Unlisted and anonymous requests, query, unsupported method and URL attempts were denied. Browser-injected guidance 401/403 after healthy weather removed the frame. Core separately withheld simultaneous in-flight weather and guidance after viewer disablement and rejected a revoked refresh token over HTTP and WebSocket. Sampled debug handlers, HA states and browser storage checks found no test discussion marker. The weather payload carried no regional prose or schedule. These samples do not audit production logging or recorder exclusions.
* [Browser scenarios](../../tests/browser.py) covered five tabs, cold start, foreground recreation, theme changes, dashboard return, one explicit refresh, road image, still cooldown and Sherpa. Exact synthetic bulletin and MSC links reached the embedded address dialog without a GIF offer or new context. Five GIFs required HA confirmation. Chromium intercepted all five destinations with the retained renderer. Chromium also confirmed the new compact Summit selection and return. WebKit intercepted Snow Plot with the 0.8.0 frame. [Navigation tests](../../tests/test_navigation.py) check origin, nonce, private port, user gesture, selection, stale replies, opt-out, cancellation, copy and opener/referrer isolation. No physical iOS or guest-viewer claim.

### Clean-process rehearsal

[Transition driver](../../tests/transition.py) used the same synthetic logins across five separate Core boots. Each compared all installed files, fixture ownership and modes and both complete authenticated template digests. Configuration checks passed in both host directions. Reversal used prior Git bytes in the disposable installation. No backups were created or restored.

| Stage | HA component | Mountain | Result |
|---|---|---|---|
| Baseline | 0.3.1 | 0.7.2 | Both accepted, both 0.8.0 variants denied, retry passed |
| Two-file host update | 0.3.2 | 0.7.2 | Both accepted |
| Mountain change | 0.3.2 | 0.8.0 | Both accepted, native kiosk branch passed |
| Mountain reversal | 0.3.2 | 0.7.2 | Both accepted |
| Two-file host reversal | 0.3.1 | 0.7.2 | Both accepted, both 0.8.0 variants denied, retry passed |

### Signed-in views

The sheets show the authenticated household path. The wall-sized browser uses HA's 256 px sidebar. The separate native check used the saved loopback iframe at 1920 × 1080 and verified Overview, Discussion, Forecast and Weather & Avalanche above the fixture dock. In both light and dark authenticated views at 1920 × 1080, 1440 × 900, 390 × 844 and 320 × 844, all six headings were present, seven date buttons stayed aligned in one row and the frame cleared the dock. Phones require vertical scrolling. Check small labels and touch targets physically. All stills reuse a simulated road drawing, including Summit. The Lodge confirmation is a separate gallery selection. Only reviewed contact sheets are included. Raw captures stay outside Git.

![Authenticated six cards in both wall themes](wall.jpg)

![Authenticated mobile Overview, week, camera and time-lapse prompt](mobile.jpg)

### Resource limits

Enabled template size rose from 217417 to 249604 bytes (+32187). HTML and script have 142849 and 32552 bytes of headroom respectively. With inputs already loaded, three warmups and 25 timed Python 3.12.14 compiles, median wall time was 4.82 ms for 0.7.2 and 6.48 ms for 0.8.0. A separate single compile plus UTF-8 measurement after garbage collection peaked at 1922946 and 2213612 traced Python bytes respectively. These samples exclude networking, process baseline and browser memory. No new background job or persistent host state. The [Mountain measurements](https://github.com/taylorrussell-sudo/whitewater-mountain/blob/e8d299a2ed29626ade4af596fc4df22264276cdb/review/ww-12a-2/resources.json) concern a standalone renderer. Neither run predicts combined Core, kiosk, GPU, archive and concurrent load on 4 GB ARM64 with 16 KiB pages. Our host used 4 KiB pages.

## Reproduction

Use clean trusted histories, separate isolated workspaces and available loopback ports 8123, 8766 and 18443. Acquire dependencies separately. Use Python 3.12.14 with Playwright 1.62.0 and its WebKit browser, Chromium 156.0.8078.79, Node 24.22.3, OpenSSL, and a disposable Python 3.14.10 environment with homeassistant==2026.10.2, ifaddr==0.2.0, colorlog==6.10.1 and home-assistant-frontend==20260930.4. Set CORE_PY to its absolute Python path, MOUNTAIN to the clean pinned merge and CHROMIUM to the local binary. Run from wall/whitewater-access using Bash. Use only the named no-backup modes here.

```sh
set -euo pipefail
export MOUNTAIN CHROMIUM CHROMIUM_PATH="$CHROMIUM"
BROWSER_PY="$(command -v python)"
out="$(mktemp -d)"
export ACCESS="$out/access"
mkdir "$ACCESS" "$out/072"
base=805af2417b365f61787d9d075e12077027d5e971
pkg=351a26cb5b036889755184cb5839837c4046aa3c
git diff --check "$base" HEAD
git diff --exit-code "$pkg" HEAD -- custom_components frontend
git archive "$base" custom_components frontend | tar xf - -C "$ACCESS"
for rev in 2b8e58694cf31d1ddd24edc429220b258b01a0ec "$pkg"
do
  git archive --format=tar "$rev" custom_components frontend | sha256sum
done
sha256sum release/0.3.{1,2}/manifest.json
python -B tests/release.py | diff release/0.3.2/manifest.json -
python -B -m unittest discover -s tests -v
node --check custom_components/russell_wall_whitewater/bridge.js
node --check frontend/russell-wall-whitewater.js
PYTHONPYCACHEPREFIX="$out/cache" python -m compileall -q custom_components tests
test "$(git -C "$MOUNTAIN" rev-parse HEAD)" = e8d299a2ed29626ade4af596fc4df22264276cdb
git -C "$MOUNTAIN" archive 756b747485c983d31bb8a3849478f7b6c98cc1e5 | tar xf - -C "$out/072"
"$CORE_PY" -B tests/lab.py pair "$out/072" "$BROWSER_PY" "$out/pair" "$MOUNTAIN"
"$CORE_PY" -B tests/lab.py qualify "$out/072" "$BROWSER_PY" "$out/old"
"$CORE_PY" -B tests/lab.py qualify "$MOUNTAIN" "$BROWSER_PY" "$out/new"
cd "$MOUNTAIN"
python -B review/ww-12a-2/host_test.py
python -B review/v0.7.0/renderer.py | diff - review/ww-12a-2/manifest.json
python -B review/ww-12a-2/stage.py | diff - review/ww-12a-2/release.json
python -B -m unittest -v mountain_service.tests.test_backcountry
python -B -m unittest discover -s tests -v
node --test tests/decision.test.cjs
git status --short
```

Development notes. The sandbox initially denied loopback sockets. The isolated test process used permitted loopback access. WebKit lacked shared libraries and its wrapper reset the library path. Supplied Debian libraries in the temporary browser search path and skipped the system dependency precheck there. The original simulated weather 503 suppresses 0.8.0 bulletin demand, so the old denial scenario remains on 0.7.2 and the new one uses healthy weather through Core. An early mobile capture repeated the page top. The revised test requires the week in the viewport. Expected lab warnings included skipped package installation, a custom integration, synthetic networking and zlib fallback.
