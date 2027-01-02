# WD-08B.5 · Home v7 compatibility · 2027-01-02 UTC

**Ready for independent review.** Installation needs the fresh local result,
owner approval of the original image, independent review, merge, deployment
authorization and the runtime and recovery gates in the [runbook](RECOVERY.md).
The only next step is the pinned Bash block in [PR #14](https://github.com/taylorrussell-sudo/russell-pi-infrastructure/pull/14).
Preserve the WD-08B.4 case. Share only the WD-08B.5 redacted output.

## Reconciliation

The remote branch and PR started at 4c9e4b41b836ac032ca774c3e244a979086c70ae.
The prior merge base is 6ddb9692520643acfa27942fbac2dfc4306515d4.
Main advanced to 5c593c03c8eae40486c5a6558894de5854c8d17a through External
Viewer PR #13, entirely under wall/external-viewer. No merge, history rewrite,
loader change, new destination or change to that work. The bounded frames,
initial viewport checks, kiosk/cache flags, Christmas management first,
Calendar entry, Whitewater kiosk card and theme bridge remain intact.

## Scope since WD-08B.4

All files are under wall/home-v7.

* inspect_v6.py uses the WD-08B.4A observations with the exact existing
  byte pins. The production path has no generic parser fallback. It verifies
  domains, collections, HTML action associations, helper arguments, branch
  targets, pending-script confirmation, panel checks, thermostat delegation,
  charger threshold, original image and numeric settings. The actual private
  source was unavailable in development. Any unmatched structure remains a
  local exception. E15 is optional and needs an explicit outdoor association.
* qualify.py separates control checks, artwork approval, private completeness,
  runtime and backup status. migrate.py validates the pinned contract and
  restricts the original HTTPS reference. recovery.py includes this reference
  through dashboard storage. There is no local copy of provider image bytes.
* frontend/production-v7.js and frontend/russell-wall-v7.js keep Concept B.1.
  The installed profile uses E14 separately from E9, HA details as fallback,
  independent explicit lights, two outdoor switches with partial state,
  script.turn_on, one-shot Warm cabin and Frost dialogs and the existing
  Departure confirmation. The controller receives partial minute-based
  updates and a false return is a failure. Direct charger state, raw power
  threshold and runtime units replace the earlier synthetic enum/age
  requirements. No invented update interval. No HUUM, vehicle polling or
  new script parameters. [SHA256SUMS](SHA256SUMS) pins the pair.
* test_installed.py adds purely synthetic fixtures and refusal, migration,
  readback and rollback tests. test_migration.py and test_qualification.py
  explicitly retain older synthetic examples. integration.py uses a generated
  profile and intercepted image failure. [evidence/frost-confirmation.png](evidence/frost-confirmation.png)
  shows the guarded dialog and unavailable art. No original image was fetched.
* README.md, RECOVERY.md, WD-08B.4-2027-01-01.md and this file record
  reproduction, superseded assumptions, checkpoints and reversal.

## Reproduction and limits

Follow [README](README.md) from the reviewed checkout. On Linux x86-64 with
Python 3.12 and Playwright 1.62, 31 Python tests passed. Chromium 156.0.8078.79
and WebKit 26.5 passed the integration and responsive suites, including the
16 viewport/theme cases per engine, safe areas, resume, rotation, native
loader delegation, history, session changes and zero incidental dispatch.
WebKit used temporary Linux libraries and skipped the host package check.
The synthetic 37-unit comparison exercises the boundary. Production reads
the private comparison directly. Recovery and HA were simulated.

No real Pi, HA account, physical device, iOS Companion or provider was used.
Check the installed script and measurement semantics, original host trust,
rights, direct anonymous image delivery, native UI behavior and encrypted
recovery locally. An image request can disclose the client network address
to the original provider. No production installation or recovery is claimed.
