# Authenticated Whitewater in Russell Wall

The Whitewater tab has one dashboard configuration. On a phone or desktop it loads Mountain through the signed-in Home Assistant connection. The Pi kiosk at its existing loopback HA origin instantiates its saved native iframe card. This preserves its current path, card settings and external-link integration.

## How access works

Core checks a private list of household user IDs and the active HA session on each request. The custom integration reads the existing Mountain service on loopback. It accepts a fixed set of weather, refresh, guidance and image operations. The collector continues to decide when a refresh is eligible. The standalone Mountain endpoint and its frame policy require no changes.

The public HA resource contains the card code. The Mountain document, weather, refresh and road camera use authenticated HA WebSocket messages. Core can log WebSocket responses at debug level. The card therefore uses HA’s authenticated HTTP client for the avalanche bulletin, Sherpa metadata and graphic. The dedicated GET route under `/api/russell_wall_whitewater/guidance/` accepts only `bulletin`, `sherpa` and a numeric Sherpa PNG filename. It checks the household account and session before retrieval and again before delivery, rejects query strings and marks successful responses `private, no-store`. The embedded Mountain document runs in an opaque sandbox with hash-pinned scripts. It receives results over its own message channel and has no HA token. The existing opt-in resort stills load directly from the approved HTTPS camera host with the Mountain renderer’s own cooldown. The bridge stores no provider data on disk.

Version 0.3.2 accepts only the reviewed pairs of served HTML and JavaScript for Mountain v0.6.0, v0.7.0, v0.7.1, v0.7.2 and v0.8.0, each with webcams off or on. It verifies the entire compiled template, including its CSP, before returning it. A future Mountain renderer release requires verifying new hashes and adaptation points before enabling it on mobile. A rejected release produces a retryable status in the tab.

## Existing installation (0.3.1 → 0.3.2)

Read the [WW-12C handoff, release inventory and recovery gates](release/0.3.2/README.md) before staging. Replace only the component manifest and compiler after review and approval. Keep the existing 0.3.0 frontend, registration and Mountain 0.7.2 through host acceptance and recovery. The [0.3.1 handoff](release/0.3.1/README.md) describes the previous update.

On a separately approved Mountain 0.7.2 installation, open **Expert weather** from Overview or snow detail, expand it in Forecast or visit Weather & Avalanche. Regional discussion uses the existing private bulletin opt-in. Model hours and amounts remain independent. Both official links use the existing address and copy dialog when embedded.

On a later, separately approved Mountain 0.8.0 installation, **Discussion** on the Avalanche Canada card opens regional weather. Automatic visible Overview checks require separate Mountain permission and configuration. This host update leaves them off by default and makes no provider changes.

With opted-in Mountain 0.7.0, 0.7.1, 0.7.2 or 0.8.0, choose a resort camera and tap **Time-lapse**, then **Open time-lapse** in the HA confirmation. The official destination opens separately where supported. If the browser blocks it, the address and copy controls remain available. The kiosk keeps its own viewer path.

## First installation and full removal after review

1. Read back the saved Whitewater view, adjacent dock, HA resource inventory and Mountain release. Use the existing wall’s kiosk origin and verify its native iframe. Record whether the optional external viewer recognizes that iframe after wrapping it in the custom card.
2. Before altering production, identify an encrypted checkpoint covering the private HA dashboard, resource registration, configuration, secrets and the pinned Mountain release. Restore those paths privately and compare with the running versions. Record the exact checkpoint and a reversible copy of the original view.
3. Copy the four files in `custom_components/russell_wall_whitewater/` to the same directory under HA configuration. Install `frontend/russell-wall-whitewater.js` under HA’s `www/`. Register `/local/russell-wall-whitewater.js?v=0.3.0` as a JavaScript module alongside existing resources.
4. Configure the integration as shown below. In private HA secrets, set the referenced value to the approved list of household HA user IDs. Check configuration before restarting Core and verify the authenticated connection after restart.
5. In the existing Whitewater view replace only the iframe card with `type: custom:russell-wall-whitewater`. Give it a `kiosk_card` property containing the complete original native iframe card mapping verbatim, including its URL and sizing. Leave the dock in place. Verify the saved view and resource by readback.
6. On home Wi-Fi, check the iOS Companion view with the household account. Exercise snow, forecast, camera enlargement, avalanche detail, external links and return after backgrounding. Check the physical kiosk, dock and external viewer. Confirm the other shared dashboard routes, including Calendar. Take a consolidated encrypted backup and verify targeted recovery of the updated configuration, code, dashboard, resources, viewer list and paired Mountain version.
7. To reverse, restore the saved native iframe card, remove the new resource registration, integration configuration and files, and restore the prior private viewer configuration. Check configuration, restart Core, reopen Whitewater and confirm the other dashboard routes.

```yaml
russell_wall_whitewater:
  viewer_ids: !secret russell_wall_whitewater_viewers
```

## Reproduce qualification

See the [0.3.2 test matrix and reproduction](release/0.3.2/TESTS.md) and the [original installation lab](qualification-2026-12-27.md). Run only in a disposable environment.
