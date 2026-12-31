# WW-11C · Whitewater Home Assistant 0.3.1

Project handoff · 30 December 2026 · America/Vancouver · independent review candidate

**Keep the current pair in service.** The owner reports HA Core 2026.10.2 on Pi 5 ARM64, Whitewater 0.3.0 and finalized Mountain 0.7.1 with webcams enabled, forecast archive v1 active, Companion time-lapse accepted and wall time-lapse blocked by guest viewer policy. Previous targeted encrypted HA and System restores were reported successful. Production identities, current snapshot eligibility and device behavior need private verification.

[Release manifest](manifest.json) · [Validation and reproduction](TESTS.md) · [Acceptance and recovery](RECOVERY.md) · [Prior release](../0.3.0/README.md) · [Mountain review](https://github.com/taylorrussell-sudo/whitewater-mountain/tree/81cbf8dbda8b839ecd36ad63ddbe61939b3ef601/review/ww-11a-1)

## What changes

Only the component version and [compiler allowlist](../../custom_components/russell_wall_whitewater/view.py) change at runtime. Two exact HTML and JavaScript pairs reuse the 0.7 transport adapter. The compiler pins the entire transformed, session-free document including all five ordered script hashes. The six earlier outputs match 0.3.0 byte for byte. No frontend update, resource query change, cache purge, extra dashboard, permission, account, dependency, secret, scheduled work or durable data.

| Identity | Commit or SHA-256 |
|---|---|
| Infrastructure base, merged PR #10 | `b1773080d21ecc7ad326be366b007474330a618e` |
| Branch in taylorrussell-sudo/russell-pi-infrastructure | `ww-11c-ha-0.3.1` |
| 0.3.0 package | `3695460f9b3723e33ee6216bf2a499fc5b51a9bd` |
| 0.3.0 five-file Git tar | `f3fd5e8c0f7da6de454a743c93f4deef8941ee7b1827c9c85b6c29158fe9e78e` |
| 0.3.1 package | `2b8e58694cf31d1ddd24edc429220b258b01a0ec` |
| 0.3.1 five-file Git tar | `55502be88956c87ac321c1f03ba2801621c83a47aebc00bd3e3140f0760d45a6` |
| 0.3.1 manifest | `991e5b33ac0120c493a059958d231616e3dd64d5f18eafbacc4c784f0866076b` |
| Mountain 0.7.1 reviewed runtime | `55bc4b5ce914e42fd554a6e4f5c9a230eef8bb65` |
| Mountain 0.7.2 reviewed runtime | `756b747485c983d31bb8a3849478f7b6c98cc1e5` |
| Mountain PR #51 head | `81cbf8dbda8b839ecd36ad63ddbe61939b3ef601` |
| Mountain verified merge | `961ecd077f0c2fd019d4ad7b3021d1e0c0982c54` |

Use the PR head for the complete handoff. Reproduce the tar from the package commit in the access directory. Its commit metadata affects the tar hash. Compare runtime paths against that commit before staging.

## Paired identity and rollback

| Mountain | Whitewater 0.3.0 off / on | Whitewater 0.3.1 off / on | Status |
|---|---|---|---|
| 0.6.0 | Pass / pass | Pass / pass | Historical, no host time-lapse |
| 0.7.0 | Pass / pass | Pass / pass | Historical |
| 0.7.1 | Pass / pass | Pass / pass | Current Mountain and first rollback target |
| 0.7.2 | Deny / deny | Pass / pass | Requires 0.3.1 first |

The three Mountain revisions for 0.7.2 have identical Git entries for `index.html` (`9a5d44026238818053c163f1d41d4f2cd7e89e1b`), `mountain_service` (`f91be95ec6ceafa0495970bf6d3c86b81fef456e`) and `poc` (`c1b4b3ecac22e4e0b53c8592f2ec1fb0c7fe37cc`). The separate offline analysis present at merge does not enter these paths. The #51 baseline `a4e7125fdbb18bd7e35e119155c1ca6b7de66cdf` also matches the 0.7.1 runtime above. Keep the exact installed SHA and selector from the private recovery receipt for reversal.

| Independently served or compiled 0.7.2 entity | Bytes | SHA-256 |
|---|---:|---|
| HTML off | 140912 | `0db4724e65eb2c085fd12085232cb8adc2d9e72f76b7516a07c1dde7d7abb7fd` |
| HTML on | 140936 | `9b52bd49168b04335280f887c85593dd8e7ecd3b3ee40a57dd58a0506ba45072` |
| JavaScript both | 71476 | `edbd827902f886bcf9725f3144ac3978ee05d558c9e391cbdf94992fc7af00fb` |
| Authenticated template off | 215577 | `edf4cac63f2b99cce4acf499791f99f7031bb2089afd908206c8288ea1957309` |
| Authenticated template on | 217417 | `6c1c03599ce94a8928c9b97c9491654a081fbc672ed5dafa9684d769e3af1e55` |

## Security and source review

- PR [#8](https://github.com/taylorrussell-sudo/russell-pi-infrastructure/pull/8) established the active household session checks and the authenticated HTTP path for products that must stay out of WebSocket debug logs. PR [#9](https://github.com/taylorrussell-sudo/russell-pi-infrastructure/pull/9) pinned the literal 0.7 transport and whole templates. PR [#10](https://github.com/taylorrussell-sudo/russell-pi-infrastructure/pull/10) confined host navigation to five camera keys. All three boundaries remain.
- Fixed loopback reads of `/` and `/dashboard.js` require successful HTML and JavaScript responses within 300000 and 120000 bytes. Both hashes must match one entry before decoding. Single substitutions, preference counts, unique session placeholder, script inventory and final hash fail closed. The camera flag comes from the exact served HTML. No separate HA camera setting exists. An unrecognized variant, altered destination or mixed release cannot acquire authority. The opaque sandbox still grants only scripts. No new CSP origin, external script, top navigation or popup privilege.
- HA verifies membership, active user and refresh-token ownership before and after retrieval. The frame gets a nonce-bound private port, never an HA credential. The parent still checks source, opaque origin, nonce, one port, lifecycle and user. Only approved operations, methods and bounded response types are available. Upstream redirects are disabled. Six slots and the eight-second upstream limit remain. Only an explicit refresh posts to Mountain with the existing fixed origin and header. Mountain owns cooldowns. Road stills stay on the image path. The loopback kiosk origin delegates to the existing native card. Wall theme, navigation, ingress and exposure stay under their existing owners.
- Bulletin, Sherpa metadata and numeric PNGs remain on authenticated, query-free, private no-store guidance GETs. The expert text is the same regional field of the opted-in private Avalanche Canada point bulletin. Explicit opens and expansion can use the shared check earlier. Ordinary Overview and Forecast do not request it. While open, local reads poll at 15 seconds or 700 ms during initial checking. Mountain coalesces concurrent requests, allows one provider attempt per two hours per process subject to backoff and access stops, and discards the single in-memory result by the earlier of expiry and check start plus two hours and 30 seconds. Restart loses that budget and edition history. Avoid retry loops. Sherpa remains separately opted in and requested on enlargement.
- The discussion stays separate from the selected model interval, amounts and half-total times. No changes to snow arithmetic, model agreement, danger ratings, geography or archive v1. Corrected editions replace earlier ones when checked. Missing, ambiguous, invalid or expired information gives no expert estimate. No MSC prose is collected. Keep [source restrictions](https://github.com/taylorrussell-sudo/whitewater-mountain/blob/81cbf8dbda8b839ecd36ad63ddbe61939b3ef601/review/ww-11a-1/SOURCES.md), private permission and access stops in force. No persistent expert state, browser preference, log payload, backup target or history is added. Never enable response-body logging or archive real discussions.

## Wall/Kiosk boundary

The existing embedded address and copy flow accommodates the official bulletin (`https://avalanche.ca/forecasts/<slug>` or `https://avalanche.ca/en/forecasts/<slug>`, ASCII letters, digits, underscore and hyphen only), fallback `https://avalanche.ca/en/map` and MSC `https://avalanche.ca/weather/forecast`. These paths already existed. No expert URL is an approved HA launch action. Only the five opted-in, mapped resort GIFs can use the trusted host confirmation, with a fresh template check, opener and referrer isolation. DriveBC remains excluded.

The installed guest viewer list is outside this repository. Direct guest opening and safe return for those Avalanche Canada paths require separate Wall/Kiosk verification and explicit policy review if absent. The known physical wall GIF restriction remains open there. No domain was added or bypassed. Device navigation, network boundaries and encrypted household recovery remain owner gates.
