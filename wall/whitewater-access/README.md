# Authenticated Whitewater in Russell Wall

The Whitewater tab has one dashboard configuration. On a phone or desktop it loads Mountain through the signed-in Home Assistant connection. The Pi kiosk at its existing loopback HA origin instantiates its saved native iframe card. This preserves its current path, card settings and external-link integration.

## How access works

Core checks a private list of household user IDs and the active HA session on each request. The custom integration reads the existing Mountain service on loopback. It accepts a fixed set of weather, refresh, guidance and image operations. The collector continues to decide when a refresh is eligible. The standalone Mountain endpoint and its frame policy require no changes.

The public HA resource contains the card code. The Mountain document, weather, refresh and road camera use authenticated HA WebSocket messages. Core can log WebSocket responses at debug level. The card therefore uses HA’s authenticated HTTP client for the avalanche bulletin, Sherpa metadata and graphic. The dedicated GET route under `/api/russell_wall_whitewater/guidance/` accepts only `bulletin`, `sherpa` and a numeric Sherpa PNG filename. It checks the household account and session before retrieval and again before delivery, rejects query strings and marks successful responses `private, no-store`. The embedded Mountain document runs in an opaque sandbox with hash-pinned scripts. It receives results over its own message channel and has no HA token. The existing opt-in resort stills load directly from the approved HTTPS camera host with the Mountain renderer’s own cooldown. The bridge stores no provider data on disk.

Version 0.2.0 accepts only the reviewed pairs of served HTML and JavaScript for Mountain v0.6.0 and the frozen v0.7.0, each with webcams off or on. It verifies the entire compiled template, including its CSP, before returning it. A future Mountain renderer release requires verifying new hashes and adaptation points before enabling it on mobile. A rejected release produces a retryable status in the tab.

## Existing installation (0.1.1 → 0.2.0)

Use the [WW-06B release matrix, qualification and upgrade handoff](handoff-2026-12-28.md). Replace only the compiler and component manifest and restart Core after validation. Keep the registered 0.1.1 card module and all existing configuration. The procedure below is for first installation only.

## First installation and full removal after review

1. Read back the saved Whitewater view, adjacent dock, HA resource inventory and Mountain release. Use the existing wall’s kiosk origin and verify its native iframe. Record whether the optional external viewer recognizes that iframe after wrapping it in the custom card.
2. Before altering production, identify an encrypted checkpoint covering the private HA dashboard, resource registration, configuration, secrets and the pinned Mountain release. Restore those paths privately and compare with the running versions. Record the exact checkpoint and a reversible copy of the original view.
3. Copy the four files in `custom_components/russell_wall_whitewater/` to the same directory under HA configuration. Install `frontend/russell-wall-whitewater.js` under HA’s `www/`. Register `/local/russell-wall-whitewater.js?v=0.1.1` as a JavaScript module alongside existing resources.
4. Configure the integration as shown below. In private HA secrets, set the referenced value to the approved list of household HA user IDs. Check configuration before restarting Core and verify the authenticated connection after restart.
5. In the existing Whitewater view replace only the iframe card with `type: custom:russell-wall-whitewater`. Give it a `kiosk_card` property containing the complete original native iframe card mapping verbatim, including its URL and sizing. Leave the dock in place. Verify the saved view and resource by readback.
6. On home Wi-Fi, check the iOS Companion view with the household account. Exercise snow, forecast, camera enlargement, avalanche detail, external links and return after backgrounding. Check the physical kiosk, dock and external viewer. Confirm the other shared dashboard routes, including Calendar. Take a consolidated encrypted backup and verify targeted recovery of the updated configuration, code, dashboard, resources, viewer list and paired Mountain version.
7. To reverse, restore the saved native iframe card, remove the new resource registration, integration configuration and files, and restore the prior private viewer configuration. Check configuration, restart Core, reopen Whitewater and confirm the other dashboard routes.

```yaml
russell_wall_whitewater:
  viewer_ids: !secret russell_wall_whitewater_viewers
```

## Reproduce qualification

See the [dual-host lab instructions](handoff-2026-12-28.md#reproduction) and the [original installation lab](qualification-2026-12-27.md). Run only in a disposable environment.
