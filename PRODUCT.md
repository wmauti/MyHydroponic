# Product

## Register

product

## Users

A single hobbyist-grower (the project owner) running **intensive tuning sessions** at a laptop. They sit with the dashboard open for tens of minutes at a time — watching pH/EC trends, adjusting PID parameters, dosing manually, correlating events to FSM state changes. The UI is not glanced at every few hours; it is *operated*. The user expects the same trust and density a control-room operator expects from Grafana: numbers line up, anomalies are obvious, status is unambiguous, and nothing decorative distracts during a long session.

On the iPhone (home-screen web app) the same owner does the opposite: a one-handed check and a command, seconds not minutes. Tuning stays on the laptop.

Browser is the only client. The device itself is in another room (Arduino UNO Q running headless), so the UI is the user's entire surface for understanding what the controller is doing. Network is local LAN; outages mean physical access.

## Product Purpose

MYHydroponic is a self-hosted controller for a closed-loop hydroponic system. The Python FSM on the MPU drives 5 actuators (4 pumps + valve) based on 4 sensor streams (temp, pH, EC, float), and the dashboard is how the operator (a) understands the controller's current decisions, (b) overrides them when the model is wrong, and (c) tunes the system over time (PID, schedules, dosing thresholds, liquid reservoirs).

Success looks like: the operator opens the UI, knows within 2 seconds whether the system is healthy, and within 10 seconds can find the data they need to make a tuning decision. No misreads, no surprises, no "what did that color mean again."

## Brand Personality

Confident, calm, instrument-like. Three words: **precise, unhurried, honest.**

Voice in copy: terse, technical, Italian where user-facing, English-leaning for engineering terms (`IRRIGATE`, `pH Down`, `DOSING`). Numbers always carry their unit. Status changes are stated, not celebrated. The UI does not congratulate the user, animate decorative success, or use playful copy.

Emotional goal: the operator should feel they are reading a measurement, not a marketing surface. Closer to a marine chartplotter or a Grafana board than to a smart-home consumer app.

## Anti-references

- **Smart-garden consumer apps** (Click & Grow, AeroGarden, Plantum) — soft leaves, curved gradients, cute icons, cottagecore IoT. Explicitly out of scope.
- **SaaS-cream hero metrics** — giant number + tiny label + gradient accent, the cliched "10x faster" dashboard hero block. Never the right pattern here.
- **Decorative animation** — idle pulses, looped breathing effects, animated gradient backgrounds. Motion must encode change of state, not personality.
- **Color-only status encoding** — relying on red/green alone for OK/alert. The operator will be staring at this for an hour at a time; shape, icon, or label must reinforce.

## Design Principles

1. **Glance-first, deep-second.** The primary view must answer "is anything wrong?" in 2 seconds. Tuning depth (PID, calibration, schedules) lives one click away, never on the main surface.
2. **Instrument honesty.** Every displayed number carries its unit, its freshness, and — where it matters — its provenance (theoretical / measured / empirical). No gradient text on numbers. No decoration on data.
3. **Quiet motion.** Motion exists only to communicate a change of state (a pump started, a value crossed a threshold). No ambient animation, no idle pulses on healthy components, and `prefers-reduced-motion` is fully honored.
4. **Status by shape and color, never color alone.** Every state badge must carry a label or shape distinction in addition to its hue, so the UI degrades gracefully for colorblind operators and for those staring at it long enough to lose color sensitivity.
5. **Tabular numerics.** All changing numbers use a monospaced font with `font-variant-numeric: tabular-nums`. Numbers in the same column must line up across rows; this is what makes anomalies visible in a glance.

## Accessibility & Inclusion

- **WCAG AA** contrast across both themes (dark default, light variant).
- **`prefers-reduced-motion`** must disable: the `.kpi-alert-flash` keyframes, the `.pump-pulse` animation, the `#live-circle` flash, and the dose-button pulse. State-change transitions ≤200ms may remain.
- Tabular layout (the `data-table`, the dosaggi tables) must remain readable when zoomed to 200%.
- State semantics must not rely on color alone: badges already carry text labels — keep that invariant for any future status element.
