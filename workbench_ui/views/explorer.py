"""2. Drawing Explorer: large interactive viewer with the PDF's actual layers (optional content groups)."""
from __future__ import annotations

import streamlit as st

from workbench_ui import state
from workbench_ui.viewer import viewer
from workbench_ui.views import workspace as W

S = state.S


def render():
    W.header('Drawing Explorer', 'Original drawing · read-only')
    state.require_documents()
    d = state.drawing()
    layers = d.layers()
    ids = [l['id'] for l in layers]
    names = {l['id']: l['name'] for l in layers}
    hidden = set(state.keep('exp_hidden', [l['id'] for l in layers if not l['visible']]))
    canvas, side = W.frame()
    with side:
        W.panel_heading('Layers', 'The layers stored in the PDF. Visibility changes affect this view only; the PDF '
                        'is not modified.')
        with W.scroll():
            iso = st.selectbox('Isolate one layer', ids, index=None, format_func=names.get,
                               placeholder='Choose a layer…', key=state.wkey('exp_iso'),
                               on_change=state.synced('exp_iso'))
            if st.button('Show only this layer', disabled=iso is None, use_container_width=True):
                S['exp_hidden'] = [i for i in ids if i != iso]
                st.rerun()
            W.section('Visible layers', f'{len(ids) - len(hidden)} of {len(ids)}')
            new_hidden = []
            for l in sorted(layers, key=lambda l: l['name'].lower()):
                on = st.checkbox(l['name'], value=l['id'] not in hidden,
                                 key=f"exp_l_{l['id']}_{'-'.join(map(str, sorted(hidden)))}")
                if not on:
                    new_hidden.append(l['id'])
            if set(new_hidden) != hidden:
                S['exp_hidden'] = new_hidden
                st.rerun()
        with W.footer():
            b1, b2 = st.columns(2, gap='small')
            if b1.button('Show all', use_container_width=True, type='primary' if hidden else 'secondary'):
                S['exp_hidden'] = []
                st.rerun()
            if b2.button('Hide all', use_container_width=True):
                S['exp_hidden'] = list(ids)
                st.rerun()
    with canvas:
        W.canvas_heading('Drawing', f'{len(ids) - len(hidden)} of {len(ids)} layers visible')
        viewer('explorer', d.render(tuple(sorted(hidden)), scale=3.0), [], focus=state.focus_for('explorer'),
               height=W.CANVAS_HEIGHT, min_height=330, studio=True)
        W.canvas_foot(f'{len(ids)} layers read from the PDF · Hidden layers are hidden in this view only')
