# Russell Wall Home v7 · WD-08C

For the deployed v7 dashboard, use the [correction handoff and synthetic
comparisons](WD-08C-2027-01-02.md) and [pinned update and rollback](UPDATE.md).
The correction is for review. Provider verification, deployment, encrypted
recovery verification and full physical acceptance are separate decisions.

## Historical WD-08B baseline

The following links and captures describe the original v6 transition only.
Skip that procedure on an existing v7 installation.

**WD-08B.5 · Ready for independent review. Installation requires private
source qualification.** [Frozen design](DESIGN.md) · [Implementation handoff](WD-08B.5-2027-01-02.md) ·
[Owner preflight, installation, rollback and recovery](RECOVERY.md)

Start with the single pinned command in [PR #14](https://github.com/taylorrussell-sudo/russell-pi-infrastructure/pull/14).
The [local qualifier](qualify.py) creates the private candidate automatically.
The manual WD-08B.3 review template is retired. Never upload the private case.

### Production adapter with synthetic bindings

[WD-08B.5 Frost confirmation](evidence/frost-confirmation.png) uses the
production profile with anonymized bindings. A blocked synthetic image
demonstrates the unavailable label. No remote artwork was accessed.
The earlier captures below show the same frozen layout with sauna hidden.

| Layout | Dark | Light |
|---|---|---|
| Wall | [1920×1080](evidence/bound-1920-dark.png) | [1920×1080](evidence/bound-1920-light.png) |
| Phone | [430×932](evidence/bound-430-dark.png) | [430×932](evidence/bound-430-light.png) |

### Original Concept B.1 fixtures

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
  fixture's saved browser preference. The owner confirmed the existing 07:00–19:00 default.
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

[production-v7.js](frontend/production-v7.js) registers the per-card
adapter factory with installAdapter. Register only this entry. It imports
the versioned layout. No raw IDs, credentials or private configuration
belong under www. The private role map travels in the existing authenticated
dashboard configuration. The factory validates the local contract and
provides read, intent, preferences and save. Only the existing HA session
can handle services and the existing authority handles local display writes.
Do not install the preview adapter or test fixtures.

For the complete verification, also run these from this directory.

```bash
sha256sum -c SHA256SUMS
python3 -B -m unittest -v test_migration test_qualification test_installed
python3 -B integration.py
ENGINE=webkit python3 -B integration.py
```

Use `python3 -B integration.py --capture-profile` for the Frost dialog.
The original layout captures use `--capture`. The [older timestamp fixture](evidence/report-unknown.png)
covers a legacy synthetic policy only. The installed profile has no such
cutoff or mandatory report time.
The fixtures deliberately use an unrelated alias mapping, simulated HA
services, an isolated theme double and intercepted routes. No native HA
app, authentication, device or cloud service is required.

Additional browser checks show the [1366×768 desktop](evidence/layout-1366.png),
[1024×768 desktop](evidence/layout-1024.png), [844×390 landscape initial viewport](evidence/layout-844.png)
and [selected mountain at 320 px](evidence/mountain.png).
