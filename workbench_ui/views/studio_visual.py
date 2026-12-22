"""Correction Studio visual-review layout over the existing verified session/job workflow.

Initial selection and a genuine successful correction are the visual approval
checkpoint. Broader interaction qualification follows owner approval.
"""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from workbench_ui import adapter as A, design as D, jobs, state, theme as T, studio_theme
from workbench_ui.docking import docking
from workbench_ui.viewer import viewer
from workbench_ui.views import studio as base, workspace
from workbench_ui.views.common import b64

S = state.S
VIEWS = ['Original', 'Corrected', 'Side-by-side']
BODY_H = 'calc(100dvh - 168px)'               # the refreshed frame: header and status bar outside it
CANVAS_H = 'calc(var(--tn-body-h) - 112px)'   # drawing card minus its heading row and foot
SBS_H = 'calc(var(--tn-body-h) - 112px - 72px)'   # side by side: also minus the panel heading, padding and border


def _verified(job):
    if not job or job['state'] != 'applied':
        return False
    tx = job.get('result') or {}
    return bool(tx.get('status') == 'APPLIED' and tx.get('original_unchanged') and
                (tx.get('revalidation') or {}).get('passed') and tx.get('steps') and all(
                    s['change']['verification']['passed'] and all(c.get('passed') is True and
                        c.get('status', 'PASS') == 'PASS' for c in s['change']['verification']['checks']
                        if c.get('mandatory', True)) for s in tx['steps']))


def _symbols(left, right, source, target, corrected=False):
    def card(label, png, name, cls=''):
        image = f'<img src="{b64(png)}" alt="{T.esc(label)} symbol"/>' if png else ''
        return (f'<div class="studio-symbol {cls}"><div class="label">{label}</div>'
                f'<div class="symbol">{image}</div><div class="name">{T.esc(name)}</div></div>')
    st.markdown('<div class="studio-symbols">' + card('Original', left, A.type_label(source)) +
                card('Corrected' if corrected else 'Replacement', right, A.type_label(target), 'after') + '</div>',
                unsafe_allow_html=True)


def _capture_export(sim, job, head):
    current = S.get('studio_export')
    if _verified(job) and (not current or current['sha'] != head):
        tx = job['result']
        if tx['output_sha256'] == head:
            S['studio_export'] = {'input_key': S['ev_key'], 'sha': head,
                                  'pdf': sim.corrected_pdf_bytes(), 'report': json.dumps(sim.change_report(), indent=1)}


def _header(head, busy=False):
    export = S.get('studio_export')
    # a running correction will replace the working copy: saving waits for its verified result
    valid = bool(export and export['input_key'] == S.get('ev_key') and export['sha'] == head) and not busy
    with st.container(key='studio_header'):
        title, mode, save = st.columns([7.6, 1.3, 1.4], vertical_alignment='center', gap='small')
        with title:
            name = S.get('ev_inputs', {}).get('drawing', {}).get('name', 'P&ID drawing')
            st.markdown('<h1 class="studio-heading">Correction Studio</h1>'
                        f'<div class="studio-subtitle">{T.esc(name)}<span class="dot">•</span>'
                        f'{"Verified working copy" if valid else "Original drawing preserved"}</div>', unsafe_allow_html=True)
        with mode, st.container(key='studio_demo'):
            with st.popover('● Demo mode', use_container_width=True):
                workspace.demo_status()
        with save, st.container(key='studio_save'):
            st.download_button('Save PDF', export['pdf'] if valid else b'',
                               'corrected_SIMULATED_NOT_FOR_ENGINEERING_USE.pdf', 'application/pdf',
                               type='primary', disabled=not valid, use_container_width=True, key='studio_save_pdf',
                               help=None if valid else ('Available when the running correction has been verified' if busy else
                                                      'Available once a correction has been applied and verified'))


def _set_view(mode):
    S['studio_visual_view'] = mode


def _another():
    job = S.get('studio_job')
    if job and job['state'] != 'running':
        job['dismissed'] = True
    S['studio_iid'] = None
    S['studio_result'] = None
    S['studio_preview_requested'] = None
    S['_studio_focus'] = None


def _selection(inst, inv, busy):
    classified = [i for i in inst if i['recognition_status'] == 'classified']
    types = [t for t in inv if any(i['type_id'] == t for i in classified)]
    if state.keep('studio_type') not in types:
        S['studio_type'] = types[0] if types else None
    type_col, id_col = st.columns([1.15, 1], gap='small')
    with type_col:
        src = st.selectbox('Component type', types, format_func=A.type_label, key=state.wkey('studio_type'),
                           on_change=base._changed('studio_type'), disabled=busy)
    cands = sorted([i for i in classified if i['type_id'] == src],
                   key=lambda i: (i['valve_number'] is None, i['valve_number'] or '', i['instance_id']))
    by_id = {i['instance_id']: i for i in cands}
    if S.get('studio_iid') not in by_id:
        S['studio_iid'] = None
    with id_col:
        iid = st.selectbox('Component ID', list(by_id),
                           format_func=lambda x: by_id[x]['valve_number'] or x,
                           key=state.wkey('studio_iid'), index=None, placeholder='Select ID',
                           on_change=base._changed('studio_iid'), disabled=busy)
    targets = [t for t, r in inv.items() if r['replacement_target_supported'] and t != src]
    if state.keep('studio_target') not in targets:
        S['studio_target'] = next(iter(targets), None)
    target = st.selectbox('Replace with', targets, format_func=A.type_label,
                          key=state.wkey('studio_target'), on_change=base._changed('studio_target'), disabled=busy,
                          help='Supported geometry from the project legend. A target need not occur in this drawing.')
    return by_id.get(iid), src, target


def _corrected_ids():
    return {s_['instance_id'] for t in S.get('studio_applied', []) for s_ in t['steps']}


def _unverified(job):
    """Applied by the backend but not every mandatory check passed: never shown as a success, never exportable."""
    checks = job['result']['steps'][-1]['change']['verification']['checks']
    bad = [c['check'] for c in checks if c.get('mandatory', True) and c.get('status', 'PASS') != 'PASS']
    base._refusal('Correction not verified.', 'Not every mandatory verification check passed; Save PDF stays '
                  'disabled.', bad, plain='The working copy changed, but not every mandatory verification check '
                  'passed. It is not shown as a success and cannot be saved.')


def _report_summary(sim, job):
    """Readable change report: actual figures from the backend transaction, plus the full JSON download."""
    tx = job['result']
    step, native, reval = tx['steps'][-1], tx['native_accounting'], tx['revalidation']
    rows = [('Correction', f"Valve {job['request']['valve']}: {A.type_label(job['request']['source_type'])} → "
                           f"{A.type_label(job['request']['target_type'])}"),
            ('Layer', step['change']['edit']['layer']),
            ('Paths removed / inserted', f"{len(step['change']['edit']['removed'])} / {step['change']['edit']['inserted_count']}"),
            ('Paths unchanged from the original', f"{native['retained']:,}"),
            ('Layers preserved', 'Yes' if native['layers_preserved'] else 'NO'),
            ('Reopens without repair', 'Yes' if native['reopened_without_repair'] else 'NO'),
            ('Components re-detected', f"{len(reval.get('rows', []))} · {'passed' if reval.get('passed') else 'FAILED'}"),
            ('Original drawing unchanged', 'Yes' if tx.get('original_unchanged') else 'NO'),
            ('Approval', 'SIMULATED · not for engineering use')]
    st.markdown('<div class="studio-report">' + T.kv([(k, T.esc(str(v))) for k, v in rows]) + '</div>',
                unsafe_allow_html=True)
    st.download_button('Download full change report (JSON)', json.dumps(sim.change_report(), indent=1, default=str),
                       'change_report_SIMULATED.json', 'application/json', use_container_width=True,
                       key=f"studio_report_{job['id']}")


def _outcome_controls(job, inv):
    r = job['request']
    # The result itself retains the actual source ID/type and target. No reset
    # or reclassification of the selection is performed after publication.
    return {'instance_id': r['instance_id'], 'valve_number': r['valve'], 'type_id': r['source_type'], 'bbox': r['bbox']}


def _group_checks(checks):
    groups = {k: [] for k in ('Document integrity', 'Geometry preservation', 'Replacement correctness', 'Visual verification')}
    for c in checks:
        text = c['check']
        if text.startswith(('No rendered change', 'Layer visibility:', 'Rendered region')):
            key = 'Visual verification'
        elif text.startswith(('Removed paths', 'Removed ink', 'All other vector', 'Unrelated paths', 'Pipeline segments', 'Text unchanged')):
            key = 'Geometry preservation'
        elif text.startswith(('Original butterfly geometry', 'Original ball geometry', 'Original gate geometry', 'Original globe geometry',
                              'Ownership manifest', 'Replacement ', 'Revised PDF re-recognised', 'Connection ports', 'Valve tag', 'All other recognised')):
            key = 'Replacement correctness'
        else:
            key = 'Document integrity'
        groups[key].append(c)
    return groups


def _success(job, d, sim):
    r, tx = job['request'], job['result']
    elapsed = base._fmt_s(job['ended'] - job['started'])
    st.markdown('<div class="studio-result"><div class="result-title"><span class="status-icon">✓</span>'
                'Correction successful</div>'
                f'<div class="result-line">Valve {T.esc(r["valve"])}: {T.esc(A.type_label(r["source_type"]))}'
                f' → {T.esc(A.type_label(r["target_type"]))}</div>'
                f'<div class="result-time">Completed in {elapsed}</div></div>', unsafe_allow_html=True)
    left = base._crop(d.backend, r['bbox'], ('visual-before', r['instance_id']), margin=4)
    right = base._crop(sim, r['bbox'], ('visual-after', tx['output_sha256'], r['instance_id']), margin=4)
    _symbols(left, right, r['source_type'], r['target_type'], True)
    checks = tx['steps'][-1]['change']['verification']['checks']
    mandatory = [c for c in checks if c.get('mandatory', True)]
    supplementary = [c for c in checks if not c.get('mandatory', True)]
    blocks = []
    for name, group in _group_checks(checks).items():
        passed = sum(c.get('passed') is True for c in group)
        other = len(group) - passed          # only supplementary checks can be non-PASS here (see _verified)
        value = (f'✓ {passed}/{len(group)} passed' if not other else
                 f'{passed}/{len(group)} passed · {other} supplementary not conclusive')
        blocks.append(f'<div class="studio-checkgroup{" partial" if other else ""}"><div class="group-label">{name}</div>'
                      f'<div class="group-value">{value}</div></div>')
    st.markdown('<div class="studio-verify-head">Verification passed'
                f'<span>{sum(c.get("passed") is True for c in mandatory)}/{len(mandatory)} mandatory · '
                f'{sum(c.get("passed") is True for c in supplementary)}/{len(supplementary)} supplementary</span></div>'
                '<div class="studio-verifications">' + ''.join(blocks) + '</div>', unsafe_allow_html=True)
    with st.expander('Technical details & change report', expanded=False):
        st.caption('Mandatory and supplementary checks retain the backend acceptance policy unchanged.')
        st.dataframe(pd.DataFrame([{'Check': c['check'], 'Result': c.get('status', 'PASS' if c.get('passed') else 'FAIL'),
                                   'Required': 'Mandatory' if c.get('mandatory', True) else 'Supplementary',
                                   'Evidence': c.get('detail', '')} for c in checks]), hide_index=True,
                     use_container_width=True)


def _panel(d, sim, inst, inv, head, job, busy, previewing=False):
    success = _verified(job) and not job.get('dismissed')
    req = S.get('studio_preview_requested')
    previewed = bool(req and req[1:] == (S.get('studio_iid'), S.get('studio_target')))
    stage = 3 if success or busy else 2 if previewed or previewing else 1
    steps = '<div class="studio-step">' + ''.join(
                    f'<span class="{"on" if n == stage else ""}"><span class="num">{n}</span> {name}</span>'
                    + ('<span class="sep"></span>' if n < 3 else '')
                    for n, name in [(1, 'Select'), (2, 'Preview'), (3, 'Apply')]) + '</div>'
    st.markdown('<div class="studio-panel-heading"><h2 class="studio-panel-title">Replace Component</h2>'
                '<div class="studio-panel-desc">' + ('Verified correction · working copy preserved' if success else
                'Select a component and a symbol from the legend.') + '</div>' + ('' if success else steps) + '</div>', unsafe_allow_html=True)
    if success:
        selected = _outcome_controls(job, inv)
        with st.container(key='studio_editor_scroll'):
            _success(job, d, sim)
        with st.container(key='studio_action_footer'):
            st.button('Replace another component', use_container_width=True, on_click=_another, key='studio_another')
            with st.popover('View change report', use_container_width=True):
                _report_summary(sim, job)
        return selected, None
    with st.container(key='studio_editor_scroll'):
        selected, src, target = _selection(inst, inv, busy or previewing)
        if busy:
            base._progress(job)
        elif selected is None:
            st.markdown('<div class="studio-safe"><span class="check">◎</span><div>Select a component ID to locate and '
                        'highlight it on the drawing.</div></div>', unsafe_allow_html=True)
        else:
            source_png = base._crop(sim, selected['bbox'], ('visual-source', head, selected['instance_id']), margin=4)
            _symbols(source_png, inv[target]['preview_png'], src, target)
        note = st.empty()
        if selected is not None and not busy:
            a = selected.get('pipeline_association') or {}
            line = A.line_name(a)
            with st.expander('Component details', expanded=False):
                st.write({'Instance': selected['instance_id'], 'Pipeline': f'{line} · {a.get("state")}' if line else
                          'Not established', 'Layers': selected['source_layers']})
        if job and job['state'] not in ('running', 'applied') and not job.get('dismissed'):
            base._outcome(job, d, sim)
        elif job and job['state'] == 'applied' and not _verified(job) and not job.get('dismissed'):
            _unverified(job)
    with st.container(key='studio_action_footer'):
        if busy:
            st.button('Applying correction…', type='primary', disabled=True, use_container_width=True, key='studio_busy_apply')
            return selected, None
        if selected is None:
            with st.container(key='studio_preview'):
                st.button('Preview replacement', disabled=True, use_container_width=True)
            with st.container(key='studio_apply'):
                st.button('Apply correction', disabled=True, type='primary', use_container_width=True)
            return None, None
        key = (head, selected['instance_id'], target)
        done = selected['instance_id'] in _corrected_ids()
        with st.container(key='studio_preview'):
            if st.button('Previewing…' if previewing else 'Preview replacement', use_container_width=True,
                         key='studio_preview_button', disabled=done or previewing):
                S['studio_preview_requested'] = key
        pv, running = (_run_preview(sim, head, selected, target, note, src)
                       if S.get('studio_preview_requested') == key and not done else (None, False))
        allowed = bool(pv and pv.get('eligible')) and not running
        with st.container() if running else note.container():   # while running, the note holds the progress
            if running:
                st.empty()
            elif done:     # the backend refuses a second correction of the same component; say so before approval
                st.markdown('<div class="studio-safe"><span class="check">ⓘ</span><div>This component was already '
                            'corrected in this working copy. Choose another component.</div></div>',
                            unsafe_allow_html=True)
            elif pv and not allowed:
                base._refusal('Replacement needs review.', pv.get('reason'))
            elif allowed:
                n = len(pv['source_ownership'].get('owned_spans') or [])
                st.markdown(f'<div class="studio-safe"><span class="check">✓</span><div>Preview ready · {n} owned paths. '
                            'Saved-copy checks will verify contacts and surrounding geometry before export.</div></div>', unsafe_allow_html=True)
            else:
                st.markdown('<div class="studio-mini-note">Preview checks the selected geometry before enabling correction.</div>',
                            unsafe_allow_html=True)
        ack_key = f'visual_ack_{head[:10]}_{selected["instance_id"]}_{target}'
        with st.container(key='studio_ack'):     # fixed key: the tick must never be remounted away
            ack = st.checkbox('Simulated approval · not for engineering use', disabled=not allowed, key=ack_key)
        with st.container(key='studio_apply'):
            if st.button('Apply correction', type='primary', use_container_width=True, disabled=not (allowed and ack), key='studio_apply_visual'):
                request = {'instance_id': selected['instance_id'], 'target_type': target, 'source_sha256': pv['source_sha256'],
                           'source_type': src, 'valve': selected['valve_number'] or selected['instance_id'], 'bbox': list(selected['bbox'])}
                try:
                    S['studio_job'] = jobs.start(sim, request, base.OPERATOR)
                    S['studio_result'] = None
                except jobs.Busy:
                    st.warning('A correction is already running on this working copy.')
                st.rerun()
        hint = ('This component is already corrected.' if done else
                'Preview running: Apply correction is enabled only after the backend finishes the preview.' if running else
                'Next: press Preview replacement.' if pv is None else
                'This replacement cannot be applied (reason above).' if not allowed else
                'Next: tick the simulated approval to enable Apply correction.' if not ack else
                'Ready: press Apply correction.')
        st.markdown(f'<div class="studio-next">{hint}</div>', unsafe_allow_html=True)
    return selected, pv


def _run_preview(sim, head, selected, target, note, src=None):
    """The backend preview (cached per working copy, component and target). It runs in a background job
    (jobs.start_preview) so the page stays live and shows the stages the backend reports. Returns
    (preview or None, running)."""
    cache = base._cache().setdefault('previews', {})
    key = (head, selected['instance_id'], target)
    if key in cache:
        return cache[key], False
    job = jobs.latest_preview(sim)
    if job is None or job.get('key') != key:
        try:
            jobs.start_preview(sim, selected['instance_id'], target, key=key,
                               info={'valve': selected['valve_number'] or selected['instance_id'], 'source_type': src})
        except jobs.Busy as e:
            with note.container():
                st.warning(str(e))
            return None, True
        st.rerun()       # redraw with the controls disabled and the progress shown
    if job['state'] == 'running':
        with note.container():
            base._progress(job)       # polls once a second; reruns the page when the preview finishes
        return None, True
    # terminal: a backend refusal or error is shown, never hidden
    cache[key] = job['result'] if job['state'] == 'done' else {'eligible': False, 'reason': job['error']}
    return cache[key], False


def _path_shapes(d, geometry, style):
    shapes = []
    for path in geometry:
        commands = []
        for op, points in path['items']:
            if op == 'h':
                commands.append('Z')
            elif op in ('m', 'l', 'c'):
                pts = [d.to_view(p) for p in points]
                commands.append(op.upper() + ' '.join(f'{x:.5f},{y:.5f}' for x, y in pts))
        shapes.append({'t': 'path', 'd': ' '.join(commands), 'c': style, 'sw': 2.5})
    return shapes


def _canvas(d, sim, selected, pv, job):
    has_copy = bool(S.get('studio_applied'))
    success = _verified(job) and not job.get('dismissed')
    if success and S.get('_visual_result_view') != job['id']:
        S['_visual_result_view'] = job['id']
        S['studio_visual_view'] = 'Corrected'
    mode = S.get('studio_visual_view', 'Original') if has_copy else 'Original'
    with st.container(key='studio_view'):
        cols = st.columns([1.9, 1, 1, 1.15], gap='small', vertical_alignment='center')
        cols[0].markdown('<div class="studio-view-heading"><h2 class="studio-panel-title">Drawing workspace</h2>'
                         '<div class="studio-document-state"><span class="state-dot"></span>'
                         f'{"Working copy with simulated corrections" if has_copy else "Original · read-only"}</div></div>',
                         unsafe_allow_html=True)
        for col, label in zip(cols[1:], VIEWS):
            with col:
                st.button(label, type='primary' if label == mode else 'secondary', use_container_width=True,
                          disabled=label != 'Original' and not has_copy, on_click=_set_view, args=(label,), key='studio_mode_'+label)
    boxes = S.get('studio_bboxes', {})
    corrected = {} if mode == 'Original' else {      # green: components corrected in the working copy
        s_['instance_id']: {'t': 'rect', 'b': d.rect_to_view(boxes[s_['instance_id']]), 'pad': 6, 'c': 'ins2', 'sw': 2.5,
                            'fs': 15, 'tip': 'Corrected in the working copy',
                            'label': f"{s_['valve_number']} → {A.type_label(s_['target_type']).replace(' valve', '')}"}
        for t in S.get('studio_applied', []) for s_ in t['steps'] if s_['instance_id'] in boxes}
    shapes = []
    if selected is not None:
        bbox = d.rect_to_view(selected['bbox'])
        if S.get('_studio_focus') != ('visual', selected['instance_id']):
            S['_studio_focus'] = ('visual', selected['instance_id'])
            state.focus(bbox, 'studio', zoom=11)
        if selected['instance_id'] in corrected:     # one marker: the corrected one, emphasised
            corrected[selected['instance_id']].update(sw=3.5, fs=18)
        else:
            shapes = [{'t': 'rect', 'b': bbox, 'padpx': 9, 'c': 'pickring', 'sw': 3},
                      {'t': 'rect', 'b': bbox, 'padpx': 3, 'c': 'pick', 'sw': 3, 'lc': 'pickt', 'fs': 18, 'pr': 100,
                       'tip': 'Selected component', 'label': str(selected['valve_number'] or selected['instance_id'])}]
        if pv and pv.get('eligible') and mode != 'Side-by-side':
            shapes += _path_shapes(d, pv['source_ownership'].get('paths', []), 'studio-removal')
            shapes += _path_shapes(d, (pv.get('target_insertion') or {}).get('paths') or [], 'studio-insertion')
    shapes = list(corrected.values()) + shapes
    original = d.render((), 3.)
    current = base._current_render(d, sim)
    if mode == 'Side-by-side' and has_copy:
        # Two equal, bordered panels with large headings; the divider is drawn by the panel row (studio_theme),
        # outside both drawing canvases, so zoom, pan and resizing never move or hide it. Zoom and pan stay
        # synchronised (sync='studio_visual'); the canvases lose only the heading row's height.
        with st.container(key='studio_sbs'):
            a, b = st.columns(2, gap='medium')
            for col, key, title, render_, color in ((a, 'studio_before', 'Original Drawing', original, T.TEAL),
                                                    (b, 'studio_after', 'Corrected Drawing', current, T.GREEN)):
                with col, st.container(key=key + '_panel'):
                    st.markdown(f'<div class="studio-sbs-title"><span class="dot" style="background:{color}"></span>'
                                f'{title}</div>', unsafe_allow_html=True)
                    viewer(key, render_, shapes, focus=state.focus_for('studio'), sync='studio_visual',
                           height=SBS_H, min_height=300, hint=False, cad=True)
    else:
        viewer('studio_visual', current if mode == 'Corrected' else original, shapes, focus=state.focus_for('studio'),
               height=CANVAS_H, min_height=300, cad=True, minimap=True,
               legend=[{'color': T.TEAL, 'label': 'Selected component'}]
                      + ([{'color': T.GREEN, 'label': 'Corrected in the working copy'}] if corrected else []))
    st.markdown('<div class="studio-canvas-foot">' + ('Preview: red = owned geometry to remove · green = replacement geometry'
                if pv and pv.get('eligible') and mode != 'Side-by-side' else
                'Layered vector PDF · Display overlays do not modify the drawing') + '</div>', unsafe_allow_html=True)


def render():
    studio_theme.setup()
    D.setup(BODY_H)
    state.require_documents()
    if not state.simulation_enabled():
        st.info('Simulated correction is disabled. Production correction remains disabled.')
        st.stop()
    d, sim = state.drawing(), base.sim_session()
    job = S.get('studio_job')
    latest = jobs.latest(sim)
    if latest and (job is None or latest['started'] > job['started']):
        job = S['studio_job'] = latest
    busy = bool(job and job['state'] == 'running')
    pjob = jobs.latest_preview(sim)
    previewing = bool(pjob and pjob['state'] == 'running') and not busy
    if job and job['state'] == 'applied' and not job.get('recorded'):   # the working copy changed either way
        job['recorded'] = True
        S.setdefault('studio_applied', []).append(job['result'])
        S.setdefault('studio_bboxes', {})[job['request']['instance_id']] = job['request']['bbox']
        S['studio_result'] = job['id']
        base._cache().pop('previews', None)
    if busy:
        head, inst, inv = S['_studio_head'], S['_studio_inst'], S['_studio_inv']
    else:
        head = base._head(sim)
        inst, inv = base._instances(sim, head), base._inventory(sim, head)
        S['_studio_head'], S['_studio_inst'], S['_studio_inv'] = head, inst, inv
        _capture_export(sim, job, head)
    _header(head, busy)
    with st.container(key='studio_workspace'):
        canvas, panel = st.columns([2.15, 1], gap='medium')
        with panel, st.container(key='studio_side'):
            selected, preview = _panel(d, sim, inst, inv, head, job, busy, previewing)
        with canvas, st.container(key='studio_canvas'):
            _canvas(d, sim, selected, preview, job)
    docking('studio', 'studio_workspace', ('canvas', 'right'), widths={'right': 470}, min_width=380)
    with st.container(key='tn_bottom'):
        D.status_bar('<b>Correction Studio</b> · ' + ('a correction is running on the disposable working copy' if busy
                     else 'simulated corrections on a disposable working copy; the original drawing is never modified; '
                     'each replacement is decided by the backend checks'), D.BLUE if busy else D.TEAL,
                     'clock' if busy else 'lock')
