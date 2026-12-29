# Whitewater household 0.3.0 · WW-08C

Implementation and security handoff · 29 December 2026 · review candidate only

**Renderer compatibility passed in isolation.** The host can precede Mountain 0.7.1. **Time-lapse passed with intercepted browser destinations.** Companion handling, wall viewer routing and provider behavior still require physical acceptance. No production, native ARM64, live provider, backup service or physical device testing took place.

[Package and six complete renderer records](manifest.json) · [Compiler](../../custom_components/russell_wall_whitewater/view.py) · [Card](../../frontend/russell-wall-whitewater.js) · [WW-06B handoff](../../handoff-2026-12-28.md) · [Mountain contract at PR #44](https://github.com/taylorrussell-sudo/whitewater-mountain/tree/31a3dda01c126f87ec9a3945a70ea29c1fc7df9c/review/v0.7.1)

## Review and package identities

|Object|Git commit or SHA-256|
|---|---|
|Infrastructure main and previous package| `a367ec0220c260a00639d1f82ea3f8102f69f872` |
|Compatibility-only review point| `bb068444a963590294efe5d5e3dbd5c2dfc031f0` |
|Complete runtime package, including confirmation| `3695460f9b3723e33ee6216bf2a499fc5b51a9bd` |
|Five-file Git tar, generated below| `f3fd5e8c0f7da6de454a743c93f4deef8941ee7b1827c9c85b6c29158fe9e78e` |
|Mountain merged main| `f7430574225d2b85c38c44638415ca8de1294c35` |
|Reviewed PR #44 head| `31a3dda01c126f87ec9a3945a70ea29c1fc7df9c` |
|0.7.1 frozen application| `55bc4b5ce914e42fd554a6e4f5c9a230eef8bb65` |
|0.7.0 active and rollback application| `9d991908c9292e72c94ab619a7cc8f55209aff40` |
|0.6.0 previous application| `d114cfc567e660edf4edf35c2a7982280dad5a2c` |

Only the complete runtime is the release candidate. The PR records the final review head, including evidence. Verify the two runtime directories are identical to the package commit. The Mountain review and merge have the same three runtime paths as the frozen application. Reviewed HOST.md, README.md, TESTS.md, manifest.json, release.json and host_test.py at the PR #44 contract. Release staging reproduced the upstream release JSON exactly.

### Renderer evidence

All six pairs passed the real compiler and authenticated Core replay over HTTP and TLS. The abbreviated SHA-256 prefixes below are for reading only. Use the [manifest](manifest.json) for full paired input, byte count, old and new output and ordered five-script CSP identities. The reference column for 0.7.1 represents the isolated compatibility addition to the old compiler. Unmodified 0.2.0 rejected both inputs with `Unsupported Mountain release`.

|Mountain|Webcams|HTML|Script|Reference template|0.3.0 template|Host action|
|---|---|---|---|---|---|---|
|0.6.0|Off|b19f2820b8f4|b9c1c41ce7d7|0bff58687a25|0bff58687a25|No|
|0.6.0|On|47357c82e7dd|b9c1c41ce7d7|308b789bb8e9|308b789bb8e9|No|
|0.7.0|Off|526ddfeb248c|abfe5889a4bd|57baf59a2a8f|57baf59a2a8f|No|
|0.7.0|On|ed58f79c9941|abfe5889a4bd|7b02c2633292|c8fa84933df7|Yes|
|0.7.1|Off|677214638f5d|24cb9637137b|671928f2047b|671928f2047b|No|
|0.7.1|On|7610b8b66a28|24cb9637137b|b861d052ff6d|ea53fcbad8ce|Yes|

Independent loopback reads from Git archives yielded 136922 and 136946 HTML bytes and 67268 script bytes for 0.7.1. We reproduced both rejections and hashed the generated compatibility templates before comparing to PR #44. [Reproduction](../../tests/release.py) verifies the historical compiler digest before executing it offline and requires the complete reference pins. The final compiler accepts no additional versions or cross-pairs. Only the opted-in 0.7 templates gain a private bridge observer and capability marker. Reversing exactly these insertions and the first script's CSP digest reproduces each reference byte for byte. The remaining four templates are byte-identical. No CSP directive or sandbox permission changed.

### Trust boundary and link audit

1. The exact kiosk origin still delegates to the saved native iframe. The guest Chromium [External Viewer r05 pilot](../../../../docs/wd-00/acceptance.md) and its installed routing policy remain separate. The LAN application keeps its ordinary isolated new-tab anchors. Embedded and fullscreen Mountain intercept external HTTP(S) clicks and auxiliary clicks into an address/copy dialog. This explains the reported Companion behavior.
2. The signed-in household card still receives a complete, validated view. Core checks viewer membership, enabled user and session ownership before and after upstream work. Fixed loopback paths, methods, response status, MIME checks, raw hashing before decode, 300000/120000-byte limits, six slots, eight-second upstream limit, no-store guidance and the exact literal, preference, script and template checks remain in place. Bulletin and Sherpa data stay on authenticated HTTP. No HA credentials enter the opaque frame.
3. Only the two opted-in templates install the observer. After the regular dialog opens, a trusted primary click must match the active Overview, gallery or enlarged selection, exact anchor and displayed address. The private port carries only the operation, finite camera key and enlarged flag. The initial handshake still requires the exact source window, opaque origin, fresh nonce and one transferred port. A window message cannot launch anything. A compromised frame could propose a known key, so the host always names the camera and destination and requires a second, trusted tap.
4. The host checks the current port, active connection, user, visibility, opted-in template, exact message shape and its own map. One outstanding recheck and a one-second cooldown bound repeats. A fresh authenticated `view` reads two local assets and must return the same template. This costs no provider budget. On drift the card reloads, on denial it clears, and on busy/unavailable the copy flow remains. No new Core operation. Closing the fallback, revocation detected by HA, hiding, changing user or connection and detaching invalidate offers. Offers expire after 20 seconds. As elsewhere, server-side revocation without a disconnect reaches the card at the next authorization check. A displayed offer has no server-side authority.
5. **Open time-lapse** creates an isolated `_blank` anchor synchronously from the trusted host button using `noopener noreferrer` and `no-referrer`. No renderer URL, path, query, general launch service, top navigation or automatic GIF request. Browser policy controls new-window handling. Provider redirects, cookies at its origin, response handling and caching are outside application control. No permission for GIF embedding, proxying, retention or redistribution was assumed.
6. **Cancel** or Escape dismisses both prompts. **Copy link instead** returns to Mountain’s copy/manual selection dialog. A silent browser block also leaves that fallback in place. A foreground dashboard keeps its camera dialog underneath. On visibility teardown only an enlarged key can pass once in memory into a newly authorized opted-in frame. Existing tab and camera preferences remain user-scoped. A full reload, connection loss or OS eviction can discard transient enlargement. No offer survives re-entry. An older cached card or old compiler retains the copy-only path.

Both 0.7 releases build the same five links from the source camera list. The card holds five literal HTTPS strings. Only the following exact initial destinations are eligible.

|Selection|Official destination|
|---|---|
|Lodge|`https://webcams.skiwhitewater.com/webcams/time-lapse/lodge.gif`|
|Summit|`https://webcams.skiwhitewater.com/webcams/time-lapse/summit.gif`|
|Raven|`https://webcams.skiwhitewater.com/webcams/time-lapse/raven.gif`|
|Glory|`https://webcams.skiwhitewater.com/webcams/time-lapse/glory.gif`|
|Snow Plot|`https://webcams.skiwhitewater.com/webcams/time-lapse/weatherstick.gif`|

DriveBC has no time-lapse. Still, resort gallery, official snow report, Avalanche Canada bulletin/map, expert outlook, Sherpa viewer, graphic and attribution links encounter the same embedded interception. They retain copy/manual access and existing in-app guidance. They span additional hosts and some dynamic paths. For separate approval, inventory and review each public destination, assign fixed host-side actions to approved constants only, verify any context or opt-in and repeat the interception and physical return tests. Review actual kiosk guest viewer matching and return controls separately. No expansion of that viewer or other apps here.

## Qualification

Debian 13 x86-64, disposable Core 2026.10.2 with frontend 20260930.4, Python 3.14.10, ifaddr 0.2.0, colorlog 6.10.1 for the CLI, Restic 0.18.0, browser Python 3.12.14, Playwright 1.62.0, Chromium 156.0.8078.79, WebKit 26.5 and Node 24.22.3. Core matched the prior lab and the reported household version. The installed ARM64 image identity is still a private preflight item. No Core upgrade.

|Offline checks|Result|
|---|---|
|Infrastructure unittest discovery|25 passed. Eight compiler, six lifecycle and eleven navigation tests|
|Mountain PR #44 host reference and PR #43 bridge regression|2 and 6 passed. Both historical staging records reproduced exactly|
|Merged Mountain UI, shipped calculations and selected synthetic service suites|57, 20 and 12 passed|
|Core, Chromium, disposable Restic and configuration|Baseline 0.2.0 on 0.7.0 and candidate on all three releases passed HTTP and TLS. Candidate configuration passed Core check_config. Separate upgrade drill booted the recovered 0.2.0 pairing and matched its original template|

122 passing tests plus staging, configuration and Core scenarios. During development a concurrent 0.7.0 TLS run exceeded the five-second Home view wait. The isolated run and upgrade drill passed without changing that wait. On the frozen 0.7.1 commit alone, 56 of 57 native UI tests passed. The 0.35/4.98 cm case expected a model split despite both being below 5 cm. PR #44 corrected the fixture and added a crossing case. All 57 passed at merged main with identical runtime. No Mountain edits.

- Real Core replayed off and on through 0.6.0 → 0.7.0 → 0.7.1 → 0.7.0, rejecting crossed pairs, redirects, bad MIME, oversized and altered responses. Exercised saturation and timeout, unauthorized requests, mid-read disable, revocation, HTTP guidance expiry, redacted logging, one explicit refresh, theme, camera cooldown, selection, five tabs, dialogs, Home return, resume and the native kiosk branch. Two encrypted disposable HA snapshots per run restored into clean destinations with all file bytes and modes checked.
- Chromium used 390 × 844, 1440 × 900 and 1920 × 1080 with a simulated dock and both Mountain themes for 0.7. Additional card fixtures exercised 320, 390 and 1366 CSS pixels. WebKit used the 390 × 844 simulated peer. The kiosk-origin path used the saved native card at 1440 × 900. Host confirmation exercised on the real Core frontend. External document requests were separately intercepted in browser fixtures with synthetic HTML. Physical WKWebView behavior remains unverified.
- Confirmed all five exact initial paths in Chromium and Snow Plot in WebKit. Checked null opener, empty referrer, absence of HA credentials, cancellation, focus, repeated tapping, untrusted activation, unavailable host, suppressed opening, manual fallback, opt-out, invalid keys and extra fields, mismatched selection, wrong source/origin/nonce, retired ports, logout, delayed replies and disconnect. Native 0.6 and disabled templates cannot request the new action. No provider traffic.

![Synthetic navigation comparison](navigation.jpg)

![Synthetic Core desktop and phone](overview.jpg)

Reviewed comparison sheets contain only synthetic browser excerpts. Raw captures, lab state and logs stay outside Git.

## Approved-window procedure

**Pending separate approval.** Owner reports that WW-06B was accepted and targeted encrypted HA and System recovery eventually passed. Mountain 0.7.0 still needs physical acceptance and finalization. Do not combine changes or reuse the old version-specific deployment script unchanged.

1. Complete the current Mountain acceptance and finalization first. Confirm its journal, recovery receipt and normal backup timer. Privately check the exact Core index, ARM64 platform manifest and image configuration digests, version, canonical config mount, viewer policy, session health, dashboard and native mapping, opt-ins, current release record, CLI, selector, served hashes, LAN and HA paths and archive health. Match all five installed 0.2.0 file digests against the manifest. Check the actual module registration, including its query. Stop on drift, outstanding work, insufficient space or inconsistent receipts.
2. Prepare and verify an encrypted pre-change checkpoint of the exact current pair as below. Retain the prior three changed files with owners and modes, full prior resource declaration and containing include/registration, matched immutable release and private journal/receipt. Check the previous 14 HA and 10 System path inventory against the current configuration privately. Counts alone cannot qualify recovery.
3. Stage only the verified 0.3.0 package off the live path. Compare the archive, extracted files, deployed bytes and ownership. In a controlled maintenance window atomically replace each of the three changed files on the same filesystem. Update the existing single JavaScript module query in its authoritative registration, preserving order, type and unrelated entries. No duplicate registration. Leave the same Mountain release running.
4. Run `python -m homeassistant --script check_config -c /config` inside the existing verified Core container against its actual mount. Inspect errors privately. Validate Lovelace resource and dashboard readback separately. On failure restore the prior files and registration before restarting. After success use the established single Core restart, wait for health and re-open or fully reload clients so the old custom element is unloaded. Verify the new resource response hash. Preserve sessions. No login reset, Pi reboot or Mountain restart.
5. Physically accept the checklist below on **0.7.0**. Verify a consolidated encrypted backup and targeted restores of that pair. Record approval, exact IDs and results privately.
6. Only in a separately approved Mountain window follow the [existing upgrade procedure](https://github.com/taylorrussell-sudo/whitewater-mountain/blob/55bc4b5ce914e42fd554a6e4f5c9a230eef8bb65/deploy/pi/README.md) for the frozen SHA and 0.7.1 CLI version. Verify the current operator utility against PR #44 release.json and private approval, locks, journal, rollback target, ingress flags and preflight. Verify both variants in staging without toggling live opt-ins. Repeat acceptance and recovery for the new pair, observing the existing finalization and backup gates.

### Installed inventory

|Under the HA configuration mount|Action|
|---|---|
|`custom_components/russell_wall_whitewater/manifest.json`|Replace 0.2.0 with 0.3.0|
|`custom_components/russell_wall_whitewater/view.py`|Replace compiler and pins|
|`custom_components/russell_wall_whitewater/__init__.py` and `bridge.js`|Verify and keep unchanged|
|`www/russell-wall-whitewater.js`|Replace from package frontend directory|
|Existing resource declaration|Change only `/local/russell-wall-whitewater.js?v=0.1.1` to `/local/russell-wall-whitewater.js?v=0.3.0` after identity verification|

Tests and release documents stay out of HA. No change to dashboard cards, dock, integration schema, secrets, storage schema, accounts, provider collection, services, ports, public access, archive v1, backup infrastructure or retention. No added persistent state. No modification of the companion repository.

### Recovery and rollback

Use the existing consolidated encrypted backup, locks and category tags at every gate. Reuse a matching verified finalization run where applicable. Check HA and System independently by exact snapshot ID against the same stable installation. Verify the previous result and next scheduled normal run. Avoid ambiguous, mid-switch and latest-by-time selection. Restore targeted paths with verification into separate empty private roots and compare digests, file types, owners and modes.

- HA coverage includes all five files, resource configuration and includes, dashboard and native kiosk mapping, viewer list and secrets reference, private auth state and matched Core configuration/image identity.
- System coverage includes immutable app or verified reconstruction material, release record and selector, service environment, operator utility, ingress, firewall and exact service fragments and drop-ins. Preserve the owner's WW-06B correction. Obtain actual FragmentPath and DropInPaths per installed unit and reconcile each absolute file path to its precise snapshot member and restored path. Check the app, edge and firewall units where installed and the edge firewall.conf drop-in where active. A basename match, directory match, symlink alias or equal path count is insufficient. If reconciliation fails, stop and retain the checkpoint and journal for a reviewed correction. The corrected private utility was not available for verification here.
- Boot matched restored software and state in isolation with synthetic peers, no provider connectivity and no device access. Keep guidance, images and transient exclusions intact. Check independent archive health and recovery separately.

**Before 0.7.1**, if HA reversal is required on verified 0.7.0, restore the matched 0.2.0 files and module registration, verify the five original hashes, validate config, restart Core once, reload clients and repeat checks. Preserve newer authentication state. **After 0.7.1**, first retain 0.3.0 and return Mountain to the verified 0.7.0 release. Use the existing reject path for pending activation or approved matched recovery if finalized. Verify journal, selector, health, served pair, LAN, HA and archive continuity. Only then consider a separately approved HA reversal. Stop on recovery discrepancies. The lab exercised synthetic HA recovery only.

### Physical acceptance checklist

- [ ] Desktop and iOS Companion on household Wi-Fi retain sign-in. Confirm excluded access still fails, themes, five tabs, swipe, details, refresh budgets, no automatic refresh POST, guidance and expiry.
- [ ] On opted-in cameras check Overview, gallery, changed enlarged camera, return, still cooldown, DriveBC exclusion, selected name, one trusted tap, correct official destination, cancellation, copy/manual fallback and browser blocking. Check background, wake, Home return, reconnect and no replay. Confirm Companion opens separately and returns without replacing the dashboard. If platform policy blocks this, retain copy and review Companion support separately.
- [ ] Physical wall uses the native iframe, normal dock, touch targets, Calendar and other routes. Check guest viewer allowlist and safe return, light/dark, wake and camera continuity. No assumption that the installed pilot accepts GIFs.
- [ ] Confirm standalone LAN behavior, health, logs, archive continuity and paired encrypted recovery at each gate. Use existing approvals for live navigation and never automatically fetch GIFs.

## Reproduction

Run from wall/whitewater-access in disposable isolation with both Git histories and the environments above. Export MOUNTAIN as a read-only clone at the verified merge, CHROMIUM and RESTIC as executable paths, and CORE_PY and BROWSER_PY as the separate interpreters. Install WebKit for Playwright. The lab uses loopback only. Run one Core scenario at a time.

```sh
set -eu
export MOUNTAIN CHROMIUM RESTIC
export CHROMIUM_PATH="$CHROMIUM"
out="$(mktemp -d)"
pkg=3695460f9b3723e33ee6216bf2a499fc5b51a9bd
git diff --exit-code "$pkg" HEAD -- custom_components frontend
git archive --format=tar "$pkg" custom_components frontend > "$out/whitewater-0.3.0.tar"
sha256sum "$out/whitewater-0.3.0.tar"
"$BROWSER_PY" -B tests/release.py > "$out/manifest.json"
diff release/0.3.0/manifest.json "$out/manifest.json"
WW_EVIDENCE="$out" "$BROWSER_PY" -B -m unittest discover -s tests -v
for rev in d114cfc567e660edf4edf35c2a7982280dad5a2c 9d991908c9292e72c94ab619a7cc8f55209aff40 55bc4b5ce914e42fd554a6e4f5c9a230eef8bb65
do
  mkdir "$out/$rev"
  git -C "$MOUNTAIN" archive -o "$out/$rev.tar" "$rev"
  tar -xf "$out/$rev.tar" -C "$out/$rev"
  "$CORE_PY" -B tests/lab.py run "$out/$rev" "$BROWSER_PY" "$out/screens-$rev"
done
"$CORE_PY" -B tests/lab.py upgrade "$out/9d991908c9292e72c94ab619a7cc8f55209aff40" "$BROWSER_PY" "$out/upgrade"
```

Use [WW-06B reproduction](../../handoff-2026-12-28.md#reproduction) for the PR #43 tests at their recorded revision. At the verified Mountain merge follow [PR #44 reproduction](https://github.com/taylorrussell-sudo/whitewater-mountain/blob/f7430574225d2b85c38c44638415ca8de1294c35/review/v0.7.1/TESTS.md) for the UI, decision, stage and host checks. Set ACCESS to an archive of the exact previous infrastructure access directory for that historical host test. The selected service suites are test_backcountry, test_cameras and test_http.
