# Calendar household access · isolated test · 2026-12-27

The existing Month view rendered inside the actual Home Assistant dashboard for a permitted non-admin. A second signed-in non-admin saw an access-denied message. Two edits to the Calendar page's data-loading calls were sufficient. The original Calendar document still owns its DOM, styles, FullCalendar instance, event formatting, and weather rendering. A small custom card supplies the two authenticated reads using its HA connection. The existing standalone page was the comparison.

## Recorded evidence

| Test | Observed result |
| --- | --- |
| Core WebSocket authentication | Invalid disposable credential rejected. Both valid non-admin sessions authenticated. |
| Permitted household user | Both commands returned successfully. The synthetic backend received one events request and one weather request during the access check. |
| Unlisted signed-in user | Both commands returned unauthorized. The backend received zero additional requests. The dashboard displayed “Calendar access denied” and removed the frame. |
| Removed user | Clearing the allowlist denied the next weather request on an existing authenticated connection before any backend access. |
| Input boundary | Core rejected a reversed event window before contacting the backend. Request paths and upstream host are server-selected. |
| Render and reload | The event label and high/low text matched the original standalone Month page at a synthetic 1920 × 1080 browser viewport. The result persisted after dashboard reload. |
| Independent failure | With only weather returning HTTP 503, the reloaded dashboard displayed weather unavailable and still showed the appointment. The embedded client had direct access to the fixture origin blocked. |

The captures show the synthetic event “Observatory visit” and synthetic weather. [Month grid](evidence/month.png) · [Weather temperatures](evidence/weather.png)

## How to reproduce

Use a disposable Linux workspace, a local Chromium executable, Python with Playwright, and a separate Python 3.14 virtual environment for Core. The recorded run used x86-64, Python 3.14.11, Core 2026.10.2, frontend 20260930.4, Playwright 1.62.0 and Chromium 158.0.8127.0. Obtain the approved Calendar repository's original `index.html` at commit `b43864b8618d98ff1e2caada9f5e09206ae3a946` privately. The build verifies the entire input SHA-256 before replacing the two transport hooks. The generated page and temporary auth store stay outside Git.

From this directory, with `CALENDAR_SOURCE` pointing to the verified input and `CHROMIUM` pointing to the browser executable:

```bash
uv venv .core --python 3.14
uv pip install --python .core/bin/python homeassistant==2026.10.2 home-assistant-frontend==20260930.4 hassil==3.12.1 mutagen==1.48.1
uv venv .browser --python 3.12
uv pip install --python .browser/bin/python playwright==1.62.0
CHROMIUM="$CHROMIUM" .core/bin/python lab.py "$CALENDAR_SOURCE" "$(realpath .browser)/bin/python" evidence
```

The runner creates a fresh HA configuration, registers two WebSocket commands, starts the synthetic upstream, and mints disposable user sessions. Core serves Lovelace over actual loopback HTTP. The lab supplies the loopback adapter inventory and narrows Core's default integrations to the frontend and its prerequisites. The browser receives credentials through a subprocess pipe. Its signed-in contexts can load only the lab's HA origin. The standalone comparison can load only the fixture origin. The harness shuts down Core, the synthetic server and the temporary HA configuration.

## Production handoff

**Recommendation:** proceed to a production candidate that reuses this page and host adapter. This test used a trusted same-origin frame to isolate document layout. It gives the reviewed Calendar JavaScript the trust of HA frontend code. A production candidate needs a reviewed build, audited script and HTML sinks, an authenticated or household-safe static asset delivery path, and the exact-origin theme bridge adapted and verified on each client. The generic static path here is for the disposable fixture. Existing labels in the privately supplied Calendar page are an additional reason to keep the generated bundle out of Git.

The commands in this test project only the fields needed by the synthetic view. Finish and validate the production field contract (including colours, owner labels, details, full weather metadata and bounded navigation), persisted private viewer configuration, disconnect/logout handling, Week and Day, existing dock, theme and external navigation. Verify device behaviour on the physical wall, iOS Companion and desktop. Before rollout, qualify encrypted coverage and scoped rollback of the HA integration, dashboard resource and card config together with the matching Calendar release. The original production iframe remains the rollback target.

This lab used local session tokens issued by real Core, synthetic appointments and weather, and desktop Chromium. Interactive login, real Google/ECCC data, native ARM64, iOS, production rollout and restored startup are outside the recorded result.
