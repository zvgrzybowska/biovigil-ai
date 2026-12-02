"""Stylesheet for the BioVigil AI app.

One family (Geist), three weights, six sizes. Neutral surfaces with hairlines only where two regions meet;
cobalt for action, selection and focus; the Low / Moderate / High colours for tier state and nothing else.
The shell is a sidebar that collapses to a rail of icons, a 48px top bar, and flat panes without cards.
Motion is reserved for state: pressable controls answer the press and the estimate marker travels from the
previous estimate to the new one.

Streamlit draws its own widgets, so most rules below restate one small vocabulary on top of them: 32px
controls, 6px radius, a 3:1 control border, and one icon set (``icons.py``) masked over Streamlit's icon slots.
"""

from __future__ import annotations

from biovigil.app.icons import mask
from biovigil.app.presets import VIGNETTES

#: Streamlit widget key -> icon. Each rule swaps the widget's built-in glyph for the app's own icon set.
KEY_ICONS: dict[str, str] = {
    "new_report": "plus",
    "nav_triage": "clipboard-list",
    "nav_triage_on": "clipboard-list",
    "nav_signals": "activity",
    "nav_signals_on": "activity",
    "nav_model": "chart",
    "nav_model_on": "chart",
    "nav_methods": "book-open",
    "nav_methods_on": "book-open",
    "about": "circle-help",
    "export": "download",
    "dl_md": "file-text",
    "dl_html": "printer",
    "undo": "undo",
    "undo_side": "undo",
    "undo_dismiss": "x",
    "morelink": "arrow-right",
    "sig_filters": "filter",
    "sig_label": "file-text",
    "shift_table": "table",
}

_SLOT = '[data-testid="stIconMaterial"]'
_icon_rules = "\n".join(
    f".st-key-{key} {_SLOT} {{ -webkit-mask-image: {mask(name)}; mask-image: {mask(name)}; }}"
    for key, name in KEY_ICONS.items()
)
_icon_keys = ", ".join(f".st-key-{key} {_SLOT}" for key in KEY_ICONS)

#: Each teaching case carries its one-line description under the title.
_case_rules = "\n".join(
    f'.st-key-vig_{v.key} button p::after {{ content: "{v.short}"; }}' for v in VIGNETTES
)

_CSS = """
:root {
  --bv-bg: #FFFFFF; --bv-bg-subtle: #F7F8FA; --bv-bg-muted: #F0F2F5; --bv-bg-active: #E6E9EF;
  --bv-line: #E3E6EB; --bv-control: #8B929D;
  --bv-fg: #14171C; --bv-fg-2: #4A525E; --bv-fg-3: #646C78;
  --bv-accent: #1E3A8A; --bv-accent-bg: #EEF2FB;
  --bv-low: #0E6B62; --bv-low-bg: #E7F4F1; --bv-low-mid: #A6D6CE;
  --bv-mod: #8F4C00; --bv-mod-bg: #FCF1DD; --bv-mod-mid: #EDCB93;
  --bv-high: #B42318; --bv-high-bg: #FCEBE9; --bv-high-mid: #EDADA6;
  --bv-error: #BE123C; /* validation and warnings: rose, its own hue, never a tier colour */
  --bv-rail: 53px; --bv-side: 264px; --bv-bar: 48px; --bv-form: 360px; --bv-r: 6px;
  --fs-12: .75rem; --fs-13: .8125rem; --fs-14: .875rem; --fs-16: 1rem; --fs-20: 1.25rem; --fs-28: 1.75rem;
  --ease-out: cubic-bezier(0.23, 1, 0.32, 1);
}

/* ---------- base and browser surfaces ---------- */
html { font-size: 16px; }
body, .stApp { color: var(--bv-fg); background: var(--bv-bg); caret-color: var(--bv-accent);
  -webkit-font-smoothing: antialiased; text-rendering: optimizeLegibility; }
::selection { background: #CBD6F2; color: var(--bv-fg); }
/* scrollbars: a thin, faint thumb on no track. Inner panes (form, sidebar, tables) show theirs only while the
   pointer is over them or they have focus, so a resting layout carries no extra bars beside its hairlines */
* { scrollbar-width: thin; scrollbar-color: rgba(20, 23, 28, .16) transparent; }
.st-key-intake, [data-testid="stSidebarContent"], .bv-scroll, .st-key-sig_label_body, .st-key-sig_labelcol {
  scrollbar-color: transparent transparent; transition: scrollbar-color 160ms ease; }
@media (hover: hover) and (pointer: fine) {
  .st-key-intake:is(:hover, :focus-within), [data-testid="stSidebarContent"]:hover,
  .bv-scroll:is(:hover, :focus-within), .st-key-sig_label_body:hover, .st-key-sig_labelcol:hover { scrollbar-color: rgba(20, 23, 28, .22) transparent; }
}
@media (hover: none) {
  .st-key-intake, [data-testid="stSidebarContent"], .bv-scroll, .st-key-sig_label_body { scrollbar-color: rgba(20, 23, 28, .16) transparent; }
}
@supports not (scrollbar-color: red blue) {
  ::-webkit-scrollbar { width: 6px; height: 6px; }
  ::-webkit-scrollbar-thumb { background: rgba(20, 23, 28, .16); border-radius: 6px; }
  ::-webkit-scrollbar-track { background: transparent; }
}
*:focus-visible { outline: 2px solid var(--bv-accent) !important; outline-offset: 2px; }
a { text-underline-offset: 3px; }
.bv-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.bv-ic { flex: 0 0 auto; }
.stMarkdown p, .stMarkdown li { text-wrap: pretty; }
.stMarkdown code { color: var(--bv-fg); background: var(--bv-bg-muted); border-radius: 4px; padding: 1px 5px; }
[data-testid="stDataFrame"] { font-variant-numeric: tabular-nums; }

/* ---------- Streamlit chrome: nothing fades, jumps or shows through while the page reruns ---------- */
[data-testid="stHeader"] { background: transparent !important; height: var(--bv-bar); pointer-events: none; z-index: 60; }
[data-testid="stToolbar"] { pointer-events: none; }
[data-testid="stDecoration"], [data-testid="stStatusWidget"], [data-testid="stHeaderActionElements"],
[data-testid="stAppDeployButton"], [data-testid="stMainMenu"], [data-testid="stToolbarActions"] { display: none !important; }
[data-stale="true"] { opacity: 1 !important; transition: none !important; }
[data-testid="stMain"] { scrollbar-gutter: stable; }
/* no rubber-band overscroll: the fixed sidebar toggle and the scrolling page never drift apart */
html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] { overscroll-behavior: none; }
/* Streamlit's own hints and loading slabs: the form keeps its settled geometry from the first paint */
[data-testid="InputInstructions"] { display: none !important; }
[data-testid="stSkeleton"] { display: none !important; }
[data-testid="stMain"]:has([data-testid="stSkeleton"]:not([hidden] *)),
[data-testid="stMain"]:not(:has(.bv-end)) { visibility: hidden; animation: bv-reveal 1ms linear 2.5s forwards; }
[data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .bv-end) { display: none; }
@keyframes bv-reveal { to { visibility: visible; } }
/* the first load reveals the whole app at once: the shell and the page stay transparent (opacity, which no child can
   override) until the script below sees the page's own controls and its first chart drawn; 3s is the fallback */
html:not([data-bv-ready]) .stApp { opacity: 0; animation: bv-show 1ms linear 3s forwards; }
@keyframes bv-show { to { opacity: 1; } }
/* every keyed widget and chart reserves its settled height, so the moment its code arrives nothing around it moves */
.st-key-in_biologic, .st-key-in_indication, .st-key-in_role, .st-key-in_route, .st-key-in_ntb, .st-key-in_age, .st-key-in_weight,
.st-key-in_sex, .st-key-in_nconc, .st-key-sig_drug, .st-key-sig_cohort, .st-key-sig_query, .st-key-sub_dim { min-height: 54px; }
[class*="st-key-in_cm_"], .st-key-other_bio_derived_view { min-height: 21px; }
.st-key-in_cm_systemic_corticosteroid, .st-key-in_cm_csdmard_immunosuppressant { min-height: 29px; }
.st-key-in_onc, .st-key-onc_derived_view { min-height: 22px; }
.st-key-landscape { min-height: 470px; } .st-key-shift { min-height: 476px; } .st-key-tiers, .st-key-abl { min-height: 340px; }
.st-key-cal, .st-key-roc, .st-key-pr, .st-key-dca { min-height: 400px; } .st-key-cmp_auroc, .st-key-cmp_auprc { min-height: 380px; }
.st-key-sub_auroc, .st-key-sub_rates { min-height: 456px; } .st-key-gshap { min-height: 480px; }
[data-testid="stMainBlockContainer"] { padding: 0 !important; max-width: none !important; }
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] { gap: 0 !important; }
[data-testid="stLayoutWrapper"]:has(> .st-key-boot) { display: none !important; }
[data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] style) { display: none; }
[data-testid="stMarkdownContainer"] { margin-bottom: 0 !important; }

/* ---------- sidebar: open, or a 52px rail of icons ---------- */
section[data-testid="stSidebar"] { background: var(--bv-bg-subtle); border-right: 1px solid var(--bv-line); box-shadow: none !important; }
[data-testid="stSidebarResizeHandle"], [data-testid="stLogoSpacer"],
section[data-testid="stSidebar"] div:has(> [data-testid="stSidebarResizeHandle"]) { display: none !important; }
[data-testid="stSidebarHeader"] { height: 0 !important; min-height: 0 !important; padding: 0 !important; margin: 0 !important; }
[data-testid="stSidebarContent"] { overflow-x: clip; padding: 0 !important; }
[data-testid="stSidebar"] [data-testid="stElementContainer"]:has(> [data-testid="stPageLink"]) { margin: 0 !important; }
[data-testid="stSidebarUserContent"] { padding: 10px !important; height: 100%; }
[data-testid="stSidebarUserContent"] > div { height: 100%; }
[data-testid="stSidebarUserContent"] > div > [data-testid="stVerticalBlock"] { min-height: 100%; gap: 0 !important; }
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] { gap: 0; }
@media (min-width: 768px) {
  section[data-testid="stSidebar"] { width: var(--bv-side) !important; min-width: var(--bv-side) !important;
    max-width: var(--bv-side) !important; transform: none !important; transition: none !important; }
  section[data-testid="stSidebar"][data-collapsed="true"] { width: var(--bv-rail) !important;
    min-width: var(--bv-rail) !important; max-width: var(--bv-rail) !important; }
  section[data-testid="stSidebar"] [data-testid="stSidebarContent"] { width: 100% !important; visibility: visible !important; }
}

/* the two native toggles share one spot: the left end of the top bar */
[data-testid="stSidebarCollapseButton"] { position: fixed; top: 10px; left: calc(var(--bv-side) + 12px); z-index: 70;
  display: block !important; visibility: visible !important; opacity: 1 !important; margin: 0 !important; }
[data-testid="stExpandSidebarButton"] { position: fixed !important; top: 10px; left: calc(var(--bv-rail) + 12px); z-index: 70;
  margin: 0 !important; pointer-events: auto; }
[data-testid="stSidebarCollapseButton"] button, [data-testid="stExpandSidebarButton"] { width: 28px; height: 28px;
  min-height: 0; padding: 0; margin: 0; border-radius: var(--bv-r); color: var(--bv-fg-2) !important; background: transparent; border: 0;
  display: inline-flex; align-items: center; justify-content: center; transition: background-color 120ms ease, color 120ms ease; }
[data-testid="stSidebarCollapseButton"] span:has(> __SLOT__), [data-testid="stExpandSidebarButton"] span:has(> __SLOT__) {
  width: 18px !important; height: 18px !important; flex: 0 0 18px !important; margin: 0 !important; display: block !important; }
[data-testid="stSidebarCollapseButton"] __SLOT__, [data-testid="stExpandSidebarButton"] __SLOT__ { font-size: 0 !important;
  width: 18px !important; height: 18px !important; margin: 0 !important; display: block; background-color: currentColor;
  -webkit-mask: center / 18px 18px no-repeat; mask: center / 18px 18px no-repeat; }
[data-testid="stSidebarCollapseButton"] __SLOT__ { -webkit-mask-image: __PANEL_CLOSE__; mask-image: __PANEL_CLOSE__; }
[data-testid="stExpandSidebarButton"] __SLOT__ { -webkit-mask-image: __PANEL__; mask-image: __PANEL__; }
@media (hover: hover) and (pointer: fine) {
  [data-testid="stSidebarCollapseButton"] button:hover, [data-testid="stExpandSidebarButton"]:hover {
    background: var(--bv-bg-muted); color: var(--bv-fg) !important; }
}

/* brand */
.bv-brand { display: flex; align-items: center; gap: 10px; height: 36px; padding: 0 2px; margin-bottom: 12px; }
.bv-brand img, .bv-brand svg { width: 28px; height: 28px; border-radius: 7px; flex: 0 0 28px; }
.bv-brand > span { min-width: 0; display: block; line-height: 1.25; }
.bv-brand b { display: block; font-size: var(--fs-14); font-weight: 600; color: var(--bv-fg); white-space: nowrap; }
.bv-brand span span { display: block; font-size: var(--fs-12); color: var(--bv-fg-3); white-space: nowrap; }

/* rows: one geometry for the new-report action, page links, cases and help */
.st-key-sb_nav, .st-key-sb_cases, .st-key-sb_foot { gap: 2px !important; }
[data-testid="stLayoutWrapper"]:has(> .st-key-sb_foot) { margin-top: auto; padding-top: 12px; }
[data-testid="stLayoutWrapper"]:has(> .st-key-sb_cases) { margin-top: 20px; }
[data-testid="stSidebar"] [data-testid="stTooltipIcon"], [data-testid="stSidebar"] [data-testid="stTooltipHoverTarget"],
[data-testid="stSidebar"] [data-testid="stTooltipHoverTarget"] > div,
[data-testid="stSidebar"] [data-testid="stPopover"], [data-testid="stSidebar"] [data-testid="stPopover"] > div { display: block; width: 100%; }
[data-testid="stSidebar"] .stButton button, [data-testid="stSidebar"] [data-testid="stPopoverButton"],
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] { display: flex; align-items: center; width: 100%; height: 32px;
  min-height: 0; padding: 0; margin: 0; border: 0; border-radius: var(--bv-r); background: transparent; color: var(--bv-fg-2);
  justify-content: flex-start; text-align: left; gap: 8px; transition: background-color 120ms ease, color 120ms ease; }
[data-testid="stSidebar"] .stButton button > div, [data-testid="stSidebar"] .stButton button > div > span,
[data-testid="stSidebar"] [data-testid="stPopoverButton"] > div, [data-testid="stSidebar"] [data-testid="stPopoverButton"] > div > div:first-child,
[data-testid="stSidebar"] [data-testid="stPopoverButton"] > div > div:first-child > span {
  display: flex; align-items: center; width: 100%; min-width: 0; justify-content: flex-start; gap: 8px; }
[data-testid="stSidebar"] span:has(> __SLOT__) { width: 32px; height: 32px; flex: 0 0 32px; display: grid; place-items: center; margin: 0; }
[data-testid="stSidebar"] .stButton button p, [data-testid="stSidebar"] [data-testid="stPopoverButton"] p,
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] p { font-size: var(--fs-13); font-weight: 500; color: inherit;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 1.35; }
[data-testid="stPopoverButton"] > div > div[aria-hidden="true"] { display: none !important; }
@media (hover: hover) and (pointer: fine) {
  [data-testid="stSidebar"] .stButton button:hover, [data-testid="stSidebar"] [data-testid="stPopoverButton"]:hover,
  [data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover { background: var(--bv-bg-muted); color: var(--bv-fg); }
}
[class*="st-key-nav_"][class*="_on"] a[data-testid="stPageLink-NavLink"],
[class*="st-key-case_"][class*="_on"] .stButton button { background: var(--bv-bg-active); color: var(--bv-fg); }

/* cases: title, one line of description, and the tier each case teaches */
.bv-sb-label { font-size: var(--fs-12); font-weight: 500; color: var(--bv-fg-3); padding: 0 10px 6px 10px; line-height: 1.3; white-space: nowrap; }
[class*="st-key-case_"] .stButton button { position: relative; height: 48px; padding: 0 10px; }
[class*="st-key-case_"] .stButton button [data-testid="stMarkdownContainer"] { flex: 1 1 auto; min-width: 0; }
[class*="st-key-case_"] .stButton button > div > span > span { flex: 1 1 auto; min-width: 0; display: block !important; }
[class*="st-key-case_"] .stButton button p { color: var(--bv-fg) !important; }
[class*="st-key-case_"] .stButton button p::after { display: block; font-size: var(--fs-12); font-weight: 400; color: var(--bv-fg-3);
  overflow: hidden; text-overflow: ellipsis; line-height: 1.35; }
[class*="st-key-case_"] .stButton button::after { position: absolute; left: 10px; bottom: 7px; font-size: var(--fs-12); font-weight: 500; line-height: 1.35; }
[class*="st-key-case_Low_"] .stButton button::after { content: "Low"; color: var(--bv-low); }
[class*="st-key-case_Low_"] .stButton button p::after { padding-left: 30px; }
[class*="st-key-case_Moderate_"] .stButton button::after { content: "Moderate"; color: var(--bv-mod); }
[class*="st-key-case_Moderate_"] .stButton button p::after { padding-left: 62px; }
[class*="st-key-case_High_"] .stButton button::after { content: "High"; color: var(--bv-high); }
[class*="st-key-case_High_"] .stButton button p::after { padding-left: 33px; }
__CASE_RULES__

/* collapsed: icons only; the labels stay in the accessibility tree */
@media (min-width: 768px) {
  section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stLayoutWrapper"]:has(> .st-key-sb_cases),
  section[data-testid="stSidebar"][data-collapsed="true"] .bv-brand > span { display: none !important; }
  section[data-testid="stSidebar"][data-collapsed="true"] .st-key-sb_nav [data-testid="stMarkdownContainer"],
  section[data-testid="stSidebar"][data-collapsed="true"] .st-key-sb_foot [data-testid="stMarkdownContainer"] {
    position: fixed; left: calc(var(--bv-rail) + 6px); z-index: 80; width: auto !important; padding: 0 8px; border-radius: 5px;
    background: var(--bv-fg); pointer-events: none; opacity: 0; transform: translateX(-2px); transition: none; }
  section[data-testid="stSidebar"][data-collapsed="true"] .st-key-sb_nav [data-testid="stMarkdownContainer"] p,
  section[data-testid="stSidebar"][data-collapsed="true"] .st-key-sb_foot [data-testid="stMarkdownContainer"] p {
    color: #fff !important; font-size: var(--fs-12) !important; font-weight: 500 !important; line-height: 24px !important; }
  section[data-testid="stSidebar"][data-collapsed="true"] .st-key-sb_nav a [data-testid="stMarkdownContainer"] { margin-top: -12px; }
  /* the label becomes the rail's tooltip: it waits a beat on hover, and shows at once for the keyboard */
  section[data-testid="stSidebar"][data-collapsed="true"] .st-key-sb_nav :is(a, button):focus-visible [data-testid="stMarkdownContainer"],
  section[data-testid="stSidebar"][data-collapsed="true"] .st-key-sb_foot button:focus-visible [data-testid="stMarkdownContainer"] {
    opacity: 1; transform: none; transition-delay: 0s; }
  @media (hover: hover) and (pointer: fine) {
    section[data-testid="stSidebar"][data-collapsed="true"] .st-key-sb_nav :is(a, button):hover [data-testid="stMarkdownContainer"],
    section[data-testid="stSidebar"][data-collapsed="true"] .st-key-sb_foot button:hover [data-testid="stMarkdownContainer"] {
      opacity: 1; transform: none; transition: opacity 120ms ease 250ms, transform 120ms var(--ease-out) 250ms; }
  }
}

/* ---------- top bar ---------- */
.st-key-topbar { position: sticky; top: 0; z-index: 40; height: var(--bv-bar); min-height: var(--bv-bar);
  padding: 0 20px 0 52px; background: var(--bv-bg); border-bottom: 1px solid var(--bv-line); flex-wrap: nowrap !important;
  gap: 16px !important; align-items: center !important; }
[data-testid="stLayoutWrapper"]:has(> .st-key-topbar) { position: sticky; top: 0; z-index: 40; }
.st-key-topbar > div { width: auto !important; flex: 0 0 auto !important; min-width: 0; }
.st-key-topbar > div:first-child { margin-right: auto; }
.bv-crumb { margin: 0; font-size: var(--fs-14); font-weight: 600; color: var(--bv-fg); white-space: nowrap;
  padding-left: 12px; border-left: 1px solid var(--bv-line); line-height: 20px; }
.bv-steps, .stMarkdown ol.bv-steps { display: flex; align-items: center; gap: 0; margin: 0 !important; padding: 0 !important; list-style: none; }
.bv-steps li, .stMarkdown ol.bv-steps li { display: flex; align-items: center; gap: 6px; margin: 0 !important; padding: 0 !important;
  font-size: var(--fs-13); font-weight: 500; color: var(--bv-fg-3); white-space: nowrap; }
.bv-steps li + li::before { content: ""; width: 16px; height: 1px; background: var(--bv-control); opacity: .5; margin: 0 6px 0 4px; }
.bv-steps li i { width: 18px; height: 18px; border-radius: 50%; display: inline-grid; place-items: center; font-style: normal;
  font-size: 11px; font-weight: 600; font-variant-numeric: tabular-nums; border: 1px solid var(--bv-control); color: var(--bv-fg-3); }
.bv-steps li.now { color: var(--bv-fg); }
.bv-steps li.now i { border-color: var(--bv-accent); background: var(--bv-accent); color: #fff; }
.bv-steps li.done { color: var(--bv-fg-2); }
.bv-steps li.done i { border-color: var(--bv-accent); color: var(--bv-accent); background: var(--bv-accent-bg); }
.bv-steps li b { font-weight: 600; font-variant-numeric: tabular-nums; }
.bv-steps b.Low { color: var(--bv-low); } .bv-steps b.Moderate { color: var(--bv-mod); } .bv-steps b.High { color: var(--bv-high); }
/* fixed widths, so a new tier or a tick never shifts the steps: the tier step is sized for "Moderate tier" and its
   connector stretches to fill what a shorter word leaves; the count is sized for "10/10" */
.bv-steps li:nth-child(2) { width: 172px; flex: 0 0 172px; }
.bv-steps li i { flex: 0 0 18px; } .bv-steps li > span:first-of-type { flex: 0 0 auto; } /* icon and label never squeeze */
.bv-steps li:nth-child(2)::after { content: ""; flex: 1 1 auto; min-width: 16px; height: 1px; background: var(--bv-control); opacity: .5; margin: 0 6px 0 4px; }
.bv-steps li:nth-child(3)::before { display: none; }
.bv-steps li:nth-child(3) > span:first-of-type { display: inline-block; min-width: 104px; }
/* the undo notice takes the page name's slot in the top bar: it sits in a reserved place, covers nothing and never
   moves the steps or Export (they stay packed at the right). The page name stays a heading for assistive technology */
.st-key-topbar:has(.bv-undo) [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .bv-crumb) {
  position: absolute !important; width: 1px !important; height: 1px; overflow: hidden; clip-path: inset(50%); }
.st-key-topbar > [data-testid="stLayoutWrapper"]:has(> .st-key-undo_note) { margin-right: auto; min-width: 0; }
.st-key-undo_note { flex-wrap: nowrap !important; align-items: center !important; gap: 2px !important; padding: 0 4px 0 10px;
  height: 32px; min-height: 32px; border-radius: 8px; background: var(--bv-bg-subtle); border: 1px solid var(--bv-line); }
.st-key-undo_note > div { width: auto !important; flex: 0 0 auto !important; }
.st-key-undo_note > div, .st-key-undo_note [data-testid="stElementContainer"], .st-key-undo_note [data-testid="stMarkdown"],
.st-key-undo_note [data-testid="stMarkdownContainer"] { display: flex; align-items: center; align-self: center; margin: 0 !important; }
.st-key-undo_note p.bv-undo { margin: 0 4px 0 0 !important; }
.st-key-undo_note .stButton { display: flex; align-items: center; height: 24px; }
[data-testid="stLayoutWrapper"]:has(> .st-key-undo_note:not(:has(.bv-undo))) { display: none; }
@media (prefers-reduced-motion: no-preference) {
  .st-key-undo_note:has(.bv-undo) { animation: bv-note-in 200ms var(--ease-out); }
  @keyframes bv-note-in { from { opacity: 0; transform: translateY(-3px); } }
}
.bv-undo, .stMarkdown p.bv-undo { margin: 0 4px 0 0; font-size: var(--fs-13); line-height: 18px; color: var(--bv-fg); white-space: nowrap; }
/* two wordings, one shown: the full sentence where the bar has room, a short one where it has not */
.bv-undo .s { display: none; }
@media (max-width: 1023px) { .bv-undo .l { display: none; } .bv-undo .s { display: inline; } }
/* the tightest bars (a 768-899px window with the sidebar closed, phones under 420px) drop the Undo icon */
@media (max-width: 419px), (min-width: 768px) and (max-width: 899px) {
  .st-key-undo button [data-testid="stIconMaterial"], .st-key-undo button span:has(> [data-testid="stIconMaterial"]) { display: none !important; }
  .st-key-undo button { padding: 0 8px !important; }
}
@media (max-width: 419px) { .st-key-undo_note { padding: 0 2px 0 8px; } }
/* with the sidebar open at 768-899px the bar has no room: the sidebar's own Restore button carries the action instead */
@media (min-width: 768px) and (max-width: 899px) {
  .stApp:has(section[data-testid="stSidebar"]:not([data-collapsed="true"])) .st-key-topbar > [data-testid="stLayoutWrapper"]:has(> .st-key-undo_note) { display: none; }
  .stApp:has(section[data-testid="stSidebar"]:not([data-collapsed="true"])) .st-key-topbar:has(.bv-undo) [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .bv-crumb) { position: absolute !important; }
  .stApp:has(section[data-testid="stSidebar"]:not([data-collapsed="true"])) .st-key-sb_undo_dup { display: block !important; }
}
.st-key-sb_undo_dup { display: none !important; }
.st-key-undo_note .stButton button { height: 24px !important; min-height: 0 !important; border-radius: 4px; }
.st-key-undo button { padding: 0 8px 0 6px !important; gap: 4px; color: var(--bv-accent) !important; }
.st-key-undo button p { color: inherit; font-weight: 500; }
.st-key-undo_dismiss [data-testid="stMarkdownContainer"] { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.st-key-undo_dismiss button { width: 24px; padding: 0 !important; justify-content: center; }
.st-key-undo_dismiss button > div, .st-key-undo_dismiss button > div > span { justify-content: center; gap: 0 !important; }
@media (hover: hover) and (pointer: fine) {
  .st-key-undo_note .stButton button:hover { background: var(--bv-bg-active) !important; }
}

/* Export: the one primary action, filled cobalt; the icon side sits 2px tighter so the label reads centred.
   The button is inline in Streamlit's wrapper, so the wrapper is made a flex box: no line-box gap below it. */
.st-key-export [data-testid="stPopover"] > div,
.st-key-export [data-testid="stTooltipIcon"], .st-key-export [data-testid="stTooltipHoverTarget"] {
  display: flex !important; align-items: center !important; height: 32px; margin: 0 !important; padding: 0 !important; }
/* Streamlit renders the disabled button twice (with a tooltip for pointers, plain for touch) and shows one: whichever
   shows, its wrapper is exactly the button's height, so the button never drops (display is left to Streamlit) */
.st-key-export [data-testid="stPopover"] > div > div { height: 32px; line-height: 0; margin: 0 !important; }
/* the disabled button's tooltip wrapper asks for 100% width: size it to the button, so Export never moves */
.st-key-export, .st-key-export [data-testid="stPopover"], .st-key-export [data-testid="stTooltipIcon"],
.st-key-export [data-testid="stTooltipHoverTarget"] { width: auto !important; flex: 0 0 auto !important; }
.st-key-export [data-testid="stPopoverButton"] { padding: 0 14px 0 12px !important; gap: 0; }
.st-key-export [data-testid="stPopoverButton"] span:has(> __SLOT__) { margin-right: 6px; }
.st-key-export [data-testid="stPopoverButton"][kind="primary"] { background: var(--bv-accent) !important; border-color: var(--bv-accent) !important;
  color: #fff !important; }
.st-key-export [data-testid="stPopoverButton"][kind="primary"] p { color: #fff !important; }
@media (hover: hover) and (pointer: fine) {
  .st-key-export [data-testid="stPopoverButton"][kind="primary"]:hover:not(:disabled) { background: #162C6B !important; border-color: #162C6B !important; }
}
.st-key-export [data-testid="stPopoverButton"]:disabled { background: var(--bv-bg-muted) !important; border-color: var(--bv-bg-muted) !important; }
.st-key-export [data-testid="stPopoverButton"]:disabled p { color: var(--bv-fg-3) !important; }
/* its menu: a heading, one line, two rows */
[data-testid="stPopoverBody"]:has(.st-key-export_menu) { width: 288px !important; min-width: 0 !important; max-width: 92vw; padding: 6px !important; }
.st-key-export_menu .bv-menu-h { margin: 0 !important; padding: 8px 10px 0 10px; font-size: var(--fs-13); font-weight: 600; color: var(--bv-fg); line-height: 18px; }
.st-key-export_menu .bv-menu-sub { margin: 0 !important; padding: 2px 10px 6px 10px; font-size: var(--fs-12); color: var(--bv-fg-3); line-height: 16px; }
.st-key-export_menu .stDownloadButton button { width: 100%; height: 32px; padding: 0 10px !important; border: 0 !important; background: transparent !important;
  justify-content: flex-start; color: var(--bv-fg) !important; }
.st-key-export_menu .stDownloadButton button > div, .st-key-export_menu .stDownloadButton button > div > span { justify-content: flex-start; gap: 10px; }
.st-key-export_menu .stDownloadButton button p { font-size: var(--fs-13); font-weight: 500; }
@media (hover: hover) and (pointer: fine) {
  .st-key-export_menu .stDownloadButton button:hover { background: var(--bv-bg-muted) !important; }
}
.st-key-export_menu, [data-testid="stPopoverBody"] .st-key-export_menu { gap: 0 !important; }
.st-key-export_menu [data-testid="stElementContainer"] { margin: 0 !important; }
[data-testid="stPopoverBody"]:has(.st-key-about_body) { width: 360px !important; min-width: 0 !important; max-width: 92vw; }
[data-testid="stPopoverBody"]:has(.st-key-sig_strong) { width: 360px !important; }
[data-testid="stPopoverBody"]:has(.st-key-sig_label_body) { width: min(560px, 92vw) !important; max-width: min(560px, 92vw) !important; }

/* ---------- panes: no cards, one hairline between form and report ---------- */
.st-key-panes { flex-wrap: wrap !important; align-items: flex-start !important; gap: 0 !important; overflow: visible !important;
  container: panes / inline-size; }
[data-testid="stLayoutWrapper"]:has(> .st-key-intake) { flex: 0 0 var(--bv-form) !important; width: var(--bv-form) !important;
  max-width: var(--bv-form) !important; position: sticky; top: var(--bv-bar); height: calc(100dvh - var(--bv-bar)); align-self: flex-start;
  border-right: 1px solid var(--bv-line); }
.st-key-intake { height: 100%; overflow-y: auto; overscroll-behavior: contain; padding: 14px 20px 20px 20px; gap: 11px !important;
  flex-wrap: nowrap !important; }
.st-key-intake > div { flex: 0 0 auto; }
[data-testid="stLayoutWrapper"]:has(> .st-key-report) { flex: 1 1 0 !important; min-width: 0; }
.st-key-report { padding: 22px 32px 0 32px; }
.st-key-report > div { max-width: 820px; margin-inline: auto; }
.st-key-page { padding: 22px 32px 0 32px; gap: 20px !important; }
.st-key-page > div { max-width: 1180px; margin-inline: auto; }

/* form */
.bv-pane-h { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
.bv-pane-t { font-size: var(--fs-14); font-weight: 600; color: var(--bv-fg); line-height: 20px; }
.bv-pane-h p, .stMarkdown .bv-pane-h p { margin: 0; font-size: var(--fs-12); color: var(--bv-fg-3); }
.bv-pane-h i { font-style: normal; color: var(--bv-error); }
[data-testid="stWidgetLabel"] { min-height: 0 !important; margin-bottom: 4px !important; align-items: center; gap: 4px; }
[data-testid="stWidgetLabel"] p { font-size: var(--fs-13); font-weight: 500; color: var(--bv-fg-2); line-height: 18px; }
[data-testid="stWidgetLabelRequired"] { font-size: 0 !important; margin: 0 !important; }
[data-testid="stWidgetLabelRequired"]::after { content: "*"; font-size: var(--fs-13); font-weight: 500; color: var(--bv-error); line-height: 18px; }
.st-key-in_route [data-testid="stWidgetLabelRequired"], .st-key-in_ntb [data-testid="stWidgetLabelRequired"],
.st-key-in_sex [data-testid="stWidgetLabelRequired"], .st-key-sig_drug [data-testid="stWidgetLabelRequired"],
.st-key-sig_cohort [data-testid="stWidgetLabelRequired"], .st-key-sub_dim [data-testid="stWidgetLabelRequired"] { display: none; }
/* a segmented control draws no required mark of its own: Role is required, so it gets the same star */
.st-key-in_role [data-testid="stWidgetLabel"] > span:first-child p::after { content: "*"; margin-left: 4px; color: var(--bv-error); font-weight: 500; }
[data-testid="stWidgetLabel"] [data-testid="stTooltipIcon"] { display: inline-flex; }
[data-testid="stWidgetLabel"] [data-testid="stTooltipHoverTarget"] > button { width: 24px; height: 24px; margin: -3px; padding: 0; display: inline-grid;
  place-items: center; color: var(--bv-fg-3); border-radius: 6px; }
[data-testid="stWidgetLabel"] [data-testid="stTooltipHoverTarget"] > button svg { width: 14px; height: 14px; stroke-width: 1.75; }
.st-key-intake [data-testid="stHorizontalBlock"] { gap: 12px !important; flex-wrap: nowrap !important; }
.st-key-intake [data-testid="stColumn"] { min-width: 0 !important; flex: 1 1 0 !important; width: auto !important; }
.st-key-intake [data-testid="stColumn"] > [data-testid="stVerticalBlock"] { gap: 6px !important; }
.st-key-count { gap: 4px !important; }
.bv-hint, .stMarkdown p.bv-hint { margin: 0; font-size: var(--fs-12); line-height: 16px; height: 16px; color: var(--bv-fg-3); white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }
.bv-hint.bad { color: var(--bv-error); font-weight: 500; } .bv-hint.warn { color: var(--bv-fg); font-weight: 500; }
.st-key-count:has(.bv-hint.bad) [data-testid="stNumberInputContainer"] { border-color: var(--bv-error) !important; }
.st-key-intake:has(.bv-bad-in_age) .st-key-in_age [data-testid="stNumberInputContainer"],
.st-key-intake:has(.bv-bad-in_weight) .st-key-in_weight [data-testid="stNumberInputContainer"],
.st-key-intake:has(.bv-bad-in_ntb) .st-key-in_ntb [data-testid="stNumberInputContainer"] { border-color: var(--bv-error) !important; }
/* the accepted range appears beside the label of the field at fault, on the same line: the form does not move */
.st-key-intake:has(.bv-bad-in_age) .st-key-in_age [data-testid="stWidgetLabel"] p::after { content: " · 0 to 115"; color: var(--bv-error); }
.st-key-intake:has(.bv-bad-in_weight) .st-key-in_weight [data-testid="stWidgetLabel"] p::after { content: " · 0.5 to 350"; color: var(--bv-error); }
.st-key-intake:has(.bv-bad-in_ntb) .st-key-in_ntb [data-testid="stWidgetLabel"] p::after { content: " · 1 to 8"; color: var(--bv-error); }
.st-key-classes_label { margin: 2px 0 -5px 0; flex-wrap: nowrap !important; justify-content: space-between !important; height: 24px; }
.st-key-classes_label > div { width: auto !important; flex: 0 0 auto !important; }
.st-key-classes_def [data-testid="stPopoverButton"] { height: 24px !important; min-height: 0 !important; padding: 0 0 0 6px !important;
  border: 0 !important; background: transparent !important; color: var(--bv-accent) !important; border-radius: 4px; }
.st-key-classes_def [data-testid="stPopoverButton"] p { font-size: var(--fs-12) !important; font-weight: 500; color: inherit !important; }
.st-key-classes_def, .st-key-classes_def [data-testid="stPopover"], .st-key-classes_def [data-testid="stPopoverButton"],
.st-key-classes_def [data-testid="stMarkdownContainer"] { width: auto !important; max-width: none !important; overflow: visible !important; }
.st-key-classes_def [data-testid="stPopoverButton"] p { white-space: nowrap; text-overflow: clip !important; overflow: visible !important; }
@media (hover: hover) and (pointer: fine) { .st-key-classes_def [data-testid="stPopoverButton"]:hover { background: var(--bv-accent-bg) !important; } }
[data-testid="stPopoverBody"]:has(.st-key-classes_def_body) { width: 320px !important; }
.st-key-classes_label p { font-size: var(--fs-13); font-weight: 500; color: var(--bv-fg-2); line-height: 24px; margin: 0; }
.st-key-classes_label [data-testid="stTooltipHoverTarget"] > button, .st-key-classes_label [data-testid="stTooltipIcon"] button { width: 18px; height: 18px;
  padding: 0; display: inline-grid; place-items: center; color: var(--bv-fg-3); }
.st-key-classes_label svg { width: 14px; height: 14px; stroke-width: 1.75; }
.st-key-in_age [data-testid="stNumberInputContainer"] button, .st-key-in_weight [data-testid="stNumberInputContainer"] button { display: none; }
/* the oncology switch and its help sit side by side: the help is its own control, outside the switch's label */
.st-key-onc_row { flex-wrap: nowrap !important; align-items: center !important; gap: 4px !important; }
.st-key-onc_row > div { width: auto !important; flex: 0 0 auto !important; }
.st-key-onc_row [data-testid="stMarkdown"], .st-key-onc_row [data-testid="stMarkdownContainer"] { display: flex; align-items: center; margin: 0 !important; }
.st-key-onc_row [data-testid="stMarkdownContainer"] p { margin: 0 !important; line-height: 0; display: flex; }
.st-key-onc_row [data-testid="stTooltipHoverTarget"] > button { width: 24px; height: 24px; padding: 0; display: inline-grid; place-items: center;
  color: var(--bv-fg-3); border-radius: 6px; }
.st-key-onc_row [data-testid="stTooltipHoverTarget"] > button svg { width: 14px; height: 14px; stroke-width: 1.75; }

/* ---------- controls: 32px tall, 6px radius, a border that reads at 3:1 ---------- */
[data-testid="stSelectbox"] [role="group"], [data-testid="stMultiSelect"] [role="group"] { min-height: 32px; height: 32px; border-radius: var(--bv-r) !important;
  background: var(--bv-bg) !important; border-color: var(--bv-control) !important; }
[data-testid="stMultiSelect"] [role="group"] { height: auto; }
[data-testid="stSelectbox"] input { height: 30px; padding: 0 0 0 10px !important; font-size: var(--fs-14); text-overflow: ellipsis; }
[data-testid="stSelectbox"] [role="group"] > button { height: 30px; padding: 0 6px 0 2px !important; color: var(--bv-fg-3); }
[data-testid="stSelectbox"] [role="group"] > button svg { width: 16px; height: 16px; }
[data-testid="stNumberInputContainer"], [data-testid="stTextInputRootElement"] { height: 32px; min-height: 0; border-radius: var(--bv-r) !important;
  background: var(--bv-bg) !important; border-color: var(--bv-control) !important; }
[data-testid="stNumberInputContainer"] input, [data-testid="stTextInput"] input { background: var(--bv-bg) !important; font-size: var(--fs-14);
  padding: 0 10px !important; height: 30px; min-height: 0; }
[data-testid="stNumberInputContainer"] button { background: var(--bv-bg) !important; color: var(--bv-fg-3); width: 26px; height: 30px; padding: 0 !important;
  justify-content: center; }
[data-testid="stNumberInputContainer"] button svg { width: 8px; height: 8px; }
[data-testid="stSelectbox"] [role="group"]:focus-within, [data-testid="stNumberInputContainer"]:focus-within,
[data-testid="stTextInputRootElement"]:focus-within { border-color: var(--bv-accent) !important; box-shadow: 0 0 0 1px var(--bv-accent); }
[data-testid="stSelectbox"] input:focus-visible, [data-testid="stNumberInputContainer"] input:focus-visible,
[data-testid="stTextInput"] input:focus-visible, [data-testid="stMultiSelect"] input:focus-visible { outline: none !important; }
input::placeholder { color: var(--bv-fg-3) !important; opacity: 1 !important; }
[data-testid="stSelectboxVirtualDropdown"] li, [role="listbox"] [role="option"] { font-size: var(--fs-14); }
/* eight biologics fit without a scroll: a list that hides its last option looks complete when it is not */
[data-testid="stSelectboxVirtualDropdown"] [role="listbox"] { max-height: min(352px, 60vh) !important; }
/* chosen values in a multiselect read as selections: cobalt tint, like every other selected control */
[data-testid="stMultiSelectTagsContainer"] [data-tag] { background: var(--bv-accent-bg) !important; color: var(--bv-accent) !important;
  border-radius: 4px !important; }
[data-testid="stMultiSelectTagsContainer"] [data-tag] * { color: var(--bv-accent) !important; }
[data-testid="stMultiSelectTagsContainer"] [data-tag] span { font-size: var(--fs-13); font-weight: 500; }

/* segmented control */
[data-testid="stButtonGroup"] [role="radiogroup"] { gap: 0 !important; flex-wrap: nowrap; }
button[data-variant="segmented_control"] { height: 32px; min-height: 0; padding: 0 12px; border-color: var(--bv-control) !important;
  background: var(--bv-bg); color: var(--bv-fg-2); transition: background-color 120ms ease, color 120ms ease; }
button[data-variant="segmented_control"] p { font-size: var(--fs-13); font-weight: 500; white-space: nowrap; }
button[data-variant="segmented_control"][data-selected="true"] { background: var(--bv-accent-bg) !important; color: var(--bv-accent) !important;
  border-color: var(--bv-accent) !important; z-index: 1; }
@media (hover: hover) and (pointer: fine) {
  button[data-variant="segmented_control"]:not([data-selected="true"]):hover { background: var(--bv-bg-muted); color: var(--bv-fg); }
}

/* checkbox and toggle */
[data-testid="stCheckbox"] { min-height: 0; }
[data-testid="stCheckbox"] label { align-items: flex-start; min-height: 0; }
[data-testid="stCheckbox"] label > div:nth-child(2) { border-color: var(--bv-control); margin-top: 2px; }
[data-testid="stCheckbox"] label:has(input:checked) > div:nth-child(2) { border-color: var(--bv-accent); }
[data-testid="stCheckbox"] label:has(input[role="switch"]) > div:nth-child(2) { background: var(--bv-control); }
[data-testid="stCheckbox"] label:has(input[role="switch"]:checked) > div:nth-child(2) { background: var(--bv-accent); }
[data-testid="stCheckbox"] [data-testid="stWidgetLabel"] { margin-bottom: 0 !important; padding-left: 8px; align-items: flex-start; }
[data-testid="stCheckbox"] [data-testid="stWidgetLabel"] p { font-size: var(--fs-14); font-weight: 400; line-height: 20px; color: var(--bv-fg); }
.st-key-intake [data-testid="stCheckbox"] [data-testid="stWidgetLabel"] p { font-size: var(--fs-13); }
.st-key-intake [data-testid="stCheckbox"] [data-testid="stWidgetLabel"] [data-testid="stTooltipHoverTarget"] > button { margin-top: 1px; }

/* buttons */
.stButton button, .stDownloadButton button, [data-testid="stPopoverButton"] { min-height: 32px; height: 32px; padding: 0 12px;
  border-radius: var(--bv-r); font-weight: 500;
  transition: transform 140ms var(--ease-out), background-color 120ms ease, border-color 120ms ease, color 120ms ease; }
.stButton button p, .stDownloadButton button p, [data-testid="stPopoverButton"] p { font-size: var(--fs-13); font-weight: 500; }
[data-testid="stMain"] .stButton button[kind="secondary"], .stDownloadButton button,
[data-testid="stMain"] [data-testid="stPopoverButton"] { border-color: var(--bv-control); background: var(--bv-bg); color: var(--bv-fg); }
[data-testid="stMain"] .stButton button:active:not(:disabled), .stDownloadButton button:active:not(:disabled),
[data-testid="stMain"] [data-testid="stPopoverButton"]:active:not(:disabled) { transform: scale(0.97); }
[data-testid="stMain"] .stButton button[kind="tertiary"] { color: var(--bv-fg-2); padding: 0 8px; }
@media (hover: hover) and (pointer: fine) {
  [data-testid="stMain"] .stButton button[kind="secondary"]:hover:not(:disabled), .stDownloadButton button:hover:not(:disabled),
  [data-testid="stMain"] [data-testid="stPopoverButton"]:hover:not(:disabled) { background: var(--bv-bg-muted); border-color: var(--bv-fg-3); color: var(--bv-fg); }
  [data-testid="stMain"] .stButton button[kind="tertiary"]:hover { background: var(--bv-bg-active); color: var(--bv-fg); }
}
.stButton button:disabled, .stDownloadButton button:disabled, [data-testid="stPopoverButton"]:disabled { color: var(--bv-fg-3) !important;
  border-color: var(--bv-line) !important; background: var(--bv-bg-subtle) !important; }
.stDownloadButton button, .stDownloadButton button > div { justify-content: flex-start; }

/* one icon set, masked over Streamlit's icon slots */
__ICON_KEYS__ { font-size: 0 !important; width: 16px !important; height: 16px !important; min-width: 16px; display: block;
  background-color: currentColor; -webkit-mask: center / 16px 16px no-repeat; mask: center / 16px 16px no-repeat; }
__ICON_RULES__

/* popovers, tooltips, toasts */
/* Streamlit sets a 704px cap inline; popovers here hold a few controls or a short text, so 400px is the cap */
[data-testid="stPopoverBody"] { border: 1px solid var(--bv-line); border-radius: 10px; padding: 16px; max-width: min(400px, 92vw) !important;
  background: var(--bv-bg) !important; color: var(--bv-fg);
  box-shadow: 0 8px 24px rgba(20, 23, 28, .10), 0 1px 2px rgba(20, 23, 28, .06); }
[data-testid="stPopoverBody"] [data-testid="stVerticalBlock"] { gap: 10px; }
[data-testid="stPopoverBody"] p, [data-testid="stPopoverBody"] li { font-size: var(--fs-13); line-height: 1.55; }
[data-testid="stPopoverBody"] strong { font-weight: 600; }
[data-testid="stPopoverBody"] [data-testid="stCheckbox"] label { min-height: 28px; align-items: center; }
/* tooltips: small ink labels, not panels. 280px at most, tight padding, white 12px text */
[data-testid="stTooltipContent"] { max-width: 280px !important; max-height: 70vh !important; padding: 7px 10px !important; border-radius: 6px !important; border: 0 !important;
  background: var(--bv-fg) !important; color: #fff !important; box-shadow: 0 4px 12px rgba(20, 23, 28, .16); }
[data-testid="stTooltipContent"] * { color: #fff !important; font-size: var(--fs-12) !important; }
[data-testid="stTooltipContent"] p, [data-testid="stTooltipContent"] li { margin: 0 !important; font-size: var(--fs-12) !important; line-height: 1.45 !important; }
[data-testid="stTooltipContent"] p + p, [data-testid="stTooltipContent"] p + ul, [data-testid="stTooltipContent"] ul + p { margin-top: 6px !important; }
[data-testid="stTooltipContent"] ul { margin: 4px 0 0 0 !important; padding-left: 14px !important; }
[data-testid="stTooltipContent"] li + li { margin-top: 2px !important; }
[data-testid="stTooltipContent"] strong { font-weight: 600; }
[data-testid="stTooltipContent"] [data-testid="stMarkdownContainer"] { margin: 0 !important; }
[data-testid="stToast"] { border: 1px solid var(--bv-line); border-radius: 10px; background: var(--bv-bg); color: var(--bv-fg);
  box-shadow: 0 8px 24px rgba(20, 23, 28, .12), 0 1px 2px rgba(20, 23, 28, .06); }
[data-testid="stToast"] p { font-size: var(--fs-13); }
[data-testid="stToast"] { padding: 12px 14px 12px 16px !important; }
/* status messages land bottom right, clear of the top bar and its actions */
[data-testid="stToastContainer"] { top: auto !important; bottom: 16px !important; right: 16px !important; }
[data-testid="stToast"] button { min-width: 24px !important; min-height: 24px !important; display: inline-grid; place-items: center; }
@media (max-width: 767px) { [data-testid="stToastContainer"] { bottom: 84px !important; left: 12px !important; right: 12px !important; } }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { opacity: 1 !important; color: var(--bv-fg-3) !important;
  font-size: var(--fs-13); line-height: 1.55; max-width: 78ch; }

/* tabs */
[role="tablist"] { gap: 20px !important; }
[data-testid="stTab"] { height: 38px; padding: 0 !important; color: var(--bv-fg-3); transition: color 120ms ease; }
[data-testid="stTab"] p { font-size: var(--fs-14); font-weight: 500; color: inherit; }
[data-testid="stTab"][aria-selected="true"] { color: var(--bv-fg); }
[data-testid="stTab"] > div[data-rac] { background: var(--bv-accent) !important; }
@media (hover: hover) and (pointer: fine) { [data-testid="stTab"]:hover { color: var(--bv-fg); } }
[data-testid="stTabPanel"] { padding-top: 18px; }
/* the report's tabs share one minimum height (the evidence tab's), so switching tabs rarely moves the footer */
.st-key-report_tabs [data-testid="stTabPanel"] { min-height: 620px; }

/* ---------- report ---------- */
/* report title row: heading, then the case tag (a button for teaching cases) */
.st-key-rhead { flex-wrap: nowrap !important; gap: 10px !important; min-height: 28px; justify-content: space-between !important; }
#bv-report-head { scroll-margin-top: calc(var(--bv-bar) + 16px); } /* View result lands on the heading, clear of the bar */
.st-key-rhead > div { width: auto !important; flex: 0 1 auto !important; min-width: 0; }
.st-key-case_tag [data-testid="stPopoverButton"] { height: 24px !important; min-height: 0 !important; padding: 0 6px 0 9px !important;
  border: 0 !important; border-radius: 12px !important; background: var(--bv-bg-muted) !important; color: var(--bv-fg-2) !important; }
.st-key-case_tag [data-testid="stPopoverButton"] p { font-size: var(--fs-12) !important; font-weight: 500; color: inherit !important; white-space: nowrap; }
.st-key-case_tag [data-testid="stPopoverButton"] > div > div[aria-hidden="true"] { display: flex !important; margin-left: 2px; }
.st-key-case_tag [data-testid="stPopoverButton"] > div > div[aria-hidden="true"] svg,
.st-key-case_tag [data-testid="stPopoverButton"] > div > div[aria-hidden="true"] [data-testid="stIconMaterial"] { width: 14px; height: 14px; font-size: 14px; }
@media (hover: hover) and (pointer: fine) { .st-key-case_tag [data-testid="stPopoverButton"]:hover { background: var(--bv-bg-active) !important; color: var(--bv-fg) !important; } }
[data-testid="stPopoverBody"]:has(.st-key-case_tag_body) { width: 320px !important; }
.bv-rh-t { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; font-size: var(--fs-20); font-weight: 600;
  letter-spacing: -.01em; line-height: 1.3; color: var(--bv-fg); }
.bv-rh p, .stMarkdown .bv-rh p { margin: 4px 0 0 0; font-size: var(--fs-14); line-height: 21px; height: 21px; color: var(--bv-fg-2);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
/* in a narrow report pane the summary keeps two lines, always, so nothing is cut and no report changes the height */
.st-key-report { container: report / inline-size; }
@container report (max-width: 600px) {
  .bv-rh p, .stMarkdown .bv-rh p { height: 42px; white-space: normal; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
}
.bv-stack { display: grid; }
.bv-stack > * { grid-area: 1 / 1; }
.bv-ghost { visibility: hidden; pointer-events: none; user-select: none; }
.bv-tag { display: inline-flex; align-items: center; height: 22px; padding: 0 8px; border-radius: 11px; background: var(--bv-bg-muted);
  color: var(--bv-fg-2); font-size: var(--fs-12); font-weight: 500; letter-spacing: 0; }

.bv-result { margin: 16px 0 10px 0; padding: 20px 24px 18px 24px; border-radius: 10px; scroll-margin-top: calc(var(--bv-bar) + 12px);
  font-variant-numeric: tabular-nums; --t: var(--bv-fg); --t-bg: var(--bv-bg-subtle); background: var(--t-bg); }
.bv-result.Low { --t: var(--bv-low); --t-bg: var(--bv-low-bg); }
.bv-result.Moderate { --t: var(--bv-mod); --t-bg: var(--bv-mod-bg); }
.bv-result.High { --t: var(--bv-high); --t-bg: var(--bv-high-bg); }
.bv-tier { display: flex; align-items: baseline; flex-wrap: wrap; gap: 2px 12px; font-size: var(--fs-28); font-weight: 600;
  letter-spacing: -.02em; line-height: 1.15; color: var(--t); }
.bv-action { font-size: var(--fs-16); font-weight: 500; letter-spacing: 0; color: var(--bv-fg); }
.bv-read, .stMarkdown p.bv-read { margin: 10px 0 0 0; font-size: var(--fs-14); line-height: 1.55; color: var(--bv-fg); max-width: 72ch; }
.bv-read b { font-weight: 600; }
.bv-ruler { position: relative; margin: 40px 0 0 0; overflow-x: clip; overflow-clip-margin: 10px; } /* the travelling layer is full width: never widen the page */
.bv-track { display: flex; gap: 2px; height: 8px; }
.bv-track i { display: block; height: 100%; border-radius: 2px; }
.bv-track i:first-child { border-radius: 4px 2px 2px 4px; } .bv-track i:last-child { border-radius: 2px 4px 4px 2px; flex: 1; }
.bv-track .Low { background: var(--bv-low-mid); } .bv-track .Moderate { background: var(--bv-mod-mid); } .bv-track .High { background: var(--bv-high-mid); }
.bv-result.Low .bv-track .Low { background: var(--bv-low); } .bv-result.Moderate .bv-track .Moderate { background: var(--bv-mod); }
.bv-result.High .bv-track .High { background: var(--bv-high); }
.bv-mv { position: absolute; inset: -5px 0 -5px 0; pointer-events: none; transform: translateX(var(--to)); }
/* the marker is a transition on its own transform: Streamlit keeps the element across reruns, so every new estimate
   retargets it from wherever it is, even mid-flight */
.bv-mv { transition: transform 420ms cubic-bezier(0.33, 1, 0.68, 1); will-change: transform; } /* a gentle ease-out: no first-frame leap */
/* a panel drawn afresh (after a blocked or empty state) starts at the last estimate shown and transitions from there:
   one mechanism for every move, so an edit mid-way always retargets from where the marker is */
@starting-style { .bv-mv.moved { transform: translateX(var(--from)); } }
.bv-pin { position: absolute; left: -2px; top: 0; bottom: 0; width: 4px; border-radius: 2px; background: var(--bv-fg);
  box-shadow: 0 0 0 2px var(--t-bg); }
.bv-pin b { position: absolute; bottom: calc(100% + 6px); left: 50%; transform: translateX(-50%); padding: 0 7px; border-radius: 5px;
  background: var(--bv-fg); color: #fff; font-size: var(--fs-13); font-weight: 600; white-space: nowrap; line-height: 22px; }
.bv-pin.start b { left: -2px; transform: none; } .bv-pin.end b { left: auto; right: -2px; transform: none; }
.bv-keys, .stMarkdown ul.bv-keys { display: flex; flex-wrap: wrap; gap: 2px 18px; margin: 12px 0 0 0 !important; padding: 0 !important; list-style: none; }
.bv-keys li, .stMarkdown ul.bv-keys li { margin: 0 !important; padding: 0 !important; white-space: nowrap; font-size: var(--fs-12); color: var(--bv-fg-2); }
.bv-keys i { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 6px; }
.bv-keys .Low i { background: var(--bv-low); } .bv-keys .Moderate i { background: var(--bv-mod); } .bv-keys .High i { background: var(--bv-high); }
.bv-drivers, .stMarkdown ul.bv-drivers { display: flex; flex-wrap: nowrap; gap: 4px 18px; margin: 16px 0 0 0 !important; padding: 12px 0 0 0 !important;
  list-style: none; border-top: 1px solid color-mix(in srgb, var(--t) 16%, transparent); }
.bv-drivers li, .stMarkdown ul.bv-drivers li { display: flex; align-items: center; gap: 5px; margin: 0 !important; padding: 0 !important;
  min-width: 0; flex: 0 1 auto; font-size: var(--fs-13); line-height: 20px; color: var(--bv-fg); white-space: nowrap; }
.bv-drivers li.lead, .stMarkdown ul.bv-drivers li.lead { flex: 0 0 auto; color: var(--bv-fg-2); }
.bv-drivers .t { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.bv-drivers .up svg { color: var(--bv-high); } .bv-drivers .down svg { color: var(--bv-low); }
.bv-result { container-type: inline-size; }
@container (max-width: 600px) {
  .bv-tier { flex-direction: column; align-items: flex-start; gap: 4px; }
}
/* the legend keeps two lines in a narrow panel, so extra cutoff decimals never add one */
@container (max-width: 640px) { .bv-keys, .stMarkdown ul.bv-keys { min-height: 44px; align-content: flex-start; } }
@container (max-width: 640px) {
  .bv-drivers, .stMarkdown ul.bv-drivers { flex-direction: column; gap: 2px; }
}

/* empty and blocked states */
.bv-empty { margin: 16px 0 0 0; padding: 20px 24px; border-radius: 10px; background: var(--bv-bg-subtle); }
.bv-empty-h { display: flex; align-items: center; gap: 8px; margin: 0 0 6px 0; font-size: var(--fs-16); font-weight: 600; color: var(--bv-fg); }
.bv-empty p, .stMarkdown .bv-empty p { margin: 0 0 8px 0; font-size: var(--fs-14); line-height: 1.55; color: var(--bv-fg-2); max-width: 64ch; }
.bv-empty p.bv-empty-need, .stMarkdown .bv-empty p.bv-empty-need { margin: 14px 0 6px 0; font-size: var(--fs-13); font-weight: 500; color: var(--bv-fg); }
.bv-empty ul, .stMarkdown .bv-empty ul { display: flex; flex-wrap: wrap; gap: 6px; margin: 0 !important; padding: 0 !important; list-style: none; }
.bv-empty ul li, .stMarkdown .bv-empty ul li { margin: 0 !important; padding: 0 9px !important; border-radius: 11px; background: var(--bv-bg-active);
  font-size: var(--fs-12); font-weight: 500; line-height: 22px; color: var(--bv-fg); }
.bv-empty-steps, .stMarkdown ol.bv-empty-steps { margin: 18px 0 0 0 !important; padding: 14px 0 0 18px !important; border-top: 1px solid var(--bv-line); }
.bv-empty-steps li, .stMarkdown ol.bv-empty-steps li { margin: 0 0 4px 0 !important; padding: 0 0 0 4px !important; font-size: var(--fs-13); line-height: 1.55; color: var(--bv-fg-2); }
.bv-empty-steps b { font-weight: 600; color: var(--bv-fg); }
/* pink means High and nothing else: a blocked report keeps the neutral surface, and the icon carries the alarm */
.bv-empty.blocked .bv-empty-h svg { color: var(--bv-error); }
.bv-empty.blocked p, .stMarkdown .bv-empty.blocked p { color: var(--bv-fg); }

/* checklist */
.bv-box { padding: 12px 16px; border: 1px solid var(--bv-line); border-radius: 10px; background: var(--bv-bg); }
.bv-box-h, .stMarkdown p.bv-box-h { display: flex; align-items: flex-start; gap: 8px; margin: 0; font-size: var(--fs-14); font-weight: 600; color: var(--bv-fg); line-height: 1.45; }
.bv-box-h svg { color: var(--bv-error); margin-top: 2px; }
.bv-box ul, .stMarkdown .bv-box ul { margin: 6px 0 0 0 !important; padding: 0 0 0 40px !important; }
.bv-box li, .stMarkdown .bv-box li { margin: 0 0 2px 0 !important; padding: 0 !important; font-size: var(--fs-14); line-height: 1.5; color: var(--bv-fg); }
.bv-box-src, .stMarkdown p.bv-box-src { margin: 8px 0 0 24px; font-size: var(--fs-12); color: var(--bv-fg-3); line-height: 1.5; }
.bv-nobox, .stMarkdown p.bv-nobox { margin: 0; font-size: var(--fs-13); color: var(--bv-fg-3); line-height: 1.5; }
.bv-box-src a, .bv-nobox a { color: var(--bv-accent); white-space: nowrap; display: inline-flex; align-items: center; gap: 3px;
  position: relative; }
.bv-box-src a::after, .bv-nobox a::after { content: ""; position: absolute; inset: -4px -2px; }
.st-key-sig_label_body .bv-lede a { position: relative; white-space: nowrap; }
.st-key-sig_label_body .bv-lede a::after { content: ""; position: absolute; inset: -6px -2px; } /* a 28px target in running text */
.st-key-checks { gap: 0 !important; }
.bv-group { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin: 20px 0 2px 0;
  font-size: var(--fs-14); font-weight: 600; color: var(--bv-fg); }
.bv-count { font-size: var(--fs-12); font-weight: 400; color: var(--bv-fg-3); font-variant-numeric: tabular-nums; }
.st-key-checks [data-testid="stElementContainer"]:has(> [data-testid="stCheckbox"]) { width: 100% !important; }
.st-key-checks [data-testid="stCheckbox"] { padding: 7px 0; width: 100%; }
.st-key-checks [data-testid="stCheckbox"] label { width: 100%; }
.st-key-checks [data-testid="stCheckbox"] [data-testid="stWidgetLabel"] { padding-left: 10px; }
.st-key-checks [data-testid="stCheckbox"] [data-testid="stWidgetLabel"] p { max-width: 76ch; line-height: 1.45; }
.st-key-checks [data-testid="stCheckbox"] label em { display: block; margin-top: 2px; font-style: normal; font-size: var(--fs-12);
  line-height: 1.45; color: var(--bv-fg-3); }
.st-key-checks [data-testid="stCheckbox"] [data-testid="stWidgetLabel"] p { text-wrap: pretty; }
.st-key-checks [data-testid="stCheckbox"] label:has(input:checked) p { color: var(--bv-fg-3); }
.st-key-checks [class*="st-key-na_"] p { color: var(--bv-fg-3) !important; }
.bv-checks-total, .stMarkdown p.bv-checks-total { display: none; margin: 0 0 4px 0; font-size: var(--fs-13); font-weight: 500; color: var(--bv-fg);
  font-variant-numeric: tabular-nums; }
@media (max-width: 767px) { .bv-checks-total, .stMarkdown p.bv-checks-total { display: block; } }
.bv-note, .stMarkdown p.bv-note { margin: 16px 0 0 0; font-size: var(--fs-13); line-height: 1.55; color: var(--bv-fg-3); max-width: 76ch; }
.bv-note b { font-weight: 500; color: var(--bv-fg-2); }

/* factors */
.bv-factors, .stMarkdown ul.bv-factors { margin: 0 !important; padding: 0 !important; list-style: none; }
.bv-factors li, .stMarkdown ul.bv-factors li { display: grid; grid-template-columns: minmax(0, 1fr) minmax(96px, 220px) 9.5rem 3.5rem; align-items: center;
  gap: 16px; margin: 0 !important; padding: 8px 0 !important; font-size: var(--fs-14); color: var(--bv-fg); }
/* every factor row is two lines tall whatever its wording, so an edit that swaps a fact never moves the rows below */
.bv-factors li:not(.key), .stMarkdown ul.bv-factors li:not(.key) { box-sizing: border-box; height: 56px; }
.bv-factors li .ph { line-height: 20px; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }
.bv-factors li.key, .stMarkdown ul.bv-factors li.key { padding: 0 0 8px 0 !important; margin-bottom: 4px !important;
  border-bottom: 1px solid var(--bv-line); font-size: var(--fs-12); color: var(--bv-fg-3); }
.bv-factors .scale { display: flex; justify-content: space-between; font-variant-numeric: tabular-nums; }
/* an effect beyond the scale's end gets a small cap at that end */
.bv-axis.over-up::after, .bv-axis.over-down::after { content: ""; position: absolute; top: -3px; width: 2px; height: 14px; background: var(--bv-fg); }
.bv-axis.over-up::after { right: 0; } .bv-axis.over-down::after { left: 0; }
.bv-axis { position: relative; height: 8px; }
.bv-axis::before { content: ""; position: absolute; left: 50%; top: -5px; bottom: -5px; border-left: 1px solid var(--bv-control); }
/* each half is a full-width bar scaled from the centre line: lengths animate on transform, never on layout */
.bv-axis i { position: absolute; top: 0; width: 50%; height: 8px; border-radius: 2px; transform: scaleX(var(--w, 0));
  transition: transform 420ms var(--ease-out); will-change: transform; }
.bv-axis i.up { left: 50%; transform-origin: left center; background: var(--bv-accent); }
.bv-axis i.down { right: 50%; transform-origin: right center; background: #6C87D3; }
.bv-factors .ef { font-size: var(--fs-13); color: var(--bv-fg-2); white-space: nowrap; }
.bv-factors .ef.up, .bv-factors .ef.down { color: var(--bv-fg-2); }
.bv-factors .od { font-size: var(--fs-13); color: var(--bv-fg-3); text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.bv-factors li.key .ef, .bv-factors li.key .od { font-size: var(--fs-12); color: var(--bv-fg-3); }

/* tables written by hand: one rule under the header, rows separated by space alone */
.bv-table, .stMarkdown table.bv-table { width: 100%; border-collapse: collapse; margin: 0; font-size: var(--fs-14); font-variant-numeric: tabular-nums; }
.bv-table tr, .stMarkdown table.bv-table tr { border: 0 !important; background: transparent !important; }
.bv-table th, .bv-table td, .stMarkdown table.bv-table th, .stMarkdown table.bv-table td { border: 0;
  padding: 8px 0; text-align: left; vertical-align: top; background: transparent; font-weight: 400; color: var(--bv-fg); }
.bv-table thead th, .stMarkdown table.bv-table thead th { padding-top: 0; padding-bottom: 8px; border-bottom: 1px solid var(--bv-line);
  font-size: var(--fs-12); font-weight: 400; color: var(--bv-fg-3); }
.bv-table tbody tr:first-child > *, .stMarkdown table.bv-table tbody tr:first-child > * { padding-top: 12px; }
.bv-table tbody th, .stMarkdown table.bv-table tbody th { font-weight: 500; }
.bv-table tbody th small { display: block; margin-top: 1px; font-size: var(--fs-12); font-weight: 400; color: var(--bv-fg-3); }
.bv-table td, .bv-table thead th + th, .stMarkdown table.bv-table td, .stMarkdown table.bv-table thead th + th { text-align: right; white-space: nowrap; padding-left: 24px; }
.bv-table td:nth-child(2), .stMarkdown table.bv-table td:nth-child(2) { font-weight: 400; }
.bv-table.bv-fixed { table-layout: fixed; }
.bv-table.bv-fixed col.c-rate { width: 104px; } .bv-table.bv-fixed col.c-n { width: 136px; }
.bv-table.bv-fixed th.num, .bv-table.bv-fixed td.num, .stMarkdown table.bv-table.bv-fixed th.num, .stMarkdown table.bv-table.bv-fixed td.num {
  text-align: right; padding-left: 16px; padding-right: 0; }
.bv-table.bv-fixed tbody th, .stMarkdown table.bv-table.bv-fixed tbody th { white-space: normal; padding-right: 8px; }
/* reference data: every column the same weight, text left, numbers right, a header that stays while it scrolls */
.bv-table.bv-data th, .bv-table.bv-data td, .stMarkdown table.bv-table.bv-data td { font-size: var(--fs-14); font-weight: 400; padding: 8px 0 8px 20px;
  line-height: 20px; vertical-align: baseline; white-space: nowrap; }
.bv-table.bv-data thead th { font-size: var(--fs-12); }
.bv-table.bv-data tbody th { font-weight: 500; padding-left: 0; white-space: normal; }
.bv-table.bv-data thead th:first-child { padding-left: 0; }
.bv-table.bv-data .num, .stMarkdown table.bv-table.bv-data .num { text-align: right; }
.bv-table.bv-data .txt, .stMarkdown table.bv-table.bv-data .txt { text-align: left; }
.bv-table.bv-data thead th { position: sticky; top: 0; z-index: 1; background: var(--bv-bg); padding-top: 0; }
.bv-table.bv-data tbody tr:first-child > * { padding-top: 10px; }
/* reference tables live in their own region: it scrolls sideways on a narrow screen, so the page never widens */
.bv-scroll { max-width: 100%; overflow-x: auto; overscroll-behavior-x: contain; border-radius: 4px;
  background: linear-gradient(to right, var(--bv-bg) 30%, rgba(255, 255, 255, 0)) left center / 32px 100% no-repeat local,
    linear-gradient(to left, var(--bv-bg) 30%, rgba(255, 255, 255, 0)) right center / 32px 100% no-repeat local,
    radial-gradient(farthest-side at 0 50%, rgba(20, 23, 28, .14), rgba(20, 23, 28, 0)) left center / 10px 100% no-repeat scroll,
    radial-gradient(farthest-side at 100% 50%, rgba(20, 23, 28, .14), rgba(20, 23, 28, 0)) right center / 10px 100% no-repeat scroll; }
.bv-scroll:focus-visible { outline-offset: 0; }
.bv-scroll > .bv-table { min-width: 560px; }
.st-key-sig_table { border: 0 !important; padding: 0 !important; overflow: hidden !important; }
.st-key-sig_table .bv-scroll { height: 444px; overflow: auto; }
.st-key-sig_table .bv-scroll > .bv-table { min-width: 1040px; } /* the reaction column keeps ~220px at any width */
.st-key-sub_table .bv-scroll > .bv-table { min-width: 720px; } /* fixed columns: switching the breakdown moves nothing */
.st-key-sub_table { min-height: 336px; margin-top: 8px; }
.bv-reading, .stMarkdown ul.bv-reading { margin: 20px 0 0 0 !important; padding: 0 0 0 18px !important; }
.bv-reading li, .stMarkdown ul.bv-reading li { margin: 0 0 6px 0 !important; padding: 0 !important; font-size: var(--fs-13); line-height: 1.55; color: var(--bv-fg-2); max-width: 76ch; }
.bv-reading b { font-weight: 600; color: var(--bv-fg); }
[data-testid="stLayoutWrapper"]:has(> .st-key-morelink) { margin-top: 10px; }
.st-key-morelink a[data-testid="stPageLink-NavLink"] { padding: 0; margin: 0; background: transparent !important; gap: 6px; color: var(--bv-accent); }
.st-key-morelink a[data-testid="stPageLink-NavLink"] p { font-size: var(--fs-13); font-weight: 500; color: var(--bv-accent); }
@media (hover: hover) and (pointer: fine) { .st-key-morelink a[data-testid="stPageLink-NavLink"]:hover p { text-decoration: underline; } }

/* ---------- reference pages ---------- */
.bv-ph-t { font-size: var(--fs-20); font-weight: 600; letter-spacing: -.01em; line-height: 1.3; color: var(--bv-fg); text-wrap: balance; }
.bv-ph p, .stMarkdown .bv-ph p { margin: 4px 0 0 0; font-size: var(--fs-14); line-height: 1.55; color: var(--bv-fg-2); max-width: 84ch; }
.bv-h { font-size: var(--fs-16); font-weight: 600; line-height: 1.35; color: var(--bv-fg); text-wrap: balance; }
.bv-h-sm { font-size: var(--fs-14); margin: 18px 0 2px 0; }
.st-key-sig_filters_row { flex-wrap: wrap !important; gap: 12px !important; align-items: flex-end !important; }
.bv-lede, .stMarkdown p.bv-lede { margin: 2px 0 0 0; font-size: var(--fs-13); line-height: 1.55; color: var(--bv-fg-3); max-width: 84ch; }
.bv-answer { padding: 14px 18px; border-radius: 10px; background: var(--bv-bg-subtle); }
.bv-answer p, .stMarkdown .bv-answer p { margin: 0; font-size: var(--fs-14); line-height: 1.6; color: var(--bv-fg); max-width: none; }
.bv-answer p.bv-answer-note, .stMarkdown .bv-answer p.bv-answer-note { margin-top: 6px; font-size: var(--fs-13); line-height: 1.55; color: var(--bv-fg-2); }
.bv-answer strong { font-weight: 600; font-variant-numeric: tabular-nums; }
.bv-tag.quiet { background: transparent; box-shadow: inset 0 0 0 1px var(--bv-line); color: var(--bv-fg-3); }
.bv-rec { display: flex; align-items: center; flex-wrap: wrap; gap: 2px 8px; padding: 6px 0; font-size: var(--fs-13); color: var(--bv-fg); }
.bv-rec p, .stMarkdown .bv-rec p { flex-basis: 100%; margin: 0; font-size: var(--fs-12); color: var(--bv-fg-3); }
.bv-label-text { font-size: var(--fs-13); line-height: 1.6; color: var(--bv-fg); max-width: 75ch; }
.bv-toc ol, .stMarkdown .bv-toc ol { margin: 0 !important; padding: 0 !important; list-style: none; }
.bv-toc li, .stMarkdown .bv-toc li { margin: 0 !important; padding: 0 !important; }
.bv-toc a { display: block; padding: 5px 10px; border-radius: var(--bv-r); font-size: var(--fs-13); color: var(--bv-fg-2); text-decoration: none; }
@media (hover: hover) and (pointer: fine) { .bv-toc a:hover { background: var(--bv-bg-muted); color: var(--bv-fg); } }
[data-testid="stColumn"]:has(.bv-toc) { position: sticky; top: calc(var(--bv-bar) + 22px); align-self: flex-start; }
.st-key-methods h2 { scroll-margin-top: calc(var(--bv-bar) + 16px); margin: 28px 0 6px 0 !important; padding: 0 !important; font-size: var(--fs-16) !important; }
.st-key-methods [data-testid="stMarkdownContainer"] > div:first-child h2 { margin-top: 0 !important; }
.st-key-methods li, .st-key-methods p { max-width: 74ch; font-size: var(--fs-14); line-height: 1.6; color: var(--bv-fg); }
.st-key-methods strong { font-weight: 600; }

.bv-foot { margin: 40px 0 0 0; padding: 16px 0 28px 0; border-top: 1px solid var(--bv-line); }
.bv-foot p, .stMarkdown .bv-foot p { margin: 0; font-size: var(--fs-12); line-height: 1.55; color: var(--bv-fg-3); max-width: 100ch; }
.bv-foot b { font-weight: 500; color: var(--bv-fg-2); }

.bv-jump { display: none; }
/* the cold-start notice floats bottom right like a toast: the page under it never shifts when it goes */
[data-testid="stElementContainer"]:has(.bv-loading) { position: fixed !important; right: 16px; bottom: 16px; z-index: 90; width: auto !important; }
.bv-loading, .stMarkdown p.bv-loading { display: flex; align-items: center; gap: 10px; margin: 0; padding: 10px 14px; border-radius: 10px;
  border: 1px solid var(--bv-line); background: var(--bv-bg); box-shadow: 0 8px 24px rgba(20, 23, 28, .12), 0 1px 2px rgba(20, 23, 28, .06);
  font-size: var(--fs-13); color: var(--bv-fg-2); }
.bv-loading i { width: 14px; height: 14px; border-radius: 50%; border: 2px solid var(--bv-line); border-top-color: var(--bv-accent);
  animation: bv-spin 600ms linear infinite; }
@keyframes bv-spin { to { transform: rotate(360deg); } }

@media (prefers-reduced-motion: reduce) {
  .bv-mv { transition: none; }
  .bv-axis i { transition: none; }
  .bv-loading i { animation-duration: 1800ms; }
  .stButton button:active, .stDownloadButton button:active, [data-testid="stPopoverButton"]:active { transform: none !important; }
}

/* the panes respond to the width they actually get (sidebar open or not), not to the window */
@container panes (max-width: 959px) {
  [data-testid="stLayoutWrapper"]:has(> .st-key-intake) { flex-basis: 312px !important; width: 312px !important; max-width: 312px !important; }
}
@container panes (max-width: 779px) {
  .bv-foot.side { display: none !important; }
  [data-testid="stLayoutWrapper"]:has(> .st-key-foot_short) { display: flex !important; }
  [data-testid="stLayoutWrapper"]:has(> .st-key-intake) { position: static; height: auto; flex: 0 0 100% !important; width: 100% !important;
    max-width: none !important; border-right: 0; border-bottom: 1px solid var(--bv-line); }
  .st-key-intake { overflow: visible; height: auto; padding: 16px 20px 20px 20px; }
  [data-testid="stLayoutWrapper"]:has(> .st-key-report) { flex: 0 0 100% !important; width: 100% !important; }
  .st-key-report { padding: 20px 20px 72px 20px; }
  .bv-jump { display: flex; position: fixed; left: 12px; right: 12px; bottom: 12px; z-index: 50; align-items: center; gap: 10px; padding: 10px 14px;
    border-radius: 10px; background: var(--bv-fg); color: #fff !important; text-decoration: none !important; font-size: var(--fs-13);
    box-shadow: 0 8px 24px rgba(20, 23, 28, .24); max-width: 560px; margin-inline: auto; }
  .bv-jump b { font-weight: 600; } .bv-jump em { margin-left: auto; font-style: normal; font-weight: 500; }
  .bv-jump { flex-direction: column; align-items: stretch; gap: 2px; }
  .bv-jump-t { display: flex; align-items: center; gap: 10px; } .bv-jump-s { font-size: var(--fs-12); opacity: .85; }
}
/* the jump bar centres on the main pane, beside the sidebar or its rail, never under it */
@media (min-width: 768px) {
  .bv-jump { left: calc(var(--bv-side) + 12px) !important; }
  .stApp:has(section[data-testid="stSidebar"][data-collapsed="true"]) .bv-jump { left: calc(var(--bv-rail) + 12px) !important; }
}
/* the intended-use note ends the form at every width: the form's height does not depend on the report, so the note
   never moves when a tab, a case or a checklist changes */
.bv-foot.side { margin-top: 28px; padding-bottom: 8px; }
[data-testid="stLayoutWrapper"]:has(> .st-key-foot_short) { display: none; }
.st-key-foot_short { flex-wrap: wrap !important; gap: 4px 8px !important; margin-top: 20px; }
.st-key-foot_short > div { width: auto !important; flex: 0 1 auto !important; }
.st-key-foot_short > .st-key-foot_more { flex: 0 0 auto !important; } /* the link keeps its full width; the line wraps instead */
.bv-foot-short, .stMarkdown p.bv-foot-short { margin: 0; font-size: var(--fs-12); line-height: 24px; color: var(--bv-fg-3); }
.st-key-foot_more [data-testid="stPopoverButton"] { height: 24px !important; min-height: 0 !important; padding: 0 6px !important; border: 0 !important;
  background: transparent !important; color: var(--bv-accent) !important; }
.st-key-foot_more [data-testid="stPopoverButton"] p { font-size: var(--fs-12) !important; font-weight: 500; color: inherit !important; }
[data-testid="stPopoverBody"]:has(.st-key-foot_more_body) { width: 360px !important; }
.st-key-foot_more_body .bv-foot { margin: 0; padding: 0; border: 0; }
/* (after the base factor rules, so it wins) a narrow report pane stacks each factor (fact and effect, then the bar) so a fact never needs a third line */
@container report (max-width: 700px) {
  .bv-factors li, .stMarkdown ul.bv-factors li { grid-template-columns: minmax(0, 1fr) auto auto; row-gap: 6px; column-gap: 12px; }
  .bv-factors li:not(.key), .stMarkdown ul.bv-factors li:not(.key) { height: 74px; align-content: center; }
  .bv-factors .bv-axis, .bv-factors .scale { grid-column: 1 / -1; grid-row: 2; }
}
/* the top bar and the reference pages respond to the width they actually get, sidebar open or not */
.st-key-topbar { container: topbar / inline-size; }
/* a narrow bar drops the page name before the steps (the sidebar names the page); only a phone drops the steps */
/* the page name leaves the flow (it stays a heading for assistive technology), so its slot and gap free the space */
@container topbar (min-width: 400px) and (max-width: 619px) { .st-key-topbar:has(.bv-steps) [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .bv-crumb) { position: absolute !important; width: 1px !important;
    height: 1px; overflow: hidden; clip-path: inset(50%); }
  [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .bv-steps) { margin-left: auto; } }
/* a narrow bar keeps all three steps by dropping the connector lines; the tier step still fits "Moderate tier" */
@container topbar (max-width: 579px) {
  .bv-steps, .stMarkdown ol.bv-steps { gap: 14px; }
  .bv-steps li + li::before, .bv-steps li:nth-child(2)::after { display: none; }
  .bv-steps li:nth-child(2) { width: 110px; flex-basis: 110px; }
  .bv-steps li:nth-child(3) > span:first-of-type { min-width: 106px; }
}
@container topbar (max-width: 399px) { [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .bv-steps) { display: none; } }
/* 900-1199px: the panes sit side by side, so an opened sidebar overlays the form (the rail keeps its place) and the
   report beside it neither moves nor narrows; below 900px the panes stack and the sidebar takes its width in flow */
@media (min-width: 900px) and (max-width: 1199px) {
  .stApp:has(.st-key-panes) section[data-testid="stSidebar"]:not([data-collapsed="true"]) { position: fixed !important; left: 0; top: 0; bottom: 0; z-index: 100;
    height: 100dvh !important; box-shadow: 0 8px 24px rgba(20, 23, 28, .14), 0 1px 2px rgba(20, 23, 28, .06); }
  .stApp:has(.st-key-panes):has(section[data-testid="stSidebar"]:not([data-collapsed="true"])) [data-testid="stMain"] { margin-left: var(--bv-rail);
    width: calc(100% - var(--bv-rail)) !important; max-width: calc(100% - var(--bv-rail)) !important; flex: 1 1 auto; }
  .stApp:has(.st-key-panes):has(section[data-testid="stSidebar"]:not([data-collapsed="true"])) [data-testid="stSidebarCollapseButton"] { left: calc(var(--bv-side) - 40px); }
  .stApp:has(.st-key-panes):has(section[data-testid="stSidebar"]:not([data-collapsed="true"])) .bv-jump { left: calc(var(--bv-rail) + 12px) !important; }
  /* a drawer reads as one: the page beside it is dimmed, and a tap on the dimmed page closes it */
  .stApp:has(.st-key-panes) section[data-testid="stSidebar"]:not([data-collapsed="true"])::after { content: ""; position: fixed; top: 0; bottom: 0;
    left: var(--bv-side); right: 0; background: rgba(20, 23, 28, .18); cursor: pointer; }
}
.st-key-page { container: page / inline-size; }
/* reference tabs share the height of their tallest panel (measured per layout), so the footer below never moves */
.st-key-model_tabs [data-testid="stTabPanel"] { min-height: 1170px; }
.st-key-sig_tabs [data-testid="stTabPanel"] { min-height: 700px; }
@container page (max-width: 759px) {
  [data-testid="stColumn"]:has(.bv-toc) { position: static !important; } /* stacked above the article: not sticky */
  .st-key-model_tabs [data-testid="stTabPanel"] { min-height: 2090px; }
  .st-key-sig_tabs [data-testid="stTabPanel"] { min-height: 1300px; }
}
@container page (max-width: 759px) {
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]) { flex-direction: column !important; gap: 24px !important; }
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]) > [data-testid="stColumn"] { width: 100% !important; flex: 1 1 100% !important; min-width: 0 !important; }
}
/* 768-899px: the sidebar sits in flow, so the bar and the stacked panes use one geometry in both states: the page name
   is read from the sidebar, the steps are compact, and the stacked content keeps one width */
@media (min-width: 768px) and (max-width: 899px) {
  .st-key-topbar:has(.bv-steps) [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .bv-crumb) { position: absolute !important; width: 1px !important;
    height: 1px; overflow: hidden; clip-path: inset(50%); }
  [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .bv-steps) { margin-left: auto; }
  .bv-steps, .stMarkdown ol.bv-steps { gap: 14px; }
  .bv-steps li + li::before, .bv-steps li:nth-child(2)::after { display: none; }
  .bv-steps li:nth-child(2) { width: 110px; flex-basis: 110px; }
  .bv-steps li:nth-child(3) > span:first-of-type { min-width: 106px; }
  .st-key-topbar { padding-left: 48px !important; }
  .st-key-intake > div, .st-key-report > div { max-width: 464px !important; margin-inline: auto !important; width: 100%; }
  /* the View result bar sits on the report column in both states */
  :is(.stApp, .stApp:has(section[data-testid="stSidebar"][data-collapsed="true"])) .bv-jump { left: calc(var(--bv-side) + 20px) !important;
    right: auto !important; width: 464px; max-width: 464px; margin: 0 !important; }
  /* collapsed, the content keeps the left edge it has with the sidebar open: one origin in both states */
  .stApp:has(section[data-testid="stSidebar"][data-collapsed="true"]) :is(.st-key-intake, .st-key-report) > div {
    margin-left: calc(var(--bv-side) - var(--bv-rail)) !important; margin-right: auto !important; }
  /* the narrow-pane rules apply in both states here, whatever width the pane itself has */
  .bv-rh p, .stMarkdown .bv-rh p { height: 42px; white-space: normal; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
  .bv-factors li, .stMarkdown ul.bv-factors li { grid-template-columns: minmax(0, 1fr) auto auto; row-gap: 6px; column-gap: 12px; }
  .bv-factors li:not(.key), .stMarkdown ul.bv-factors li:not(.key) { height: 74px; align-content: center; }
  .bv-factors .bv-axis, .bv-factors .scale { grid-column: 1 / -1; grid-row: 2; }
  .bv-steps, .stMarkdown ol.bv-steps { gap: 10px; }
}
@media (max-width: 767px) {
  .bv-table.bv-fixed col.c-rate { width: 64px; } .bv-table.bv-fixed col.c-n { width: 96px; }
  .bv-table.bv-fixed td.num { white-space: normal; }
  /* 32px touch targets around the small help marks and checkbox rows */
  [data-testid="stTooltipHoverTarget"] > button { position: relative; }
  [data-testid="stTooltipHoverTarget"] > button::after { content: ""; position: absolute; inset: -7px; }
  .st-key-intake [data-testid="stCheckbox"] label { min-height: 32px; align-items: center; }
  [class*="st-key-in_cm_"], .st-key-other_bio_derived_view, .st-key-in_onc, .st-key-onc_derived_view { min-height: 32px !important; }
  [data-testid="stSidebarCollapseButton"] { position: absolute; left: auto; right: 10px; top: 14px; }
  [data-testid="stExpandSidebarButton"] { left: 12px; }
  .st-key-topbar { padding: 0 12px 0 48px; }
  [data-testid="stElementContainer"]:has(.bv-steps) { display: none; }
  .st-key-panes { flex-direction: column !important; }
  [data-testid="stLayoutWrapper"]:has(> .st-key-intake) { position: static; height: auto; flex: 0 0 auto !important; width: 100% !important;
    max-width: none !important; border-right: 0; border-bottom: 1px solid var(--bv-line); }
  .st-key-intake { overflow: visible; height: auto; padding: 16px 16px 20px 16px; }
  [data-testid="stLayoutWrapper"]:has(> .st-key-report) { width: 100% !important; flex: 0 0 auto !important; }
  .st-key-report, .st-key-page { padding: 20px 16px 72px 16px; }
  .bv-result { padding: 16px 16px 14px 16px; }
  .bv-factors li, .stMarkdown ul.bv-factors li { grid-template-columns: minmax(0, 1fr) auto auto; row-gap: 6px; column-gap: 12px; }
  .bv-factors li:not(.key), .stMarkdown ul.bv-factors li:not(.key) { height: 74px; align-content: center; }
  .bv-factors .bv-axis, .bv-factors .scale { grid-column: 1 / -1; grid-row: 2; }
  .bv-jump { display: flex; position: fixed; left: 12px; right: 12px; bottom: 12px; z-index: 50; align-items: center; gap: 10px; padding: 10px 14px;
    border-radius: 10px; background: var(--bv-fg); color: #fff !important; text-decoration: none !important; font-size: var(--fs-13);
    box-shadow: 0 8px 24px rgba(20, 23, 28, .24); }
  .bv-jump b { font-weight: 600; } .bv-jump em { margin-left: auto; font-style: normal; font-weight: 500; }
  .bv-jump { flex-direction: column; align-items: stretch; gap: 2px; }
  .bv-jump-t { display: flex; align-items: center; gap: 10px; } .bv-jump-s { font-size: var(--fs-12); opacity: .85; }
  :root { timeline-scope: --bv-result; }
  .bv-result { view-timeline: --bv-result block; }
  @supports (animation-timeline: view()) {
    .bv-jump { animation: bv-jump-hide linear both; animation-timeline: --bv-result; animation-range: entry 0% exit 100%; }
    @keyframes bv-jump-hide { 0% { opacity: 1; } 5%, 95% { opacity: 0; visibility: hidden; } 100% { opacity: 1; } }
  }
}
"""

STYLESHEET = (
    "<style>"
    + _CSS.replace("__PANEL_CLOSE__", mask("panel-left-close"))
    .replace("__PANEL__", mask("panel-left"))
    .replace("__ICON_KEYS__", _icon_keys)
    .replace("__ICON_RULES__", _icon_rules)
    .replace("__CASE_RULES__", _case_rules)
    .replace("__SLOT__", _SLOT)
    + "</style>"
)

#: On a narrow window the sidebar starts as the rail, once per browser tab; after that the choice is the visitor's.
SCRIPT = """
<script>
(function () {
  try {
    var w = window.parent, doc = w.document;
    /* first load: mark the document ready once the page is complete, so it appears in one frame */
    if (!w.__bvReady) {
      w.__bvReady = true;
      var ready = function () {
        if (!doc.querySelector(".bv-end")) return false;
        var sk = doc.querySelectorAll('[data-testid="stSkeleton"]');
        for (var i = 0; i < sk.length; i++) { if (!sk[i].closest("[hidden]")) return false; }
        if (doc.querySelector(".st-key-panes") && !(doc.querySelector(".st-key-in_biologic input") &&
            doc.querySelector(".st-key-export button") && doc.querySelector(".st-key-in_nconc input"))) return false;
        if (doc.querySelector(".st-key-sig_drug") && !doc.querySelector(".st-key-landscape .main-svg")) return false;
        if (doc.querySelector(".st-key-model_tabs") && !doc.querySelector(".st-key-tiers .main-svg")) return false;
        /* every chart on screen (not those in a closed tab) has drawn */
        var ch = doc.querySelectorAll('[data-testid="stPlotlyChart"]');
        for (var j = 0; j < ch.length; j++) { if (ch[j].offsetParent !== null && !ch[j].querySelector(".main-svg")) return false; }
        return true;
      };
      var obsReady = new w.MutationObserver(function () {
        if (ready()) { obsReady.disconnect(); w.requestAnimationFrame(function () { doc.documentElement.setAttribute("data-bv-ready", ""); }); }
      });
      if (ready()) doc.documentElement.setAttribute("data-bv-ready", "");
      else obsReady.observe(doc.body, { subtree: true, childList: true });
    }
    /* an opened sidebar that overlays the page (phones, and 900-1199px on the triage report) behaves as a modal
       drawer: the page behind is inert, focus moves into the drawer, Escape or a tap beside it closes it, and so does
       picking a case, a new report or a page; closing hands focus back to the menu button */
    if (!w.__bvDrawer) {
      w.__bvDrawer = true;
      var modal = function () { return w.innerWidth < 768 || (w.innerWidth >= 900 && w.innerWidth < 1200 && !!doc.querySelector(".st-key-panes")); };
      var side = function () { return doc.querySelector('section[data-testid="stSidebar"]'); };
      var open = function () { var s = side(); return !!(s && s.getAttribute("data-collapsed") !== "true"); };
      var collapse = function () { var c = doc.querySelector('[data-testid="stSidebarCollapseButton"] button'); if (c) c.click(); };
      var wasOpenModal = false;
      var sync = function () {
        var m = doc.querySelector('[data-testid="stMain"]');
        if (!m) return;
        var on = modal() && open();
        if (on && !m.hasAttribute("inert")) m.setAttribute("inert", "");
        if (!on && m.hasAttribute("inert")) m.removeAttribute("inert");
        if (on && !wasOpenModal) {  /* after the drawer has painted, or the focus call is ignored */
          setTimeout(function () {
            var s2 = side(), c = doc.querySelector('[data-testid="stSidebarCollapseButton"] button');
            var target = c && c.offsetParent !== null ? c : (s2 && s2.querySelector("button, a[href]"));
            if (target && target.focus) target.focus();
          }, 120);
        }
        if (!on && wasOpenModal) {
          var b = doc.querySelector('[data-testid="stExpandSidebarButton"]'); if (b && b.focus) b.focus();
        }
        wasOpenModal = on;
      };
      doc.addEventListener("click", function (e) {
        var t = e.target.closest && e.target.closest('section[data-testid="stSidebar"] [class*="st-key-vig_"] button, ' +
          'section[data-testid="stSidebar"] .st-key-new_report button, section[data-testid="stSidebar"] .st-key-undo_side button, ' +
          'section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]');
        if (t && modal() && open()) setTimeout(collapse, 60);
        var s = side();
        if (s && e.target === s && modal() && open() && e.clientX > s.getBoundingClientRect().right) collapse();
      }, true);
      /* remember which popover button opened the open popover, to hand focus back to it */
      doc.addEventListener("pointerdown", function (e) {
        var b = e.target.closest && e.target.closest('[data-testid="stPopoverButton"]'); if (b) w.__bvPopTrigger = b;
      }, true);
      doc.addEventListener("keydown", function (e) {
        var b = (e.key === "Enter" || e.key === " ") && e.target.closest && e.target.closest('[data-testid="stPopoverButton"]');
        if (b) w.__bvPopTrigger = b;
      }, true);
      doc.addEventListener("keydown", function (e) {
        if (!(modal() && open())) return;
        if (e.key === "Escape") {
          /* an open popover or menu inside the drawer takes the first Escape and hands focus back to its trigger;
             the next one closes the drawer */
          var pop = doc.querySelector('[data-testid="stPopoverBody"], [role="listbox"]');
          if (pop) {
            var trig = w.__bvPopTrigger;
            setTimeout(function () {
              if (trig && trig.isConnected && !doc.querySelector('[data-testid="stPopoverBody"]')) trig.focus();
            }, 60);
            return;
          }
          e.preventDefault(); collapse(); return;
        }
        if (e.key !== "Tab") return;
        /* Tab and Shift+Tab wrap inside the open drawer */
        var s = side();
        var items = [].slice.call(s.querySelectorAll('button, a[href], input, [tabindex]:not([tabindex="-1"])'))
          .filter(function (el) { return el.offsetParent !== null && !el.disabled; });
        if (!items.length) return;
        var first = items[0], last = items[items.length - 1], here = doc.activeElement;
        if (e.shiftKey && (here === first || !s.contains(here))) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && (here === last || !s.contains(here))) { e.preventDefault(); first.focus(); }
      }, true);
      new w.MutationObserver(sync).observe(doc.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["data-collapsed"] });
      w.addEventListener("resize", sync);
      sync();
    }
    /* a closed phone drawer is off screen: keep it out of the focus order, and hand focus back to the menu button */
    if (!w.__bvPhoneDrawer) {
      w.__bvPhoneDrawer = true;
      var wasOpen = null;
      var phone = function () {
        var s = doc.querySelector('section[data-testid="stSidebar"]');
        if (!s) return;
        var closed = w.innerWidth < 768 && s.getAttribute("data-collapsed") === "true";
        if (closed && !s.hasAttribute("inert")) s.setAttribute("inert", "");
        if (!closed && s.hasAttribute("inert")) s.removeAttribute("inert");
        var isOpen = s.getAttribute("data-collapsed") !== "true";
        if (w.innerWidth < 768 && wasOpen === true && !isOpen) {
          var b = doc.querySelector('[data-testid="stExpandSidebarButton"]'); if (b && b.focus) b.focus();
        }
        wasOpen = isOpen;
      };
      new w.MutationObserver(phone).observe(doc.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["data-collapsed"] });
      w.addEventListener("resize", phone);
      phone();
    }
    /* a field the app rejects is marked invalid for assistive technology and pointed at its explanation */
    if (!w.__bvInvalid) {
      w.__bvInvalid = true;
      var invalid = function () {
        ["in_age", "in_weight", "in_ntb", "in_nconc"].forEach(function (k) {
          var i = doc.querySelector(".st-key-" + k + " input");
          if (!i) return;
          var bad = !!doc.querySelector(".bv-bad-" + k);
          var desc = k === "in_nconc" && doc.getElementById("bv-count-error") ? "bv-count-error" : "bv-field-error";
          if (bad) {
            if (i.getAttribute("aria-invalid") !== "true") i.setAttribute("aria-invalid", "true");
            if (i.getAttribute("aria-describedby") !== desc) i.setAttribute("aria-describedby", desc);
          } else if (i.hasAttribute("aria-invalid")) {
            i.removeAttribute("aria-invalid"); i.removeAttribute("aria-describedby");
          }
        });
      };
      new w.MutationObserver(invalid).observe(doc.body, { subtree: true, childList: true });
      invalid();
    }
    /* changing report tabs never shortens the page under the reader: the tabs keep the tallest height seen for this
       report, so the scroll position is never clamped */
    if (!w.__bvTabs) {
      w.__bvTabs = true;
      /* tabs switch on press (pointer down) or arrow keys, before any click: hold the height first */
      var hold = function (e) {
        var tab = e.target.closest && e.target.closest('.st-key-report_tabs [role="tab"], .st-key-report_tabs [role="tablist"]');
        if (!tab) return;
        var t = tab.closest(".st-key-report_tabs");
        var h = t.getBoundingClientRect().height;
        if (h > (parseFloat(t.style.minHeight) || 0)) t.style.minHeight = Math.ceil(h) + "px";
      };
      doc.addEventListener("pointerdown", hold, true);
      doc.addEventListener("keydown", hold, true);
    }
    /* the active page link is marked for assistive technology, not only by its fill */
    if (!w.__bvCurrent) {
      w.__bvCurrent = true;
      var mark = function () {
        doc.querySelectorAll('[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]').forEach(function (a) {
          var on = !!a.closest('[class*="st-key-nav_"][class*="_on"]');
          if (on && a.getAttribute("aria-current") !== "page") a.setAttribute("aria-current", "page");
          if (!on && a.hasAttribute("aria-current")) a.removeAttribute("aria-current");
        });
      };
      mark();
      new w.MutationObserver(mark).observe(doc.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["class"] });
    }
  } catch (e) {}
  try {
    var w = window.parent, store = w.sessionStorage;
    if (store.getItem("bv-sidebar-init")) return;
    var doc = w.document, tries = 0;
    var timer = setInterval(function () {
      var side = doc.querySelector('section[data-testid="stSidebar"]');
      if (side || ++tries > 40) {
        clearInterval(timer);
        store.setItem("bv-sidebar-init", "1");
        if (side && side.getAttribute("data-collapsed") !== "true" && w.innerWidth < 1200 && w.innerWidth >= 768) {
          var btn = doc.querySelector('[data-testid="stSidebarCollapseButton"] button');
          if (btn) btn.click();
        }
      }
    }, 50);
  } catch (e) {}
})();
</script>
"""
