# WW-12C installation and reversal plan

For separate owner approval only. No operational action has been performed. A failed check stops advancement. Keep the last verified working pair, journal and private recovery evidence intact.

## Establish the baseline before touching files

1. Obtain the missing **Mountain 0.7.2 finalization evidence**. Privately reconcile the journal and stable status, actual selector, release record, CLI, settings, service and edge health, webcam state, served pair, viewer r05 and independent forecast archive v1 writer. Record the last committed archive interval, normal cadence, errors and available space. Verify Core 2026.10.2, exact launch definition, persistent mounts, container changes, image index, ARM64 platform manifest and image configuration digests separately. Confirm recovery availability. Stop on drift, pending work or an unknown release.
2. Resolve the real host mapping for Core's `/config`. For every installed path in the [manifest](manifest.json) verify SHA-256 against `previous_sha256` and [0.3.1](../0.3.1/manifest.json). Record `stat -c '%u:%g %a %h %n'` per file and compare to verified restored metadata. Require one regular file, single link, trusted ancestors, no symlinks, no unexpected writers and Core read access. Preserve each path's exact numeric owner, group, mode, ACLs, extended attributes and security context. Never infer IDs from Git, lab or parent ownership. No recursive ownership or permissions changes.
3. Verify the encrypted checkpoint below for this exact unchanged baseline. Record configuration validation, dashboard readback, both working routes, session and viewer policy, private LAN access and denial before the window. Confirm an exclusive maintenance window clear of scheduled jobs. Keep a private protected rollback directory outside served paths, with both original files, verified digests and metadata, paired selector, prior arguments, approved restart method and recovery references. Keep secrets and receipts out of Git.

## Encrypted evidence required before and after

Reuse a suitable existing scheduled or finalization result. Check host, completion, category, immutable full snapshot IDs, timestamps, coherent release/configuration coverage, key availability, locks, exclusions, last and next scheduled runs and actual ability to recover. A time, tag or successful job alone proves no recovery. Exclude incomplete, mixed and ambiguous runs. Reuse valid verified evidence for unchanged members. If coverage is missing, stop for one separately approved coherent checkpoint through existing infrastructure. Preserve schedules, retention and exclusions.

**Targeted file recovery** means verified extraction of the selected HA and System members to separate empty, private destinations and comparison of exact member mappings, file type, bytes, links, owner, mode and extended metadata. Resolve absolute and relative source prefixes privately. Reconcile the previous 14 HA and 10 System paths against current inventory, never by count alone.

* HA includes all five paths below, `configuration.yaml`, authoritative includes, secrets and approved viewer list, dashboard and registration, native card, dock and theme dependencies, resource registration and containing files. Trace YAML or actual storage keys including applicable `.storage/lovelace_dashboards`, `.storage/lovelace_resources`, dashboard store, `.storage/auth`, local provider and session stores. Keep normal coherent Core recovery coverage.
* System includes matched Core launch and image identities, mount definitions, recoverable Mountain release or verified reconstruction, `current` selector, `release.txt`, `service.env`, operator wrapper, upgrade utility and recovery template. Include active edge `nginx.conf`, `proxy.conf`, `ingress/`, applicable `firewall.nft`, and actual unit FragmentPath and **all** DropInPaths for `whitewater-mountain.service`, `whitewater-mountain-edge.service` and `whitewater-mountain-firewall.service` where installed. Include the edge's `firewall.conf` drop-in and effective dependencies. Map exact installed paths through exact snapshot members to restored files. Preserve independent archive recovery evidence under its own procedure. No bulletin content, transient images or caches as new targets.

**Functional restore** additionally requires booting matched software and coherent restored state in a clean, default-deny isolated native lab with synthetic peers, separated from artifact acquisition. Verify configuration, authentication and denial, both views, services and archive compatibility. Do not connect restored automations to devices or providers. **Full rebuild** also requires bare-system provisioning, OS, storage, network, all services and persistent data plus end-to-end acceptance. Record which level actually passed and outstanding drills separately. Never infer one from another.

## Approved HA window only

Use package commit `351a26cb5b036889755184cb5839837c4046aa3c` from the reviewed tree. Build offline from `wall/whitewater-access` with `git archive --format=tar 351a26cb5b036889755184cb5839837c4046aa3c custom_components frontend`. Check its digest in the manifest and extract only in private staging. Compare all five candidate hashes and byte counts. Map frontend to www. Never unpack over Core.

| Under /config | Action |
|---|---|
| custom_components/russell_wall_whitewater/manifest.json | Replace, 317 bytes |
| custom_components/russell_wall_whitewater/view.py | Replace, 10510 bytes |
| custom_components/russell_wall_whitewater/__init__.py | Verify and retain |
| custom_components/russell_wall_whitewater/bridge.js | Verify and retain |
| www/russell-wall-whitewater.js | Verify and retain |

1. Keep Mountain 0.7.2 running. Prevent reloads or restarts through the two replacements. Stage both files on the same filesystem with the verified destination metadata. Verify bytes and metadata before atomic renames, replace compiler then manifest, and recheck all five. On any partial write restore **both** originals immediately and verify before allowing restart.
2. Run `python -m homeassistant --script check_config -c /config` in the matched Core environment. Independently verify the single module `/local/russell-wall-whitewater.js?v=0.3.0`, registration order and served bytes, saved route, `custom:russell-wall-whitewater`, complete original `kiosk_card`, viewer secret and dock. No resource re-registration, cache purge, entity, dashboard or configuration edits. On failure restore both files and revalidate before restart.
3. Restart Core once using the verified existing supervisor or container procedure. No Pi reboot, Mountain, edge or writer restart. Wait for readiness and reconnect clients. Verify loaded component version, hashes, metadata, startup health, existing logins and both routes. Check the following list and obtain owner acceptance.
4. Verify post-change targeted encrypted recovery for **0.3.2 with 0.7.2** against candidate hashes, unchanged metadata, dashboard, auth and System inventory above. Reuse eligible consolidated results. Record IDs, exact comparisons, next timer and archive continuity privately. Hold Mountain approval for any unresolved recovery gap.

## Physical checks at each release gate

- [ ] Record pair, device, viewport, theme, date and tester privately. Verify saved native iframe on the physical wall, usable dock and scrolling, touch, theme authority, adjacent routes, r05 links and safe return. Respect existing blocked destinations.
- [ ] Desktop and iOS Companion over approved paths with permitted and denied users, cold and concurrent clients, sleep/wake, reconnect, tab return, revocation with a disposable test identity and original network isolation. No credential leakage, unexpected login or response-body logging.
- [ ] Check five tabs, model detail, refresh and cooldown, road and opted-in resort images, enlargement, five named mobile GIF confirmations, cancel, copy and safe return. No DriveBC GIF. Check explicit bulletin, source addresses, expiry fallback and independent Sherpa under existing permissions.
- [ ] After a separate 0.8.0 switch verify the six cards, single-row week, compact selector, both themes and legible regional wording. Leave automatic retrieval off. Use synthetic testing for failure and automatic scenarios.
- [ ] Compare Core and browser memory, swap pressure, responsiveness and thermal state on the 4 GB Pi. Verify the independent v1 writer continues through the next expected interval without gaps, duplicates or errors. No archive migration or rewind.

## Later Mountain window and failure order

Only after separate approval use the [Mountain procedure](https://github.com/taylorrussell-sudo/whitewater-mountain/blob/e8d299a2ed29626ade4af596fc4df22264276cdb/deploy/pi/README.md#one-command-activation-for-a-reviewed-release). Verify the exact reviewed selector against the staged runtime `1c05fc972e10593661a5167105098a121fd4880f`, CLI 0.8.0 and both [response sets](manifest.json). Verify the unchanged upgrade utility SHA-256 `ccc2478ab948257b04c46f5eee4fc650b670f1029ee6305cf98d8beccc2a33af`. Use the existing private wrapper, locks, status, preflight and unchanged LAN and System options. No configuration plan or automatic switch here. On preflight failure do not switch. After activation verify both paths and physical checks before finalizing once. Verify the finalization receipt, paired HA/System targeted recovery and archive continuity. On interruption inspect status, wait for idle and resume verification of the exact result. Never retry a backup blindly.

**Reverse Mountain first** if 0.8.0 is active. Keep HA 0.3.2. Use the established journal reject path for unaccepted pending activation, or separately approved matched recovery after finalization. Restore the exact 0.7.2 selector, release record **and prior arguments together**. The older CLI cannot parse `--automatic-bulletin`. Verify journal, CLI, settings, served hashes, health, both routes and archive continuity. If any check fails, retain the dual-version host and investigate.

**Host reversal** requires proven 0.7.2. Restore only the two private 0.3.1 originals under the same exclusion and atomic replacement procedure, verify all five old hashes and metadata, validate configuration, restart Core once if the candidate ran, reconnect and repeat acceptance and recovery checks. Preserve current auth, history, archive, module and configuration. Before installation, withdrawal only requires closing the unmerged review.
