"""BioVigil AI - severe-report triage for autoimmune biologics.

Run with:  uv run streamlit run app.py

The triage report (``views/triage.py``) is the product. Safety signals, model
evidence and data & methods are reference pages one click away in the sidebar.
"""

from __future__ import annotations

import base64
import time

import streamlit as st

from biovigil.app import intake
from biovigil.app.data_loader import find_brand_image
from biovigil.app.shell import html, is_warm, keep_form_state, mark_warm, mount_topbar, sidebar
from biovigil.app.theme import SCRIPT, STYLESHEET

ICON_PATH = find_brand_image("icon")

st.set_page_config(
    page_title="BioVigil AI: triage report",
    page_icon=str(ICON_PATH) if ICON_PATH else ":material/health_and_safety:",
    layout="wide",
    initial_sidebar_state="auto",
)
with st.container(key="boot"):
    html(STYLESHEET)
    st.html(SCRIPT, unsafe_allow_javascript=True)
# The stylesheet arrives as raw HTML, whose renderer the browser loads on demand. On a session's first run, give it a
# moment before anything else is sent, so the first frame the visitor sees is already styled and settled.
if not st.session_state.get("_styled"):
    time.sleep(0.35)
    st.session_state["_styled"] = True
keep_form_state()
intake.ensure_started()

PAGES = {
    "triage": st.Page("views/triage.py", title="Triage report", default=True),
    "signals": st.Page("views/signals.py", title="Safety signals", url_path="signals"),
    "model": st.Page("views/model.py", title="Model evidence", url_path="model"),
    "methods": st.Page("views/methods.py", title="Data & methods", url_path="methods"),
}
page = st.navigation(list(PAGES.values()), position="hidden")

# a case or a new report chosen in the sidebar always opens on the triage report
if st.session_state.pop("_goto_triage", False) and page.title != PAGES["triage"].title:
    st.switch_page(PAGES["triage"])


@st.cache_data(show_spinner=False)
def _img_b64(path: str) -> str:
    with open(path, "rb") as fh:
        return base64.b64encode(fh.read()).decode()


def brand_mark() -> str:
    if ICON_PATH:
        return f'<img src="data:image/png;base64,{_img_b64(str(ICON_PATH))}" alt="" width="28" height="28"/>'
    return ('<svg viewBox="0 0 52 52" width="28" height="28" aria-hidden="true"><rect width="52" height="52" '
            'rx="12" fill="#fff"/><path d="M14 11 L23 24 L23 41" stroke="#1E3A8A" stroke-width="5" fill="none" '
            'stroke-linecap="round"/><path d="M38 11 L29 24 L29 41" stroke="#0891B2" stroke-width="5" '
            'fill="none" stroke-linecap="round"/></svg>')


sidebar(PAGES, page, brand_mark())
mount_topbar(page.title)

# the first run after the server starts imports the model stack: say so instead of showing a blank page
loading = st.empty()
if not is_warm():
    loading.markdown('<p class="bv-loading" role="status"><i aria-hidden="true"></i>Loading the triage model…</p>',
                     unsafe_allow_html=True)
page.run()
loading.empty()
mark_warm()
# the last element of every page: the stylesheet keeps the page hidden until it has arrived (and no widget is still
# loading), so the first visible frame is the whole page, settled
html('<span class="bv-end" aria-hidden="true"></span>')
