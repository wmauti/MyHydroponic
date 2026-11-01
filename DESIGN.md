---
name: MyHydroponic
description: Instrument panel for a closed-loop hydroponic controller.
colors:
  instrument-teal: "#00b8bb"
  instrument-teal-light: "#008184"
  night-water: "#0f1923"
  chart-panel: "#172331"
  input-well: "#1D2937"
  raised-panel: "#212D3C"
  panel-line: "#243246"
  readout-white: "#e0e6ed"
  bezel-grey: "#97a5b3"
  daylight-deck: "#DAE3E3"
  daylight-panel: "#ECF1F1"
  daylight-header: "#F4F7F7"
  daylight-input: "#F8FAFA"
  daylight-line: "#C9D2D2"
  ink: "#2C353A"
  ink-secondary: "#5f6b72"
  state-ok: "#4cbb83"
  state-ok-light: "#2c8056"
  state-active: "#41b1cd"
  state-active-light: "#007a9e"
  state-warn: "#e0a233"
  state-warn-light: "#b8741a"
  state-danger: "#e7553d"
  state-danger-light: "#b03a2e"
  stop-red: "#e74c3c"
  irrigate-blue: "#3498db"
  on-color: "#F4F8F8"
typography:
  display:
    fontFamily: "Roboto Mono, monospace"
    fontSize: "30px"
    fontWeight: 700
    lineHeight: 1.05
    letterSpacing: "0.5px"
  headline:
    fontFamily: "Roboto Mono, monospace"
    fontSize: "24px"
    fontWeight: 700
  title:
    fontFamily: "Roboto Mono, monospace"
    fontSize: "13px"
    fontWeight: 600
    letterSpacing: "1px"
  body:
    fontFamily: "Open Sans, sans-serif"
    fontSize: "13px"
    fontWeight: 400
  label:
    fontFamily: "Roboto Mono, monospace"
    fontSize: "11px"
    fontWeight: 600
    letterSpacing: "0.8px"
rounded:
  sm: "4px"
  md: "6px"
  lg: "8px"
  xl: "10px"
  section: "12px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
components:
  button-irrigate:
    backgroundColor: "{colors.irrigate-blue}"
    textColor: "{colors.on-color}"
    rounded: "{rounded.md}"
    padding: "8px 16px"
    height: "40px"
  button-stop:
    backgroundColor: "{colors.stop-red}"
    textColor: "{colors.on-color}"
    rounded: "{rounded.md}"
    padding: "8px 16px"
    height: "40px"
  button-secondary:
    backgroundColor: "transparent"
    textColor: "{colors.readout-white}"
    rounded: "{rounded.md}"
    padding: "8px 16px"
    height: "40px"
  button-save:
    backgroundColor: "{colors.instrument-teal}"
    textColor: "{colors.on-color}"
    rounded: "{rounded.md}"
  input-field:
    backgroundColor: "{colors.input-well}"
    textColor: "{colors.readout-white}"
    rounded: "{rounded.md}"
    padding: "6px 10px"
  state-badge:
    typography: "{typography.display}"
    rounded: "{rounded.lg}"
    padding: "6px 18px"
  readout-tile:
    backgroundColor: "{colors.chart-panel}"
    textColor: "{colors.readout-white}"
    rounded: "{rounded.xl}"
    padding: "14px 16px"
  tab-active:
    backgroundColor: "{colors.raised-panel}"
    textColor: "{colors.instrument-teal}"
    rounded: "{rounded.lg}"
---

# Design System: MyHydroponic

## 1. Overview

**Creative North Star: "The Chartplotter"**

The UI is the instrument at the helm of a boat: it sits in a dim cabin, stays calm for hours, and is trusted without a second look. PRODUCT.md puts it plainly: "closer to a marine chartplotter or a Grafana board than to a smart-home consumer app". Every surface exists to report a measurement or accept a command. Nothing celebrates, nothing idles for effect.

Two postures share one system. On the laptop the operator sits down for a long tuning session, so density wins: panels side by side, tables, PID parameters, six tabs of charts. On the iPhone the same operator wants a one-handed check and a command, so the screen collapses to the essentials: the state and STOP ALL fixed at the top, navigation fixed at the bottom, values in a single panel. Same tokens, same words, different density. The break is at 600px wide, or 480px tall in landscape.

The system rejects smart-garden consumer apps (Click & Grow, AeroGarden, Plantum: soft leaves, curved gradients, cute icons, cottagecore IoT), SaaS-cream hero metrics, and decorative animation.

**Key Characteristics:**
- Dark by default, for a screen read in a dim room; the light theme is a full peer, not an afterthought.
- Monospaced tabular numerals for everything that changes.
- One accent; every other color is a status with a meaning.
- Flat tonal layers, separated by hairlines rather than shadows.
- Motion only on a change of state.

## 2. Colors

A restrained marine palette: blue-tinted neutrals, one teal accent, four status colors.

### Primary
- **Instrument Teal** (dark `instrument-teal`, light `instrument-teal-light`): current selection, primary save action, keyboard focus, section titles in System. Never a decoration.

### Secondary
The status vocabulary. These four colors are the only ones that may mean something about the plant, each with a brighter dark-theme variant and a deeper light-theme variant. Every one ships with its soft tint at 10 to 16% opacity for badge backgrounds.
- **State OK** (`state-ok`): IDLE, sensors in range, confirmed saves.
- **State Active** (`state-active`): a cycle is running (IRRIGATING, RECIRCULATING, REFILLING, DOSING, MIXING).
- **State Warn** (`state-warn`): DRAINING and conditions that need attention soon.
- **State Danger** (`state-danger`): ERROR and out-of-range values.

### Tertiary
Fixed action colors, identical in both themes.
- **Stop Red** (`stop-red`): STOP ALL only, plus the out-of-range readout.
- **Irrigate Blue** (`irrigate-blue`): the single filled start action.

### Neutral
- **Night Water** (`night-water`): page background, dark theme.
- **Chart Panel** (`chart-panel`): panels, cards, header and bottom bars.
- **Input Well** (`input-well`) and **Raised Panel** (`raised-panel`): fields and the active tab, one step up from the panel.
- **Panel Line** (`panel-line`): every border and divider.
- **Readout White** (`readout-white`) and **Bezel Grey** (`bezel-grey`): primary and secondary text.
- **Daylight Deck**, **Daylight Panel**, **Daylight Header**, **Daylight Input**, **Daylight Line**, **Ink** and **Ink Secondary**: the same roles in the light theme.

### Named Rules
**The Earned Red Rule.** Red is reserved for what is wrong now and for STOP ALL. If every value on screen is red, none of them is an alarm: on the phone the alarm is the value in red plus ⚠, never a red frame around the tile.

**The One Voice Rule.** Teal marks selection and the primary action. It never colors an inactive element or decorates a surface.

**The Label Rule.** Color never travels alone: every status carries a word, an icon or a shape, so the UI survives colorblindness and long sessions.

## 3. Typography

**Body Font:** Open Sans (with sans-serif)
**Label/Mono Font:** Roboto Mono (with monospace)

**Character:** Roboto Mono does the measuring, Open Sans does the explaining. Both are self-hosted, because the UI must load offline over LAN or Tailscale.

### Hierarchy
- **Display** (700, 30px, line-height 1.05): the FSM state badge, the two-second answer. 16px on the phone, where it lives in the fixed top bar.
- **Headline** (700, 24px, Roboto Mono): live readouts. 26px on the phone for the same glance from further away.
- **Title** (600, 13px, 1px tracking, uppercase, Roboto Mono): panel and section titles.
- **Body** (400, 12 to 13px, Open Sans): descriptions, table text, hints. Buttons use 700 at 12px, tabs 500 at 12px.
- **Label** (600, 11px, 0.8px tracking, uppercase, Roboto Mono): readout labels and pump indicators.

### Named Rules
**The Tabular Rule.** Every changing number is Roboto Mono with `font-variant-numeric: tabular-nums`. Numbers in a column line up, and that alignment is how anomalies are spotted.

**The Unit Rule.** A number never appears without its unit and, where it can go stale, its age.

**The 16px Field Rule.** On the phone every input is at least 16px. Below that iOS zooms the page at each tap.

## 4. Elevation

Flat. Depth comes from tonal steps (Night Water, Chart Panel, Raised Panel) and 1px Panel Line hairlines. Shadows are limited to a barely visible card lift (`0 1px 2px` at 20 to 30% black in the dark theme, 5 to 6% in the light theme) and to toasts, the one element that truly floats.

### Shadow Vocabulary
- **Panel lift** (`box-shadow: 0 1px 2px rgba(0, 0, 0, 0.3)`): resting cards, dark theme.
- **Hairline ring** (`box-shadow: inset 0 0 0 1px var(--border-card)`): outline buttons, drawn inside the box.
- **Toast** (`box-shadow: 0 4px 16px rgba(0,0,0,0.4)`): transient messages only.

### Named Rules
**The No-Glow Rule.** Nothing glows. A healthy component has no halo, no pulse and no gradient. If a surface looks lit from inside, it is wrong.

## 5. Components

### Buttons
Square-shouldered and plain, like hardware keys.
- **Shape:** gently curved (6px), 40px high on desktop, 44px minimum on touch.
- **Primary:** IRRIGATE is the only filled start action, in Irrigate Blue.
- **Secondary:** MIX and REFILL are outlined with an inset hairline; hover tints them teal.
- **Emergency:** STOP ALL is filled Stop Red and isolated from the others: behind a divider on desktop, fixed in the top bar on the phone, reachable from every view.
- **Focus:** 2px teal outline, 2px offset.
- **Disabled:** dimmed, and busy buttons say so.

### Chips
- **Pump indicators:** 8px radius, mono 11px, LED dot plus the word ON or OFF. On the phone only running pumps appear, next to the next irrigation time.

### Cards / Containers
- **Corner Style:** 10px for readouts, 12px for sections.
- **Background:** Chart Panel on Night Water.
- **Shadow Strategy:** panel lift at most.
- **Border:** 1px Panel Line.
- **Internal Padding:** 14px 16px; 10px 12px on the phone.
- **Phone:** readouts are not cards. They share one panel divided by 1px hairlines, pH and EC first.

### Inputs / Fields
- **Style:** Input Well fill, 1px Panel Line, 6px radius, right-aligned Roboto Mono.
- **Focus:** the border turns teal.
- **Live data:** config inputs fill only on tab entry. Background refreshes update status text and never touch a value the operator may be typing.

### Navigation
- **Desktop:** a single rounded bar of tabs below the readouts, time ranges and views separated by a divider. Active tab: Raised Panel fill, teal text, weight 700.
- **Phone:** fixed bottom bar with four text items (Live, Grafici, Dosing, System). Active item: teal text and a 2px line along the top edge. Time ranges appear in a row above the bar only inside Grafici.

### State Badge
The signature element. State name in mono with a leading glyph (⏸ ▶ ↻ ↑ ● ≈ ⚠ ✖), status color on its soft tint, a countdown beside it, and a thin progress line for timed states.

## 6. Do's and Don'ts

### Do:
- **Do** answer "is anything wrong?" within 2 seconds of opening any view.
- **Do** carry every status with a word or shape as well as a color.
- **Do** keep the state and STOP ALL on screen in every phone view.
- **Do** keep touch targets at 44px minimum and inputs at 16px on the phone.
- **Do** honor `prefers-reduced-motion`, and keep state transitions at 200ms or less.
- **Do** define colors as tokens on `:root` and `[data-theme="dark"]`, and check WCAG AA in both themes.

### Don't:
- **Don't** drift toward smart-garden consumer apps: "soft leaves, curved gradients, cute icons, cottagecore IoT".
- **Don't** use SaaS-cream hero metrics: "giant number + tiny label + gradient accent".
- **Don't** add decorative animation: "idle pulses, looped breathing effects, animated gradient backgrounds".
- **Don't** rely on red and green alone for OK and alert.
- **Don't** use gradient text, glassmorphism, or colored side stripes wider than 1px. Existing `.settings-section` stripes on desktop are debt, not a pattern.
- **Don't** frame a tile in red for an out-of-range value on the phone.
- **Don't** repeat the desktop header above every phone view: that block once pushed the content to 657px of an 812px screen.
- **Don't** mix time ranges and views in one phone navigation row.
