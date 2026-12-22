"""Shared workspace frame in the Correction Studio design: header with the Demo mode indicator, a fixed-height drawing
card and a side panel whose primary actions stay visible without scrolling. Display only: no analysis here."""
from __future__ import annotations

import streamlit as st

from workbench_ui import design, state, theme as T, workspace_theme

S = state.S
CANVAS_HEIGHT = 'calc(100dvh - 292px)'      # drawing card minus its heading row and foot (as in the Studio)


def demo_status():
    """Demonstration status and limitations: the disclosure that replaces the banner (header Demo mode indicator)."""
    approvals = ('Simulated approvals enabled (demo operator)' if state.simulation_enabled()
                 else 'Read-only: simulated approvals off')
    st.markdown('<div class="ws-demo-status"><ul>'
                '<li><b>SIMULATED DEMONSTRATION</b> · not for engineering use</li>'
                '<li><span class="off">Production correction disabled</span></li>'
                '<li><span class="open">Independent review C-01 open</span></li>'
                f'<li>{approvals}</li>'
                '<li>Original drawing never modified · corrections use a disposable working copy</li>'
                '</ul></div>', unsafe_allow_html=True)
    st.markdown('**Limitations**')
    st.markdown('\n'.join(f'- {t}' for t in T.LIMITATIONS))


def header(title, context, refreshed=False):
    """Page heading (30 px), the drawing and its state, and the Demo mode indicator at the right. refreshed=True
    applies the refreshed CAD-style design (workbench_ui/design.py) on this page."""
    workspace_theme.setup()
    if refreshed:
        design.setup()
    with st.container(key='ws_header'):
        head, mode = st.columns([8.9, 1.4], vertical_alignment='center', gap='small')
        name = S.get('ev_inputs', {}).get('drawing', {}).get('name')
        head.markdown(f'<h1 class="ws-heading">{T.esc(title)}</h1>'
                      f'<div class="ws-subtitle">{T.esc(name or "No drawing loaded")}<span class="dot">•</span>'
                      f'{T.esc(context)}</div>', unsafe_allow_html=True)
        with mode, st.container(key='ws_demo'):
            with st.popover('● Demo mode', use_container_width=True):
                demo_status()


def frame():
    """(drawing card, side panel) containers, side by side at the Studio's proportions."""
    with st.container(key='ws_body'):
        left, right = st.columns([2.15, 1], gap='medium')
        canvas = left.container(key='ws_canvas')
        side = right.container(key='ws_side')
    return canvas, side


def page():
    """Single fixed-height card with its own scrolling (workspaces without a drawing)."""
    return st.container(key='ws_page')


def panel_heading(title, desc=''):
    st.markdown(f'<div class="ws-panel-heading"><h2 class="ws-panel-title">{T.esc(title)}</h2>'
                + (f'<div class="ws-panel-desc">{desc}</div>' if desc else '') + '</div>', unsafe_allow_html=True)


def section(title, note=''):
    st.markdown(f'<div class="ws-section">{T.esc(title)}' + (f' <span>· {T.esc(note)}</span>' if note else '')
                + '</div>', unsafe_allow_html=True)


def scroll():
    """Scrolling middle of the side panel."""
    return st.container(key='ws_scroll')


def footer():
    """Bottom of the side panel: always visible."""
    return st.container(key='ws_footer')


def canvas_heading(title, state_text, controls=()):
    """Drawing card heading row. `controls`: relative widths of extra columns, returned for the caller to fill."""
    with st.container(key='ws_view'):
        cols = st.columns([1.9, *controls], gap='small', vertical_alignment='center')
        cols[0].markdown(f'<div class="ws-view-heading"><h2 class="ws-panel-title">{T.esc(title)}</h2>'
                         f'<div class="ws-document-state"><span class="state-dot"></span>{T.esc(state_text)}</div></div>',
                         unsafe_allow_html=True)
    return cols[1:]


def canvas_foot(text='Layered vector PDF · Display overlays do not modify the drawing'):
    st.markdown(f'<div class="ws-canvas-foot">{T.esc(text)}</div>', unsafe_allow_html=True)


def tiles(items):
    """Compact summary tiles: (number, label, colour)."""
    st.markdown('<div class="ws-tiles">' + ''.join(
        f'<div class="ws-tile" style="border-top-color:{c}"><div class="n">{T.esc(n)}</div>'
        f'<div class="l">{T.esc(lbl)}</div></div>' for n, lbl, c in items) + '</div>', unsafe_allow_html=True)
