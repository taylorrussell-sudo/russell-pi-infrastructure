# Russell Wall Home v7 · WD-08B

**Ready for synthetic review. Production bindings are incomplete.** The
[approved B.1 specification](DESIGN.md), [development handoff](HANDOFF-2027-01-01.md)
and [migration, recovery and one read-only extraction](RECOVERY.md) belong together.

[![Wall, heating](evidence/wall-dark.png)](evidence/wall-dark.png)

| Initial phone | Light and charging | Simulated safe areas |
|---|---|---|
| ![Dark](evidence/mobile-dark.png) | ![Light](evidence/mobile-light.png) | ![47 px top and 34 px bottom](evidence/safe-area.png) |

[Light wall with sauna off](evidence/wall-light.png) ·
[Hidden on wall](evidence/wall-hidden.png) · [Hidden on phone](evidence/hidden.png) ·
[Unavailable](evidence/unavailable.png) · [Display](evidence/display.png) ·
[Confirmation](evidence/confirmation.png) · [Changed lights and target](evidence/adjusted.png)

## Reproduce

From this directory in a clean checkout, serve only these public fixtures
on loopback with `python3 -m http.server 8765 --bind 127.0.0.1`. Start at
[dark heating](http://127.0.0.1:8765/?theme=dark&sauna=heating) or
[light charging](http://127.0.0.1:8765/?theme=light&charging).
Use the root link again to reload. Navigation simulates dashboard history
in memory and a static server has no HA route handler. Use a disposable
browser profile. Never install index.html or preview.js in HA.

* Set `sauna` to off, heating, reached, unavailable, fault, unconfigured or hidden.
  Add `safe` for 47/34 px top/bottom simulation. Omit `theme` to use the
  fixture's saved browser preference. Production schedule defaults are unknown.
* Tap Christmas Lights to manage its group. Other tile bodies toggle.
  The separate dots open simulated brightness. Tap Climate for a simulated mode selector. The thermostat
  buttons use model limits. Confirmation, Warm cabin and Frost trial record
  intents only. Inspect `window.intents` in this fixture. Non-Home destinations
  are tall stand-ins. No network reads or device services back the demo.
* Use Python 3.12, Playwright 1.62.0, system Chromium (override `CHROMIUM`)
  and Playwright WebKit with its Linux runtime dependencies. Acquire tools
  separately. Run `python3 browser.py`, `ENGINE=webkit python3 browser.py`
  and optionally `python3 browser.py --capture` to regenerate Chromium PNGs.
  The test uses request interception and fixed local time, with no server.
  Font metrics and rasterization may vary by platform.

## Resource contract

One native ES module defines `custom:russell-wall-v7` (panel shell) and
`custom:russell-home-layout-v7-card` (Home content). The shell takes the six
reviewed same-dashboard pathnames in order and a single `card` object.
It delegates creation to HA card helpers, forwards hass, and reserves a
separate dock row outside the scrolling main area. For the two first-party frame cards mounted directly in the shell it adopts a local frame height cap in their open roots. It never searches HA internals. No guest window, frame messages or new auth channels.
The host theme authority remains responsible for secure distribution.
Both elements subscribe to the existing effectiveTheme reader. Music, Spotify
and Chores retain their content components and internal styling.

The following names are **local UI contracts**. No HA service name, device
identifier, script payload, schedule storage key or bridge writer is assumed.
A future reviewed adapter imports `installAdapter` from the same exact module
URL once, before mounting. Never place private mappings or secrets in public
static resources. Obtain authorized inputs through the existing authenticated
card configuration and HA session. Only register one entry module to avoid
duplicate custom element definitions.

* `read(hass)` returns a small JSON-compatible projection in the shape shown
  in [preview.js](preview.js). It must be pure, fast and fail closed. Resolve
  units, quality, permissions, absence and conflicts before display. Mark
  stale flags explicitly, omit unknown values and omit sauna until commissioned.
  `art` accepts only a simple local /local/ PNG, JPG or WebP path. Omit it
  without approved, publication-safe art. Device keys are UI slots.
* `intent(id, target, hass)` handles only verified and authorized tap intents.
  Keep info-string management-only. Separate toggle-* from info-*. Forward climate to existing detail UI and
  minus/plus to a freshly revalidated absolute setpoint. Supply min, max,
  step and adjustable only when verified. Route confirm to the unchanged
  departure routine. Warm and frost retain their existing checks and any
  additional confirmations. Never dispatch during read, resume or navigation.
  Reject unrecognized, stale, unavailable, unauthorized and mismatched actions.
* `preferences()` projects mode and light/dark start strings (HH:MM).
  `save(value)` maps changes or null for reset to the verified existing writer.
  Auto resolution and persistence stay with that authority. Browser fixtures
  are isolated and must never overwrite the installed authority.
* Without the adapter the resource shows unavailable data, disables device
  buttons, hides sauna and supplies no simulated measurements. Review the
  missing contract before considering any installation.

Additional browser checks show the [1366×768 desktop](evidence/layout-1366.png),
[1024×768 desktop](evidence/layout-1024.png), [844×390 landscape initial viewport](evidence/layout-844.png)
and [selected mountain at 320 px](evidence/mountain.png).
