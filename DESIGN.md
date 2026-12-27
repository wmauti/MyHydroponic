---
name: MyHydroponic
description: Control-room console for a closed-loop hydroponic controller.
colors:
  accent: "#F2E9D8"
  accent-light: "#2B2A28"
  bg: "#141414"
  bg-light: "#E4E3E0"
  panel: "#1E1E1F"
  panel-light: "#FAFAF8"
  raised: "#2B2B2D"
  raised-light: "#ECEBE8"
  line: "#39393C"
  line-light: "#CFCDC8"
  edge: "#77777D"
  edge-light: "#807E79"
  text: "#ECEBE8"
  text-light: "#1F1F1E"
  text-2: "#AFAEAB"
  text-2-light: "#56544F"
  ph: "#B99DF8"
  ph-light: "#6B3FB5"
  ec: "#45CFC4"
  ec-light: "#006978"
  water: "#64AAF6"
  water-light: "#1D52B0"
  ok: "#6CC48F"
  ok-light: "#23683F"
  warn: "#E8B04A"
  warn-light: "#7D4E08"
  danger: "#F48C7C"
  danger-light: "#A32A1D"
  stop: "#C62717"
typography:
  reading: { fontFamily: "Roboto Mono", fontSize: "30px", fontWeight: 600 }
  state: { fontFamily: "Open Sans", fontSize: "22px", fontWeight: 700 }
  title: { fontFamily: "Open Sans", fontSize: "14px", fontWeight: 700 }
  body: { fontFamily: "Open Sans", fontSize: "14px", fontWeight: 400 }
  value: { fontFamily: "Roboto Mono", fontSize: "14px", fontWeight: 400 }
  axis: { fontFamily: "Roboto Mono", fontSize: "12px", fontWeight: 400 }
rounded: { control: "4px", slab: "6px" }
---

# Design System: MyHydroponic

I token vivono in cima a `assets/style.css` (`:root` e `[data-theme="dark"]`): questo file dice come si usano.

## 1. Overview

**Creative North Star: "The Chartplotter"**

The UI is the instrument at the helm of a boat: it sits in a dim cabin, stays calm for hours, and is trusted without a second look. The operator works the plant from here, so the page is a console: dense, aligned, one screen that answers what the plant is doing, why, and what it did before. It rejects smart-garden apps, SaaS hero metrics and decorative animation (see PRODUCT.md).

Five pages: **Controllo** (operate), **Analisi dosi** (did it work), **Liquidi** (what is left), **Taratura** (loops, pump flow, probes), **Configurazione** (thresholds, durations, hours, pump tests, export). Each fact has one home. State, commands and STOP stay on screen everywhere.

Break: 860px turns two columns into one; 600px wide, or 480px tall in landscape, is the phone.

## 2. Layout

- **One slab, not cards.** The panels of a page sit in one grid with a 1px gap over `line`: hairlines divide, space does not. No panel inside a panel, no shadows.
- **State deck** (sticky): state in words, when it began and what comes next, the start commands, **Ferma tutto**, then the phase strip.
- **Phase strip**: the path actually running (irrigation, dose or refill), planned durations, the current phase outlined with a thin progress line.
- **Dose…** opens a strip under the deck, never a modal. It states the ml, or why the dose is blocked.
- **Phone**: state and Ferma tutto fixed on top, pages fixed at the bottom, everything else in one column: loops, plant, signals, log. It is for a quick check in the garden: the chart opens on request, and the idle phase strip and the tuning rows are left out.

## 3. Signals

The signature element. pH, EC, water temperature (tank level when the ultrasonic sensor is on) and the pump lanes share one time axis, so cause and effect are read vertically.

- Each trace has the color of its quantity. The stretch outside the band turns `warn`; the band itself is a faint tint of the same color. Temperature has no band: nothing acts on it.
- Traces are separated by a gap and a rule, so two of them can never be read as one line. Each name wears its quantity's color.
- Lanes are labelled by position and name; a pump takes the color of the quantity it moves, `warn` is low level, `danger` is errors. A run is at least 2px wide.
- The cursor (pointer, finger, arrow keys, or a click on a log time) reads every value and running pump at the same instant.
- Missing history is a gap, never a joined line. Lanes disappear at scales where they would be a solid bar, and a note says so.

## 4. Color

**Graphite.** Every surface, text and the accent (cream on dark, ink on light) is neutral, so the only live colors on screen say something about the plant.

**The Color Code.** Violet `ph` is pH and acid, turquoise `ec` is EC and nutrients, blue `water` is temperature, level, irrigation, recirculation and top-up. Same meaning on every page: value, trace, pump, bottle, dose. In the DOM it is `data-q`, in CSS `--q`. A square of the color sits before the name, so the code is learned by reading. It says *what*, never *how it is going*: that is ok, warn, danger.

- **Accent** marks selection, focus, links and the save action. Nothing else. It is close to the text color, so it never works alone: selection is filled or underlined, links are underlined.
- **Ok / warn / danger** describe the plant. `warn` is out of band or needs attention; `danger` is a fault.
- **Stop** fills one button.

**The Earned Red Rule.** Red is for faults and Ferma tutto. Out of band is amber, in the badge and on the trace; the number keeps the color of its quantity.

**The Label Rule.** Every status carries a word: "In fascia", "Fuori fascia", "Sta dosando", "Fermo".

**The Reason Rule.** When the plant could act and does not, the panel says why in a full sentence. The sentence comes from the server (`regulators` in `/api/system_status`); the page never guesses it.

## 5. Typography

Roboto Mono measures (tabular numerals, right aligned, comma decimals), Open Sans explains. Both are self-hosted. Sentence case, no tracked capitals. Nothing under 12px. Hints stay under 75 characters a line. Every number has its unit; a stale reading is struck through and its loop reads "Fermo".

## 6. Controls

- Buttons: 1px `edge` outline, 4px radius, 34px high, 44px on touch. Save buttons are accent outlines. A disabled button has its reason in `title` or next to it.
- Single choice (periods, durations): joined buttons with `aria-pressed`, the chosen one filled.
- Fields: label left, value right, 16px text on the phone or iOS zooms.
- Live refreshes update text only and never a field the operator may be typing in.

## 7. Don'ts

- No side stripes over 1px, gradients, glow, glass, or nested cards.
- No modal except the browser's own confirm before liquid leaves a bottle or a level is reset.
- No looping animation; transitions at 200ms or less, off with `prefers-reduced-motion`.
- No color without a word, no contrast below WCAG AA in either theme.
- No FSM code names in the page: Italian words on screen, the internal name in the `title`.
