"""4. Pipeline Explorer: connected vector extent of an actual line tag, with its components.

Refreshed layout: the drawing with an overview and a resizable, collapsible line panel; the engineering list for the
components on the line; the common status bar. Display only.
"""
from __future__ import annotations

import streamlit as st

from workbench_ui import adapter as A, design as D, state, theme as T
from workbench_ui.listview import listview
from workbench_ui.viewer import viewer
from workbench_ui.views.common import instance_label
from workbench_ui.views import workspace as W

S = state.S
LEGEND = [{'color': T.TEAL, 'label': 'Traced pipe'}, {'color': T.AMBER, 'label': 'Uncertain boundary / provisional',
                                                          'style': 'dash'},
          {'color': T.NAVY, 'label': 'Line tag', 'style': 'dash'}]


def line_groups(d):
    """Actual line tags grouped by their normalized text (a line can be tagged more than once on a sheet)."""
    groups = {}
    for t in d.pipelines():
        groups.setdefault(t['normalized'] or t['raw_text'], []).append(t)
    return groups


def render():
    W.header('Pipeline Explorer', 'Follow a tagged line through the drawn pipe network', refreshed=True)
    state.require_documents()
    d = state.drawing()
    if d.network_error:
        st.error(f'The pipeline network could not be built for this drawing: {d.network_error}')
        st.stop()
    groups = line_groups(d)
    names = sorted(groups)
    psm = (state.analysis() or {}).get('psm_lines') or {}
    D.body_height('calc(100dvh - 168px)')
    left, right = D.docked('pipelines', (2.3, 1), ('canvas', 'right'), dock_px={'right': 420})
    with st.container(key='tn_bottom'):
        D.status_bar(f'<b>Pipeline network</b> · {len(names)} line tags on this drawing · a traced extent follows '
                     'connected vector pipe geometry; uncertain boundaries are marked', D.BLUE, 'piping')
    extents, comps = [], []
    with right:
        D.dock_title('Line', 'piping', 'trace a line tag')
        scroller = st.container(key='tn_rscroll')
    with scroller:
        if state.keep('pipe_tag', None) not in names:
            S['pipe_tag'] = None
        tag = st.selectbox(f'Line tag ({len(names)} on this drawing)', names, index=None,
                           placeholder='Type to search a line tag…', key=state.wkey('pipe_tag'),
                           on_change=state.synced('pipe_tag'))
        if tag is None:
            st.markdown('<div class="wb-note">Select a line tag to trace its connected pipe and list its '
                        'components. Type part of the tag (for example <b>QCW</b> or <b>3695</b>) to search.</div>',
                        unsafe_allow_html=True)
        else:
            tags = groups[tag]
            extents = [d.pipeline(t['pipeline_id']) for t in tags]
            p = tags[0]['parsed'] or {}
            if any(e['extent_status'] == 'provisional' for e in extents):
                chip = T.chip('Provisional extent', T.AMBER)
            elif all(e['extent_status'] == 'connected_geometry' for e in extents):
                chip = T.chip('Connected', T.GREEN)
            else:
                chip = T.chip('Not traced', T.GREY)
            pl = psm.get(tag)
            st.markdown('<div class="wb-panel"><h4>Line attributes</h4>' + T.kv([
                ('Service (fluid)', T.esc(p.get('fluid') or '—')),
                ('Size', T.esc(f"{p['size_in']}\"" if p.get('size_in') else '—')),
                ('Piping class', T.esc(p.get('piping_class') or '—')),
                ('Plant unit / no.', T.esc(f"{p.get('plant_unit') or '—'} / {p.get('sequence') or '—'}")),
                ('Tag occurrences', T.esc(len(tags))),
                ('Traced extent', chip + f" &nbsp;{sum(1 for e in extents for x in e['segments'] if x.get('is_pdf_pipe_geometry'))} pipe segments"),
                ('PSM line check', T.status_chip(pl['status']) if pl else T.esc('not checked'))]) + '</div>',
                unsafe_allow_html=True)
            seen = set()
            for e in extents:
                for c in e['components']:        # association records of valves on the traced extent
                    if c['valve_id'] not in seen:
                        seen.add(c['valve_id'])
                        comps.append({'instance_id': c['valve_id'], 'association_state': c.get('state')})
            notes = sorted({u for e in extents for u in e['uncertainty']} |
                           {b['reason'] for e in extents for b in e['boundaries']})
            W.section('Components on this line', str(len(comps)))
            if comps:
                rows, ids = [], []
                for c in comps:
                    i = d.instance(c['instance_id'])
                    rows.append({'ID': i['valve_number'] or '—', 'Type': A.type_label(i['type_id']),
                                 'Connection': A.ASSOC_LABEL.get(c['association_state'], c['association_state'] or '—')})
                    ids.append(c['instance_id'])
                picked = listview(f'pipe_list_{tag}', [{'key': 'ID', 'label': 'Valve', 'width': 80, 'mono': True},
                                                       {'key': 'Type', 'label': 'Type'},
                                                       {'key': 'Connection', 'label': 'Connection'}],
                                  [{'id': i, 'cells': r, 'color': D.TEAL} for i, r in zip(ids, rows)],
                                  S.get('sel_instance'), max_height='300px')
                if picked:
                    state.select_instance(picked, 'pipelines')
            else:
                st.caption('No recognised valve lies on the traced extent of this line.')
            inline = {}
            for e in extents:
                for sgm in e['segments']:
                    for k in (c['kind'] for c in sgm.get('contents') or []):
                        inline[k] = inline.get(k, 0) + 1
            if inline:
                st.caption('In-line items on the traced pipe: ' + ', '.join(f'{v} {k.replace("_", " ")}'
                                                                           for k, v in sorted(inline.items())))
            if notes:
                with st.expander(f'Uncertain connectivity ({len(notes)})'):
                    for n in notes:
                        st.markdown(f'- {n}')
                    st.caption(extents[0].get('qualification', ''))
    with right, st.container(key='tn_rfoot'):
        if st.button('Show selected component in Recognition', use_container_width=True,
                     disabled=not (tag and S.get('sel_instance') in {c['instance_id'] for c in comps})):
            i = d.instance(S['sel_instance'])
            state.go('recognition', rec_type=i['type_id'])
        if st.button('Clear line', use_container_width=True, disabled=tag is None):
            S['pipe_tag'] = None
            st.rerun()
    with left:
        W.canvas_heading('Drawing', f'Line {tag}' if tag else 'Original drawing · select a line tag')
        shapes = []
        if tag is not None:
            for e in extents:
                for s in e['segments']:
                    if not s.get('is_pdf_pipe_geometry'):     # in-line connectivity links are not drawn pipe
                        continue
                    a, b = d.to_view(s['p0']), d.to_view(s['p1'])
                    shapes.append({'t': 'line', 'p': [*a, *b], 'c': 'pipe'})
                for b in e['boundaries']:
                    if b.get('point'):
                        x, y = d.to_view(b['point'])
                        shapes.append({'t': 'circle', 'x': x, 'y': y, 'r': 4, 'px': 7, 'c': 'bnd', 'tip': b['reason']})
                for t in e.get('tags') or []:
                    if t.get('rect'):
                        shapes.append({'t': 'rect', 'b': d.rect_to_view(t['rect']), 'pad': 2, 'c': 'tag', 'tip': tag})
            sel = S.get('sel_instance')
            for c in comps:
                i = d.instance(c['instance_id'])
                shapes.append({'id': i['instance_id'], 't': 'rect', 'b': d.rect_to_view(i['bbox']), 'pad': 3,
                               'c': 'sel' if i['instance_id'] == sel else
                               ('inst' if c['association_state'] == 'algorithmically_supported' else 'amb'),
                               'label': instance_label(i),
                               'tip': f"{instance_label(i)} · {A.ASSOC_LABEL.get(c['association_state'], '')}"})
            if S.get('_pipe_focus_tag') != tag:
                S['_pipe_focus_tag'] = tag
                pts = [d.to_view(p) for e in extents for s in e['segments'] if s.get('is_pdf_pipe_geometry')
                       for p in (s['p0'], s['p1'])]
                if pts:
                    state.focus([min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts),
                                 max(p[1] for p in pts)], 'pipelines')
        clicked = viewer('pipelines', d.render((), 3.0), shapes, focus=state.focus_for('pipelines'), legend=LEGEND,
                         height='calc(var(--tn-body-h) - 50px)', min_height=300, cad=True, minimap=True)
        if clicked and clicked.get('id') and clicked['id'] != S.get('sel_instance'):
            S['sel_instance'] = clicked['id']
            st.rerun()
