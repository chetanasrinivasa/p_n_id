"""3. Component Recognition: recognised instances of a component type, linked between drawing and table."""
from __future__ import annotations

import streamlit as st

from workbench_ui import adapter as A, state, theme as T
from workbench_ui.viewer import viewer
from workbench_ui.views.common import LEGEND_RECOG, halo, instance_label, instance_shape, port_shapes
from workbench_ui.views.common_table import selectable_table
from workbench_ui.views import workspace as W

S = state.S
ORDER = ['butterfly', 'ball', 'gate', 'globe', 'check', 'plug', 'actuated_valve_body']


def render():
    W.header('Component Recognition', 'Recognised instances, linked between drawing and table')
    state.require_documents()
    d = state.drawing()
    inst = d.instances()
    counts = d.type_counts()
    types = [t for t in ORDER if t in counts or t in d.lib.by_type] + sorted(set(counts) - set(ORDER) - {'unknown'})
    keep_type = state.keep('rec_type', 'butterfly')
    if keep_type not in types:
        S['rec_type'] = keep_type = types[0]

    def fmt(t):
        n = sum(v for k, v in counts.get(t, {}).items() if k != 'unknown')
        return f'{A.type_label(t)} ({n})'

    canvas, side = W.frame()
    with canvas:      # drawing-card heading first: its display toggles decide what the panel and drawing show
        t1, t2, t3 = W.canvas_heading('Drawing', 'Original drawing · click a component to select it', (0.55, 0.75, 0.6))
        show_ids = t1.toggle('IDs', value=state.keep('rec_ids', True), key='_t_rec_ids')
        show_hl = t2.toggle('Highlights', value=state.keep('rec_hl', True), key='_t_rec_hl')
        show_ports = t3.toggle('Ports', value=state.keep('rec_ports', False), key='_t_rec_ports')
        S['rec_ids'], S['rec_hl'], S['rec_ports'] = show_ids, show_hl, show_ports
    sel_inst = None
    with side:
        W.panel_heading('Components', 'Select a type, then a row or a component on the drawing.')
        with W.scroll():
            typ = st.selectbox('Component type', types, format_func=fmt, key=state.wkey('rec_type'),
                               on_change=state.synced('rec_type'))
            sym = d.lib.by_type.get(typ)
            if sym is not None:
                st.caption(f"Legend reference: “{sym.legend_label}”"
                           + ('' if sym.supported else ' · reference negative (look-alikes are rejected, not recognised)'))
            mine = sorted([i for i in inst if i['type_id'] == typ],
                          key=lambda i: (i['recognition_status'] != 'classified', i['valve_number'] is None,
                                         i['valve_number'] or '', i['instance_id']))
            sel = S.get('sel_instance')
            if not mine:
                T.empty(f'No {A.type_label(typ).lower()} instances', 'This legend symbol was not recognised in the '
                        'loaded drawing.')
            else:
                n_c = sum(i['recognition_status'] == 'classified' for i in mine)
                st.markdown(T.chip(f'{n_c} confirmed', T.TEAL) + ' ' +
                            (T.chip(f'{len(mine) - n_c} ambiguous / rejected', T.AMBER) if len(mine) > n_c else ''),
                            unsafe_allow_html=True)
                rows = []
                for i in mine:
                    a = i['pipeline_association'] or {}
                    rows.append({'ID': i['valve_number'] or '—', 'Type': A.type_label(i['type_id']).replace(' valve', ''),
                                 'Recognition': T.RECOG.get(i['recognition_status'], (i['recognition_status'],))[0],
                                 'Pipeline': A.line_name(a) or A.ASSOC_LABEL.get(a.get('state'), '—'),
                                 'Instance': i['instance_id']})
                picked = selectable_table(f'rec_tbl_{typ}', rows, [i['instance_id'] for i in mine], sel,
                                          height=min(38 + 35 * len(rows), 300))
                if picked:
                    state.select_instance(picked, 'recognition')
                    sel = picked
            if sel:
                try:
                    sel_inst = d.instance(sel)
                except A.AdapterError:
                    sel_inst = None
            if sel_inst is not None:
                i = sel_inst
                a = i['pipeline_association'] or {}
                st.markdown(f'<div class="wb-panel"><h4>{T.esc(A.type_label(i["type_id"]))} {T.esc(instance_label(i))}'
                            f'</h4>' + T.kv([
                                ('Recognition', T.recog_chip(i['recognition_status'])),
                                ('Valve number', T.esc(i['valve_number'] or 'not read')),
                                ('Pipeline', T.esc(A.line_name(a) or '—')),
                                ('Connection', T.esc(A.ASSOC_LABEL.get(a.get('state'), '—'))),
                                ('Instance ID', T.esc(i['instance_id'])),
                                ('Source layers', T.esc(', '.join(i['source_layers']) or '—'))]) + '</div>',
                            unsafe_allow_html=True)
        with W.footer():
            if st.button('Open in Correction Studio', type='primary', use_container_width=True,
                         disabled=sel_inst is None or sel_inst['recognition_status'] != 'classified',
                         help=None if sel_inst is not None else 'Select a confirmed component first'):
                state.go('studio', studio_type=sel_inst['type_id'], studio_iid=sel, studio_result=None,
                         studio_from_link=True)
            if st.button('Clear selection', use_container_width=True, disabled=sel_inst is None):
                S['sel_instance'] = None
                st.rerun()
    with canvas:
        shapes = []
        if show_hl:
            for i in mine:
                shapes.append(instance_shape(d, i, selected=i['instance_id'] == sel, label=show_ids))
        if show_ports:
            for i in mine:
                shapes += port_shapes(d, i)
        if sel and sel in {i['instance_id'] for i in mine}:
            shapes.append(halo(d, d.instance(sel)))
        clicked = viewer('recognition', d.render((), 3.0), shapes, focus=state.focus_for('recognition'),
                         legend=LEGEND_RECOG, show_labels=show_ids, height=W.CANVAS_HEIGHT, min_height=330, studio=True)
        W.canvas_foot()
        if clicked and clicked.get('id') and clicked['id'] != S.get('sel_instance'):
            S['sel_instance'] = clicked['id']
            st.rerun()
