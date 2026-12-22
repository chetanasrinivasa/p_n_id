"""6. Correction Studio: manual replacement of one drawing component on a disposable working copy (SIMULATED).

Engineer workflow: component type -> component ID (auto locate, highlight and zoom) -> replacement symbol from the legend
-> original and replacement side by side with the backend's proposed removal / insertion -> Apply Correction ->
observed progress -> result with verification, Before / After / Side by side, permitted export.

Execution is the real backend transaction (backend_workbench.BackendSession.apply_requests) with its preview binding,
SIMULATED approval, ownership checks, raster/vector verification, revalidation, native accounting and all-or-nothing
publication. It runs in a worker thread (workbench_ui.jobs) so the page stays responsive and always reaches a visible
terminal state. Nothing here writes to the original drawing.
"""
from __future__ import annotations

import json
import os
import time

import pandas as pd
import streamlit as st

import simulated_demo as sd
from demo_correction import explain
from workbench_ui import adapter as A, jobs, state, theme as T
from workbench_ui.viewer import viewer
from workbench_ui.views.common import b64

S = state.S
OPERATOR = 'Demo operator'
RETRY = 'To try again, tick the approval again and press Apply Correction, or choose another component or symbol.'
VIEWS = ['After', 'Before', 'Side by side']


def fault_demo():
    return os.environ.get('TENOVA_WORKBENCH_FAULT_DEMO') == '1'


# ============================================================================================ backend session

def sim_session():
    """Per-browser-session SIMULATED backend session on its own disposable copy of the original drawing."""
    if not state.simulation_enabled():
        return None
    cur = S.get('wb_sim')
    if cur is None or cur[0] != S['ev_key']:
        if cur is not None and not jobs.running(cur[1]):
            cur[1].close()
        d_path = _paths()[0]
        with st.spinner('Preparing a disposable working copy of the drawing (about 20 s)…'):
            cur = (S['ev_key'], A.open_session(d_path.name, d_path.read_bytes(), simulated=True))
        S['wb_sim'] = cur
        _forget()
    return cur[1]


def _paths():
    import review as rv
    return rv.paths(S)


def _forget():
    for k in ('studio_job', 'studio_result', 'studio_cache', 'studio_applied', 'studio_bboxes', '_studio_head',
              '_studio_inst', '_studio_inv', '_studio_focus'):
        S.pop(k, None)


def _cache():
    return S.setdefault('studio_cache', {})


def _head(sim):
    """SHA-256 of the current working copy (cached per applied transaction; never called while a job runs)."""
    c = _cache()
    n = len(S.get('studio_applied', []))
    if c.get('head', (None,))[0] != n:
        c['head'] = (n, sim.change_report()['current_sha256'])
    return c['head'][1]


def _instances(sim, head):
    c = _cache()
    if c.get('inst', (None,))[0] != head:
        c['inst'] = (head, sim.instances())
    return c['inst'][1]


def _inventory(sim, head):
    c = _cache()
    if c.get('inv', (None,))[0] != head:
        c['inv'] = (head, {r['type_id']: r for r in sim.legend_inventory()['components']})
    return c['inv'][1]


def _preview(sim, head, iid, tgt):
    c = _cache().setdefault('previews', {})
    key = (head, iid, tgt)
    if key not in c:
        with st.spinner('Preparing the proposed replacement…'):
            try:
                c[key] = sim.preview(iid, tgt)
            except Exception as e:      # a backend refusal is shown, never hidden
                c[key] = {'eligible': False, 'reason': f'{type(e).__name__}: {e}'}
    return c[key]


def _crop(session, bbox, key, scale=9.0, margin=16):
    """Magnified crop of the real document around a component (backend renderer, display only)."""
    c = _cache().setdefault('crops', {})
    if key not in c:
        x0, y0, x1, y1 = bbox
        c[key] = session.render(page=0, scale=scale, clip=[x0 - margin, y0 - margin, x1 + margin, y1 + margin])['png']
    return c[key]


def _current_render(d, sim):
    """Display rendering of the current working copy (the original until a correction has been applied)."""
    if not S.get('studio_applied'):
        return d.render((), 3.0)
    c = _cache()
    n = len(S['studio_applied'])
    if c.get('wc', (None,))[0] != n:
        c['wc'] = (n, A.render_bytes(sim.corrected_pdf_bytes(), 3.0))
    return c['wc'][1]


# ============================================================================================ small blocks

def _refusal(head, reason, failed=(), plain=None):
    plain = plain or explain.explain(reason or '')
    items = ''.join(f'<li>{T.esc(x)}</li>' for x in failed)
    st.markdown(f'<div class="wb-refusal"><b>{T.esc(head)}</b> {T.esc(plain)}'
                + (f'<div style="margin-top:6px">Failed checks:<ul style="margin:4px 0 0 18px">{items}</ul></div>'
                   if items else '') + '</div>', unsafe_allow_html=True)
    if reason and plain != reason:
        with st.expander('Technical reason'):
            st.code(reason, language=None)


def _ok(html_text):
    st.markdown(f'<div class="wb-ok">{html_text}</div>', unsafe_allow_html=True)


def _pair(left_title, left_png, left_name, right_title, right_png, right_name, note=''):
    def side(t, png, name):
        return (f'<div class="side"><div class="t">{T.esc(t)}</div>'
                + (f'<img src="{b64(png)}"/>' if png else '<div style="height:120px"></div>')
                + f'<div class="n">{T.esc(name)}</div></div>')
    st.markdown('<div class="wb-compare sm">' + side(left_title, left_png, left_name) + side(right_title, right_png, right_name)
                + '</div>' + (f'<div class="wb-cap">{note}</div>' if note else ''), unsafe_allow_html=True)


def _fmt_s(sec):
    sec = int(sec)
    return f'{sec // 60} min {sec % 60:02d} s' if sec >= 60 else f'{sec} s'


def _pipeline_text(i):
    a = i.get('pipeline_association') or {}
    name = A.line_name(a)
    if name and a.get('state') in ('algorithmically_supported', 'engineer_verified'):
        return T.esc(name)
    if name:
        return f"{T.esc(name)} <span style='color:{T.MUTED};font-weight:500'>(not reliably determined)</span>"
    return f"<span style='color:{T.MUTED};font-weight:500'>Not reliably determined</span>"


# ============================================================================================ progress

def progress_html(job, now=None):
    """Progress of a running correction or preview: the stages the backend has reached (in its order), the current
    one, elapsed time and an indeterminate activity bar. Stage counts are completed work; no percentages."""
    preview = job.get('kind') == 'preview'
    stages = jobs.PREVIEW_STAGES if preview else jobs.STAGES
    order = [k for k, _ in stages]
    cur = order.index(job['stage']) if job['stage'] in order else 0
    seen = {s: t for s, t in job['timeline']}
    rows = []
    for k, (key, label) in enumerate(stages):
        cls, mark = ('done', '✓') if k < cur else (('cur', '') if k == cur else ('todo', ''))
        when = f"<span class='t'>{_fmt_s(seen[key] - job['started'])}</span>" if key in seen else ''
        rows.append(f"<div class='st {cls}'><span class='m'>{mark}</span><span class='l'>{T.esc(label)}</span>{when}</div>")
    r = job['request']
    what = (f"valve {T.esc(r.get('valve') or r.get('instance_id', ''))}"
            + (f": {T.esc(A.type_label(r['source_type']).lower())}" if r.get('source_type') else '')
            + f" → {T.esc(A.type_label(r['target_type']).lower())}")
    usual = ('usually 5–15 seconds. Nothing is changed by a preview.' if preview else
             'usually under 2 minutes per valve. The result appears here only when the backend transaction finishes.')
    return (f"<div class='wb-run'><div class='h'>{'Previewing replacement' if preview else 'Applying correction'} · "
            f"{what}</div><div class='wb-indet'><div></div></div>"
            f"<div class='now'>Stage {cur + 1} of {len(stages)}: {T.esc(jobs.STAGE_LABEL.get(job['stage'], ''))}…</div>"
            + ''.join(rows) +
            f"<div class='el'>{_fmt_s((now or time.time()) - job['started'])} elapsed · {usual} "
            'The page stays usable.</div></div>')


def _progress(job, every=1.0):
    def tick():
        if job['state'] != 'running':
            st.rerun()      # whole page: render the terminal state
        st.markdown(progress_html(job), unsafe_allow_html=True)
    st.fragment(tick, run_every=every)()


# ============================================================================================ outcome

def _outcome(job, d, sim):
    st_ = job['state']
    r = job['request']
    if st_ == 'applied':
        tx = job['result']
        step = tx['steps'][-1]
        v = step['change']['verification']
        native = tx['native_accounting']
        reval = tx['revalidation']
        export_ok = tx['status'] == 'APPLIED' and bool(reval.get('passed')) and bool(tx.get('original_unchanged'))
        _ok(f"<b>Correction applied and verified</b> · valve {T.esc(r['valve'])}: "
            f"{T.esc(A.type_label(r['source_type']).lower())} → {T.esc(A.type_label(r['target_type']).lower())} "
            f"in {_fmt_s(job['ended'] - job['started'])}.<br>"
            f"<span style='font-size:14.5px'>Output: <b>saved vector replacement</b> in a disposable working copy "
            f"(the symbol's paths removed and the legend's vector paths inserted on layer "
            f"{T.esc(step['change']['edit']['layer'])}) — not a graphical overlay. SIMULATED approval: not for "
            "engineering use.</span>")
        crops = job.setdefault('crops', {})
        if 'before' not in crops:
            crops['before'] = _crop(d.backend, r['bbox'], ('orig', r['instance_id']))
            crops['after'] = _crop(sim, r['bbox'], ('wc', tx['output_sha256'], r['instance_id']))
        _pair('Original (magnified)', crops['before'], A.type_label(r['source_type']),
              'Corrected (magnified)', crops['after'], A.type_label(r['target_type']))

        def good(b):
            return f"<b style='color:{T.GREEN if b else T.RED}'>{'Yes' if b else 'NO'}</b>"
        tally = v['tally']
        st.markdown('<div class="wb-panel"><h4>Verification results</h4>' + T.kv([
            ('Replacement checks', f"<b>{tally['pass']}/{tally['total']}</b> passed"
             + (f" ({tally['inconclusive']} inconclusive)" if tally.get('inconclusive') else '')),
            ('Paths removed / inserted', f"{len(step['change']['edit']['removed'])} / "
                                         f"{step['change']['edit']['inserted_count']} in this correction"
             + (f" · {native['removed']} / {native['inserted']} across all {n_applied} corrections"
                if (n_applied := sum(len(t['steps']) for t in S.get('studio_applied', []))) > 1 else '')),
            ('Paths unchanged from the original', f"{native['retained']:,}"),
            ('Layers preserved', good(native['layers_preserved'])),
            ('Reopens without repair', good(native['reopened_without_repair'])),
            ('Revalidation', good(reval.get('passed')) + f" · {len(reval.get('rows', []))} components re-detected"),
            ('Original drawing unchanged', good(tx.get('original_unchanged')))]) + '</div>', unsafe_allow_html=True)
        with st.expander(f"All {tally['total']} replacement checks"):
            st.dataframe(pd.DataFrame([{'Check': c['check'], 'Result': c.get('status') or ('PASS' if c['passed'] else 'FAIL'),
                                        'Detail': str(c.get('detail', ''))[:160]} for c in v['checks']]),
                         hide_index=True, use_container_width=True)
        if export_ok:
            st.download_button('Export corrected PDF (SIMULATED · not for engineering use)', sim.corrected_pdf_bytes(),
                               'corrected_SIMULATED_DEMO_NOT_FOR_ENGINEERING_USE.pdf', 'application/pdf',
                               type='primary', use_container_width=True, key=f"dl_pdf_{job['id']}")
            st.download_button('Download change report (JSON)', json.dumps(sim.change_report(), indent=2, default=str),
                               'change_report_SIMULATED_DEMO.json', 'application/json', use_container_width=True,
                               key=f"dl_rep_{job['id']}")
        else:
            st.markdown('<div class="wb-note">Export is not permitted: the saved copy did not pass revalidation or the '
                        'original-integrity check.</div>', unsafe_allow_html=True)
        return
    if st_ == 'failed':
        tx = job['result'] or {}
        failed = [c['check'] for c in ((tx.get('failed_verification') or {}).get('checks') or []) if not c.get('passed')]
        reason = tx.get('failure') or job['error']
        if jobs.INJECTED in (reason or ''):
            _refusal('Correction failed and was rolled back.', reason, failed,
                     plain='A failure was injected deliberately inside the transaction, before the first edit, to '
                           "show the failure path: the backend abandoned the transaction, nothing is recorded as "
                           'applied and the working drawing is byte-identical to before.')
        else:
            _refusal('Correction failed and was rolled back.', reason, failed)
        st.caption(f"Working copy unchanged: {'yes' if tx.get('head_unchanged') else 'NO'} · the original drawing is "
                   f"never modified · job {job['id']} (details in the application log).")
        st.caption(RETRY)
    elif st_ == 'rejected':
        _refusal('Correction refused by a safety check before any edit.', job['error'])
        st.caption(f"Nothing was changed · job {job['id']} (details in the application log).")
        st.caption(RETRY)
    else:
        _refusal('Correction could not be executed.', job['error'])
        st.caption(f"Nothing was published · job {job['id']} (details in the application log).")
        st.caption(RETRY)
        if job.get('diagnostics'):
            with st.expander('Diagnostics'):
                st.code(job['diagnostics'], language=None)


# ============================================================================================ page

def render():
    T.title('Correction Studio', 'Replace a drawing component with a legend symbol on a disposable working copy')
    state.require_documents()
    if not state.simulation_enabled():
        st.markdown('<div class="wb-note">Corrections are switched off (the application was not started with '
                    f'{sd.ENV}=enabled). The other workspaces remain fully usable.</div>', unsafe_allow_html=True)
        st.stop()
    d = state.drawing()
    sim = sim_session()
    job = S.get('studio_job')
    lj = jobs.latest(sim)
    if lj and (job is None or (lj['id'] != job['id'] and lj['started'] > job['started'])):
        job = S['studio_job'] = lj       # re-adopt a job whose submitting run was superseded
    busy = bool(job and job['state'] == 'running')
    if job and job['state'] == 'applied' and not job.get('recorded'):
        job['recorded'] = True
        S.setdefault('studio_applied', []).append(job['result'])
        S.setdefault('studio_bboxes', {})[job['request']['instance_id']] = job['request']['bbox']
        S['studio_result'] = job['id']
        _cache().pop('previews', None)
    if busy:      # never touch the backend session while its transaction runs
        head, inst, inv = S['_studio_head'], S['_studio_inst'], S['_studio_inv']
    else:
        head = _head(sim)
        inst, inv = _instances(sim, head), _inventory(sim, head)
        S['_studio_head'], S['_studio_inst'], S['_studio_inv'] = head, inst, inv

    left, right = st.columns([2.15, 1], gap='medium')
    with right:
        sel = _panel(d, sim, inst, inv, head, job, busy)
    with left:
        _drawing(d, sim, sel, job)


def _panel(d, sim, inst, inv, head, job, busy):
    st.markdown('<div class="wb-h2" style="font-size:21px;margin:0 0 4px 0">Manual Operation</div>',
                unsafe_allow_html=True)
    classified = [i for i in inst if i['recognition_status'] == 'classified']
    types = [t for t in inv if any(i['type_id'] == t for i in classified)]
    if S.pop('studio_from_link', False) and not busy:
        # Opened from Recognition or Validation (which show the original drawing): the component may already have a
        # different type in this working copy, so take its type from here; the previous outcome no longer applies.
        linked = next((x for x in classified if x['instance_id'] == S.get('studio_iid')), None)
        if linked:
            S['studio_type'] = linked['type_id']
        if job and job['state'] != 'running':
            job['dismissed'] = True
    if state.keep('studio_type') not in types:
        S['studio_type'] = types[0] if types else None
    src = st.selectbox('Component type', types, format_func=lambda t: f"{A.type_label(t)} "
                       f"({sum(i['type_id'] == t for i in classified)})", key=state.wkey('studio_type'),
                       on_change=_changed('studio_type'), disabled=busy)
    cands = sorted([i for i in classified if i['type_id'] == src],
                   key=lambda i: (i['valve_number'] is None, i['valve_number'] or '', i['instance_id']))
    numbers = [i['valve_number'] for i in classified if i['valve_number']]
    by_id = {i['instance_id']: i for i in cands}

    def ifmt(iid):
        n = by_id[iid]['valve_number']
        tail = '' if n and numbers.count(n) == 1 else ('  (valve number not unique)' if n else '  (no valve number)')
        return f"{n or '—'}  ·  {iid}{tail}"
    if S.get('studio_iid') not in by_id:
        S['studio_iid'] = None
    iid = st.selectbox('Component ID', list(by_id), format_func=ifmt, key=state.wkey('studio_iid'), index=None,
                       placeholder='Type a valve number or instance ID…', on_change=_changed('studio_iid'),
                       disabled=busy)
    i = by_id.get(iid)
    if i is None:
        st.markdown('<div class="wb-note">Choose a component: it is located, highlighted and zoomed on the drawing.'
                    '</div>', unsafe_allow_html=True)
        _outcome_or_progress(job, d, sim)
        _reset(busy)
        return None
    st.markdown('<div class="wb-panel">' + T.kv([
        ('Valve number', T.esc(i['valve_number'] or 'not read')),
        ('Instance ID', T.esc(i['instance_id'])),
        ('Recognition', T.recog_chip(i['recognition_status'])),
        ('Pipeline', _pipeline_text(i)),
        ('Drawing layers', T.esc(', '.join(i['source_layers']) or '—'))]) + '</div>', unsafe_allow_html=True)

    targets = list(inv)
    if state.keep('studio_target') not in targets or S['studio_target'] == src:
        S['studio_target'] = next((t for t in targets if t != src and inv[t]['replacement_target_supported']), targets[0])

    def tfmt(t):
        r = inv[t]
        if not r['replacement_target_supported']:
            return f'{A.type_label(t)} — reference only, not available'
        n = r['recognized_instance_count']
        return f'{A.type_label(t)} ({n} in drawing)' if n else f'{A.type_label(t)} (not in this drawing)'
    tgt = st.selectbox('Replace with (legend symbol)', targets, format_func=tfmt, key=state.wkey('studio_target'),
                       on_change=_changed('studio_target'), disabled=busy)

    if busy:      # the running correction replaces the preview area, directly under the selection
        _progress(job)
        st.button('Applying correction…', type='primary', use_container_width=True, disabled=True, key='studio_apply')
        return i
    ckey = ('wc', head, i['instance_id'])
    orig = _crop(sim, i['bbox'], ckey)
    _pair('Original (from the drawing)', orig, A.type_label(src),
          'Replacement (from the legend)', inv[tgt].get('preview_png'), A.type_label(tgt))

    block = None
    corrected = {s_['instance_id'] for t in S.get('studio_applied', []) for s_ in t['steps']}
    if i['instance_id'] in corrected:      # the backend refuses this too (duplicate correction); say so before approval
        block = ('This component was already corrected in this working copy. A second correction of the same '
                 'component is refused; use "Start again from the original drawing" to correct it differently.')
    elif tgt == src:
        block = 'The replacement symbol is the same as the current symbol.'
    elif not inv[tgt]['replacement_target_supported']:
        block = (f'{A.type_label(tgt)} is a reference symbol in the legend inventory (used to reject look-alikes). It '
                 'is not qualified as a replacement symbol.')
    pv = None
    if block:
        _refusal('Not available.', block, plain=block)
    else:
        pv = _preview(sim, head, i['instance_id'], tgt)
        if not pv['eligible']:
            _refusal('This replacement is not permitted.', pv.get('reason'))
    if pv and pv.get('eligible'):
        n_ins = (pv.get('target_insertion') or {}).get('path_count')
        _pair('Proposed removal', pv.get('removal_png'), 'Symbol geometry owned by this valve',
              'Proposed insertion', pv.get('replacement_png'), f'{n_ins or ""} legend paths aligned to the ports'.strip(),
              note='Neighbouring lines, text and instruments are protected from the edit.')

    allowed = bool(pv and pv.get('eligible')) and not block
    inject = False
    if fault_demo() and allowed:
        with st.expander('Demonstration: failure handling'):
            inject = st.checkbox('Inject a controlled failure inside the transaction (before the first edit)', key='studio_inject')
    ack = st.checkbox('I approve this correction as a SIMULATED demonstration (not for engineering use).',
                      key=f"studio_ack_{len(S.get('studio_applied', []))}_{i['instance_id']}_{tgt}",
                      disabled=not allowed)
    if st.button('Apply Correction', type='primary', use_container_width=True, disabled=not (allowed and ack),
                 key='studio_apply'):
        req = {'instance_id': i['instance_id'], 'target_type': tgt, 'source_sha256': pv['source_sha256'],
               'source_type': src, 'valve': i['valve_number'] or i['instance_id'], 'bbox': list(i['bbox'])}
        try:
            S['studio_job'] = jobs.start(sim, req, OPERATOR, inject_failure=inject)
            S['studio_result'] = None
        except jobs.Busy as e:
            S['studio_busy_note'] = str(e)
        st.rerun()
    if S.pop('studio_busy_note', None):
        st.warning('A correction is already running on this working copy; the request was not submitted twice.')
    st.markdown('<div class="wb-cap">Changes are made only to a disposable working copy. The original drawing is never '
                'modified.</div>', unsafe_allow_html=True)
    _outcome_or_progress(job, d, sim)
    _reset(busy)
    return i


def _outcome_or_progress(job, d, sim):
    if not job:
        return
    if job['state'] == 'running':
        _progress(job)
    elif not job.get('dismissed'):
        _outcome(job, d, sim)


def _changed(name):
    """Selection change: store it and leave the result view of the previous correction."""
    sync = state.synced(name)

    def cb():
        sync()
        S['studio_result'] = None
        j = S.get('studio_job')
        if j and j['state'] != 'running':
            j['dismissed'] = True
    return cb


def _reset(busy):
    if not S.get('studio_applied') or busy:
        return
    with st.expander('Start again from the original drawing'):
        st.caption('Discards the working copy and every simulated correction of this session (about 20 s). The '
                   'original drawing is untouched either way.')
        if st.button('Discard the working copy', use_container_width=True):
            cur = S.pop('wb_sim', None)
            if cur:
                cur[1].close()
            _forget()
            st.rerun()


# ============================================================================================ drawing

def _drawing(d, sim, sel, job):
    boxes = S.get('studio_bboxes', {})
    done = [{'t': 'rect', 'b': d.rect_to_view(boxes[s_['instance_id']]), 'pad': 5, 'c': 'ins2', 'sw': 3, 'fs': 15,
             'label': f"{s_['valve_number']} → {A.type_label(s_['target_type']).replace(' valve', '')}",
             'tip': 'Corrected in the working copy', 'iid': s_['instance_id']}
            for t in S.get('studio_applied', []) for s_ in t['steps'] if s_['instance_id'] in boxes]
    result_job = job if (job and job['state'] == 'applied' and S.get('studio_result') == job['id']) else None
    if result_job:
        _result_view(d, sim, result_job)
        return
    shapes = list(done)
    if sel is not None:
        b = d.rect_to_view(sel['bbox'])
        tgt = S.get('studio_target')
        was = next((x for x in done if x['iid'] == sel['instance_id']), None)
        if was:                          # one label only: the selection replaces the corrected marker it sits on
            shapes.remove(was)
        tail = (' · corrected' if was else
                f" → {A.type_label(tgt).replace(' valve', '')}" if tgt and tgt != sel['type_id'] else '')
        shapes += [{'t': 'rect', 'b': b, 'pad': 5, 'c': 'pickring', 'sw': 3},
                   {'t': 'rect', 'b': b, 'pad': 1.5, 'c': 'pick', 'sw': 3.5, 'lc': 'pickt', 'fs': 20, 'tip': 'Selected component',
                    'label': f"{sel['valve_number'] or sel['instance_id']}{tail}"}]
        if S.get('_studio_focus') != ('sel', sel['instance_id']):
            S['_studio_focus'] = ('sel', sel['instance_id'])
            state.focus(b, 'studio', zoom=9)
    legend = [{'color': T.TEAL, 'label': 'Selected component'}]
    if done:
        legend.append({'color': T.GREEN, 'label': 'Corrected in the working copy'})
    st.markdown(f"<div class='wb-vh'>{'Working copy (SIMULATED corrections applied)' if done else 'Original drawing'}"
                '</div>', unsafe_allow_html=True)
    viewer('studio', _current_render(d, sim), shapes, focus=state.focus_for('studio'), legend=legend,
           height='calc(100vh - 250px)')


def _result_view(d, sim, job):
    r = job['request']
    b = d.rect_to_view(r['bbox'])
    if S.get('_studio_focus') != ('res', job['id']):
        S['_studio_focus'] = ('res', job['id'])
        state.focus(b, 'studio', zoom=9)
    mode = st.segmented_control('View', VIEWS, key=state.wkey('studio_view', 'After'),
                                on_change=state.synced('studio_view', required=True), label_visibility='collapsed')
    mode = mode or 'After'
    lbl = f"{r['valve']} → {A.type_label(r['target_type']).replace(' valve', '')}"
    before = [{'t': 'rect', 'b': b, 'pad': 9, 'c': 'rem2', 'sw': 3, 'label': f"{r['valve']} (original)", 'fs': 17}]
    after = [{'t': 'rect', 'b': b, 'pad': 9, 'c': 'ins2', 'sw': 3, 'label': lbl, 'fs': 17}]
    wc = _current_render(d, sim)
    if mode == 'Side by side':
        c1, c2 = st.columns(2, gap='small')
        with c1:
            st.markdown('<div class="wb-vh">Before · original drawing</div>', unsafe_allow_html=True)
            viewer('studio_b', d.render((), 3.0), before, focus=state.focus_for('studio'), sync='studio',
                   height='calc(100vh - 300px)', hint=False)
        with c2:
            st.markdown(f'<div class="wb-vh" style="color:{T.GREEN}">After · corrected working copy (SIMULATED)</div>',
                        unsafe_allow_html=True)
            viewer('studio_a', wc, after, focus=state.focus_for('studio'), sync='studio',
                   height='calc(100vh - 300px)', hint=False)
        st.caption('Synchronized zoom: zooming or panning either drawing moves both.')
        return
    is_after = mode == 'After'
    st.markdown(f"<div class='wb-vh' style='color:{T.GREEN if is_after else T.NAVY}'>"
                f"{'After · corrected working copy (SIMULATED)' if is_after else 'Before · original drawing'}</div>",
                unsafe_allow_html=True)
    viewer('studio', wc if is_after else d.render((), 3.0), after if is_after else before,
           focus=state.focus_for('studio'), sync='studio', height='calc(100vh - 290px)',
           legend=[{'color': T.GREEN, 'label': 'Corrected component'}] if is_after else
           [{'color': T.RED, 'label': 'Original component', 'style': 'dash'}])
