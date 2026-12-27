# Russell Wall Calendar · production candidate 0.1.0

This release gives the existing Calendar view an authenticated path through Home Assistant Container. A permitted non-admin on a phone, desktop or wall uses their existing HA session. The browser receives the Calendar document, events and weather through three fixed WebSocket commands. Core reads the two data feeds from the existing loopback service. The original Calendar service and Google authorization stay independent.

The small public JS module contains only the card loader. Core checks the active HA user, server-side list of viewer IDs and refresh session before returning the private renderer or reading data. The same check runs again after an upstream read. An absent integration or failed authorization cannot produce private HTML. Missing or empty viewer configuration denies access. The renderer is prepared once per Core startup from an exact private source copy. It is trusted frontend code in a same-origin document. Source changes require a separately reviewed digest and adapter. Inline scripts are pinned by CSP hashes, the frame has no network reads, and event data is projected to the renderer's known fields. The weather source link remains user-initiated.

## Files and placement

| Candidate input | Location under the HA configuration directory |
| --- | --- |
| Integration manifest and two Python files | `custom_components/russell_wall_calendar/` |
| Generic card module | `www/russell-wall-calendar.js` |
| Privately supplied accepted Calendar `index.html` | `russell_wall_calendar/calendar.html` |
| Private HA user IDs | A list referenced with `!secret` from the integration's YAML entry |

`stage.py` takes the **accepted** Calendar source (SHA-256 `514460332dbb2201aecfe087e4ca9d47ffb796f4bfbc63bb5bedae6b357188fd`). It prepares a fresh private directory below the given parent, sets the private page to mode 0600, builds it to validate the transport hooks, and emits `SHA256SUMS`. Run it on a private workspace checkout of the approved commit. Never put the source page or generated document under `www`, on GitHub, or in a shared attachment.

```sh
python3 stage.py "$CALENDAR_SOURCE" --parent "$PRIVATE_STAGING_PARENT"
```

## Installation plan for a separately approved window

1. Save the existing single Calendar card, surrounding stack/dock, resource inventory, HA config and relevant private settings. Identify the wall and household viewer accounts using their immutable HA IDs. Record file owners and modes, previous resource configuration/hash and the paired Calendar release privately. Qualify the existing encrypted HA and Calendar backups and targeted rollback before changing security-sensitive configuration.
2. Verify the staging manifest privately. Copy only its five listed files into the matching configuration paths. Check host/container ownership so Core can read the 0600 private source. Use the existing HA configuration and secrets includes. Add the following entry and a list of the permitted account IDs under the secret name. A change to this list takes effect on Core restart. Omit service, integration and remote administration identities.
   
   ```yaml
   russell_wall_calendar:
     viewer_ids: !secret russell_wall_calendar_viewers
   ```
3. Validate HA configuration with the installed Core version and restart Core in the authorized window. Register `/local/russell-wall-calendar.js?v=0.1.0` as a JS module. Use the supported Lovelace UI/API and re-read the dashboard immediately before applying. Replace only the Calendar iframe at the start of the existing vertical stack with `type: custom:russell-wall-calendar`. Keep the navbar sibling, six routes and private settings. Preserve a fresh copy of the original card for rollback.
4. Read the card and resource back. Verify the permitted wall account, the owner's iOS Companion account and a household desktop. An unlisted signed-in account must see the denial message. On the wall, check touch scrolling, safe clearance, all six dock destinations, and opening and closing the official weather link through the installed guest viewer. The frame document now uses `srcdoc`. The guest extension's physical acceptance on the previous frame URL does not establish acceptance for this candidate. If that interaction regresses, restore the original card before finalizing. Preserve the viewer allowlist and kiosk profile.
5. Confirm Month, Week, Day, label, colour, details, Auto transitions, tab resume, and normal independent weather failure. Verify the 03:00 schedule and capture a coherent encrypted post-change backup. Restore the five files, private configuration/allowlist and dashboard/resource configuration in isolation with their exact release identities. Record device and recovery results privately before marking production accepted.

Roll back the card first through the supported dashboard UI/API using its exact saved configuration. Re-read it and verify the native Calendar works on the Pi. Remove the candidate resource, integration entry and candidate-only files in the approved rollback window, reversing only the recorded changes. Validate configuration, perform the required Core restart, and verify the prior dashboard, login and remaining routes. The prior iPhone behaviour returns with the original iframe.

## Wall integration

The December 27 read-only inspection confirmed a panel containing one vertical stack, with the native Calendar iframe first and a six-route floating navbar second. The installed Home Display preferences expose `get().effectiveTheme` and `subscribe(listener)`. The card consumes that result for Light, Dark and Auto. It uses the existing versioned Calendar ready/state protocol with the current frame window, exact HA origin and per-document session ID. If Home Display is unavailable, the Calendar's own theme controls remain available. Hidden tabs, navigation, disconnect and account changes discard the embedded document. During a temporary interruption the mounted card remembers only the displayed date in memory. Returning to the tab requires a fresh authorized document and data read. A different account or a denial clears the date.

The card sizes its own frame against the visual viewport and, when visible, the adjacent navbar surface. The upstream Month scroll reserve and popover positioning remain in the renderer. An optional `bottom_clearance` in CSS pixels can reserve additional room where dock geometry cannot be read. The isolated test uses a representative floating navbar. Verify actual hardware layout and accessibility before setting an override.

## Verification

See the [December 27 results and test instructions](qualification-2026-12-27.md). Candidate files are published for review. Production deployment, device acceptance and production recovery evidence are separate milestones.
