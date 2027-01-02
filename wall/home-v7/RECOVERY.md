# WD-08B.5b · Historical owner procedure

For an existing v7 installation, use [WD-08C](UPDATE.md). The original
transition and its acceptance gate below apply only to WD-08B.

This supersedes the WD-08B.5a qualification and all earlier installation
instructions. Keep the previous case intact. Use a fresh checkout and case. The approved design and production baseline stay fixed. The
candidate is for independent review. No production change is authorized.

## 1. One local qualification

Use the single revision-pinned Bash block in [PR #14](https://github.com/taylorrussell-sudo/russell-pi-infrastructure/pull/14)
from the existing Pi owner account. The public checkout needs Git, Bash,
sha256sum and Python 3.10+ with its standard library. No clone, token,
package install, new service or configuration edit is required beforehand.
Use a private, unserved, unsynchronized home directory and the normal account
with read access to the dashboard stores. Keep the shell variables WD08B and
WD08REV for later. If reconnecting, select that same private .wd08b directory
under HOME and the exact reviewed SHA from the PR. Never use another
checkout or the current tip implicitly.

The block verifies the Git object and clean tree before running the local
utility. The default mode only reads local evidence after acquisition. It
creates an exclusive 0700 case beside the checkout, with a 0600
candidate.json. Both are outside HA and Git. It never runs v6, calls HA,
reads auth storage, fetches art, triggers a script, invokes Restic or writes a
production file. Send **only** the bounded report starting at WD-08B.5b
QUALIFICATION. Never send the case, checkout paths, receipts, private
screenshots, source, logs or storage files.

* PASS means the stated local check succeeded. FAIL means bad input or
  identity. BLOCKED means unsupported or unsafe to use. REVIEW identifies
  a bounded question or a separate checkpoint. A null plan key cannot stage.
  Exit 2 means the candidate is incomplete. Exit 0 still requires independent
  review, runtime checks and a verified recovery checkpoint.
* The [pins](migrate.py) cover Home v6 and v5, settings, bridge, all three
  retained inline resources and both household loaders. Matching bytes
  identify resources independently of order. Registration alone cannot
  prove an old dock is active. Unresolved remote/HACS implementations are
  never fetched. Check for active competing navigation on the real client.
* [Static recognition](inspect_v6.py) requires the exact Home, settings and
  bridge fingerprints. It checks WD-08B.4A line windows, literal domains,
  collections, the handler selector, dataset field and data-entity links,
  service helper, script targets, visibility and confirmation guards. The
  report gives control counts, entity aliases and vehicle confirmation order
  without exposing private action names. The earlier generic recognizer
  remains limited to synthetic regression examples. No fallback can bypass
  the pinned checks. The two outdoor switches form the Christmas group.
  Tree and Twinkly use explicit light services and separate HA more-info.
  The four original scripts receive script.turn_on with entity_id only.
* The installed thermostat delegates to HA. Its details remain available
  through native more-info. E14 supplies the independent indoor measurement.
  Only an explicit outside-temperature association selects E15. Otherwise
  E15 stays unassigned and the weather reading needs runtime verification.
* The charger threshold and comparison come from the private E10 expression.
  E11 alone cannot establish charging. An explicit positive connection label
  permits connection wording. E17 supplies the status directly. No custom
  enum table, last_updated test, last_reported requirement or age policy.
  The adapter guards unavailable, contradictory, explicitly stale and fault
  states. The shared controller retains numeric minutes, partial updates,
  rejection handling, reset, route checks and browser-local persistence.
* Only the original literal HTTPS image from the verified source qualifies.
  The URL stays in the private candidate and subsequently the authenticated
  dashboard. No external URL goes into a public module. Credentials, query
  strings, fragments, IP addresses, local hosts, traversal and unsupported
  image paths fail closed. The browser uses an anonymous image request with
  no referrer. A failed load displays Image unavailable. No proxy, separate
  downloader, persistent cache, new host or substitute asset is installed.
  Control checks are reported independently from artwork.
* When an already authorized restored config directory is available in
  WD08_RESTORED_CONFIG or PRE, compare both stores and their metadata. Only a matching copy can supply optional historical
  recorder evidence. The query is immutable and restricted to resolved
  measurement roles. It never opens the active database. No matching restore
  or protected WD-00 receipt leaves a separate recovery review. There is no
  discovery questionnaire or operator attestation. Resolve only the listed
  exceptions against the report before approving installation.

## 2. One installation sequence, only after review, merge and explicit authorization

Use the exact qualified revision. Verify the merged release contains those
bytes. Resolve every static exception first. Require an authorized operator
with existing Restic/Rclone access, a successful guarded pre-change receipt,
the usual WD-00 coordination and a quiet dashboard editing window. Keep the
existing recovery record independently reachable. No overlapping maintenance,
ambiguous WD-00 transaction, job, restart, retention change or live storage edit.

**Runtime and artwork gate.** During the approved installation window,
use the existing signed-in HA UI and the working v6 view. Without calling
services, compare the actual states and attributes, service availability and
permissions against the private candidate. Confirm indoor/outdoor sources,
°C, supported target, step, bounds and mode. If an adjustment prerequisite
is absent, require working native details and disabled compact adjustment.
Check battery %, km, W or kW, the extracted threshold in raw units, the
binary sensor meaning, current charger status and existing script availability.
Keep uncertain data and trials guarded. Stop for any unexplained discrepancy.
Never expose the private map or ask for new credentials.

Before staging, the owner must approve continued use of the original host
and image under the existing provider terms. Confirm the original reference
is direct, trusted, non-redirecting and suitable for anonymous cross-origin
display. The provider will see a browser request and client network address.
The existing origin policy and provider CORS settings must allow it. The
browser may follow redirects. Do not approve an untrusted or redirecting
source. No fetch occurs during qualification. Invoking stage-approved-image
explicitly confirms this decision for installation. If approval or compatibility
is missing, stop before changing HA. Do not substitute another image.

[Recovery checks](recovery.py) use the existing [WD-00 selector](../../tools/wd00/snapshots.py),
the single installed guard drop-in or existing WD00_ROOT, and the corresponding
site and backup receipt. If the normal account cannot read protected state,
use the existing authorized operator's private copy of just the current
backup-receipt.json and unit names via WD08_RECEIPT, WD08_UNIT and WD08_TIMER.
Refresh those inputs for closeout. Never loosen permissions or copy credentials.
A tie requires a previously verified full WD08_SNAPSHOT for that interval.
Clear any pre-change override before selecting the post-change snapshot.

Run in Bash. The stage first re-extracts private facts, compares the approved
plan, verifies pre-change backup membership and performs a **targeted restore
to a fresh private directory**. It saves the full private snapshot identity,
receipt digest, member digests and restored path. It compares bytes, uid/gid,
mode and xattrs. It then stages before.json, resources.json, after.json, the
plan and two public modules. Check repeats the original-store, registration,
bundle, provenance and file checks. Stop at any failure. If stage already
succeeded, reuse its checked bundle. Never replace an occupied module path.

```bash
wd08_check() (
  set -eu
  cd "${WD08B:?}/repo/wall/home-v7"
  test "$(git rev-parse HEAD)" = "${WD08REV:?}"
  test -z "$(git status --porcelain)"
  sha256sum -c --quiet SHA256SUMS
  WD00_ROOT="${WD00_ROOT:-${wd_root:-}}" python3 -ESB qualify.py "$WD08REV" "$1"
)
(
  set -euC
  umask 077
  bundle="$WD08B/case/bundle"
  www="$HOME/HomeAssistant/config/www"
  if test ! -e "$bundle"; then wd08_check stage-approved-image; fi
  wd08_check check
  for name in russell-wall-v7.js production-v7.js; do
    test ! -e "$www/$name" && test ! -L "$www/$name" || exit 1
    cat "$bundle/$name" > "$www/$name"
    cmp -s "$bundle/$name" "$www/$name"
    chmod 0644 "$www/$name"
  done
)
```

Using the existing signed-in HA admin UI, make only these two edits. Keep a
second authenticated admin tab for reversal. Do not upload the case or
dashboard to www. Transfer the JSON only via a private local editor/clipboard.

1. Settings → Dashboards → Resources. Add exactly one JavaScript module
   `/local/production-v7.js?v=db4fa6685c49`. Its import selects
   `russell-wall-v7.js?v=d27d487d867d`. Keep all original 59 entries.
2. At /wall-integration-test edit the dashboard in the raw editor. Replace
   only its configuration with the complete private bundle/after.json.
   JSON is valid YAML. Save, let HA persist, reload the frontend normally
   without clearing sessions or browser preferences. Run `wd08_check installed`.
   Require both file digests, the one addition, all existing registrations
   and full transformed configuration to match. Unexpected drift stops work.

The original panel paths, order, metadata and five non-Home content objects
remain intact, including Whitewater kiosk_card. Calendar stays the sole
ordinary entry. Five HA subviews preserve direct paths and back navigation.
The dock belongs only to the six shells. No global toolbar hiding or view
visibility override. Confirm actual frontend behavior before acceptance.

## 3. Physical acceptance and one recovery closeout

* Open the bare dashboard, all six routes, history and admin entry. Check
  wall fullscreen and touch, Companion both orientations, safe areas, large
  text, background/resume, dock clearance, native tab behavior, kiosk/cache
  flags and first-paint frame fit. Check authenticated Calendar, Whitewater
  household and native kiosk, External Viewer, Music, fixed-dark Spotify and
  Chores. Verify no other dashboard changed.
* As the existing wall user compare real values, units, modes, bounds,
  increments, scripts and service availability. Verify the original image,
  battery, range, separate charger state/power, explicit stale flags and disconnect
  handling. Confirm no sauna, read-only radon in Systems, no unsolicited
  dispatch. Check details separately from toggles, Christmas management first,
  independent tree and Twinkly, cancel Departure and vehicle prompts. Keep
  the vehicle warning. Never test physical actions without separate authority.
* Test Light, Dark, Auto, quarter hours, unequal and overnight times, reset,
  persistence and bridge isolation. Restore prior local preferences. Confirm
  no monitor schedule changes. On failure use the rollback below.
* Only after actual owner acceptance run `wd08_check accepted` once. Allow
  **one** existing consolidated encrypted backup to finish on schedule or use
  the previously approved WD-00 run-backup procedure once instead. Verify
  success. Then run `wd08_check final` with that job's current evidence.
  Require a successful unit and matching config inode, a post-acceptance
  interval, enabled active 03:00 timer with next run and unchanged job receipt
  across verification. The helper selects one full home-assistant snapshot
  within the receipt interval, checks exact archive members, runs Restic
  restore --verify on just the affected files into a fresh private directory
  and repeats metadata, content and live readback checks. Retain closeout.json
  and the pre-change evidence securely off-host with the existing recovery
  record. Keep protected snapshots. Never restore over active files.

The WD-00 archive prefix is /home-assistant/config. Required members are
.storage/lovelace.wall_integration_test, .storage/lovelace_resources, and, after installation, www/production-v7.js and
www/russell-wall-v7.js. The private bindings and original image reference are inside the dashboard.
The remote image bytes are outside the backup and depend on the provider.
The registered inline fallback resources, settings and bridge are in the
resource store. Browser-local preferences remain on each client. Retain recent
verified evidence for unchanged loaders, scripts, dashboard registration,
applications and their independent rollbacks. [WD-07](../../docs/wd-07/operator.md)
limits its exclusion to Music thumbnails. The actual backup script is local.
Expected staging coverage, backup success, verified restore and functional
acceptance are separate findings. This procedure does not certify full DR.

## 4. One rollback for partial or complete installation

Run `wd08_check rollback`. It reports whether the dashboard and registration
changed and lists only verified v7 files. Stop on unrelated drift, a changed
file, or missing evidence. Reconcile under the existing recovery process
before touching anything else.

1. If dashboard changed, use the same raw editor to restore bundle/before.json.
   If the entry was added, remove just the exact versioned module registration
   through Resources. Keep every previous entry, including inactive ones.
2. After persistence rerun `wd08_check rollback`. Require both flags false.
   Move only the reported digest-matched v7 files out of www into the private
   case under unused names. Recheck with `wd08_check rolled`. Reload normally.
3. Confirm v6, the old navigation, six routes, settings, sessions, loaders
   and backup timer. Record the result privately. If the bundle is lost, use
   the isolated pre-change restore for data.config and data.items comparison
   through the same HA editors. Never overwrite storage, auth or the recorder.
