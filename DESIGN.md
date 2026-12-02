---
name: BioVigil AI
description: Adverse-event report triage for autoimmune biologics; a calm working tool where the review tier is the only loud thing on screen.
colors:
  accent: "#1E3A8A"
  accent-tint: "#EEF2FB"
  ink: "#14171C"
  ink-secondary: "#4A525E"
  ink-tertiary: "#646C78"
  surface: "#FFFFFF"
  surface-subtle: "#F7F8FA"
  surface-muted: "#F0F2F5"
  surface-active: "#E6E9EF"
  hairline: "#E3E6EB"
  control-border: "#8B929D"
  tier-low: "#0E6B62"
  tier-low-tint: "#E7F4F1"
  tier-low-mid: "#A6D6CE"
  tier-moderate: "#8F4C00"
  tier-moderate-tint: "#FCF1DD"
  tier-moderate-mid: "#EDCB93"
  tier-high: "#B42318"
  tier-high-tint: "#FCEBE9"
  tier-high-mid: "#EDADA6"
typography:
  display:
    fontFamily: "Geist, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: "-0.02em"
  headline:
    fontFamily: "Geist, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Geist, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "1rem"
    fontWeight: 600
    lineHeight: 1.35
  body:
    fontFamily: "Geist, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Geist, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 500
    lineHeight: 1.35
  meta:
    fontFamily: "Geist, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.5
rounded:
  control: "6px"
  panel: "10px"
  pill: "11px"
spacing:
  field-gap: "11px"
  pane-x: "20px"
  report-x: "32px"
  panel: "20px 24px"
components:
  button:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "32px"
  button-hover:
    backgroundColor: "{colors.surface-muted}"
  input:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "0 10px"
    height: "32px"
  segment-selected:
    backgroundColor: "{colors.accent-tint}"
    textColor: "{colors.accent}"
    typography: "{typography.label}"
    height: "32px"
  nav-row:
    textColor: "{colors.ink-secondary}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    height: "32px"
  nav-row-active:
    backgroundColor: "{colors.surface-active}"
    textColor: "{colors.ink}"
  tag:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink-secondary}"
    typography: "{typography.meta}"
    rounded: "{rounded.pill}"
    padding: "0 8px"
    height: "22px"
  result-panel-high:
    backgroundColor: "{colors.tier-high-tint}"
    textColor: "{colors.ink}"
    rounded: "{rounded.panel}"
    padding: "20px 24px 18px"
---

# Design System: BioVigil AI

## Overview

**Creative North Star: "The Quiet Desk"**

A pharmacist's working surface: the report on the left, the answer on the right, nothing else asking for attention. The interface is neutral so that one thing can be loud, the review tier. Everything a reviewer does not need at this moment sits one step away in a sidebar that folds to a rail of icons.

The system is built on Streamlit, so it is a small vocabulary restated over stock widgets rather than a component library: one family, three weights, six sizes; 32px controls with a 6px radius; a hairline only where two regions meet; one outline icon set. The shell (sidebar and top bar) is drawn once by the entry point and never moves; pages change underneath it.

**Key Characteristics:**
- Flat panes, no cards: a pane is a region of the page, separated from its neighbour by one hairline.
- One tinted surface per screen, and its tint is the tier's colour.
- Text carries hierarchy by size and weight inside one family; no uppercase labels, no eyebrows.
- Nothing moves on rerun: validation, status and progress have fixed slots.
- Every number sits in a sentence or a row that names its reference population.

## Colors

Cool neutrals with a cobalt accent taken from the logo; teal, amber and red exist only as the Low, Moderate and High tiers.

### Primary
- **Cobalt** (`accent`): the logo's blue. Used for the selected segment, checked boxes, switches, the active tab underline, focus rings, links and the current step. Never a background for a region.
- **Cobalt Tint** (`accent-tint`): fill of the selected segment and of completed steps.

### Tertiary
- **Tier Low / Moderate / High** (`tier-low`, `tier-moderate`, `tier-high`): the tier word, the active segment of the tier scale, the tier named in the top bar and on a teaching case. Each has a tint (`*-tint`) for the result panel and a mid tone (`*-mid`) for the inactive segments of the scale. Red also marks an invalid field and the boxed-warning icon; teal and red colour the factor bars (lowers, raises).

### Neutral
- **Ink** (`ink`): body text and headings. **Ink Secondary** (`ink-secondary`): labels and sidebar rows. **Ink Tertiary** (`ink-tertiary`): hints, sources, placeholders; the lightest text allowed, 5.3:1 on white.
- **Surface** (`surface`): the page. **Surface Subtle** (`surface-subtle`): the sidebar and quiet callouts. **Surface Muted / Active** (`surface-muted`, `surface-active`): hover and the active row.
- **Hairline** (`hairline`): dividers between regions and the one rule under a table header; table rows are separated by space alone. **Control Border** (`control-border`): the outline of every input, checkbox and outlined button, 3.1:1 on white.

### Named Rules
**The One Tint Rule.** A screen has at most one tinted surface, and its colour is a tier. Any other emphasis is weight or position.

**The Tier-Only Rule.** Teal, amber and red never decorate. If something is one of those colours it is a tier, a direction of effect, or an error, and a word says so beside it.

## Typography

**Display Font:** Geist (with ui-sans-serif, system-ui)
**Body Font:** Geist
**Label/Mono Font:** Geist; ui-monospace only for code identifiers in Data & methods

**Character:** One workhorse sans doing everything, self-hosted so the app runs offline. Numerals are tabular wherever figures change or align.

### Hierarchy
- **Display** (600, 1.75rem, 1.15): the tier word in the result panel. Nothing else.
- **Headline** (600, 1.25rem, 1.3): the drug name of the report; a reference page's title.
- **Title** (600, 1rem, 1.35): section headings inside a page; the action beside the tier.
- **Body** (400, 0.875rem, 1.55): reading text, inputs, checklist items, tables. Prose is capped at 72 to 84ch.
- **Label** (500, 0.8125rem, 1.35): field labels, buttons, sidebar rows, the progress steps.
- **Meta** (400, 0.75rem, 1.5): hints, sources, counts, table headers, the tag.

### Named Rules
**The Three Weights Rule.** 400 to read, 500 to label, 600 to head. Nothing bolder, nothing lighter, no uppercase, no letter-spaced captions.

## Layout

A product shell of three fixed-width regions and one fluid one: sidebar (264px, or a 53px rail), form pane (360px, own scroll, pinned under the top bar), report pane (fluid, content capped at 820px and centred). The top bar is 48px and sticky. Reference pages use the report region alone, capped at 1180px. Page padding is 32px, pane padding 20px, 11px between fields.

Below 1200px the sidebar starts as the rail; between 768 and 1099px an opened sidebar overlays the page (the rail keeps its place), so the report never loses width. The form pane follows the width the panes actually get: 360px, 312px below a 960px pane, and stacked above the report below 780px (tablet and phone alike), where the intended-use note moves from the end of the form to the end of the report; below 768px the panes stack (form, then report), the sidebar becomes Streamlit's overlay drawer, the progress steps hide, and a fixed bar at the bottom names the tier and jumps to the result. From 768px up the steps keep all three words; the tier step and the checklist count have fixed widths, so a new tier or a two-digit count never shifts them.

Secondary detail goes into tabs and popovers, never into disclosures that push content down. Status has fixed places: validation in the one-line hint under its field, replace-and-undo in a small notice that takes the page name's slot at the left of the top bar (it covers nothing and never moves the steps or Export; where the bar has no room, at 768-899px with the sidebar open, the sidebar's Restore entry carries it), tier changes in a toast at the bottom right. The top-bar checklist count covers every check, routine ones included.

## Elevation & Depth

Flat. Regions are told apart by a hairline and by the sidebar's slightly cooler ground. Shadows exist only on things that float above the page.

### Shadow Vocabulary
- **Popover** (`box-shadow: 0 8px 24px rgba(20,23,28,.10), 0 1px 2px rgba(20,23,28,.06)`): popovers and select lists.
- **Toast** (`box-shadow: 0 8px 24px rgba(20,23,28,.12), 0 1px 2px rgba(20,23,28,.06)`): toasts.

### Named Rules
**The Flat-At-Rest Rule.** Nothing resting on the page has a shadow or a border of its own. A box appears only when it carries a quotation (the boxed warning) or a tier (the result panel).

## Shapes

Soft and consistent: controls 6px, panels and popovers 10px, tags fully rounded at 22px tall. Borders are one pixel. Icons are outlines on a 24px grid at 1.75 stroke with round caps, drawn at 16px (18px for the sidebar toggle), always in the colour of the text beside them.

## Components

### Buttons
- **Shape:** 32px tall, 6px radius, label at 13px/500, optional 16px leading icon.
- **Outlined (default):** white fill, control border; hover fills `surface-muted`; press scales to 0.97 over 140ms.
- **Quiet (sidebar rows, Undo):** no border; hover fills `surface-active`.
- **Disabled:** `surface-subtle` fill, hairline border, tertiary text, with a tooltip that says what is missing.

### Inputs / Fields
- **Style:** 32px tall, white, control border, 6px radius; label above at 13px/500; a required field carries a red asterisk after its label.
- **Focus:** the border turns cobalt with a 1px cobalt ring.
- **Error:** the border turns red and the one-line hint under the field states the problem; the hint is always present so nothing below moves.
- **Segmented control:** joined 32px segments; the selected one is cobalt-tinted with cobalt text and border.

### Navigation
- **Sidebar:** rows 32px tall with a 32px icon cell and a 13px/500 label; active row fills `surface-active`. Teaching cases are two-line rows (title, then tier and one line of description). Collapsed, the rail keeps the icons and each label becomes a tooltip to the right.
- **Top bar:** sidebar toggle, page name, then on the triage report the three progress steps and Export, right-aligned. Export is the one filled cobalt button in the app; it opens a 288px menu of borderless rows. Popovers cap at 400px (the full label text at 560px) and share the white surface.
- **Tabs:** text tabs, 14px/500, a 2px cobalt underline on the selected one.

### Tag
22px pill, `surface-muted`, 12px/500. States a fact about the thing beside it (Synthetic case, Edited synthetic case, New report; a missing field). Never clickable.

### Result panel (signature)
A 10px-radius surface tinted by the tier. The tier at Display size in the tier colour with the queue action beside it; one sentence with the estimate and its 2025 comparison; the tier scale (8px track in three segments, the active one saturated) with a black marker and its value in a chip above; a legend; then the three largest factors with up or down arrows. When an edit changes the estimate the marker travels from the old value to the new one in 320ms, ease-out, on every edit (two identical keyframes alternate, so the browser replays it); reduced motion places it directly. The evidence sentence keeps the height of its longest variant, so no case moves the scale or the tabs.

## Do's and Don'ts

### Do:
- **Do** put a new piece of status in an existing fixed slot (field hint, top bar, toast) before inventing a banner.
- **Do** give every figure its reference group in the same sentence or row.
- **Do** use tabs or a popover for secondary detail.
- **Do** give any text that changes with a selection the height of its longest variant (`ui.stable`), and give charts and tables that change with a selection the size of their largest variant.
- **Do** keep reference charts on the cobalt-and-ink ramp, with shape as well as colour for categories; tier colours appear only where a tier is meant.
- **Do** keep inner scrollbars hidden until the pointer is over their pane.
- **Do** key a user's work to a stable identity (checklist ticks to the rule, not the wording); when the wording changes after a tick, keep the tick and say so.
- **Do** put a glossary behind a click-open popover (Definitions), never in a hover tooltip.
- **Do** validate numbers in the app, not the browser: an entry out of range or not whole (counts) blocks the result and Export with an explanation; nothing is silently rounded, truncated or replaced by a minimum.
- **Do** reveal the first load in one frame: the app stays transparent until the page's controls and every chart on screen have drawn (3s fallback).
- **Do** let an open popover take the first Escape inside a modal drawer; the next Escape closes the drawer.
- **Do** keep notes that explain a list above the list when the list can grow, so an added row never moves them.
- **Don't** fold two reaction types into one label that names only one of them: the table says Lack of efficacy or Product or process, the legend names both.
- **Do** keep every replaced edited report in the Undo history (up to five), including the one on screen when stepping back. Dismissing the notice only hides it: the sidebar footer keeps a Restore entry while the history has a report.
- **Do** list the checks a report's own details add (co-medication, age, history, missing fields) in a final group, after the checks that hold for every report of the biologic, so an edit never moves the checks above.
- **Do** untick and flag ("Ticked before it changed: review again") a check whose wording changed after its tick; the count and the export treat it as not done.
- **Do** print the estimate and the cutoffs with the precision that keeps them apart (up to four decimals; a value just below a cutoff rounds down), so the number never contradicts the tier.
- **Do** keep a field's help outside its label when the label toggles the field (switches, checkboxes).
- **Do** keep a slot for each check a report's details added: if an edit makes it no longer apply, it stays greyed ("No longer applies after your edit") and new ones join at the end.
- **Do** draw factor bars in cobalt (raises) and light cobalt (lowers): direction is the side, the word and the arrow, never a tier colour.
- **Do** dim the page beside an overlay drawer (900-1199px) and close the drawer on a tap there, on a case, a new report or a page.
- **Do** print the cutoffs with the estimate's precision everywhere they appear (scale, evidence copy, export).
- **Do** name a rejected entry's accepted range beside its label (same line), mark it aria-invalid and point it at the explanation; explain it even before the required facts are in.
- **Do** treat an overlaying sidebar (phones; 900-1199px on the triage report) as a modal drawer: page inert, focus moved in and trapped, Escape or a tap beside it closes it and returns focus to the menu button.
- **Do** say what a figure estimates wherever it appears alone (the phone's View result bar names the outcome), and give every table one typography: 14px regular figures, one row rhythm.
- **Do** hold the report tabs at the tallest height seen when switching, so the scroll position is never clamped; keep a closed phone drawer inert.
- **Do** make chart legends static keys (no pointer-only series toggles), and use a dropdown when a segmented choice would truncate on a phone; re-activating the selected segment keeps it.
- **Do** reserve every widget's and chart's settled height, and keep the page hidden until no placeholder is pending, so the first visible frame is the final layout.
- **Do** keep one geometry per layout band: between 768 and 899px the bar, the stacked panes and the narrow-pane rules are identical with the sidebar open or closed; between 900 and 1199px the opened sidebar overlays the triage form only.
- **Do** take icons from `src/biovigil/app/icons.py` and mask them over Streamlit's icon slots through `KEY_ICONS` in `theme.py`.
- **Do** keep control borders at `control-border` and dividers at `hairline`; they are different jobs.

### Don't:
- **Don't** wrap a region in a bordered or shadowed card.
- **Don't** add an eyebrow, an uppercase label, small caps or a second typeface.
- **Don't** use a tier colour for anything that is not a tier, a direction of effect or an error.
- **Don't** use an expander that pushes content, or any element whose presence shifts the form or the result.
- **Don't** fill a placeholder late in the script; compute first, then draw each region once.
