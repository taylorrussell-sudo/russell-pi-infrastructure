# WW-12C · Whitewater for Home Assistant 0.3.2

Implementation handoff · 2027-01-01 UTC (31 December 2026 in Vancouver) · for independent review

**Keep Mountain 0.7.2 in service through host acceptance and targeted encrypted recovery.** The owner reports activation with finalization evidence pending, Core 2026.10.2 on a 4 GB Pi 5, Whitewater 0.3.1 accepted and recovered, archive v1 active and external viewer r05. Verify those facts privately before scheduling anything. This branch contains no production action.

[Package and renderer inventory](manifest.json) · [Synthetic qualification](TESTS.md) · [Installation, reversal and recovery](RECOVERY.md) · [WW-11C](../0.3.1/README.md)

## Reviewed objects

| Item | Identity |
|---|---|
| Verified infrastructure main and branch point | `805af2417b365f61787d9d075e12077027d5e971` |
| Branch | `ww-12c-ha-032` (inclusive HEAD recorded in the PR) |
| Five runtime files frozen at | `351a26cb5b036889755184cb5839837c4046aa3c` |
| Git tar SHA-256 at that commit | `658b70f9647f5a3b17557740c1de9cbfa76d844ca2729b8d1ec0f8379408297f` |
| Release manifest SHA-256 | `4a07f2f18d0fdcecefba48c97185eaac6ed79c7cdfb23e125836ceb453e69e42` |
| Mountain PR #54 review head | `62295abdc3cab21fb049ab9fa273645c360cfdaa` |
| Mountain merge tested | `e8d299a2ed29626ade4af596fc4df22264276cdb` |
| Shared full tree | `88f57ac7dcda01ca5274095e669d30c7a8ce342b` |
| Mountain staged runtime | `1c05fc972e10593661a5167105098a121fd4880f` |

Reviewed the [WW-12A.2 handoff](https://github.com/taylorrussell-sudo/whitewater-mountain/blob/e8d299a2ed29626ade4af596fc4df22264276cdb/handoffs/2026-12-31_1914_ww-12a-2-overview.md), release and service notes and [review directory](https://github.com/taylorrussell-sudo/whitewater-mountain/tree/e8d299a2ed29626ade4af596fc4df22264276cdb/review/ww-12a-2) including HOST.md, README.md, manifest.json, templates.json, release.json and host_test.py. The merge matches the staged index.html, mountain_service and poc. The reference 0.7.2 runtime also matches the WW-12A.2 baseline for those paths.

## Compatibility

| Mountain | 0.3.1 off / on | 0.3.2 off / on | Pre-session result |
|---|---|---|---|
| 0.6.0 | pass / pass | pass / pass | Identical, no host GIF offer |
| 0.7.0 | pass / pass | pass / pass | Identical |
| 0.7.1 | pass / pass | pass / pass | Identical |
| 0.7.2 | pass / pass | pass / pass | Identical, rollback target |
| 0.8.0 | deny / deny | pass / pass | Both match HOST.md |

| Independently measured 0.8.0 | Bytes | SHA-256 |
|---|---:|---|
| HTML off | 157127 | `8c4b4f86801b8c3239f4b1e01c5391e04e7be637af2f1edec695e28ff8a851ac` |
| HTML on | 157151 | `212aac02bfa09424fb2e3c15de7e485e895a17abc76ee2804e1899e5f622f875` |
| JS both | 87448 | `d60749ebab0872292db2911ab48fea29c8c9af60db73f40fa75d4805d7cf671f` |
| Template off | 247764 | `484817a7af8fdf58d88b14a1f53b501d4ce888fc067d76e9b06c5455aa9cb106` |
| Template on | 249604 | `aa7336a42a9f181d517ff4ec85a7f7580425f7a3ea8aac681c0087a0604c6c55` |

The manifest records all ten input pairs, sizes, full outputs and ordered CSP digests plus installed and prior fingerprints. Only the component version and two exact renderer rows with a shared script constant change at runtime. The compiler still matches raw bodies before decoding, substitutes the literal 0.7 transport once, checks preference inventory, five scripts and one session marker, then pins the complete document. A version label confers no authority. The camera flag selects the existing CSP and host confirmation behavior.

## Guidance and navigation

Weather carries only the new boolean capability over the existing WebSocket path. The renderer reads bulletin content, `checking` and `next_check_at` via authenticated GET `/api/russell_wall_whitewater/guidance/bulletin`. Core sets the fixed loopback path and guidance header. The existing bridge already passes these JSON fields intact. Keep query rejection, no redirects, 2,000,000-byte JSON limit, private no-store, six shared slots, eight-second upstream limit and active viewer/session ownership checks on both sides of I/O. Keep payload logging off. No bulletin history, new worker, provider, privilege or archive target.

Automatic demand requires both Mountain opt-ins and separate authorization for recurring use. Leave it off. Visible Overview can share one Mountain check with explicit readers. Missing or incompatible scheduling falls back to Discussion. Server budgets, backoff, expiry and access stops still apply. Restart loses process-local limits and history. Near expiry a cold read can leave up to 115 minutes without guidance in the documented five-minute example. Retain official access. Regional prose never establishes local totals or safety.

The unchanged frontend accepts one private port from the expected opaque frame and nonce. The sandbox grants only scripts. The saved native kiosk mapping stays on the loopback HA origin. Embedded official bulletin, map fallback and MSC links retain their address flow. Only five mapped resort GIFs can use the household confirmation with a fresh renderer check. DriveBC is excluded. No viewer changes, additional guest destinations or dependency on WW-12B.2. Physical r05 restrictions remain in force.

## Branch inventory

All paths relative to `wall/whitewater-access/`. Only the first two go into the installation.

```text
custom_components/russell_wall_whitewater/manifest.json
custom_components/russell_wall_whitewater/view.py
README.md
release/0.3.2/README.md
release/0.3.2/RECOVERY.md
release/0.3.2/TESTS.md
release/0.3.2/manifest.json
release/0.3.2/mobile.jpg
release/0.3.2/wall.jpg
tests/browser.py
tests/lab.py
tests/overview.py
tests/release.py
tests/served.py
tests/test_navigation.py
tests/test_renderer.py
tests/test_sessions.py
tests/transition.py
```
