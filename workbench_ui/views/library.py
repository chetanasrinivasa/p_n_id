"""1. Symbol Library: the actual legend symbols, with instance counts in the loaded drawing and support status."""
from __future__ import annotations

import streamlit as st

from workbench_ui import adapter as A, state, theme as T
from workbench_ui.views.common import b64
from workbench_ui.views import workspace as W


def _support(r):
    if r['replacement_target_supported']:
        return T.chip('Recognition + replacement', T.TEAL)
    if r['recognition_supported']:
        return T.chip('Recognition only', T.AMBER)
    return T.chip('Reference negative', T.GREY)


def render():
    W.header('Symbol Library', 'Legend symbols extracted from the project legend sheet')
    state.require_documents()
    d = state.drawing()
    inv = d.legend_inventory()
    src = inv['source']
    with W.page():
        W.panel_heading('Legend symbols', f'Source: <b>{T.esc(src["document"])}</b>, “{T.esc(src["panel"])}” panel '
                        f'(sheet {src["page"] + 1}). Each card shows the symbol exactly as drawn on the legend sheet and '
                        f'how many instances were recognised in <b>{T.esc(state.S["ev_inputs"]["drawing"]["name"])}</b>.')
        rows = inv['components']
        for start in range(0, len(rows), 3):
            cols = st.columns(3, gap='medium')
            for col, r in zip(cols, rows[start:start + 3]):
                with col, st.container(border=True):
                    n, amb, rej = r['recognized_instance_count'], r['ambiguous_instance_count'], r['rejected_lookalike_count']
                    extra = []
                    if amb:
                        extra.append(f'{amb} ambiguous')
                    if rej:
                        extra.append(f'{rej} rejected look-alike' + ('s' if rej > 1 else ''))
                    count = (f'<b>{n}</b> confirmed in this drawing' + (f' · {", ".join(extra)}' if extra else '')
                             if n or extra else '<b>0</b> · not present in this drawing')
                    st.markdown(
                        f'<div class="ws-sym"><img src="{b64(r["preview_png"])}" alt="{T.esc(r["display_name"])}"/></div>'
                        f'<div class="ws-sym-name">{T.esc(r["display_name"])}</div>'
                        f'<div class="ws-sym-src">Legend: “{T.esc(r["legend_label"])}” · '
                        f'{T.esc(src["document"].split("DOINA-")[-1])}</div>'
                        f'<div class="ws-sym-count">{count}</div>{_support(r)}',
                        unsafe_allow_html=True)
                    total = n + amb + rej
                    if st.button(f'View instances ({total})' if total else 'Open in Component Recognition',
                                 key=f'lib_{r["type_id"]}', use_container_width=True,
                                 type='primary' if total else 'secondary'):
                        state.go('recognition', rec_type=r['type_id'], sel_instance=None)
        others = inv['unextracted']
        if others:
            W.panel_heading('Other legend entries', 'Shown as drawn on the legend sheet; not extracted, not '
                            'recognised and not available as replacements.')
            cols = st.columns(4, gap='small')
            for k, u in enumerate(others):
                with cols[k % 4], st.container(border=True):
                    st.markdown(f'<div class="ws-sym sm"><img src="{b64(u["crop_png"])}" '
                                f'alt="{T.esc(u["display_name"])}"/></div>'
                                f'<div class="ws-sym-name sm">{T.esc(u["display_name"])}</div>'
                                f'{T.chip("Not extracted", T.GREY)}', unsafe_allow_html=True)
        with st.expander('Coverage and limitations of the legend inventory'):
            cov = inv['coverage']
            st.markdown(f"- Configured legend references: **{cov['configured_reference_count']}** "
                        f"(recognised types: {', '.join(A.type_label(t) for t in cov['supported_type_ids'])}).\n"
                        "- Check and plug valves are reference negatives: they are used to reject look-alikes and are "
                        "neither recognised nor inserted.\n"
                        "- Actuator and generic symbol panels of the legend sheet are not extracted.\n"
                        "- Instance counts are recognition results on this drawing, not verified detection accuracy.")
