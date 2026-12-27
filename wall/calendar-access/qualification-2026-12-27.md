# Calendar route · qualification handoff · December 27, 2026

**Review scope:** a production candidate on the existing Wall/Kiosk review branch. No production installation, device operation or Core upgrade was part of the test.

| Area | Verified in the disposable environment |
| --- | --- |
| Real startup | HA loaded the candidate through its custom integration manifest and private YAML settings. The normal staging tool verified the accepted renderer digest. The allowlist and disposable users survived backup, restore and restart. |
| Authentication | Core rejected an invalid credential. A permitted non-admin could read the document, events and weather. All three operations were denied to another signed-in non-admin before any upstream read. Anonymous static paths did not serve the renderer. |
| Data and navigation | Month, Week and Day rendered synthetic all-day and timed appointments. The event accent, label, location and rich-text notes appeared. Distant Month navigation retained the selected view and today's separate agenda. Week selection survived a reload. |
| Presentation | Actual HA frontend at 1920 × 1080 and 390 × 844, with a synthetic floating dock. The phone-width frame stayed above the dock. The private readback of the installed Home Display preferences resource drove Light, Dark and an overnight Auto schedule inside the lab. The app exposed weather details, and a weather 503 left events visible. |
| Session lifecycle | The unlisted user's dashboard displayed access denied without mounting an iframe. A browser page-hide signal discarded the signed-in frame. Review reproduced a reset from a selected future week to the current week after page-hide/page-show. The updated browser test selects the next week, checks its heading after reauthorization, then returns to Today and checks the events. |
| Encrypted recovery | Synthetic before/after configurations were backed up using Restic 0.18.0 into a new temporary repository. Both exact snapshot IDs were restored with verification. File paths, bytes and permission bits matched before startup. The restored candidate then ran the authenticated browser tests. The restored baseline booted separately, accepted the original disposable account and returned the prior native iframe config. |

[Desktop Month screenshot](evidence/desktop-month.png) · [Phone-width Day screenshot](evidence/phone-day.png)

## Reproduction

The recorded run used Linux x86-64, Core 2026.10.2, frontend 20260930.4, Python 3.14.11, Chromium 158.0.8127.0, Playwright 1.62.0 and Restic 0.18.0. Use a disposable workspace with loopback port 8765 available, a local Chromium executable, a Restic executable and the verified Calendar source file. The Python environment supplies a loopback-only interface inventory and a reduced set of default integrations. HA authentication, WebSocket dispatch, Lovelace, the renderer and Restic run normally. All upstream event and weather responses, users, credentials and the dock fixture are synthetic. No live accounts or backup repositories are needed.

From this candidate directory:

```sh
uv venv .core --python 3.14
uv pip install --python .core/bin/python homeassistant==2026.10.2 home-assistant-frontend==20260930.4 hassil==3.12.1 mutagen==1.48.1
uv venv .browser --python 3.12
uv pip install --python .browser/bin/python playwright==1.62.0
CHROMIUM="$CHROMIUM" RESTIC="$RESTIC" .core/bin/python tests/lab.py run "$CALENDAR_SOURCE" "$(realpath .browser)/bin/python" "$PRIVATE_EVIDENCE_DIR"
```

The default test supplies the observed Home Display interface. To replay the test with the installed preferences JS, set `WALL_PREFS_JS` to its private local copy. The test checks its exact SHA-256 before running it in the disposable browser. The recorded qualification used the hash-verified installed resource. The lab never publishes that file. Screenshots contain synthetic fixtures only.

**Still open for acceptance:** touch on the actual wall, Companion sign-in and resume on a real iPhone, desktop behaviour on the household connection, the real navbar and external guest-viewer return, and scheduled production backup and recovery after a separately approved rollout. No access to the production Google calendar or feed was needed for the candidate tests.
