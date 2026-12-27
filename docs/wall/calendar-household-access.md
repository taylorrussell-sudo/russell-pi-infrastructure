# Authenticated Calendar access in Russell Wall

December 27, 2026 · Wall/Kiosk design for owner review

## Problem and evidence

The production Calendar card embeds a browser loopback address. A read-only dashboard lookup confirmed that setting. It works on the wall because the browser and Calendar share a host. On an iPhone or desktop the same address resolves to the device displaying the dashboard.

At Calendar release [b43864b8](https://github.com/taylorrussell-sudo/russell-calendar/tree/b43864b8618d98ff1e2caada9f5e09206ae3a946), `server.py` binds to loopback and serves the page, release health and two data endpoints. The page in `index.html` requests events using an ISO start/end range and weather independently. The page also contains document-wide selectors and styles, browser preference storage, FullCalendar and a theme handshake. Changing the address alone would neither make the server reachable nor provide household authorization. Google OAuth gives the backend permission to fetch the source calendars. The dashboard still needs to authorize its viewers separately.

## Proposed route

Use the existing Home Assistant dashboard session. The Calendar card calls two read-only HA WebSocket commands provided by a small Wall-owned integration. Core contacts the existing Calendar service through host loopback. A household member signs in to the usual dashboard on the wall, iPhone or desktop and opens Calendar. Google credentials stay with the Calendar service. This design requires neither a new listener nor the administrative tunnel.

- Authorize each command against the current active HA user and a locally configured list of permitted household user IDs. Include the dedicated non-admin kiosk identity. Default to deny when the list is missing or empty. Check access before contacting Calendar. Keep the actual list in private HA configuration. Verify account removal, logout, identity switching and reconnect using disposable users.
- Fix the upstream scheme, host, port, method and paths in the integration. Accept only a validated time range for events. Match the actual Month/Week/Day and agenda lookahead ranges, bound range width, concurrent requests, duration and response size. Disable redirects. Return only the fields consumed by the reviewed UI. Keep errors generic and omit event contents and identifiers from diagnostics.
- Use the existing Calendar rendering source for embedded and standalone entry points. The card supplies typed event and weather reads through the dashboard's existing authenticated connection. A small host adapter supplies theme, viewport and lifecycle. Scope DOM and styles to the card, clean up timers and listeners on navigation, and clear private display state on account change or disconnect. Keep event data in memory. The existing standalone entry continues to use its HTTP reads and validated theme handshake.
- The embedded renderer runs inside the HA frontend trust boundary. Ship only reviewed, version-pinned local code as a dashboard resource. Treat upstream fields as untrusted text, validate links, and check existing HTML sinks before enabling real data. Do not execute HTML fetched from the Calendar service in the parent, load remote executable scripts or place credentials in URLs, static assets or browser storage. Preserve the approved external-link behaviour on the wall.

## Smallest implementation to approve

Use the installed Core version and a disposable HA instance with synthetic Calendar responses. Register both commands, verify access as a permitted non-admin and denial as a second signed-in user, and render one representative existing Calendar view and its weather area from the shared source. Exercise a service failure and a reload. Compare the embedded view against the standalone page. Record the actual changes needed to isolate document-level assumptions. Stop for owner review if reuse requires a second Calendar implementation or a broad UI rewrite. Keep production on the accepted iframe throughout this test.

## Acceptance, rollout and recovery

| Check | Required evidence before production acceptance |
| --- | --- |
| Identity and transport | Unauthenticated and unlisted clients receive no private data. A listed non-admin succeeds. Captured synthetic backend requests show only the two allowed reads. The backend bind stays loopback-only and the ordinary dashboard works with the remote administration tunnel closed. |
| Calendar parity | Compare Month, Week, Day, agenda, colours, touch scrolling, event detail dismissal, view persistence and independent weather failure. Check light, dark and Auto, dock clearance, external-link return and leaving/re-entering Calendar. |
| Devices | Verify actual wall, desktop browser and iOS Companion from the household connection. Record portrait and landscape behaviour and session expiry/relogin. Use synthetic fixtures for published screenshots. |
| Release and reversal | Pin the integration, reviewed frontend bundle and matching Calendar release. Capture the original card and resource configuration privately. Confirm encrypted HA and Calendar coverage and targeted restore for changed files and configuration, including private authorization settings. Rehearse switching the dashboard back to the accepted iframe and removing the adapter in isolation. Schedule any required HA restart in an approved window. |

The proposal adds no public endpoint or automatic deployment. Review the isolated implementation separately before any merge, live access-policy change or rollout.

## Technical references

- [HA WebSocket API and authentication](https://developers.home-assistant.io/docs/api/websocket/)
- [Calling integration WebSocket commands from a frontend card](https://contributors.home-assistant.io/frontend/extending/websocket-api/)
- [HA integration authorization guidance](https://contributors.home-assistant.io/security/guides/integrations/)
