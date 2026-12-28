# Whitewater mobile qualification · December 27, 2026

The candidate serves the existing Mountain v0.6.0 renderer inside the shared Home Assistant dashboard. The household account’s HA connection carries private reads and refresh requests. The previous native iframe remains the kiosk path.

## Test environment

Home Assistant Core 2026.10.2 and frontend 20260930.4, Mountain commit `d114cfc567e660edf4edf35c2a7982280dad5a2c`, Linux x86-64, Chromium 158.0.8127.0, Playwright 1.62.0 and Restic 0.18.0. The test used real Core, Lovelace, HA sessions, the Mountain HTTP handler and collector. Weather, guidance, images, theme authority, dock and user accounts were fixtures. A temporary certificate supplied HTTPS. Both HA and Mountain listened on loopback. Provider requests were served from synthetic inputs.

## Recorded checks

| Check | Lab result |
|---|---|
| Household phone | The same 390 × 844 touch viewport loaded Whitewater through a signed-in non-admin account on both a plain HTTP origin and an HTTPS origin. Overview showed the synthetic 17 cm overnight, 22 cm over 24 hours and 65 cm base. The mobile frame fit the width and cleared the dock. |
| Interactions | Overview, Forecast, Webcams, Weather & Avalanche, and Sources opened. The webcam enlarged and closed. The road still and Sherpa graphic loaded through the bridge. The synthetic bulletin rendered and the official outlook link opened the in-frame address dialog. |
| Refresh and budgets | One explicit Refresh Data action reached the real collector per mobile run. Reopening the view and requesting a recent webcam produced no extra cache revalidation. An expired fixture timestamp produced exactly one revalidation of the selected still. |
| Return and theme | A simulated page hide removed the frame. Showing the page re-authorized the view and restored the selected Forecast tab. Leaving for another HA view and going back also restored Forecast. Light and dark changes reached the renderer. |
| Household authorization | A signed-in, unlisted non-admin received an access-denied message. All five WebSocket operations and all three guidance HTTP requests failed for that account before Mountain received a request. Anonymous guidance requests and an HTTP request with a revoked token also failed. After session revocation HA rejected reconnecting with the former access token. The fixture upstream checked for absence of HA cookies and authorization headers. |
| Diagnostic logging | On the original PR head `e2e9cb7`, both the synthetic bulletin title and the encoded Sherpa graphic reached the Core WebSocket debug logger over HTTP and HTTPS. With 0.1.1 the test scans WebSocket, HA HTTP and aiohttp access records in memory. It requires actual debug traffic from both transports, verifies the bulletin and byte-exact image were delivered, and checks for the bulletin title, encoded PNG prefix and raw PNG representation. Both runs passed with zero marker matches and no-store responses. The former WebSocket operations and Sherpa image path were rejected before upstream access. |
| Release compatibility | The two pinned v0.6.0 page variants compiled and a synthetic sample loaded through the image operation. Altering the served dashboard script made the view unavailable. |
| Wall | At the kiosk origin the real native HA iframe card showed the same synthetic snow figures. |
| Recovery | Two independent encrypted Restic snapshots of the disposable HA configuration restored into empty directories. All file contents and permission bits matched. Restored candidate users, configuration and files supported the functional test. The restored baseline booted and returned its original native dashboard card to the existing household account. |

[Phone overview](evidence/mobile-overview.jpg) · [Phone guidance](evidence/mobile-guidance.jpg) · [Native wall fixture](evidence/wall-native.jpg)

## Rollout handoff

The lab covers the authenticated transport, the existing renderer’s main interactions and rollback in a disposable installation. Physical iOS Companion, the Pi’s kiosk extension and launcher, live provider service and recovery from the household’s encrypted repositories remain production checks. The native fixture screenshot uses a lab dashboard and dock. Review the proposed code and configuration before approving any installation. [Installation, reversal and device checks](README.md)
