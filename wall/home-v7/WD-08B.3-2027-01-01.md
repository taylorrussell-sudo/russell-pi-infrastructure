# WD-08B.3 · Implementation handoff · 2027-01-01 UTC

> Historical record. [WD-08B.4](WD-08B.4-2027-01-01.md) supersedes this procedure and retires the manual questionnaire.

**Ready for independent code review. Installation remains gated on private
contract verification.** Same PR #14, branch wd-08b-home-v7. Fetched main
6ddb9692520643acfa27942fbac2dfc4306515d4 and fast-forwarded directly to
WD-08B.1 0b4b93e96691ce21b68ec975d5540e40a5f98d67 before editing. The frozen
[design](DESIGN.md), reviewed screenshot set and original browser.py checks
remain in place. No changes outside wall/home-v7. Mountain 0.8.0 and the
Whitewater 0.3.2 integration and their rollback plans are untouched.

## Changes

* [SHA256SUMS](SHA256SUMS) pins both ES modules. production-v7.js is the
  only new registration. It imports russell-wall-v7.js. The per-card
  factory uses authenticated dashboard values and standard HA state,
  more-info and narrowly selected service calls. No polling, private IDs
  in public files, alternate storage key, sauna binding or bridge changes.
  The server enforces HA permissions. The client rechecks availability,
  session, capabilities, measurements and intent before dispatch.
* [migrate.py](migrate.py) holds the exact WD-08B.2 identities. The
  candidate reads the two existing storage files, validates registered
  bytes and settings markers, extracts unique aliases and requires local
  role and contract review. The command never executes v6 or writes active
  configuration. The private stage includes both configurations, original
  registrations, plan digest and two modules. Installation uses the
  existing editor. Readback rejects unexplained deltas. [Procedure](RECOVERY.md)
  supersedes earlier guidance to hide every tab.
* All six panels receive one shell. The original non-Home card remains its
  direct child. WD-08B.1 frame caps, initial-fit checks, kiosk/cache flags
  and Christmas management remain. The native loader still owns kiosk_card.
  The shell sets the [HA iframe panel layout](https://github.com/home-assistant/frontend/blob/20260930.4/src/panels/lovelace/cards/hui-iframe-card.ts#L71-L82)
  on the direct iframe and loopback delegated card. No changes to its
  sandbox, source or navigation options.
* The former review.template.json is intentionally invalid
  until completed privately. [test_migration.py](test_migration.py) and
  [integration.py](integration.py) exercise the migration and actual entry.
  [README](README.md) links the four new synthetic captures and commands.

## Verification

Linux x86_64, Python 3.12, Playwright 1.62, Chromium 156.0.8078.79 and
WebKit 26.5 with temporary Linux runtime libraries. The WebKit host package
check was skipped after providing its libraries in the test directory.
Both engines passed browser.py and integration.py. Both layouts ran in
light and dark at the eight requested sizes. Verified the original frame
fit before scroll, route history, flag filtering, safe areas, landscape
dialogs, text scaling, foreground return and no incidental service calls.
The new harness also exercised shuffled bindings, native details, member
controls, explicit departure confirmation, script variants, invalid targets,
read-only and disconnected sessions, stale, missing and conflicting data,
theme writer, overnight settings and reset. The loopback origin is a
Playwright interception with an iframe double. The two real household
loader files match the observed byte counts and digests. Eight synthetic
migration tests cover round trip, refusal, drift and recovery comparisons.
The inline fixture pins are substituted only in tests.

The supplied fingerprints and proximity observations do not establish the
actual script calls, sensor semantics, controller writer signature, group
management behavior or artwork URL. Actual inline bodies remain private.
No guessed role assignment is enabled. The original image is omitted from
the screenshots. If the reviewed bodies differ from any supported shape,
stop before staging. No real Companion, Raspberry Pi, signed-in HA,
physical device, encrypted snapshot, timer or production readback was
accessed. No authorization for installation or merge is implied.

Re-ran the unchanged Whitewater test_navigation suite against pinned
Mountain Git archives. All 12 passed, including WebKit. No production
application or HA integration files were changed.
