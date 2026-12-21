"""5. Engineering Validation: component-specification findings and piping-class (PSM) line checks."""
from __future__ import annotations

import streamlit as st

from workbench_ui import adapter as A, state, theme as T
from workbench_ui.viewer import viewer
from workbench_ui.views.common_table import selectable_table
from workbench_ui.views.pipelines import line_groups
from workbench_ui.views import workspace as W

S = state.S
FILTERS = ['MISMATCH', 'CONFLICTING_RULES', 'REVIEW_REQUIRED', 'COMPLIANT', 'NOT_EVALUATED']
ACTIONABLE = ('MISMATCH', 'CONFLICTING_RULES', 'REVIEW_REQUIRED')


def _legend():
    return [{'color': T.STATUS[s][1], 'label': T.STATUS[s][0], 'style': 'dash' if s == 'REVIEW_REQUIRED' else
             ('dot' if s == 'NOT_EVALUATED' else '')} for s in FILTERS[:4]]


def render():
    W.header('Engineering Validation', 'Drawing checked against the specification and the piping material specification')
    state.require_documents()
    d = state.drawing()
    a = state.analysis()
    findings = {f['finding_id']: f for f in a['findings']}
    summ = a['summary']
    psm = a.get('psm_lines') or {}
    psm_bad = sum(1 for v in psm.values() if v['status'] == 'MISMATCH')
    rs = a['ruleset']
    left, right = W.frame()
    shapes = []
    action = {}
    with right:
        W.panel_heading('Findings', 'Select a finding or a component on the drawing to see its rule source.')
        scroller = W.scroll()
    with scroller:
        W.tiles([(len(findings), 'Valves checked', T.NAVY_2),
                 (summ.get('MISMATCH', 0), 'Mismatch', T.RED),
                 (summ.get('CONFLICTING_RULES', 0), 'Rule conflict', T.PURPLE),
                 (summ.get('REVIEW_REQUIRED', 0), 'Review required', T.AMBER),
                 (summ.get('COMPLIANT', 0), 'Compliant', T.GREEN),
                 (summ.get('NOT_EVALUATED', 0), 'Not evaluated', T.GREY),
                 (f'{psm_bad}/{len(psm)}', 'PSM line mismatch', T.RED if psm_bad else T.GREEN)])
        mode = st.segmented_control('Findings', ['Component specification', 'Piping class (PSM)'],
                                    format_func=lambda m: 'Valve specification' if m == 'Component specification' else m,
                                    key=state.wkey('val_mode', 'Component specification'),
                                    on_change=state.synced('val_mode', required=True), label_visibility='collapsed')
        mode = mode or 'Component specification'
        if mode == 'Component specification':
            st.caption(f"Rules: {rs['document']} rev {rs['revision']} · {len(rs['rules'])} rules"
                       + (' · SYNTHETIC specification' if rs.get('synthetic') else ''))
            flt = st.pills('Status filter', FILTERS, selection_mode='multi', format_func=lambda s: T.STATUS[s][0],
                           key=state.wkey('val_filter', ['MISMATCH', 'CONFLICTING_RULES', 'REVIEW_REQUIRED']),
                           on_change=state.synced('val_filter'), label_visibility='collapsed')
            flt = flt or FILTERS
            rows = [r for r in A.finding_rows(a, S.get('ev_decisions')) if r['Status'] in flt]
            order = {s: k for k, s in enumerate(FILTERS)}
            rows.sort(key=lambda r: (order[r['Status']], r['Valve']))
            ids = [r['finding_id'] for r in rows]
            sel_f = S.get('val_finding')
            view_rows = [{'Valve': r['Valve'], 'Current': r['Current'].replace(' valve', ''),
                          'Required': r['Required'].replace(' valve', ''), 'Status': T.STATUS[r['Status']][0],
                          'Rule': r['Rule']} for r in rows]
            picked = selectable_table('val_tbl', view_rows, ids, sel_f, height=min(38 + 35 * len(rows), 300))
            if picked:
                S['val_finding'] = sel_f = picked
                state.select_instance(findings[picked]['candidate_id'], 'validation')
            f = findings.get(sel_f)
            if f is not None and f['finding_id'] in ids:
                _finding_detail(a, f)
                action['finding'] = f
            elif rows:
                st.caption('Select a finding to see the rule source and the suggested action.')
            for r in rows:
                fx = findings[r['finding_id']]
                shapes.append({'id': fx['candidate_id'], 't': 'rect', 'b': d.rect_to_view(fx['facts']['bbox']), 'pad': 3,
                               'c': 'sel' if fx['finding_id'] == sel_f else T.STATUS[fx['status']][2],
                               'label': fx['valve_number'] or None,
                               'tip': f"{fx['valve_number'] or fx['candidate_id']} · {T.STATUS[fx['status']][0]}"})
        else:
            st.caption(f"Piping material specification: {(a.get('psm_document') or {}).get('name', 'PSM') if isinstance(a.get('psm_document'), dict) else (a.get('psm_document') or 'PSM')}"
                       f" · extraction {a.get('psm_completeness', '?')}")
            prow = A.psm_rows(a)
            order = {s: k for k, s in enumerate(FILTERS)}
            prow.sort(key=lambda r: (order.get(r['Status'], 9), r['Line']))
            ids = [r['Line'] for r in prow]
            sel_l = S.get('val_line')
            picked = selectable_table('val_psm_tbl', [{'Line': r['Line'], 'Status': T.STATUS.get(r['Status'], (r['Status'],))[0]}
                                                      for r in prow], ids, sel_l, height=min(38 + 35 * len(prow), 300))
            if picked:
                S['val_line'] = sel_l = picked
            groups = line_groups(d)
            if sel_l in psm:
                rec = psm[sel_l]
                rows = ''.join(f'<div class="wb-check">{T.status_chip(c["status"])} <b>{T.esc(c["check"])}</b>'
                               f'<br><span style="color:{T.MUTED}">{T.esc(c.get("detail", ""))}'
                               + (f' · {T.esc(c["source"])}' if c.get('source') else '') + '</span></div>'
                               for c in rec['checks'])
                st.markdown(f'<div class="wb-panel"><h4>{T.esc(sel_l)}</h4>{rows}</div>', unsafe_allow_html=True)
                action['line'] = sel_l if sel_l in groups else None
                pts = []
                for t in groups.get(sel_l, []):
                    e = d.pipeline(t['pipeline_id'])
                    for s in e['segments']:
                        if not s.get('is_pdf_pipe_geometry'):
                            continue
                        a0, b0 = d.to_view(s['p0']), d.to_view(s['p1'])
                        shapes.append({'t': 'line', 'p': [*a0, *b0],
                                       'c': 'pipe' if rec['status'] == 'COMPLIANT' else 'pipeu'})
                        pts += [a0, b0]
                if pts and S.get('_val_focus_line') != sel_l:
                    S['_val_focus_line'] = sel_l
                    state.focus([min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts),
                                 max(p[1] for p in pts)], 'validation')
    with right, W.footer():
        if mode == 'Component specification':
            f = action.get('finding')
            actionable = bool(f and f['status'] in ACTIONABLE and f['valve_number'])
            if st.button('Open in Correction Studio  →', type='primary', use_container_width=True,
                         disabled=not actionable,
                         help=None if actionable else 'Select a mismatch, rule conflict or review item'):
                state.go('studio', studio_type=f['symbol_type'], studio_iid=f['candidate_id'], studio_result=None,
                         studio_from_link=True,
                         **({'studio_target': f['required_type']} if f.get('required_type') else {}))
        else:
            line = action.get('line')
            if st.button('Show this line in Pipeline Explorer', type='primary', use_container_width=True,
                         disabled=not line):
                state.go('pipelines', pipe_tag=line)
    with left:
        W.canvas_heading('Drawing', 'Findings marked on the original drawing' if mode == 'Component specification'
                         else 'Selected line marked on the original drawing')
        clicked = viewer('validation', d.render((), 3.0), shapes, focus=state.focus_for('validation'),
                         legend=_legend() if mode == 'Component specification' else [], height=W.CANVAS_HEIGHT,
                         min_height=330, studio=True)
        W.canvas_foot()
        if clicked and clicked.get('id'):
            fid = next((f['finding_id'] for f in a['findings'] if f['candidate_id'] == clicked['id']), None)
            if fid and fid != S.get('val_finding'):
                S['val_finding'] = fid
                S['sel_instance'] = clicked['id']
                st.rerun()


def _finding_detail(a, f):
    rules = {r['rule_id']: r for r in a['ruleset']['rules']}
    req = f.get('required_type') or ' / '.join(f.get('required_types') or []) or '—'
    src_html = ''
    for rid in f.get('governing_rules') or []:
        r = rules.get(rid) or {}
        s = r.get('source') or {}
        src_html += (f'<div style="margin-top:4px"><b>{T.esc(rid)}</b> · {T.esc(s.get("document", "?"))} rev '
                     f'{T.esc(s.get("revision", "?"))} · {T.esc(s.get("section", ""))} · row {T.esc(s.get("table_row", "?"))}'
                     + (f'<div style="font-family:monospace;font-size:14px;color:{T.MUTED};word-break:break-word">'
                        f'{T.esc(s.get("row_text", ""))}</div>' if s.get('row_text') else '') + '</div>')
    line, cert = f['facts']['line']['line']
    expl = f.get('explanation')
    if isinstance(expl, (list, tuple)):
        expl = ' '.join(str(x) for x in expl)
    st.markdown(f'<div class="wb-panel"><h4>Valve {T.esc(f["valve_number"] or "(unread)")} '
                f'{T.status_chip(f["status"])}</h4>' + T.kv([
                    ('Current (drawing)', T.esc(A.type_label(f['symbol_type']))),
                    ('Required', T.esc(A.type_label(req) if req != '—' else '—')),
                    ('Pipeline', T.esc((line if isinstance(line, str) else '—') + ('' if cert == 'certain' or not line
                                                                                  else f' ({cert})'))),
                    ('Suggested action', T.esc(A.suggested_action(f)))]) +
                (f'<div style="margin-top:8px;font-size:15px"><span style="color:{T.MUTED}">Rule source</span>'
                 f'{src_html}</div>' if src_html else '') +
                (f'<div style="margin-top:6px;font-size:14px;color:{T.MUTED}">{T.esc(expl)}</div>' if expl else '') +
                '</div>', unsafe_allow_html=True)
