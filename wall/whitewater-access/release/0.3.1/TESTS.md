# Synthetic qualification · WW-11C

30 December 2026 · Debian 13 x86-64. All service instances, tokens, users, weather, bulletins, images, keys and backup repositories were disposable fixtures. Actual Core 2026.10.2 and frontend 20260930.4 ran on loopback. The browser used real Lovelace, the saved synthetic dashboard and the released frontend module. Provider responses and the dock and theme authority were simulated. No Pi, installed HA, live provider, household credential, real backup, production change or native ARM64 test.

**338 passed, one skipped**, excluding repeat runs, staging comparisons, configuration and the separate Core scenarios below.

| Suite | Passed | Skipped |
|---|---:|---:|
| Infrastructure root | 79 | 0 |
| Access compiler, lifecycle and navigation | 27 | 0 |
| Historical Mountain PR #43 bridge and #44 host | 6 + 2 | 0 |
| Mountain #51 merge dashboard | 60 | 0 |
| Mountain services, provider controls, ingress, cameras and archive | 80 | 1 |
| Mountain deployment and recovery fixtures | 48 | 0 |
| Mountain PoC | 16 | 0 |
| Shipped Node decisions | 20 | 0 |

The skipped cross-UID encrypted restore explicitly requires an isolated root lab. All runs here used an unprivileged account. The deployment suites used temporary service fixtures only. The independent offline analysis project and concurrent Mountain work are outside this host release.

## Findings

- Reconstructed the old five-file tar and manifest before editing. Replayed the unmodified compiler against both new variants and observed `Unsupported Mountain release`. Collected actual HTTP responses independently from clean Git archives of the #51 runtime, review head and merge. All three had identical bodies, status, identity encoding, lengths, MIME and no-store. The Mountain staging probe matched `release.json` exactly through 0.7.1 → 0.7.2 → 0.7.1. Both historical stage records and the independent renderer manifest matched. The release generator verifies and executes the pinned historical compiler, compares six old templates and checks the ordered CSP hashes in all eight candidate templates.
- All mixed versions, superseded inputs, byte drift, invalid UTF-8, changed inline code, unexpected webcam marker, wrong variant association, modified host, wrong script location, missing or duplicated blocks, bridge drift, preference changes and wrong template hashes fail closed. The two variants within a release serve the same script bytes. There is no distinct off/on script to cross within that release.
- The restored Core lab replayed paired and crossed reads on one signed-in socket over HTTP and TLS. Verified retry, altered code, redirect status, bad MIME, oversize, six shared slots, timeouts, unsupported image paths and URLs, unlisted viewer, anonymous guidance, query refusal, method rejection, revoked token and mid-read disable. Checks include exact graphic bytes, no-store, no upstream HA credentials, five tabs, theme, refresh and cooldown, road image, session return and native delegation. Authorized views never displayed for the denied account. Active WebSocket and HTTP debug probes found no bulletin, expert text or graphic markers. The expert case also checks HA state and client local and session storage for synthetic discussion markers. This is sampled evidence. Recorder and private backup exclusions require owner confirmation.
- Real signed-in Chromium through the compiled 0.7.2 frame exercised the [expert cases](../../tests/expert.py) over both HTTP and TLS. Zero local bulletin reads on ordinary Overview / Forecast switches. Repeated opens, expansion, Weather & Avalanche, nested selected-day dialog and foreground recreation with cameras off and on shared **one** synthetic provider check. No Sherpa request. After the first check, eight controlled advances of 7231 seconds allowed exactly eight more attempts. Exercised same-issue correction, older version suppression, missing and non-text weather, foreign bulletin URL, long text, in-place expiry, provider failure, disabled bulletin with Sherpa enabled and a local service 503. The regular lab then exercised independent chart retrieval. The phone fixture kept IFS 6 cm and HRDPS 4 cm, timed separately, through the fallback cases. Selected opening amounts, interval and available half-total times matched the snow detail. The native suite separately covers multiple clients, literal markup and conflicting model guidance.
- Both expert links reached the embedded, read-only address flow with exact destinations, no new browsing context, no time-lapse offer and focus restored. Invalid editions retained the map fallback. The host navigation suite intercepted all five eligible GIFs in Chromium and Snow Plot in Playwright WebKit. Verified opener and referrer isolation, no cookies or auth headers, untrusted input, wrong window, origin, nonce, port, selection and key, extra fields, late responses, cooldown, cancellation, copy, busy denial, disconnect, opt-out, revoked access and enlarged selection on resume. WebKit used a simulated HA peer. Physical Companion, kiosk policy, browser handling of real destinations and provider availability remain unverified.

### Clean-process transition

[Lab](../../tests/lab.py) · [Transition driver](../../tests/transition.py) · [Browser](../../tests/browser.py)

Each row booted the real component and Mountain fixture in a clean process and checked both complete template digests through HA WebSocket. All five used the same synthetic refresh-token identities. The lab checked installation hashes and file metadata. The separate browser runs exercise ongoing connection and page lifecycle behavior. The 0.7.1 lab ran first with the existing browser harness. The 0.7.2 run added expert actions, the eight-pair replay and negative method checks. The two older releases exercised the stricter post-fault synchronization described below. The package was identical throughout.

| Stage | Integration | Mountain | Result |
|---|---|---|---|
| Before | 0.3.0 | 0.7.1 | Accepted both, rejected both 0.7.2 variants, recovered on coherent retry |
| Host only | 0.3.1 | 0.7.1 | Accepted both after configuration check and verified restore |
| Activation | 0.3.1 | 0.7.2 | Accepted both |
| Mountain reversal | 0.3.1 | 0.7.1 | Accepted both |
| Host reversal | 0.3.0 | 0.7.1 | Restored only the two old files, accepted both and again denied 0.7.2 |

Restic 0.18.0 encrypted throwaway HA snapshots restored into empty directories with file content and mode comparisons. The transition used the candidate restore and the prior restore's two release files. `check_config` ran on the changed fixture. Recovery and archive suites separately exercised synthetic System selection and restore. These are independent of the required private paired recovery proof.

## Visual evidence

[Wall comparison](wall.jpg) · [Phone comparison](mobile.jpg). These sheets contain only reviewed synthetic browser captures. Raw screenshots stay outside Git. Actual HA chrome, synthetic account, dashboard, floating dock and theme authority. In the authenticated 1920 × 1080 fixture the sidebar leaves 1664 px and the header and dock leave 956 px for Mountain. At 390 × 844 and 320 × 844 the frame fills the width with 720 px available vertically. It ends four pixels above the fixture dock.

The dark wall overview fits the seven days, measurements and camera. Expanded Forecast keeps its table and plots. Both compact discussion panels can scroll internally and the full dialog has room for model timing and both source controls. Phones wrap the text and require vertical scrolling. The scrolled sources capture demonstrates the lower link. Partial lines at scroll edges move with the content. Close remains visible on long text. No horizontal overflow or dock obstruction was observed in the authenticated captures. The narrow tab labels and seven-day columns remain small. Check text size and touch at the actual wall scale and on devices. The enlarged Lodge image uses the same synthetic road drawing as the intercepted stills. The manual address selects the full text even though the field only shows a portion.

![Wall overview, discussion, expanded Forecast and Weather and Avalanche](wall.jpg)

![Mobile details, expiry, narrow screen and camera flow](mobile.jpg)

The separate 1920 × 1080 loopback-origin test confirmed the saved native card, its own embedded scroll area above the dock, and all four wall views. The native iframe used 1662 or 1664 CSS pixels across runs. At 1440 × 900 the shorter native fixture shows only the upper part of the lower cards until scrolled. Keep physical dimensions and the existing native mapping private. The review ZIP includes both routes at full resolution, 19 captures, a local gallery and SHA-256 checksums.

## Development failures and limits

- Initial WebKit setup encountered a read-only default cache and missing shared libraries. A workspace-local cache and extracted Debian libraries resolved startup. Playwright's system-library precheck could not find the local GLES library. Verified loading it directly, supplied the dependencies in the disposable browser's search path and used `PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS=1` there. WebKit launched and passed the actual intercepted navigation test. A file URL was blocked during comparison-sheet layout, so the sheets use the captured image bytes in memory.
- The initial transition passed with a Core warning for importing a lab module that read the manifest inside the event loop. Moved that import before the loop. Two subsequent native capture attempts assumed one fixed width each and observed the other. The corrected fixture accepts just the two observed widths and checks content overflow and dock bounds directly. The full transition and native branch passed on rerun without a blocking warning.
- In an additional 0.6.0 HTTPS replay, a post-fault request-count assertion failed after the oversized JavaScript case. A failed parallel read can finish before its sibling has selected its fixture response. The harness now synchronizes both reads before changing either response and checks exact counts even on failed reads. The 0.6.0 rerun and the 0.7.0 run passed HTTP and TLS, including the coherent retry. Authorization and runtime timeouts are unchanged.
- Expected lab warnings include disabled package installation, custom integration status, loopback networking, zlib fallback and intentionally simulated upstream and backup faults. No third-party endpoint was used to validate an address. No physical performance, live edition, actual WebView, installed UID/GID, backup retention or household recovery claim.

## Reproduction

Use isolated workspaces, no provider access, full trusted Git histories including historical review objects, and free loopback ports 8123, 8766 and 18443. Run one Core scenario at a time. Set MOUNTAIN to an absolute, clean checkout of the verified merge. Define CORE_PY, BROWSER_PY, CHROMIUM, RESTIC and NGINX_PATH as absolute paths. Keep the sibling Calendar recovery and loader fixtures available. Put rsync and Restic on PATH. Keep generated evidence outside the repositories.

Browser Python 3.12.14, Playwright 1.62.0, Chromium 156.0.8078.79, WebKit 26.5, Node 24.22.3, OpenSSL, rsync 3.5.0, Restic 0.18.0 and Nginx 1.26.3. The separate local lab used Python 3.14.10 with these dependencies. No installation on the Pi.

```sh
uv venv --python 3.14.10 "$LAB/core"
export CORE_PY="$LAB/core/bin/python"
uv pip install --python "$CORE_PY" homeassistant==2026.10.2 ifaddr==0.2.0 colorlog==6.10.1
uv pip install --python "$CORE_PY" home-assistant-frontend==20260930.4
"$BROWSER_PY" -m playwright install webkit
```

From the infrastructure root, using Bash and a disposable workspace.

```sh
set -euo pipefail
export INFRA="$(git rev-parse --show-toplevel)"
export MOUNTAIN CHROMIUM RESTIC NGINX_PATH
export RESTIC_PATH="$RESTIC" CHROMIUM_PATH="$CHROMIUM"
out="$(mktemp -d)"
export WW_EVIDENCE="$out/screens" PYTHONPYCACHEPREFIX="$out/bytecode"
mkdir "$WW_EVIDENCE"
"$BROWSER_PY" -B -m unittest discover -s tests -v
cd wall/whitewater-access
base=b1773080d21ecc7ad326be366b007474330a618e
pkg=2b8e58694cf31d1ddd24edc429220b258b01a0ec
git diff --check "$base" HEAD
git diff --exit-code "$pkg" HEAD -- custom_components frontend
for commit in 3695460f9b3723e33ee6216bf2a499fc5b51a9bd "$pkg"
do
  git archive --format=tar "$commit" custom_components frontend > "$out/$commit.tar"
  sha256sum "$out/$commit.tar"
done
sha256sum release/0.3.{0,1}/manifest.json
"$BROWSER_PY" -B tests/release.py | diff release/0.3.1/manifest.json -
"$BROWSER_PY" -B -m unittest discover -s tests -v
node --check frontend/russell-wall-whitewater.js
node --check custom_components/russell_wall_whitewater/bridge.js
"$BROWSER_PY" -m compileall -q custom_components tests

old=55bc4b5ce914e42fd554a6e4f5c9a230eef8bb65
new=756b747485c983d31bb8a3849478f7b6c98cc1e5
revisions=(d114cfc567e660edf4edf35c2a7982280dad5a2c 9d991908c9292e72c94ab619a7cc8f55209aff40 "$old" "$new")
for rev in "${revisions[@]}"
do
  mkdir "$out/$rev"
  git -C "$MOUNTAIN" archive "$rev" | tar -xf - -C "$out/$rev"
done
"$CORE_PY" tests/lab.py transition "$out/$old" "$BROWSER_PY" "$out/transition" "$out/$new"
for rev in "${revisions[@]}"
do
  "$CORE_PY" tests/lab.py run "$out/$rev" "$BROWSER_PY" "$out/screens-$rev"
done
```

For historical contract tests, run from the same access directory. Create separate disposable clones so concurrent branches remain untouched.

```sh
export ACCESS="$out/historical"
mkdir "$ACCESS"
git archive a367ec0220c260a00639d1f82ea3f8102f69f872 | tar -xf - -C "$ACCESS"
for rev in 5113ce54930aba204bb80311661f3b57e60f85f5 f7430574225d2b85c38c44638415ca8de1294c35
do
  git clone -q --local --no-checkout "$MOUNTAIN" "$out/$rev"
  git -C "$out/$rev" checkout -q --detach "$rev"
done
cd "$out/5113ce54930aba204bb80311661f3b57e60f85f5"
"$BROWSER_PY" -B review/v0.7.0/stage_test.py | diff review/v0.7.0/release.json -
"$BROWSER_PY" -B review/v0.7.0/bridge_test.py
cd "$out/f7430574225d2b85c38c44638415ca8de1294c35"
"$BROWSER_PY" -B review/v0.7.1/stage_test.py | diff review/v0.7.1/release.json -
"$BROWSER_PY" -B review/v0.7.1/host_test.py
cd "$MOUNTAIN"
test "$(git rev-parse HEAD)" = 961ecd077f0c2fd019d4ad7b3021d1e0c0982c54
git diff --check a4e7125 81cbf8d
git diff --exit-code "$old" a4e7125 -- index.html mountain_service poc
for rev in "$new" 81cbf8dbda8b839ecd36ad63ddbe61939b3ef601 HEAD
do
  git ls-tree "$rev" index.html mountain_service poc
  git diff --exit-code "$new" "$rev" -- index.html mountain_service poc
done
"$BROWSER_PY" -B review/v0.7.0/renderer.py | diff review/ww-11a-1/manifest.json -
"$BROWSER_PY" -B review/ww-11a-1/stage.py | diff review/ww-11a-1/release.json -
"$BROWSER_PY" -B -m unittest discover -s tests -v
"$BROWSER_PY" -B -m unittest discover -s mountain_service/tests -v
"$BROWSER_PY" -B -m unittest discover -s deploy/pi/tests -v
"$BROWSER_PY" -B -m unittest discover -s poc/tests -v
node --check mountain_service/dashboard.js
node tests/decision.test.cjs
git status --short
```
