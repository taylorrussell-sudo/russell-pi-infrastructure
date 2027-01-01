# WD-08B.3 · Owner procedure

**Hold installation until local semantic review and preflight pass.** The
published code contains no production mapping. The owner observations verify
identities and layout. Occurrence order, proximity and hashes alone cannot
prove behavior. One operator with private source access can resolve the
remaining inputs locally. Keep every filled file, plan key, original,
restore and transcript private. No live access by Codex.

## One read-only preflight

Use a clean trusted checkout at the exact independently reviewed PR SHA.
Use Python 3.10+ and Git. The working directory below is `wall/home-v7`.
Use the actual trusted configuration root (default
`$HOME/HomeAssistant/config`) or an equivalent verified copy. Supply the
existing owner-only case directory and previously restored config root from
an identified encrypted snapshot. Reuse prior proof for unchanged loaders,
dependencies and application releases. See [recovery](#encrypted-recovery).
If there is no existing suitable restore, obtain that evidence under the
existing backup authorization before installation. Preflight never runs a
backup or restore.

Prepare **one** private, mode 0600 review input from
[review.template.json](review.template.json) in the case directory outside
Git, HA and served paths. Reconcile the installed fingerprint-matched v6 and
settings bodies with the [contract below](#private-review-input). Do this in
a trusted local editor with sync and telemetry off. Decode data URLs as text
only. Never run extracted code. The adapter and checks cannot infer script
semantics. If the input is absent the same command gives bounded alias, line
and marker hints and fails closed. No source or real identifiers are printed.
Do not send the files to GitHub.

Set REVIEW_SHA to the exact reviewed 40-character commit, CASE to the private
directory, PRE to the restored config root. Use absolute paths. Run together
in Bash, keeping the variables for the subsequent approved procedure.

```bash
set -euo pipefail
umask 077
: "${REVIEW_SHA:?}" "${CASE:?}" "${PRE:?}"
cfg="$HOME/HomeAssistant/config"
test "$(git rev-parse HEAD)" = "$REVIEW_SHA"
test -z "$(git --no-optional-locks status --porcelain -- .)"
sha256sum -c SHA256SUMS
wd08=(python3 -B migrate.py --revision "$REVIEW_SHA" --config "$cfg"
      --review "$CASE/review.json" --bundle "$CASE/v7")
"${wd08[@]}" --restored "$PRE"
```

Expect `PASS preflight` and a private plan digest. Any FAIL blocks staging.
The script checks 59 registrations by identity, the seven exact decoded
inline resources, two local loader digests, the literal inventory and
controller markers. It reads registered local JS for collisions and never
fetches URLs. It checks the dashboard and resource rollback files against
the restore, includes any selected local art, and validates the transformation
in memory. The plan binds configuration, registrations, review and both
candidate modules. Resource positions and real route names are never assumed.
Externally delivered or dynamically constructed definitions and actual bridge
effects need local review. A marker match cannot establish that a dock is active.

### Private review input

Use only the following supported shapes, after confirming each in context.
A mismatch is a compatibility failure. Do not select the closest shape.
The fixture's aliases are deliberately shuffled and its source hash is
different. Never reuse its values.

* Keep source_sha256. Match the unique quoted literals in v6 in first-use
  order using [migrate.py](migrate.py) LITERAL. Map each role to its
  confirmed E-number string. For indoor use the confirmed sensor alias or
  `current_temperature` for the climate attribute. Confirm E5, E14 and E15
  by actual use. Verify the radon switch is read only. The dashboard will
  hold the resolved IDs privately. No mappings belong under www.
* Verify click and pointer handlers, service helper, more-info targets,
  prompts and actual script bodies privately. For desk, patio, tree, spark,
  fan and group members use `toggle` or `explicit` for domain toggle or
  state-dependent turn_on/turn_off with entity_id. Set details to the
  supported role names using HA more-info. Verify brightness is HA 0–255.
  Members is the ordered array of existing light/switch aliases. Group is
  `any` or `all` for its On rule. Verify individual member toggles and the
  existing Christmas script match this management UI. Never include radon.
* Each script action must independently match `start` for script.turn_on
  with entity_id, or `direct` for the service of that exact script with
  empty data. No additional arguments are supported. Confirm is the list of
  prompted roles, always including departure. Verify existing patio and
  vehicle settings stay inside the unchanged departure routine and verify
  the vehicle warning, warm and frost paths. Verify the climate entity uses
  a single Celsius target with explicit HA bounds, step and absolute
  climate.set_temperature with entity_id and temperature. Stop for other
  contracts, missing capabilities or unresolved permissions.
* Confirm battery in %, range in km, Grizzl-E power in W or kW. Map the
  charger's raw enum values in states to Charging, Idle, Standby,
  Disconnected or Fault. Link describes the verified binary sensor as
  `connected` or `charging`. Positive is `on` or `off`. Supply positive
  integer age limits in seconds for vehicle and charger only if verified
  for HA last_updated. Verify zero/nonzero power consistency is appropriate.
  Missing, stale or inconsistent readings inhibit cabin and frost commands.
  Charger activity is labelled separately from vehicle measurements.
  Do not infer vehicle charging from a plug alone.
* Inspect settings get/set/reset/subscribe, including v6 usage around
  lines 459–524 and the controller near lines 3, 29 and 33. Require a
  synchronous get object with mode, effectiveTheme, lightStart and darkStart,
  set accepting one object with mode and both boundaries, and reset without
  arguments. Select theme `clock` for HH:MM or `minutes` for minutes since
  midnight. Confirm 07:00–19:00 reset. The adapter also checks shape and
  readback at runtime. The original controller retains its key, persistence,
  reevaluation, resume and storage handling. Leave the validated bridge intact.
* Follow the actual img reference in v6. For existing approved public-safe
  local art set artwork to an object with path (simple literal /local/ path
  ending in png, jpg or webp) and sha256. Verify bytes and original appearance
  privately. A remote reference discloses client requests and adds a network
  dependency. Do not request it or copy it. For remote, unavailable or
  incompatible art explicitly select `"omit"`. No substitute is generated.
* Verify all other resource definitions, custom elements, dock activation,
  application isolation, restrictions, release versions and user access.
  Require the reviewed common audience, one active dock per route after
  replacement, no independent injected legacy navigation, no competing
  definitions. Confirm the Music and Chores objects at positions 3 and 6.
  Only then set reviewed to
  `["roles","calls","group","measurements","theme","art","other-resources"]`.
  This is the operator's attestation. The software validates the schema,
  domains and pins, not the truth of that review.

## One proposed installation and finalization sequence

**Separate explicit approval required.** Use the same clean checkout and
exclusive dashboard edit window. Confirm the current production frontend
matches the reviewed behavior, backup coordination is clear, rollback
material is available and preflight passed. Rehearse the same transformation
and reversal with synthetic peers in isolation. Keep the session signed in.
Do not edit live .storage, change Core, or alter other dashboards.

1. **Stage.** Set PLAN to the exact preflight digest. Only stage writes
   files, exclusively into a new private directory. Check revalidates the
   staged package and live baseline before installation.

   ```bash
   : "${PLAN:?}"
   "${wd08[@]}" stage --expect "$PLAN" --restored "$PRE"
   "${wd08[@]}" check --expect "$PLAN"
   ```

   Review before.json, resources.json and after.json locally. The first
   two are rollback values for the dashboard and registration list.
   Keep the full original storage files in the verified encrypted checkpoint.
   Each single panel stack becomes one shell with the original content
   directly inside, except Home. Paths, order, icons, titles, the complete
   kiosk_card and unrelated values remain intact. Calendar stays the first
   regular view. Other views become subviews. Visibility is unchanged.
   [HA frontend routing](https://github.com/home-assistant/frontend/blob/20260930.4/src/panels/lovelace/hui-root.ts#L760-L788)
   selects the first visible view at root and keeps query parameters.
   [Header selection](https://github.com/home-assistant/frontend/blob/20260930.4/src/panels/lovelace/hui-root.ts#L548-L625)
   renders the title with one regular view and a back control on subviews.
   The native menu remains at Calendar and editing retains admin tabs.
   Hiding every view would leave no valid first selection.

2. **Install via the existing resource and dashboard mechanisms.** Copy
   only the two generic JS files to new files in the actual www directory.
   Require trusted parents, no symlinks, no path collisions and the existing
   public loader ownership, mode, ACLs and labels. Use the same approved
   file publication method as the loaders. Never copy the bundle wholesale.
   Compare both destination digests to [SHA256SUMS](SHA256SUMS).
   Add exactly one JavaScript module in Settings → Dashboards → Resources,
   `/local/production-v7.js?v=49c4ac4bdadd`. Its relative import is
   `/local/russell-wall-v7.js?v=dc2d279bb55f`. Do not register the latter
   separately. Keep all 59 old entries and order. Confirm the two served
   response bodies match their files and JavaScript MIME types. Reload the
   client. Immediately compare the dashboard editor contents with before.json.
   Stop for any intervening edit. Replace the raw configuration of
   /wall-integration-test only with after.json (JSON is valid YAML) and save.
   Reload clients without clearing sessions. Wait for storage persistence.
   Verify semantic dashboard readback, one new module and both file hashes.

   ```bash
   "${wd08[@]}" installed --expect "$PLAN"
   ```

3. **Physical acceptance.** Any failure stops finalization. No physical
   service test is authorized here. Use only synthetic peers for dispatch.

   - [ ] Cold and warm root entry reaches Calendar. All six routes,
     back/forward, kiosk/cache flags, app resume and editor access work.
     No duplicate tabs, dock, auth prompt or changes to other dashboards.
   - [ ] Touch wall 1920×1080, desktop, tablet and Companion portrait and
     landscape have safe insets, reachable dialogs and no hidden footer,
     scroll traps or outer wall scroll. Check Calendar date and weather,
     Whitewater household and loopback kiosk, access denial, frame recreation,
     External Viewer return, Music, Spotify and Chores.
   - [ ] Confirm v6-equivalent displays, original art or approved omission,
     indoor and target units, charging source, stale behavior, separate lights,
     management-first Christmas, Systems status and hidden sauna. Open then
     cancel departure. Never confirm on a physical device during qualification.
   - [ ] Verify automatic, manual and overnight themes, shared distribution,
     unchanged independent apps and browser-local persistence on a disposable
     client. Check session continuity and absence of unexpected actions.

4. **Finalize.** Complete the encrypted recovery check below. Keep the old
   resources and private before/after evidence until acceptance is recorded.

## Encrypted recovery

Use the existing encrypted Restic/Rclone Home Assistant category and lock
coordination. No retention, timer, exclusion or pruning changes. Resolve
the actual archive prefix, exact full IDs, successful job receipts, key access
and scope. Reuse [the existing selector](../../docs/wd-00/operator.md) if
applicable. For both checkpoints prove the selected members were restored
into distinct new private paths with matching contents and metadata.
Use recent verified evidence for unchanged files. Do not repeat unrelated
OS, Docker or Mountain qualification.

The dashboard and resource stores contain the private mappings, all v6/v5
inline bytes, theme controller, bridge and legacy registrations. The two new
files are under the existing HA config tree. Expected coverage depends on
current stage rules and exclusions. Check the two stores and both new files
explicitly. Include selected artwork. Keep verified prior coverage for both
loaders, scripts, dashboard registration, unchanged resources and their
dependencies. Browser-local preferences stay outside Restic unless the
existing client backup covers them. No new standalone configuration is
needed at runtime. The private review can be reconstructed from after.json,
the alias list and art digest. Keep the review and exact Git revision in
the private recovery record.

After acceptance use **one** existing consolidated encrypted backup, scheduled
or separately approved, verified to contain the changed HA category. Check
its exit status, timer enabled/active and next run against the original
schedule. Use the existing authenticated local Restic environment and a
fresh, protected empty RESTORE path, after privately confirming the actual
`/home-assistant/config` archive mapping. Restore only affected paths.
Add an include for any selected art. Omit the two v7 includes for a previous
checkpoint. Never restore over active data. Keep Restic output private.

```bash
: "${SNAPSHOT:?}" "${RESTORE:?}" "${BACKUP_TIMER:?}"
[[ "$SNAPSHOT" =~ ^[0-9a-f]{64}$ ]]
systemctl is-enabled --quiet "$BACKUP_TIMER"
systemctl is-active --quiet "$BACKUP_TIMER"
systemctl list-timers "$BACKUP_TIMER" --no-pager
test ! -e "$RESTORE"
mkdir -m 700 "$RESTORE"
restic restore "$SNAPSHOT:/home-assistant/config" --target "$RESTORE" --verify \
  --include /.storage/lovelace.wall_integration_test \
  --include /.storage/lovelace_resources \
  --include /www/russell-wall-v7.js --include /www/production-v7.js \
  "${ART_INCLUDE[@]}"
"${wd08[@]}" final --expect "$PLAN" --restored "$RESTORE"
```

Set ART_INCLUDE to an empty Bash array or to two items, --include and the
exact archive member under /www. Final checks content, owner/group, mode,
extended attributes and live semantic readback. A pass alone cannot prove
snapshot provenance or functional recovery. Exercise targeted reconstruction
and reversal in a clean isolated dashboard with synthetic peers. Keep the
post-change snapshot ID, checks, timer evidence and acceptance privately.

## Rollback

Under reversal authority freeze edits. Check for drift against after.json and
the one added registration. For interrupted installation compare only the
completed changes. Stop on unrelated edits. Restore before.json using the
same dashboard editor, then remove **only** the new entry registration.
Retain all previous resources including the original inline implementations.
Reload the clients. Verify with the following read-only check.

```bash
"${wd08[@]}" rolled --expect "$PLAN"
```

Confirm original six stacks, navbar, v6, default route, sessions and themes.
Remove only the two now unreferenced files after verifying ownership and
candidate hashes under reversal authority. If the private bundle is lost,
use the verified pre-change restored dashboard data.config and resource
data.items for comparison and scoped editor recovery. Never replace unrelated
storage, auth or database state. Recheck the backup timer and record the
selected working version privately.
