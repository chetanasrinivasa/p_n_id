"""Engineering validation: multi-rule specification, PSM line checks, multiple findings, engineer decisions.

P3A safety controls: a correction is offered only for an authoritative MISMATCH or a deliberately resolved
conflict; uncertainty (drawing scope, pipeline line, valve number) is resolved by an explicit, attributed engineer
action; acknowledging a finding never authorises a correction; multi-page drawings are refused. Correction is
additionally gated by demo_mode.py (read-only by default).

Layout only; logic lives in review.py (state), validation/ (rules, PSM, execution), association/ (pipeline),
recognition/ (symbols) and replacement/ (vector correction); shared presentation in ui_shell.py. All results are
live output for the uploaded files.
"""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

import demo_mode
import review as rv
import ui_shell as ui
import workbench as wb

ui.setup()
S = st.session_state
esc = ui.esc
LIVE = demo_mode.live_correction_enabled()
STATUS_COLOUR = {k: c for k, (_, c) in ui.STATUS.items()}
STATUS_LABEL = {k: lbl for k, (lbl, _) in ui.STATUS.items()}


@st.cache_data(max_entries=32, show_spinner=False)
def drawing_png(path, sha, marks, clip, scale):
    return wb.render_png(path, 0, marks, clip, scale)


@st.cache_data(max_entries=16, show_spinner=False)
def pipeline_png(path, sha, pipe_json, clip, scale, highlight):
    return wb.render_pipeline(path, json.loads(pipe_json), clip, scale, highlight)


@st.cache_data(max_entries=16, show_spinner=False)
def spec_png(path, sha, rule_json):
    return rv.spec_evidence_png(path, json.loads(rule_json))


def corrections_panel():
    """P2E: apply approved corrections (verified vector replacement, one transaction), revalidate, download.
    In read-only mode nothing can be applied: authorised corrections are listed as not applied."""
    ui.sec('Authorised corrections')
    c = rv.corrections(S)
    pend = rv.pending_corrections(S)
    if not LIVE:   # read-only demonstration mode: nothing can be applied (backend refuses as well)
        st.warning('READ-ONLY: authorised corrections are recorded but cannot be applied. Corrected-PDF '
                   'generation and download are disabled in this demonstration.')
        if pend:
            st.dataframe(pd.DataFrame([{'Valve': d['valve_number'], 'From': d['drawing_type'], 'To': d['required_type'],
                                        'Status at decision': d['status_at_decision'], 'Authorised by': d['reviewer'],
                                        'Applied': 'no (read-only mode)'} for d in pend]),
                         hide_index=True, width='stretch')
        else:
            st.caption('No correction authorised. Only an authoritative mismatch, or a conflict resolved '
                       'deliberately with a rationale, can authorise one.')
        return
    st.caption(rv.OUTPUT_NOTICE)
    if pend:
        labels = {d['finding_id']: f"{d['valve_number']}: {d['drawing_type']} → {d['required_type']} "
                                   f"({d['status_at_decision'].replace('_', ' ').lower()}, approved by {d['reviewer']})"
                  for d in pend}
        pick = st.multiselect('Corrections to apply (one transaction; select one for a sequential step)',
                              list(labels), default=list(labels), format_func=labels.get, key='ev_apply_pick')
        who = st.text_input('Applied by', key='ev_apply_who')
        ok = st.checkbox('I confirm these approved corrections may be applied to a new PDF copy', key='ev_apply_ok')
        if st.button(f'Apply {len(pick)} correction(s)', type='primary', disabled=not (pick and ok)):
            bar = st.progress(0.0, text='Applying…')
            try:
                rv.apply_corrections(S, pick, confirm=ok, reviewer=who, progress=lambda i, n, fid: bar.progress(
                    i / n, text=f'Replacing and verifying {labels[fid]} ({i + 1}/{n})…'))
                bar.empty()
                st.rerun()
            except rv.ReviewError as e:
                bar.empty()
                st.error(str(e))
    elif not c['applied']:
        st.caption('No authorised correction pending. Only an authoritative mismatch, or a conflict resolved '
                   'deliberately with a rationale, can authorise one.')
    b = S.get('ev_batch')
    if b and b['status'] == 'FAILED_NO_CHANGES':
        fl = b['failure']
        where = (f"valve {fl['valve_number']}" if fl.get('valve_number')
                 else f"the {fl.get('stage', 'unknown')} stage")   # P3A: publication failures have no valve
        st.error(f"Transaction {b['transaction']} failed at {where}: {fl['error']}. "
                 'No correction was applied; the previous PDF is unchanged.')
        st.dataframe(pd.DataFrame([{'Finding': k, 'Outcome': v} for k, v in b['outcomes'].items()]), hide_index=True)
    if c['applied']:
        st.success(f"{len(c['applied'])} correction(s) applied and verified · corrected PDF sha256 "
                   f"{c['head_sha256'][:12]}… · original drawing unchanged")
        st.dataframe(pd.DataFrame([{'Valve': x['valve_number'], 'From': x['from'], 'To': x['to'],
                                    'Rules': ', '.join(x['rules'] or []), 'Approved by': x['approved_by'],
                                    'Layer': x['layer'],
                                    'Checks': f"{x['checks_passed']} pass / {x['checks_total']}"
                                              + (f" ({x['checks_inconclusive']} inconclusive, not counted)"
                                                 if x.get('checks_inconclusive') else ''),
                                    'Unrelated paths kept': len((x.get('ownership') or {}).get(
                                        'unrelated_paths_in_envelope_preserved', [])),
                                    'Transaction': x['transaction']} for x in c['applied']]),
                     hide_index=True, width='stretch')
        head = str(rv.current_pdf(S))
        imgs = st.columns(min(4, len(c['applied'])))
        for col_, x in zip(imgs, c['applied'][-4:]):
            f_ = rv.finding(S, x['finding_id'])
            cx, cy = f_['facts']['center']
            box = (cx - 40, cy - 28, cx + 40, cy + 28)
            col_.image(drawing_png(dp, d_sha, (), box, 5.0), caption=f"{x['valve_number']} before", width='stretch')
            col_.image(drawing_png(head, c['head_sha256'], (), box, 5.0), caption=f"{x['valve_number']} after",
                       width='stretch')
        if st.button('Revalidate corrected PDF'):
            with st.spinner('Re-recognising and revalidating the corrected copy…'):
                try:
                    rv.revalidate(S)
                except rv.ReviewError as e:
                    st.error(str(e))
        v = S.get('ev_revalidation')
        if v:
            (st.success if v['passed'] else st.error)(
                f"Revalidation {'as expected' if v['passed'] else 'UNEXPECTED: ' + ', '.join(v['unexpected'])} · "
                f"before {v['summary_before']} · after {v['summary_after']}")
            st.caption(f"Revised findings of the corrected copy ({len(v['revised_findings'])}) compared with the "
                       f"original findings on: {', '.join(v['compared_facts'])}.")
            st.dataframe(pd.DataFrame([{'Valve': r['valve_number'], 'Original': f"{r['before']} · {r['symbol_before']}",
                                        'Revised': f"{r['after']} · {r['symbol_after']}", 'Corrected': r['corrected'],
                                        'As expected': r['as_expected'],
                                        'Changed facts': json.dumps(r['changed_facts']) if r['changed_facts'] else ''}
                                       for r in v['rows'] if r['corrected'] or not r['as_expected']]),
                         hide_index=True, width='stretch')
            if v['new_findings'] or v['resolutions_lost']:
                st.error(f"New findings in the corrected copy: {v['new_findings']}; engineer resolutions that could "
                         f"not be carried over: {v['resolutions_lost']}")
            st.caption(v['note'])
        st.download_button('Corrected PDF (DEMO ONLY)', rv.corrected_pdf_bytes(S),
                           file_name='corrected_vector_DEMO_ONLY.pdf', mime='application/pdf')
        st.download_button('Change report (JSON)', rv.change_report_json(S), file_name='change_report_DEMO_ONLY.json',
                           mime='application/json')


def resolution_panel(f):
    """M-05: explicit, attributed resolution of the specific uncertainty behind a finding. Re-evaluates."""
    facts = f['facts']
    line, cert = facts['line']['line']
    vid, vcert = facts['valve_id'][:2]
    needs_line = f['status'] == 'REVIEW_REQUIRED' and cert not in ('certain', 'engineer_resolved')
    needs_id = vcert not in ('certain', 'engineer_resolved')
    if not (needs_line or needs_id) or rv.corrections(S)['applied']:
        return
    fid = f['finding_id']
    with st.expander('Resolve uncertainty (engineer)'):
        who = st.text_input('Reviewer', key=f'ev_rwho_{fid}')
        note = st.text_input('Basis (required)', key=f'ev_rnote_{fid}')
        if needs_line:
            tags = sorted({t['normalized'] for t in S['ev_analysis']['pipeline']['line_tags'] if t['normalized']})
            pick = st.selectbox(f'Pipeline line of this valve (automatic: {line or "unknown"}, {cert})', tags,
                                index=None, placeholder='choose the line from the drawing', key=f'ev_rline_{fid}')
            if st.button('Confirm pipeline line', key=f'ev_rline_btn_{fid}', disabled=pick is None):
                try:
                    rv.resolve_line(S, fid, who, pick, note)
                    st.rerun()
                except rv.ReviewError as e:
                    st.error(str(e))
        if needs_id:
            num = st.text_input(f'Valve number as printed (automatic: {vid or "not read"}, {vcert})',
                                key=f'ev_rnum_{fid}')
            if st.button('Resolve valve number', key=f'ev_rnum_btn_{fid}', disabled=not num):
                try:
                    rv.resolve_identity(S, fid, who, num, note)
                    st.rerun()
                except rv.ReviewError as e:
                    st.error(str(e))


def reports():
    with st.container(border=True, key='card_reports'):
        ui.card_title('Corrections and reports')
        corrections_panel()
        ui.sec('Read-only reports')
        st.download_button('Validation report (JSON)', rv.report_json(S), file_name='validation_report_DEMO_ONLY.json',
                           mime='application/json')
        a_ = S.get('ev_analysis') or {}
        rs_ = a_.get('ruleset') or {}
        st.caption(f"Analysed: {S['ev_inputs']['drawing']['name']} · specification {rs_.get('document')} rev "
                   f"{rs_.get('revision')} · PSM {a_.get('psm_document') or 'not supplied'} · analysis "
                   f"{a_.get('analysis_id', '')[:12]}")
        with st.expander('Audit log'):
            st.code('\n'.join(S.get('ev_log', [])[-40:]) or 'no events', language=None)


ui.header('Engineering validation')
ui.banner()
notice_slot = st.container()
kpi_slot = st.container()
left, centre, right = st.columns([16, 50, 34], gap='small')

# ----------------------------------------------------------------------------- left: documents
with left, st.container(border=True, key='card_docs'):
    ui.card_title('Documents')
    leg_no, lib_ver = ui.legend_identity()
    inp = S.get('ev_inputs') or {}
    a0 = S.get('ev_analysis')
    unsupported = None
    with st.expander('Upload or replace documents', expanded=not S.get('ev_key')):
        up_d = st.file_uploader('P&ID drawing (vector PDF)', type=['pdf'], key='ev_up_drawing')
        up_s = st.file_uploader('Valve specification (PDF)', type=['pdf'], key='ev_up_spec',
                                help='Multi-rule valve selection table, or the single-rule demo specification.')
        up_p = st.file_uploader('PSM (Word, optional)', type=['docx'], key='ev_up_psm',
                                help='Piping Material Specification for fluid/class/size checks of line numbers.')
    status = rv.set_inputs(S, (up_d.name, up_d.getvalue()) if up_d else None,
                           (up_s.name, up_s.getvalue()) if up_s else None,
                           (up_p.name, up_p.getvalue()) if up_p else None)
    if status in ('reset', 'cleared'):
        S['ev_notice'] = 'Inputs changed: previous analysis, decisions and outputs were discarded.'
    inp = S.get('ev_inputs') or {}
    if S.get('ev_key'):
        try:
            rv.vrun.check_drawing(rv.paths(S)[0])
        except rv.vrun.UnsupportedDrawing as e:   # M-06: refused at upload, nothing is evaluated
            unsupported = str(e)
    a0 = S.get('ev_analysis')
    rs0 = (a0 or {}).get('ruleset')
    ui.doc_row('P&ID drawing', inp['drawing']['name'] if 'drawing' in inp else 'not uploaded',
               'unsupported' if unsupported else 'uploaded' if 'drawing' in inp else 'missing')
    if unsupported:
        st.error(unsupported)
    ui.doc_row('Project legend', f'{leg_no} · library {lib_ver}', 'configured')
    if 'spec' in inp:
        if rs0:   # M-04: absence of a synthetic marker is NOT customer provenance
            nature = ('<b style="color:#B42318">SYNTHETIC: not a Tenova or customer requirement</b>' if rs0['synthetic']
                      else '<b style="color:#A15C00">UNVERIFIED provenance: not established as a customer '
                           'requirement</b>')
            ui.doc_row('Valve specification', f"{inp['spec']['name']} · {rs0['document']} rev {rs0['revision']}",
                       'synthetic' if rs0['synthetic'] else 'uploaded', nature)
        else:
            ui.doc_row('Valve specification', inp['spec']['name'], 'uploaded', 'provenance shown after analysis')
    else:
        ui.doc_row('Valve specification', 'not uploaded', 'missing')
    ui.doc_row('Piping Material Specification (PSM)', inp['psm']['name'] if 'psm' in inp else 'not supplied',
               'uploaded' if 'psm' in inp else 'optional',
               (f"actual project document · index {a0['psm_completeness']}" if a0 and a0.get('psm_document') else
                'line numbers are not checked without it' if 'psm' not in inp else ''))
    if st.button('Run validation', type='primary', width='stretch', disabled=not S.get('ev_key') or bool(unsupported)):
        with st.spinner('Recognising symbols, tracing pipelines, extracting rules, checking PSM…'):
            rv.analyze(S)
        S.pop('ev_notice', None)
        st.rerun()
    st.caption('Uses generalized recognition and drawing-derived pipeline context. Running again discards all '
               'decisions.')
    with st.expander('Advanced settings'):
        for k, i in inp.items():
            st.caption(f"{k}: {i['size'] / 1024:.0f} KB · sha256 {i['sha256'][:16]}…" if 'size' in i
                       else f"{k}: sha256 {i['sha256'][:16]}…")
        st.caption('Recognition method: generalized recognition (legend symbol library). Correction method: '
                   + ('layer-preserving vector replacement (developer mode).' if LIVE
                      else 'not available in read-only mode.'))

if S.get('ev_notice'):
    notice_slot.warning(S['ev_notice'])


def stop_with(message, kind='info'):
    with centre, st.container(border=True, key='card_empty'):
        ui.card_title('Engineering findings')
        getattr(st, kind)(message)
    st.stop()


if S.get('ev_error'):
    stop_with(f"Analysis failed: {S['ev_error']}", 'error')
a = S.get('ev_analysis')
if not a:
    stop_with('Upload the drawing and the valve specification (and optionally the PSM) in the Documents panel, '
              'then run validation.')

dp, sp, pp = (str(p) for p in rv.paths(S))
d_sha, s_sha = S['ev_inputs']['drawing']['sha256'], S['ev_inputs']['spec']['sha256']
rs = a['ruleset']
det_c = (S.get('ev_det') or {}).get('detections', {}).get('candidates', [])
n_lines = len({t['normalized'] for t in a['pipeline']['line_tags'] if t['normalized']})
summ = a['summary']

with kpi_slot:
    ui.kpis([
        ('rec', 'Recognized components', sum(c.get('recognition_status') == 'classified' for c in det_c), ui.NAVY,
         'Valve symbols classified by generalized recognition (ambiguous symbols and rejected lookalikes '
         'excluded). A detection count: it differs from the number of validation findings.'),
        ('lines', 'Identified pipelines', n_lines, ui.NAVY,
         'Distinct line numbers read from the drawing text. Not a count of verified pipe runs.'),
        ('find', 'Validation findings', len(a['findings']), ui.NAVY,
         'Valves evaluated against the specification, one finding each (includes ambiguous symbols).'),
        ('mm', 'Mismatch', summ.get('MISMATCH', 0), ui.RED,
         'Authoritative mismatch: the drawing symbol differs from the required type on established facts.'),
        ('rr', 'Review required', summ.get('REVIEW_REQUIRED', 0), ui.AMBER,
         'Result depends on an uncertain fact (pipeline, valve number, scope or specification row). Provisional.'),
        ('cr', 'Rule conflict', summ.get('CONFLICTING_RULES', 0), ui.RED,
         'Applicable rules require different valve types. Needs a deliberate engineering resolution.'),
        ('ok', 'Compliant', summ.get('COMPLIANT', 0), ui.GREEN,
         'Drawing symbol matches the required type on established facts (synthetic specification).'),
        ('ne', 'Not evaluated', summ.get('NOT_EVALUATED', 0), ui.GREY,
         'No applicable rule was established for the valve.'),
    ])

# ----------------------------------------------------------------------------- centre: findings
with centre:
    with st.container(border=True, key='card_findings'):
        psm_txt = (f"Actual PSM ({a['psm_completeness']} index)" if a['psm_document'] else 'no PSM supplied')
        ui.card_title('Engineering findings',
                      esc(f"{Path(S['ev_inputs']['drawing']['name']).stem} · "
                          f"{'Synthetic' if rs['synthetic'] else 'Unverified'} specification {rs['document']} rev "
                          f"{rs['revision']} · {psm_txt}"))
        show = st.multiselect('Show findings with status', list(STATUS_COLOUR),
                              default=['MISMATCH', 'CONFLICTING_RULES', 'REVIEW_REQUIRED'], key='ev_filter',
                              format_func=lambda s: f"{STATUS_LABEL[s]} ({summ.get(s, 0)})")
        table = rv.rows(S, show)
        if not table:
            st.info('No findings with the selected statuses.')
        else:
            df = pd.DataFrame(table)
            df['Status'] = [STATUS_LABEL[s] for s in df['Status']]
            colour_of = {STATUS_LABEL[k]: c for k, c in STATUS_COLOUR.items()}
            order = ['Valve no.', 'Drawing symbol', 'Required', 'Status', 'Result basis', 'Pipeline',
                     'PSM line check', 'Rules', 'Decision']
            sel = st.dataframe(
                df.style.apply(lambda col: [f'color: {colour_of[s]}; font-weight:600' for s in df['Status']],
                               subset=['Status']),
                hide_index=True, on_select='rerun', selection_mode='single-row', key=f"ev_table_{S.get('ev_run')}",
                width='stretch', height=min(38 + 35 * len(table), 330), column_order=order,
                column_config={'Result basis': st.column_config.TextColumn(width='large'),
                               'Valve no.': st.column_config.TextColumn(width='medium')})
            picked = sel.selection.rows[0] if sel and sel.selection.rows else 0
            fid = table[min(picked, len(table) - 1)]['Finding']
            f = rv.finding(S, fid)
            facts = f['facts']
            x, y = facts['center']
            g1, g2 = st.columns([40, 60])
            g1.image(drawing_png(dp, d_sha, ((tuple(facts['bbox']), STATUS_COLOUR[f['status']], f['valve_number'] or '',
                                              True),), (x - 70, y - 45, x + 70, y + 45), 6.0),
                     caption='Selected valve on the drawing (frame is display only)', width='stretch')
            g2.image(pipeline_png(dp, d_sha, json.dumps(a['pipeline']), (x - 260, y - 120, x + 260, y + 120), 2.4,
                                  f['candidate_id']),
                     caption='Pipeline connectivity: traced path magenta · valve frame green supported, amber '
                             'provisional, red ambiguous', width='stretch')

    with st.container(border=True, key='card_spec'):
        tab_spec, tab_rules, tab_psm = st.tabs(['Specification', f"Extracted rules ({len(rs['rules'])})",
                                                'PSM line checks'])
        with tab_spec:
            st.markdown(ui.kv([
                ('Document', esc(f"{rs['document']} rev {rs['revision']} · {rs['title']}")),
                ('Nature', '<b style="color:#B42318">SYNTHETIC: not a Tenova or customer requirement</b>'
                 if rs['synthetic'] else '<b style="color:#A15C00">UNVERIFIED provenance: not established as a '
                                         'customer requirement</b>'),
                ('Provenance', esc(str(rs.get('provenance')))),
                ('Format', esc(rs['format'])), ('Rules extracted', str(len(rs['rules']))),
                ('Extraction issues', esc('; '.join(f"row {i['row'] and i['row'].get('table_row')}: "
                                                    f"{', '.join(i['problems'])}" for i in rs['issues'])) or 'none'),
                ('Extraction', esc(f"{a['specification_completeness']}" + (
                    ' · rows that failed extraction may apply: affected findings stay REVIEW REQUIRED'
                    if a['specification_completeness'] != 'complete' else ''))),
                ('Drawing scope', esc(f"{a['drawing_scope']['status']}"
                                      + (f" · specification covers {a['drawing_scope']['stated']}"
                                         if a['drawing_scope'].get('stated') else '')
                                      + (f" · {a['drawing_scope'].get('note')}" if a['drawing_scope'].get('note')
                                         else ''))),
            ]), unsafe_allow_html=True)
            st.caption('Revision comparison: run validation with the other specification revision; the '
                       'application does not compare revisions automatically.')
            if a['drawing_scope'].get('stated') and a['drawing_scope']['status'] not in ('engineer_confirmed',
                                                                                          'drawing_text'):
                with st.expander('Confirm drawing scope (engineer)'):
                    st.caption('Valve-number rules apply only when the specification covers this drawing. A matching '
                               'valve number does not prove it.')
                    sw = st.text_input('Reviewer', key='ev_scope_who')
                    sn = st.text_input('Basis (required)', key='ev_scope_note')
                    if st.button('Confirm the specification applies to this drawing', key='ev_scope_btn'):
                        try:
                            rv.confirm_scope(S, sw, sn)
                            st.rerun()
                        except rv.ReviewError as e:
                            st.error(str(e))
        with tab_rules:
            st.dataframe(pd.DataFrame([{
                'Rule': r['rule_id'], 'Valve': ', '.join(r['valve_ids'] or []) or 'any', 'Line': r['line'] or 'any',
                'Fluid': r['fluid'] or 'any', 'Class': r['piping_class'] or 'any',
                'Size': (f"{r['size_min']}–{r['size_max']}" if r['size_min'] is not None or r['size_max'] is not None
                         else 'any'),
                'Duty': r['duty'] or 'any', 'Required': r['required_type'], 'Priority': r['priority'],
                'Exceptions': ', '.join(r['exceptions']), 'Source': f"p.{r['source']['page']} §{r['source']['section']}"}
                for r in rs['rules']]), hide_index=True, width='stretch', height=260)
            st.caption(f"Synthetic valve-selection rules from {rs['document']} rev {rs['revision']}."
                       if rs['synthetic'] else 'Rules from a specification of unverified provenance.')
        with tab_psm:
            if not a['psm_document']:
                st.info('No PSM supplied: line numbers are not checked against the Piping Material Specification.')
            else:
                st.caption(f"Actual project PSM: {a['psm_document']} · index {a['psm_completeness']} · "
                           f"{len(a['psm_issues'])} extraction notes. These checks use the PSM, not the synthetic "
                           'valve specification.')
                st.dataframe(pd.DataFrame([{
                    'Valve no.': fx['valve_number'] or '(unread)', 'Line': fx['psm']['line'],
                    'Line certainty': fx['psm'].get('certainty'), 'PSM check': fx['psm']['status'],
                    'Details': '; '.join(f"{c['check']}: {c['status']}" for c in fx['psm']['checks'])}
                    for fx in a['findings'] if fx.get('psm')]), hide_index=True, width='stretch', height=260)
    if not table:
        reports()

if not table:
    st.stop()

# ----------------------------------------------------------------------------- right: selected finding inspector
with right, st.container(border=True, key='card_inspector'):
    col = STATUS_COLOUR[f['status']]
    line, cert = facts['line']['line']
    line_txt = line if isinstance(line, str) else (', '.join(line) if line else 'unknown')
    st.markdown(f"<div style='display:flex;justify-content:space-between;align-items:center'>"
                f"<span class='tv-big'>Valve {esc(f['valve_number'] or '(unread)')}</span>"
                f"{ui.chip(STATUS_LABEL[f['status']], col)}</div>", unsafe_allow_html=True)
    st.markdown(f"<div class='tv-finding' style='border-color:{col}'>{esc(f['explanation'])}<br>"
                f"<span class='tv-note'>{esc(rv.result_basis(f))}</span></div>", unsafe_allow_html=True)

    # Component identity
    ui.sec('Component identity')
    st.markdown(ui.kv([
        ('Detected type', f"<b>{esc(facts['symbol_type'])}</b>"),
        ('Classification', esc(facts['recognition_status'])),
        ('Valve number (OCR)', esc(f"{facts['valve_id'][0] or 'not read'} ({facts['valve_id'][2]})")),
        ('Nominal size · code', esc(f"{facts['valve_size_raw'] or 'not read'}\" · {facts['valve_code'] or 'no code'}")),
    ]), unsafe_allow_html=True)

    # Engineering context
    ui.sec('Engineering context')
    est = cert in ('certain', 'engineer_resolved')
    st.markdown(ui.kv([
        ('Associated pipeline', f"<code>{esc(line_txt)}</code>"),
        ('Fluid · piping class · line size', esc(' · '.join(str(facts['line'][k][0] or 'unknown')
                                                          for k in ('fluid', 'piping_class', 'line_size')))),
        ('Association status', f"<b style='color:{ui.GREEN if est else ui.AMBER}'>{esc(cert)}</b> · "
                               f"{esc(facts['association_state'])}"),
        ('Valve code vs symbol', esc(f"{f['code_consistency']['status']}: {f['code_consistency']['detail']}")),
    ]), unsafe_allow_html=True)

    # Visual comparison
    ui.sec('Actual symbol vs required symbol')
    v1, v2 = st.columns(2)
    v1.image(drawing_png(dp, d_sha, (), (x - 40, y - 26, x + 40, y + 26), 8.0), width=230,
             caption=f"Drawing: {facts['symbol_type']} (actual)")
    req = f.get('required_type')
    if req and ui.legend_symbol(req):
        prov = ' · provisional' if f['status'] == 'REVIEW_REQUIRED' else ''
        v2.image(ui.legend_symbol(req), width=230,
                 caption=f"Required: {req} (legend {leg_no}){prov} · "
                         f"{'synthetic' if rs['synthetic'] else 'unverified'} requirement")
    elif f['status'] == 'CONFLICTING_RULES':
        v2.markdown(f"<div class='tv-note' style='padding-top:1rem'><b style='color:{ui.RED}'>Conflicting "
                    f"requirements:</b> {esc(' / '.join(f.get('required_types') or []))}. No single required symbol "
                    'until an engineer resolves the conflict.</div>', unsafe_allow_html=True)
    else:
        v2.markdown("<div class='tv-note' style='padding-top:1rem'>No required symbol: no applicable rule was "
                    'established for this valve.</div>', unsafe_allow_html=True)

    # Validation finding
    ui.sec('Validation finding')
    rule_rows = [t for t in f.get('rules', []) if t['verdict'] != 'no']
    src = []
    for rid in f.get('governing_rules', []):
        r = rv.rule_by_id(S, rid)
        src.append(f"{rid}: {r['source']['document']} rev {r['source']['revision']}, page {r['source']['page']} "
                   f"§{r['source']['section']}")
    st.markdown(ui.kv([
        ('Outcome', f"<b style='color:{col}'>{esc(STATUS_LABEL[f['status']])}</b>"),
        ('Applicable rules', esc(', '.join(f.get('governing_rules') or []) or 'none established')),
        ('Source', '<br>'.join(esc(s) for s in src) or 'none'),
    ]), unsafe_allow_html=True)
    if f.get('psm'):
        st.markdown(f"<div class='tv-note' style='margin-top:.3rem'><b>PSM line check (actual PSM):</b> "
                    f"{esc(f['psm']['line'])} · {esc(f['psm']['status'])}</div>", unsafe_allow_html=True)

    # Engineering evidence
    ui.sec('Engineering evidence')
    with st.expander(f'Specification rules evaluated ({len(rule_rows)})'):
        st.dataframe(pd.DataFrame([{'Rule': t['rule_id'], 'Applies': t['verdict'], 'Priority': t['priority'],
                                    'Requires': t['required_type'], 'Why': '; '.join(t['reasons'])}
                                   for t in rule_rows] or
                                  [{'Rule': '-', 'Applies': 'none', 'Priority': '', 'Requires': '',
                                    'Why': f['explanation']}]), hide_index=True, width='stretch')
        for rid in f.get('governing_rules', [])[:2]:
            r = rv.rule_by_id(S, rid)
            st.image(spec_png(sp, s_sha, json.dumps(r)), width='stretch',
                     caption=f"{rid}: {r['source']['document']} rev {r['source']['revision']}, page "
                             f"{r['source']['page']} §{r['source']['section']} (highlight is display only)")
    if f.get('psm'):
        with st.expander(f"PSM check of {f['psm']['line']}: {f['psm']['status']}"):
            st.markdown(ui.kv([(c['check'], esc(f"{c['status']}: {c['detail']}")) for c in f['psm']['checks']]),
                        unsafe_allow_html=True)
    with st.expander('Technical evidence'):
        st.json({'finding_id': f['finding_id'], 'candidate_id': f['candidate_id'], 'facts': facts}, expanded=False)

    # Review decision
    ui.sec('Review decision')
    resolution_panel(f)
    dec = S.get('ev_decisions', {}).get(fid)
    if dec:
        st.success(f"{dec['action'].title()} by {dec['reviewer']} at {dec['at']}"
                   + (f" · required {dec['required_type']} · {dec['correction']}" if dec['action'] == 'approve' else ''))
    elif f['status'] in rv.APPROVABLE:
        who = st.text_input('Reviewer', key=f'ev_who_{fid}')
        rtype = None
        if f['status'] == 'CONFLICTING_RULES':
            rtype = st.selectbox('Resolve conflict to (deliberate choice)', f['required_types'], index=None,
                                 placeholder='choose a type', key=f'ev_type_{fid}')
            note = st.text_input('Rationale (required to authorise)', key=f'ev_note_{fid}')
        else:
            note = st.text_input('Note (optional)', key=f'ev_note_{fid}')
        actions = ([('approve', 'Authorise correction')] if f['status'] in rv.AUTHORISABLE else []) + \
            [('acknowledge', 'Acknowledge'), ('reject', 'Reject')]
        if f['status'] not in rv.AUTHORISABLE:
            st.caption('Review required: no correction can be authorised until the specific uncertainty is resolved. '
                       'Acknowledging records that the finding was seen; it changes nothing.')
        elif not LIVE:
            st.caption('Authorising records the engineering decision only. In read-only mode the correction is never '
                       'applied to a PDF.')
        cols_ = st.columns(len(actions))
        for btn, (action, label) in zip(cols_, actions):
            if btn.button(label, key=f'ev_{action}_{fid}', width='stretch',
                          type='primary' if action == 'approve' else 'secondary'):
                try:
                    rv.decide(S, fid, action, who, note, rtype)
                    st.rerun()
                except rv.ReviewError as e:
                    st.error(str(e))
    else:
        st.caption('No decision needed for this status.')
    if not LIVE:
        st.markdown('<div class="tv-ro"><b>Read-only mode</b><br>No corrected PDF generation or download.</div>',
                    unsafe_allow_html=True)

with centre:
    reports()
