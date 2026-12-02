---
version: 1
slug: "app-py"
primary_target: "app.py"
related_targets: ["views/triage.py","views/signals.py","views/model.py","views/methods.py"]
---

# Surface: BioVigil AI app (Triage report + reference pages)

Mode: Operate. Audience: clinical pharmacists / physicians doing PV triage at a desk; hackathon jury reading cold. Task: enter or load an adverse-event report, read the review tier with its reference population, see why, work the label checklist, export the triage report. Reference pages (Safety signals, Model evidence, Data & methods) support it from the sidebar.

Constraints: stays on Streamlit (>= 1.67); English; offline after setup; four synthetic cases stay labelled synthetic; no claim beyond the 2025 test evidence. Nothing may move when a field, a tick, a tab, a menu or the page changes.

## Direction contract

THESIS: A calm working tool: the form on the left, the answer on the right, and the tier the only loud thing on the screen. Refuses the dashboard of boxed sections, coloured header band, instruction strip and stacked run-in heads.

OWN-WORLD: White content on a cool grey sidebar (#F7F8FA); ink #14171C; one hairline (#E3E6EB) only where two regions meet; cobalt #1E3A8A for action, selection and focus; teal / amber / red for Low / Moderate / High and nothing else. Geist, three weights (400/500/600), six sizes (12/13/14/16/20/28). 32px controls, 6px radius, a 3:1 control border. One icon set: Lucide outlines at 1.75 stroke.

STORY: The visitor sees a worked case at once, reads the tier and the sentence that names its 2025 comparison, ticks the checklist, exports; or starts a new report and watches the result appear when the four required facts are in. Reference pages prove the numbers.

FIRST VIEWPORT: Sidebar (264px, collapses to a 53px icon rail): brand, New report, four pages, four teaching cases, How it works. Top bar (48px): sidebar toggle, page name, progress (Details, Tier, Checklist n/m), Export. Form pane (360px, own scroll): every model input, required facts starred. Report pane: drug name with status tag and one-line summary; tier panel tinted by tier with the tier at 28px, one sentence of evidence, the tier scale with the travelling marker, the three largest factors; then tabs Checklist / Why this score / 2025 evidence. Signature move: the tier scale, where the marker travels from the previous estimate to the new one on every edit. Primary action: Export, top right.

FORM: Collapsible-sidebar product shell (the category standard, taken by request); seed: none (pinned). Pinned by the user: "make the UI cleaner and more intuitive", "left sidebar that could be hidden (this type of side bar like in t3 code ...), let the small sidebar with compact icons be visible always", "make the upper bar with the steps more compact", "less space dividers lines, less differences between fonts, its sizes weights, no eyebrows texts", "monochromatic icons", "OTHER UI ELEMENTS CANNOT MOVE", "make the UI elements more modern, use latest conventions".

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
