# Operator proposal · owner approval required

**Do not install from this PR.** The private release has not been reconciled, the native renderer needs a source-use and security decision, and physical and recovery qualification remain open. Keep the working viewer and kiosk. Never paste private receipts, paths, profile names, identifiers, screenshots or actual hashes into Git. No operational command in this document was run against the Pi.

## Minimal local reconciliation

The owner has the six independent r05 SHA-256 values from WW-12B.2a. A hash cannot establish launcher flags, branch semantics or the supported Chromium input transport. The new package consumes pristine bytes. No source marker, executable import or edit of r05 is needed. Prefer an existing private release and receipt. If evidence is missing, authorize **one read-only local comparison** before an installation window.

Prepare a private mode 0600 JSON receipt in a trusted personal directory with two maps `paths` and `sha256`. Both have exactly the following seven role names. Paths are canonical absolute names of regular, single-link, wall-user-owned inputs. Use the original six independent values in the second map. Do not replace a mismatching expected hash with one measured from the candidate installation.

| Role | Required input |
|---|---|
| launcher | Accepted dedicated wall launcher |
| manifest | Active unpacked manifest.json |
| worker | Its declared classic service worker |
| content1, content2 | The two existing scripts in the owner's original fingerprint order |
| host | Exact registered 0700 executable |
| registration | Sole profile native messaging JSON. Pin its additional hash privately after comparing the full approved registration, including its path and origin, to the owner's record |

Add four top-level strings to the same object. Supply `parent` for the full approved loopback dashboard route, `child` for the full saved iframe URL, `host_name` for the existing native registration name and `origin` for the sole extension origin including its trailing slash. Derive them from the verified installed inventory, never process dumps. Do not include user data, credentials, query strings, profiles or secrets. Where using an offline copy, preserve canonical mapping in an isolated identical filesystem layout. Never point a private release at an untrusted manifest or scan the profile.

With separately approved access and verified source, from this directory the single read-only check is

```sh
/usr/bin/python3 -IB bind.py "$PRIVATE_RECEIPT"
```

The [checker](bind.py) reads only the explicit receipt and seven named files plus file metadata. It never executes the target. It validates expected hashes, direct mapping, 0.5.0 MV3 key-derived identity, sole caller, stdio, script list/layout and collision-free sibling names. It fails closed on incompatible layouts, including unknown JS paths or injection timing. The CLI emits a fixed success or stop message. Success is necessary and insufficient. Privately review the following short checklist and share only yes, no or unknown by role.

- Is this the loaded, single unpacked extension, with trusted writable ancestors and unchanged grants? Does its current document-start isolated injection cover the **exact** parent and direct nonopaque Mountain frame? Can the parent find that focused iframe through open shadow roots? Verify actual URL serialization and sandbox. No broadening of matches, frame privileges or sender permissions.
- Does the old worker ignore the reserved port names and internal messages? Are old content listeners downstream of the new capture handler, without a second independent launch from pointerdown, another world or a dialog mutation? Check for conflicting script imports and dynamic rules. Identify the existing rejection predicate and previously authorized destination categories locally.
- Can the original host run unchanged as a same-directory sibling, with identical origin argv and stdio? Does it read a caller-sent first frame, perform its own caller validation, reject unknown messages and have no basename, self-hash, paired launcher or alternate-registration dependency? Confirm the new hello does not collide with any legacy format. Verify anonymous Linux **pipe** transport, Chromium serialization and launch timeout on a disconnected synthetic replica. No raw process arguments needed.

Stop on any mismatch. Request only the failed role and a manually redacted description of its contract. No upload of code, configuration or IDs. An incompatible registration or transport needs separate design approval. The Linux selector cannot be qualified by fingerprints alone.

## Staging and rollback set

Use an offline clean checkout at the PR head. Compare the runtime hashes in [PACKAGE.sha256](PACKAGE.sha256) and confirm an unchanged [private decision record](SECURITY.md). Stage in a fresh private directory only after all inputs qualify. Neither command installs anything.

```sh
sha256sum -c PACKAGE.sha256
/usr/bin/python3 -IB bind.py "$PRIVATE_RECEIPT" "$NEW_PRIVATE_STAGE"
```

The output is an overlay, **not** a replacement extension directory. Repeat into a second empty destination and compare every byte and mode. Verify exact release hashes privately, including the generated site-specific code. A failed stage is never eligible. Use the currently installed extension directory and registered executable location from the receipt, never a guessed bin path. Map the following files one to one.

| Candidate path beneath stage | Destination and mode | Exact reversal |
|---|---|---|
| candidate/extension/manifest.json | Active manifest, original mode. Only version 0.6.0 and content JS order change | rollback/extension/manifest.json |
| candidate/extension/ plus declared worker basename | Active worker, original mode. New code precedes exact original worker bytes | Same basename under rollback/extension |
| candidate/extension/ww-content.js | New sibling 0600, prepended to existing groups | Withdraw this new file |
| candidate/native/host | Actual registered executable **at its original name**, 0700, built from dispatch.py | rollback/native/host at that same registered name |
| candidate/native/ww_r05 | New sibling 0700, exact original executable bytes | Withdraw only after restoring original executable |
| candidate/native/ww_view.py, ww_media.py, ww_decode.py | Three new siblings 0600 | Withdraw all three |

Keep the verified wall user's numeric owner and group, directory permissions, ACLs and xattrs. The binder captures original bytes and modes for the three replacements. Preserve independent original metadata and copies for reversal. The two old content scripts, other assets, registration JSON, authorized origin, extension key, launcher, kiosk user data, compositor, dock, themes, all HA files and resource registrations, Mountain application, network policy, archive and backup architecture stay untouched. No browser-managed cache edits. No fallback to broader permissions or a different extension ID.

Runtime prerequisites are Debian system Python 3.13, standard SSL and CA trust, GTK3 with Wayland backend, GObject introspection and GdkPixbuf, Pillow GIF support, Linux pipe duplication and libseccomp. Check corresponding Trixie ARM64 packages `python3`, `ca-certificates`, `python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-gdkpixbuf-2.0`, `libgtk-3-0t64`, `python3-pil` and `libseccomp2` privately. Confirm patched native libraries work with 16 KiB pages and decoder filter. A missing dependency is a separate review. No pip install, additional service, swap, browser, kernel or memory-setting change. The test-only X11 tools and synthetic servers do not ship.

## Recovery before and after

1. Keep the [existing System architecture](../../docs/wd-00/backup-impact.md) and [WW-12C recovery obligations](https://github.com/taylorrussell-sudo/russell-pi-infrastructure/blob/6ddb9692520643acfa27942fbac2dfc4306515d4/wall/whitewater-access/release/0.3.2/RECOVERY.md). Historical r05 evidence establishes no current coverage. Verify a stable, completed encrypted pre-change run, all relevant category and host identities, full immutable snapshot IDs, timestamps, restore keys, lock and journal status, prior result, next timer and capacity. Never select by recency or count alone.
2. Reconcile **System** per file. Include the seven verified inputs, full loaded extension including imports and policy, launcher dependencies, return controls, relevant autostart, units, drop-ins and deterministic package reconstruction material. Map each canonical active path, including the single registration inside the profile, to its exact archived member and restored location. Require future coverage of every new sibling and generated file above. Exclude all other browser profile data, cookies, history, HA credentials, temporary guests and media from the viewer payload. If membership is missing, stop for separately approved coverage work. Do not change backup selection, schedule, locks, pruning or retention here.
3. Retain the matched HA and System checkpoints under existing controls, including protected HA session stores in their own category, pinned Core index/platform/config identities, mounting, dashboard, integration, Mountain selector, service environment, ingress/firewall and applicable drop-ins. Keep archive v1 independent. No restore of these unrelated stores for viewer reversal.
4. **Targeted restore** requires verified extraction to empty private destinations and byte, type, path, ownership, mode, ACL, xattr and origin comparisons. **Functional recovery** additionally requires booting the matched release and exercising the actual extension/host, denied cases and return on disconnected native ARM64 using disposable identities and synthetic peers. Rehearse interrupted installation and complete reversal. **Full-system recovery** also needs the wider platform, system state and separate recovery procedures. None follows from a file hash or this lab.
5. After acceptance require another stable encrypted checkpoint and verified targeted restores of the **new** complete set, the paired software and matching state. Retain the previous verified recovery set. Verify timer health and archive continuity. Missing evidence prevents finalization.

## Separately approved change window

1. First run the [offline matrix](TESTS.md) on an isolated Pi 5 equivalent, default-deny network, synthetic media and a separate disposable profile. Verify source rights, existing Chromium sandbox and native messaging, window activation and actual return. Stop if the registered host is killed before handoff, legacy handler sees a second tap or the new action cannot be contained.
2. With distinct installation authority, freeze launches, close only the owned guest, exit only the dedicated kiosk using its supported manual control and verify it has stopped. Journal and verify the original files and rollback set privately. Stage on the target filesystem outside active paths. Publish verified new siblings first, then verified replacements with same-filesystem atomic renames while the browser is stopped. This is a multi-file transaction. Never start from a partial set.
3. Relaunch the dedicated kiosk once with its unchanged launcher. Verify extension 0.6.0, same key/ID, original grants, sole native registration and caller, effective loaded scripts, profile, authorized session, theme, dock and six routes. No reboot, HA restart, ordinary Chromium change, profile reset or login workaround.
4. Test Lodge, Summit, Raven, Glory and Snow Plot individually from Overview, Webcams and enlarged view. One touch opens the correct label and undistorted animation. The viewer remains active over the kiosk. Close once during load, during playback and after a fault. Confirm same route, scroll, focus, camera and dialog. Switch cameras, refresh stills, check Highway 6 exclusion, rapid taps, Escape, session withdrawal, screen blank/wake, a killed viewer, manual exit and relaunch. Exercise 20 cycles and sustained playback. Record headroom, CPU, RSS/PSS, swap, temperature, throttling, UI response, archive and Core health privately. No dependency on PSI. Real viewing requires separate explicit authorization.
5. Compare r05 and candidate behaviour for every old accepted and denied destination, Calendar weather, resort stills and Avalanche links. Confirm Copy Link, current automatic theme, zoom, scrolling and dock. Verify mobile and desktop login boundaries, confirmation, cancellation, copying and resume. Run failure cases with synthetic peers only. Require no duplicate tabs, pressure trend, orphan, stray request or lost session.

**Reverse on failure** including loss of return, policy drift or incomplete update. Keep kiosk stopped. Close only the owned viewer, confirm decoder exit, restore all three exact prior files and metadata, withdraw the five recorded additions only after matching their candidate hashes, and compare all seven original fingerprints and sole registration. Use the same one-kiosk relaunch. Confirm r05 0.5.0, known GIF denial and fallback, previous official links, click return, profile continuity and household/mobile access. No broad kill, auth rollback or Mountain/HA downgrade. If restoration fails, keep launches disabled, preserve the private journal and escalate for recovery.
