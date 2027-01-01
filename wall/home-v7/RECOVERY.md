# WD-08B · Private qualification, installation and reversal

Proposal only. No production read, installation, backup, restore, merge or
actuation has been performed or authorized. Stop before installation until
the missing inputs, private adapter, approved local diff, recovery proof and
separate maintenance authorization exist.

## One consolidated read-only extraction

For a separately authorized local operator on an existing trusted workstation.
Prefer a current verified private offline copy already available to the owner.
No new backup, Pi access, API token, dashboard save, browser storage dump,
state export or service call is part of this procedure.

1. In a private, offline workspace open the existing dashboard source and
   resource registration read-only. Trace only the integration dashboard
   through its registered storage key or YAML includes. Identify the current
   six paths, Home v6 card and options, wrapper types, navbar configuration,
   kiosk/header rules, conditional view visibility, panel geometry, resource
   load order and versions. Include only the structural parts required to
   preserve admin access, authenticated cards and External Viewer routing.
   Do not export other views' content, users, credentials or URLs.
2. Follow only those references in the copy. Privately establish exact basename,
   version query, local path, ownership, mode, size and SHA-256 for Home v6,
   the active dock/theme resources and the referenced black vehicle asset.
   Example read-only checks with locally resolved regular files follow.
   Never print paths into a shared terminal or follow unknown links.

   ```sh
   for item in "$home_v6" "$dock" "$theme" "$vehicle"; do
     test -f "$item" && test ! -L "$item" || exit 1
     stat -c '%u:%g %a %s %h' -- "$item" || exit 1
     sha256sum < "$item" || exit 1
   done
   ```

   If the dock and bridge are unified use that same file. If art is embedded,
   record its enclosing digest and format. Historical Home v6
   `95e54473ef0d9c60783f9ae4e571cd542b6aa6271c5e56109163d3ba4ec3d97b`
   and unified
   `856ba22581ab78a7d8cba539c3eb232111fe31972301ef4b3afda45c41c7239c`
   are comparison clues only. Reconcile any drift privately.
3. **Construct a new allowlisted extract locally.** Use only the needed
   source excerpts for render inputs, tap/detail and group handlers, script
   warnings, climate capability/limit checks, preconditioning, freshness and
   charger precedence, radon abnormal criteria, weather, theme subscription,
   preference schema/defaults/reset/wrap, origin/source checks, dock sizing
   and routing. Replace all identifiers and names with consistent role tokens,
   values with synthetic examples, hosts with reserved example domains and
   any credentials, query values, user lists, locations, schedules specific
   to the household, VINs, opaque blobs and unused code with omissions.
   Preserve types, control flow, bounds and alias relationships. Keep the
   mapping table and all originals local. No actual entity inventory needed.
4. Review the newly written extract line by line, including literals, inline
   JS, HTML, comments, metadata, encoded strings and paths. Have the owner
   verify omissions. Share just this sanitized packet and digest comparisons
   through an approved private channel. Supply original art privately only
   after rights and metadata review, otherwise keep it local and report
   dimensions, format, transparency and digest. No raw config, source dump,
   images of a live dashboard, logs or secrets in Git. If no trusted copy
   exists, defer collection for separately authorized local review.

## Baseline and checkpoint gates

Use [WD-00](../../docs/wd-00/operator.md) and the existing encrypted
Restic/Rclone workflow. Retain [Calendar](../calendar-access/README.md)
and [Whitewater recovery](../whitewater-access/release/0.3.2/RECOVERY.md).
Verify current Core and frontend, Pi platform and mounts, release references,
image index, ARM64 manifest and configuration digest separately. The documented
2026.10.2 is an expectation to verify. Inventory all runtime changes and
launch definitions privately. Do not upgrade, restart Core or change auth.
Check maintenance locks, journal stability and schedules. Compare actual
files, served bytes and dashboard readback with the reviewed baseline.
Record permissions, ACLs, xattrs, links, selectors and working client versions.
Require trusted ancestors and regular single-link resources.

The Home Assistant archive should cover the actual /config tree, including
www assets, configuration and includes, dashboard definition, resource and
dashboard registrations, applicable .storage/lovelace_resources,
.storage/lovelace_dashboards and the actual dashboard key, scripts and
integration dependencies, plus coherent auth, session and recorder state.
Verify actual members and exclusions. Trace symlink targets and external
mounts separately. Preserve System coverage for paired launch, image,
kiosk, viewer and independent infrastructure. Browser-local theme preferences
may be outside both archives. Preserve the existing storage schema and
privately record how to reselect preferences. No additional scheduled job,
retention change, image update or backup exclusion is required.

Require pre- and post-change proof. Verify completed encrypted jobs, exact
full snapshot IDs, source, keys, health, timings, and archive mapping through
the existing selector. A tag alone is insufficient. Under separate authority
restore targeted members to empty private destinations and compare hashes,
type, ownership and metadata. Verify usable recovery with the matched release
on an isolated native ARM64 lab, default-deny network, disposable clients and
synthetic peers. Separate acquisition from restored state. Rehearse both
directions, session continuity and denial. File recovery alone cannot establish
functional restore or full rebuild. Current coverage remains unverified.

## Reversible migration for a later approved window

1. From the reviewed commit run `sha256sum -c SHA256SUMS` in this directory.
   Stage **only** frontend/russell-wall-v7.js as
   `/config/www/russell-wall-v7.js` with approved metadata. Refuse collisions.
   Use a separately reviewed entry module for the local adapter as described
   in [README](README.md). Its single versioned import should resolve to
   `/local/russell-wall-v7.js?v=f10561ab69a6` for this candidate. Record
   exact final hashes after binding review and change cache keys on byte
   changes. Preserve the prior resources, order, URLs, configuration and
   metadata as a private rollback set outside served paths. Leave v6 intact.
2. Rehearse in the isolated lab. Register the reviewed entry once as a JS
   module via the existing resource mechanism. Keep the existing bridge and
   validation intact. If it also injects a dock, first verify a supported
   dashboard-local opt-out. Stop if separation would require a global change.
3. In a private copy of the single dashboard preserve each original path,
   order, user restrictions, titles, icons and default view. Use a panel view
   with one shell per route, replacing the old dock instance only there.
   Example shape below is schematic. Bracketed values are private inputs.
   Repeat the same six exact paths for each shell. For other views replace
   the inner Home object with their intact existing content card or stack,
   including kiosk_card, viewer and viewport options. Do not nest the old dock.

   ```yaml
   type: panel
   path: "<existing Home path segment>"
   visible: false
   cards:
     - type: custom:russell-wall-v7
       routes:
         - "/wall-integration-test/<calendar>"
         - "/wall-integration-test/<home>"
         - "/wall-integration-test/<music>"
         - "/wall-integration-test/<spotify>"
         - "/wall-integration-test/<whitewater>"
         - "/wall-integration-test/<chores>"
       card:
         type: custom:russell-home-layout-v7-card
   ```

   Use HA's per-view [visibility](https://www.home-assistant.io/dashboards/views/#visible)
   for the dedicated dashboard to suppress native tab links while retaining
   direct routes and HA admin controls. Visibility is presentation only.
   This proposal assumes six destinations already available to the same
   audience. Stop on role differences, unsupported path shapes, missing
   default route, remaining duplicate tabs, lost administration or any conflict
   with existing kiosk rules. No document-wide styles or HA DOM patching.
   The dashboard source and native tab behavior require installed-version
   verification. The synthetic host has no native strip.
4. After approval apply only the reviewed changes through the installed HA
   dashboard/resource editor or authoritative YAML mechanism. Never hand-edit
   live storage. Compare saved readback with the approved semantic diff,
   preserve unrelated entries, confirm one definition of each element,
   verify module MIME type, URL, cache key and body digest in each client.
   Reload the dashboard without clearing sessions. Do not activate any
   routines. Retain the old resources until all acceptance gates pass.

## Acceptance and rollback

- [ ] Chromium wall 1920×1080, desktop 1366×768 and 1024×768, real iPhone
      Companion in both orientations, safe areas, large text, background and
      network resume. Verify one dock, selected mark, no duplicate tabs,
      clipping or scroll traps, accessible dialogs, back/forward and admin.
- [ ] Confirm six deep links and default route. Inspect Calendar date,
      weather and links, Whitewater native/household branches, External Viewer
      return, denial, session continuity, Music and Spotify appearance, Chores
      and other dashboards. Both frame loaders look for a sibling navbar-card.
      V7 caps direct Calendar and Whitewater frames to the content row. Verify that the installed cards mount directly under the shell and preserve the bare kiosk and cache flags on reload. Reject any nested touch
      trap, inaccessible frame footer or extra wall scroll before promotion.
- [ ] Inspect local Light/Dark/Auto transitions, persistence and reset in a
      disposable profile. Check frame origin/source rejection and no leakage.
      Verify reading freshness, units, original art, sauna hidden, Systems,
      warnings and capability limits. Exercise toggles, dimming, grouping,
      setpoints, script confirmation and vehicle actions only on lab doubles.
- [ ] On mismatch halt. With reversal authority restore the exact old dashboard
      and resource selection via the same mechanism, including old tab
      visibility, dock options, v6 card and cache URLs. Deselect the new
      entry, reload clients, verify old bytes and all checks again. Remove only
      unreferenced new files after approval. Recover missing originals from
      verified targeted members with matching metadata. Never overwrite
      unrelated dashboard changes or replace live auth, DB or all of .storage
      for a frontend rollback. Escalate broader damage to paired recovery.
