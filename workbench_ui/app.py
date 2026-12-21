"""TENOVA P&ID Engineering Workbench — management demonstration (SIMULATED approvals; not for engineering use).

Start with workbench_ui/run.sh (sets the theme and TENOVA_SIMULATED_DEMO=enabled; refuses TENOVA_LIVE_CORRECTION).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

import os  # noqa: E402

# Documents load from the sidebar. In the demonstration they load automatically, so it starts collapsed (the
# drawing gets the width); otherwise it starts open on the Load and analyse button.
autoload = os.environ.get('TENOVA_WORKBENCH_AUTOLOAD') == '1'
st.set_page_config(page_title='TENOVA | P&ID Engineering Workbench', layout='wide',
                   initial_sidebar_state='collapsed' if autoload else 'expanded')

from workbench_ui import state, theme as T  # noqa: E402
from workbench_ui.views import library, explorer, recognition, pipelines, validation, studio_visual as studio  # noqa: E402

T.setup()
state.guard()

PAGES = {
    'library': st.Page(library.render, title='Symbol Library', icon=':material/category:', url_path='symbols', default=True),
    'explorer': st.Page(explorer.render, title='Drawing Explorer', icon=':material/layers:', url_path='drawing'),
    'recognition': st.Page(recognition.render, title='Component Recognition', icon=':material/frame_inspect:',
                           url_path='recognition'),
    'pipelines': st.Page(pipelines.render, title='Pipeline Explorer', icon=':material/timeline:', url_path='pipelines'),
    'validation': st.Page(validation.render, title='Engineering Validation', icon=':material/fact_check:',
                          url_path='validation'),
    'studio': st.Page(studio.render, title='Correction Studio', icon=':material/build:', url_path='correction'),
}
state.PAGES.clear()
state.PAGES.update(PAGES)

svg = lambda x: 'data:image/svg+xml;utf8,' + x.replace('#', '%23')
st.logo(svg(T.logo_svg()), size='large', icon_image=svg(T.logo_svg(compact=True)))
nav = st.navigation(list(PAGES.values()), position='top')
# Every workspace carries the Demo mode indicator in its header (views/workspace.py, studio_visual._header) in place
# of the former banner; document hashes sit in a collapsed Document details section.
state.sidebar(compact=True)
nav.run()
