# WD-08B · Approved Concept B.1 · Controls First with Sauna

Sanitized design authority supplied by the owner. One responsive Home at
`/wall-integration-test` for the Chromium touch wall, desktop and iOS Companion.
[Interactive reference and reproduction](README.md) · [Wall](evidence/wall-dark.png) ·
[Phone](evidence/mobile-dark.png). Fixtures illustrate states only. The black
IONIQ 5 artwork must come from the accepted resource. Never substitute it.

## Composition

Aim for calm residential controls in sage, charcoal and amber. Use locally
available Inter or a similar sans, recognizable line icons, restrained shadows
and few borders. Keep rounded controls, clear hierarchy and generous spacing.
Avoid generic card chrome, nested boxes and decorative labels.

| Reference | Wall 1920×1080 | Phone 430×932 CSS pixels |
|---|---|---|
| Page | 40 px sides, 32 px vertical, 24 px header gap | 16 px sides, 10–12 px gaps |
| Cards | 20 px gaps, 28 px radius and padding | 22 px radius, 15 px padding |
| Controls | 18 px radius | 8 px grid gaps, ~60 px tiles, 44 px minimum targets |
| Heading / section | 42 / 27 px | 28 / 18 px |
| Labels / values | 26–28 / 52 px | 14–16 / 26 px |
| Supporting / dock | 18–22 / 18 px | 12–14 px supporting text |

Wall fits one screen. Use columns in ratio 1.18 to 1 with reference rows
350, 226 and 185 px. Favourites and Morning Departure span the first two
left rows. Sauna takes the last. Climate sits above the vehicle on the right,
with the vehicle spanning the lower two rows. Reflow when sauna is hidden.
Scale to preserve clearance at 1366×768 and 1024×768.

Header starts with Home. Align weekday, month and date, local time, current
outdoor icon and temperature, Display and Systems on the right. Calendar owns
the forecast. Omit the old subtitle and standalone clock.

Phone order is compact Home with current outdoor weather and settings,
Favourites, Morning Departure, Sauna, horizontal Climate, landscape IONIQ 5
and charger, then fixed navigation. Keep principal controls initially visible
where practical. Allow vertical scroll for smaller screens, landscape or large
text. Protect safe areas, rotation, resume and dock space. No duplicate clock,
native tab strip, horizontal scroll or oversized artwork.

## Palette

| Token | Dark | Light |
|---|---|---|
| Page / text | #17231F / #F7F7EE | #F4F1E9 / #273C36 |
| Card / inactive | #24332E / #32453E | #FFFCF6 / #E9EBE3 |
| Secondary / accent | #BACBC3 / #A6DCBE | #556961 / #316653 |
| Active / warm icon | #486651 / #FFDA88 | #F7DFAC / #8B4D12 |
| Edge | rgba(255,255,255,0.10) | rgba(36,70,56,0.11) |

Dark vehicle uses #3C5647, #F9FAF5, #D9E6DC, #283D33 and #B4E7C5
for surface, text, secondary, controls and battery respectively.
Sauna uses #33312A with #65533F edge while idle, #463729 to #392E26
with #9B7349 while active, #FFCE96 accent, #E0C8AC secondary and
#EFB36F progress. Adapt both in light mode for contrast.

## Interaction contract

* Two columns in row order, Desk Lights / Patio Lights, Bathroom Fan /
  Christmas Lights, Christmas Tree / Kids Twinkly. Show On or Off, distinct
  active fill, warm active light icons and supported brightness. Keep group
  management and adjustments separate from toggles. Preserve independent
  controls. Full-width sage Morning Departure always needs confirmation,
  existing script limits and an unverified vehicle warning.
* Climate shows current indoor reading within an amber arc, mode and action,
  separate target and large minus/plus. On phones put indoors and mode left,
  adjustment right. Use existing thermostat details, Lennox capabilities,
  increments and limits. No inferred humidity or heating source.
* IONIQ 5 shows charging state, battery, range, horizontal bar and compact
  original art to the right. Identify Grizzl-E state and power separately.
  Preserve Warm cabin and Frost trial. Handle stale, unavailable and
  conflicting reports without polling, waking the vehicle or adding APIs.
* Read-only sauna below departure. Off example 18°C, Heater off, Details.
  Heating example 62°C with progress toward 80°C. Also support reached,
  unavailable, fault, unconfigured and hidden. No HUUM/UKU operation,
  starting, scheduling, safety or load-sharing functions.
* Systems contains radon fan status. Use a subtle alert only for a reliable
  abnormal reading. Route through Display on phones. Preserve browser-local
  Light, Dark and Auto, unequal quarter-hour boundaries, overnight schedules
  and reset. Keep physical monitor scheduling and any future Keep screen on
  override separate.
* Center a floating rounded dock, charcoal in dark mode, with icons above
  labels and sage selected state. Preserve Calendar, Home, Music, Spotify,
  wH2O and Chores in order. The exact three-path mountain in the resource
  is the owner-supplied header mark. Preserve household authentication,
  External Viewer, independent music appearance, Chores content and validated
  theme channels. Scope navigation to this dashboard and retain admin access.
* No household energy features, new services, persistence infrastructure,
  dependencies on cloud assets, authentication changes or Core upgrades.
