"""End-to-end engineering correction demonstration with SIMULATED approvals (NOT FOR ENGINEERING USE).

Separate Streamlit entry point, deliberately outside the production application (app.py and pages/): it has its own
directory, so Streamlit does not attach the production pages, and the production pages cannot reach its simulated
context. Start (from the repository root):

    env -u TENOVA_LIVE_CORRECTION -u TENOVA_OWNERSHIP_STORE TENOVA_SIMULATED_DEMO=enabled \\
        .venv/bin/streamlit run demo_correction/app.py --server.port 8505

Every step calls the existing backend (review.py, replacement/, validation/): analysis, ownership preview, approval,
transactional vector correction with rollback, verification, revalidation. Nothing is hard-coded.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import demo_mode  # noqa: E402
import review as rv  # noqa: E402
import simulated_demo as sd  # noqa: E402
import ui_shell as ui  # noqa: E402
from demo_correction import demo_spec, evidence as ev, explain  # noqa: E402

st.set_page_config(page_title='TENOVA | Simulated correction demo (NOT FOR ENGINEERING USE)', layout='wide')
st.markdown(ui.CSS, unsafe_allow_html=True)
st.markdown("""<style>
.sd-banner {background:#FBE4E1; border:2px solid #C0392B; color:#7A1A10; border-radius:6px; padding:.55rem .9rem;
            font-weight:700; font-size:.95rem; letter-spacing:.01em;}
.sd-step {font-size:1.12rem; font-weight:700; color:#14284B; margin:1.0rem 0 .25rem 0; padding-top:.5rem;
          border-top:2px solid #DDE3EA;}
.sd-step .n {display:inline-block; background:#14284B; color:#fff; border-radius:50%; width:1.6rem; height:1.6rem;
             text-align:center; line-height:1.6rem; margin-right:.5rem; font-size:.9rem;}
.sd-ok {color:#1E7B34; font-weight:700;} .sd-bad {color:#B42318; font-weight:700;} .sd-warn {color:#A15C00; font-weight:700;}
</style>""", unsafe_allow_html=True)

S = st.session_state
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
PSM = ROOT / 'inputs' / '214THP1-SPINM-PSM-1000-001-7P00.docx'

st.markdown('<div class="tv-head"><div><div class="tv-title">TENOVA <span class="sep">|</span> End-to-end correction '
            'workflow</div><div class="tv-sub">Isolated development demonstration with simulated approvals</div></div>'
            '</div>', unsafe_allow_html=True)
st.markdown(f'<div class="sd-banner">{ui.esc(sd.LABEL)}. Approvals and reference templates are simulated, in '
            'memory, for this session only. Outputs are DEMO-stamped copies and must not be used for engineering. '
            'Production correction remains disabled.</div>', unsafe_allow_html=True)

# ------------------------------------------------------------------ safety gates of the demonstration process
if demo_mode.live_correction_enabled():
    st.error('TENOVA_LIVE_CORRECTION is set in this process. The simulated demonstration refuses to run alongside '
             'production correction; restart without it.')
    st.stop()
if not sd.enabled():
    st.error(f'Simulated-approval demonstration is disabled. Start this application with {sd.ENV}=enabled '
             '(see the module docstring). Production correction remains disabled either way.')
    st.stop()
st.caption(f'Production gate: {demo_mode.mode_label()} (TENOVA_LIVE_CORRECTION unset) · simulated demo: '
           f'{sd.ENV}=enabled · production template store: not used (in-memory registry only) · '
           'C-01 remains open.')


def step(n, title):
    st.markdown(f'<div class="sd-step"><span class="n">{n}</span>{ui.esc(title)}</div>', unsafe_allow_html=True)


def chip(status):
    label, col = ui.STATUS.get(status, (status, ui.GREY))
    return f'<span class="tv-chip" style="background:{col}1A;color:{col};border:1px solid {col}55">{label}</span>'


def mark(ok):
    return ('<span class="sd-ok">PASS</span>' if ok is True else '<span class="sd-bad">FAIL</span>' if ok is False
            else f'<span class="sd-warn">{ui.esc(str(ok))}</span>')


def current_ctx():
    c = S.get('sd_ctx')
    return c if c and c[0] == S.get('ev_key') else None


def findings_by_id():
    return {f['finding_id']: f for f in (S.get('ev_analysis') or {}).get('findings', [])}


def cands_by_id():
    return {c['id']: c for c in (S.get('ev_analysis') or {}).get('candidates', [])}


def target_type(f):
    d = S.get('ev_decisions', {}).get(f['finding_id'])
    if d and d.get('required_type'):
        return d['required_type']
    return f.get('required_type') or (S.get('sd_conflict_choice', {}).get(f['finding_id']))


def head_sha():
    return rv.corrections(S)['head_sha256'] or S['ev_inputs']['drawing']['sha256']


def get_preview(f, tt):
    key = (S['ev_analysis']['analysis_id'], head_sha(), f['candidate_id'], tt)
    cache = S.setdefault('sd_previews', {})
    if key not in cache:
        cache[key] = sd.preview(current_ctx()[1], rv.current_pdf(S), cands_by_id()[f['candidate_id']], tt,
                                detections=S['ev_analysis']['candidates'])
    return cache[key]


# =================================================================== 1. load
step(1, 'Load the P&ID')
c1, c2 = st.columns([3, 2])
with c1:
    src = st.radio('Inputs', ['Local development drawing PSO-3005 + synthetic demo specification + PSM',
                              'Upload documents'], label_visibility='collapsed')
    up = None
    if src.startswith('Upload'):
        a, b, c = st.columns(3)
        ud = a.file_uploader('Drawing (PDF)', type=['pdf'])
        us = b.file_uploader('Specification (PDF)', type=['pdf'])
        up_psm = c.file_uploader('PSM (DOCX, optional)', type=['docx'])
        if ud and us:
            up = ((ud.name, ud.getvalue()), (us.name, us.getvalue()),
                  (up_psm.name, up_psm.getvalue()) if up_psm else None)
    if st.button('Load and run engineering validation', type='primary'):
        if src.startswith('Local'):
            if not DRAWING.exists():
                st.error('Local development drawing not available')
                st.stop()
            docs = ((DRAWING.name, DRAWING.read_bytes()), (demo_spec.FILENAME, demo_spec.build_bytes()),
                    (PSM.name, PSM.read_bytes()) if PSM.exists() else None)
        else:
            docs = up
        if not docs:
            st.warning('Provide a drawing and a specification')
        else:
            for k in ('sd_previews', 'sd_conflict_choice', 'sd_last_tx', 'sd_native'):
                S.pop(k, None)
            rv.set_inputs(S, *docs)
            with st.spinner('Recognition, pipeline association and validation (about 30 s)...'):
                ok = rv.analyze(S)
            if ok:
                with st.spinner('Building the in-memory SIMULATED reference registry from this drawing...'):
                    S['sd_ctx'] = (S['ev_key'], sd.DemoContext.for_drawing(rv.paths(S)[0],
                                                                            S['ev_analysis']['candidates']))
            st.rerun()
with c2:
    if S.get('ev_inputs'):
        for k, v in S['ev_inputs'].items():
            st.markdown(f'<div class="tv-doc"><div class="k">{k.upper()}</div><div class="v">{ui.esc(v["name"])}'
                        f'</div><div class="tv-note">SHA-256 {v["sha256"][:16]}… · {v["size"]:,} bytes</div></div>',
                        unsafe_allow_html=True)
    st.caption('The synthetic demo specification is SYN-VSS-001 rev A plus one invented rule (SYN-D01: valve 4304 '
               'requires a butterfly valve). It is not a Tenova or customer requirement.')

if S.get('ev_error'):
    st.error(S['ev_error'])
if not S.get('ev_analysis') or not current_ctx():
    st.info('Load the documents to begin.')
    st.stop()

A = S['ev_analysis']
CTX = current_ctx()[1]
F = findings_by_id()
C = cands_by_id()
reg = CTX.registry
st.caption(f"Analysis {A['analysis_id']} · {len(A['findings'])} valves · rules: {A['ruleset']['document']} rev "
           f"{A['ruleset']['revision']} ({A['ruleset'].get('provenance')}) · SIMULATED registry: "
           f"{len(reg.templates)} references ({sum(1 for b in reg.built if b['instance'] == 'legend')} legend, "
           f"{sum(1 for b in reg.built if b['instance'] != 'legend')} drawing instances, leave-one-out), "
           f"{len(reg.skipped)} instances contributed no reference")

# =================================================================== 2. findings
step(2, 'Engineering validation findings')
summary = A['summary']
m = st.columns(len(summary))
for col, (k, v) in zip(m, summary.items()):
    col.metric(ui.STATUS.get(k, (k,))[0], v)
actionable = [f for f in A['findings'] if f['status'] in rv.APPROVABLE and f['valve_number']
              and ((f.get('required_type') and f['required_type'] != f['symbol_type'])
                   or f['status'] == 'CONFLICTING_RULES')]
scr = S.get('sd_screen', {})
df = pd.DataFrame([{**{k: r[k] for k in ('Valve no.', 'Drawing symbol', 'Required', 'Status')},
                    'Correction support (read-only preview)': scr.get(r['Finding'], ''),
                    **{k: r[k] for k in ('Rules', 'Result basis', 'Decision', 'Finding')}}
                   for r in rv.rows(S) if r['Status'] != 'COMPLIANT'])
st.dataframe(df, hide_index=True, width='stretch', height=min(36 * (len(df) + 1) + 4, 940))
cA, cB = st.columns([1, 3])
with cA:
    if st.button(f'Screen correction support for {len(actionable)} actionable findings'):
        prog = st.progress(0.0, 'Read-only ownership preview...')
        out = {}
        for i, f in enumerate(actionable):
            tt = target_type(f) or (f.get('required_types') or [None])[0]
            if tt:
                p = get_preview(f, tt)
                out[f['finding_id']] = (f"supported → {tt}" if p['supported'] else
                                        f"routed to review: {explain.short(p.get('reason') or p.get('audit_detail') or p.get('replacement_error'))}")
            prog.progress((i + 1) / len(actionable), f"{f['valve_number']}...")
        S['sd_screen'] = out
        st.rerun()
with cB:
    st.caption('Screening runs the same ownership engine, leave-one-out reference selection and continuous/raster '
               'removal gate the correction uses, read-only. A finding that is not supported is routed to engineer '
               'review; no automatic correction is offered for it.')

# =================================================================== 3. select
step(3, 'Select a valve finding')
labels = {f['finding_id']: f"{f['valve_number']} · {f['symbol_type']} → "
                           f"{f.get('required_type') or '/'.join(f.get('required_types') or [])} · "
                           f"{ui.STATUS.get(f['status'], (f['status'],))[0]}"
                           + (f" · {scr[f['finding_id']]}" if f['finding_id'] in scr else '')
          for f in actionable}
fid = st.selectbox('Finding', list(labels), format_func=labels.get, key='sd_fid')
f = F[fid]
cand = C[f['candidate_id']]

# =================================================================== 4. proposed correction
step(4, 'Proposed correction')
c1, c2 = st.columns([2, 3])
with c1:
    st.markdown(f"{chip(f['status'])} &nbsp; valve **{f['valve_number']}** · drawing symbol **{f['symbol_type']}** · "
                f"required **{f.get('required_type') or ' / '.join(f.get('required_types') or [])}**",
                unsafe_allow_html=True)
    st.markdown(f"Governing rules: {', '.join(f.get('governing_rules') or []) or '-'}  \n"
                f"Basis: {rv.result_basis(f)}")
    if f.get('explanation'):
        st.caption(f['explanation'] if isinstance(f['explanation'], str) else str(f['explanation']))
    decided = S.get('ev_decisions', {}).get(fid)
    if f['status'] == 'REVIEW_REQUIRED' and not rv.corrections(S)['applied']:
        line, cert = f['facts']['line']['line']
        st.warning(f'Review required: the pipeline line is {cert}. A correction cannot be authorised until the '
                   'specific uncertainty is resolved.')
        if line and cert not in ('certain', 'engineer_resolved'):
            options = line if isinstance(line, list) else [line]
            chosen = st.selectbox('Line confirmed on the drawing (SIMULATED engineer resolution)', options)
            who = st.text_input('Demo operator', 'demo operator', key='sd_who_res')
            if st.button('Record SIMULATED line resolution'):
                try:
                    rv.resolve_line(S, fid, sd.simulated_reviewer(who), chosen,
                                    'SIMULATED demo resolution: line followed on the drawing')
                    S.pop('sd_screen', None)
                    st.rerun()
                except (rv.ReviewError, sd.SimulatedDemoDisabled) as e:
                    st.error(str(e))
    if f['status'] == 'CONFLICTING_RULES' and not decided:
        S.setdefault('sd_conflict_choice', {})
        ch = st.radio('Rule conflict: deliberately choose the type (no default)', f.get('required_types') or [],
                      index=None, key=f'sd_conf_{fid}')
        if ch:
            S['sd_conflict_choice'][fid] = ch
tt = target_type(f)
with c2:
    st.image(ev.overview(rv.current_pdf(S), [(cand['bbox'], (192, 57, 43), f"{f['valve_number']}")], scale=2.0,
                         around=cand['center'], half=(150, 80)),
             caption='Location on the working drawing (region around the valve)', width='stretch')

if not tt:
    st.info('Choose the required type to continue.')
    st.stop()

# =================================================================== 5 + 6. removal geometry and replacement
with st.spinner('Read-only ownership preview on the working copy...'):
    pv = get_preview(f, tt)
step(5, 'Exact geometry proposed for removal')
c1, c2 = st.columns([2, 3])
with c1:
    st.image(pv['removal_png'], caption='Green: owned paths proposed for removal; blue: retained; orange/red/purple: '
                                        'blocking paths. Rendered from the engine decision, not a sketch.',
             width=430)
with c2:
    if pv['decision'] == 'automatic':
        st.markdown(f"Ownership: **automatic** · reference **{pv.get('template')}** (SIMULATED approval, "
                    "never the symbol's own geometry)")
        st.markdown(f"Paths proposed for removal: **{len(pv['owned_spans'])}** · protected paths in the envelope: "
                    f"{pv.get('protected')}")
        st.markdown(f"Continuous + raster removal gate: {mark(pv['audit_passed'])}", unsafe_allow_html=True)
        st.caption(pv['audit_detail'])
    else:
        st.markdown(f"Ownership: **{pv['decision']}** <span class='sd-bad'>no automatic correction</span>",
                    unsafe_allow_html=True)
    st.markdown(f"**Routing:** {pv['route']}")
    if not pv['supported']:
        st.error(explain.explain(pv.get('reason') or pv.get('audit_detail') or pv.get('replacement_error') or ''))
        with st.expander('Backend reason (verbatim)'):
            st.code(pv.get('reason') or pv.get('audit_detail') or pv.get('replacement_error'), language=None)

step(6, 'Replacement symbol')
if pv.get('replacement_png'):
    c1, c2 = st.columns([2, 3])
    c1.image(pv['replacement_png'], caption=f"{tt} geometry that would be inserted ({pv['replacement_paths']} paths), "
                                            'mapped into the symbol frame', width=330)
    src_ = pv['replacement_source']
    c2.markdown(f"Source: **{src_.get('kind')}** "
                + (f"(legend {src_.get('legend')})" if src_.get('kind') == 'legend' else
                   f"(drawing block at {src_.get('center')})"))
    c2.caption('Inserted into the original symbol\'s optional-content layer, at the same position and orientation. '
               'Valve identification codes and tags are not changed.')
else:
    st.info('No replacement is offered: the finding is routed to engineer review.')

# =================================================================== 7. simulated approval
step(7, 'Simulated approval')
decided = S.get('ev_decisions', {}).get(fid)
if decided:
    st.success(f"Recorded: {decided['action']} by {decided['reviewer']} at {decided['at']} · required type "
               f"{decided['required_type']} · {decided['correction']}")
elif f['status'] in rv.AUTHORISABLE:
    c1, c2 = st.columns([2, 3])
    who = c1.text_input('Demo operator name', 'demo operator', key=f'sd_who_{fid}')
    ack = c2.checkbox('I understand this is a SIMULATED approval for a demonstration. It is not an engineering '
                      'decision and the output is not for engineering use.', key=f'sd_ack_{fid}')
    if not pv['supported']:
        c2.warning('The preview routes this finding to engineer review. It can still be approved here to '
                   'demonstrate that the backend itself refuses the correction.')
    if st.button('Record SIMULATED approval', disabled=not ack):
        try:
            rv.decide(S, fid, 'approve', sd.simulated_reviewer(who),
                      'SIMULATED demo approval' + (f' (conflict resolved to {tt})' if f['status'] == 'CONFLICTING_RULES'
                                                    else ''),
                      resolved_type=tt if f['status'] == 'CONFLICTING_RULES' else None)
            st.rerun()
        except (rv.ReviewError, sd.SimulatedDemoDisabled) as e:
            st.error(str(e))
else:
    st.info(f"{f['status']}: resolve the uncertainty in step 4 before a correction can be authorised.")

# =================================================================== 8. apply
step(8, 'Correct a disposable PDF copy (single or batch transaction)')
pending = rv.pending_corrections(S)
if not pending:
    st.info('No approved, unapplied corrections. Approve one or more findings in step 7.')
else:
    plabels = {d['finding_id']: f"{d['valve_number']} → {d['required_type']}"
                                + (f" ({scr[d['finding_id']]})" if d['finding_id'] in scr else '') for d in pending}
    sel = st.multiselect('Corrections in this transaction (applied in order, all or nothing)', list(plabels),
                         default=[d['finding_id'] for d in pending if not scr.get(d['finding_id'], '').startswith(
                             'routed')], format_func=plabels.get)
    c1, c2 = st.columns([2, 3])
    who = c1.text_input('Demo operator name', 'demo operator', key='sd_who_apply')
    inject = c2.checkbox('Fault injection (demo): fail the transaction after the first verified step',
                         disabled=len(sel) < 2)
    confirm = c2.checkbox('Confirm: apply to a disposable working copy under SIMULATED approval')
    if st.button('Apply corrections', type='primary', disabled=not (sel and confirm)):
        bar = st.progress(0.0, 'Starting transaction...')

        def progress(i, n, fid_):
            bar.progress(i / n, f'Step {i + 1}/{n}: {F[fid_]["valve_number"]} (re-detection, ownership, edit, '
                                f'independent verification)...')
            if inject and i == 1:
                raise RuntimeError('DEMO fault injection: controlled failure after the first verified step')
        try:
            res = rv.apply_corrections(S, sel, confirm=True, reviewer=sd.simulated_reviewer(who), progress=progress,
                                       simulated=CTX)
            S['sd_last_tx'] = res
            S.pop('sd_native', None)
        except (rv.ReviewError, sd.SimulatedDemoDisabled) as e:
            S['sd_last_tx'] = {'status': 'NOT_STARTED', 'error': str(e)}
        st.rerun()

# =================================================================== 9. integrity
step(9, 'Integrity verification')
tx = S.get('sd_last_tx')
if not tx:
    st.info('No transaction yet.')
elif tx['status'] == 'NOT_STARTED':
    st.error(f"Transaction refused before any edit: {tx['error']}")
elif tx['status'] == 'FAILED_NO_CHANGES':
    fl = tx['failure']
    st.error(f"Transaction {tx['transaction']} FAILED at {fl.get('valve_number') or fl['stage']} — rolled back, "
             'no correction applied.')
    st.markdown(f"**Why:** {explain.explain(fl['error'])}")
    st.dataframe(pd.DataFrame([{'Finding': k, 'Valve': F[k]['valve_number'], 'Outcome': v}
                               for k, v in tx['outcomes'].items()]), hide_index=True, width='stretch')
    st.markdown(f"Working drawing unchanged after rollback (SHA-256): {mark(tx.get('head_unchanged'))} · "
                f"corrections recorded as applied: {len(rv.corrections(S)['applied'])}", unsafe_allow_html=True)
    with st.expander('Backend error (verbatim)'):
        st.code(fl['error'], language=None)
        if fl.get('failed_checks'):
            st.write('Failed checks:', fl['failed_checks'])
else:
    st.success(f"Transaction {tx['transaction']} APPLIED: "
               + ', '.join(f"{s_['valve_number']} {s_['from']}→{s_['to']}" for s_ in tx['steps'])
               + f" · corrected copy {tx['output_sha256'][:16]}… · original unchanged: "
               + ('yes' if tx.get('original_unchanged') else 'NO'))
    for s_ in tx['steps']:
        with st.expander(f"{s_['valve_number']} {s_['from']} → {s_['to']}: {s_['checks_passed']}/{s_['checks_total']} "
                         f"checks PASS ({s_['checks_inconclusive']} inconclusive) · layer {s_['layer']} · reference "
                         f"{(s_.get('ownership') or {}).get('template', {}).get('template_id')} · "
                         f"{s_['approval_mode']}", expanded=False):
            st.dataframe(pd.DataFrame([{'Check': ch['check'], 'Result': ch.get('status') or
                                        ('PASS' if ch['passed'] else 'FAIL'),
                                        'Mandatory': ch.get('mandatory', True), 'Detail': str(ch.get('detail', ''))}
                                       for ch in s_['verification']]), hide_index=True, width='stretch')
if rv.corrections(S)['applied']:
    if 'sd_native' not in S or S['sd_native'][0] != head_sha():
        S['sd_native'] = (head_sha(), ev.native_accounting(rv.paths(S)[0], rv.current_pdf(S)))
    n = S['sd_native'][1]
    st.markdown('**Independent saved-file accounting** (current corrected copy reopened and compared with the '
                'original, not from the edit record)')
    cols = st.columns(6)
    for col, (k, lab) in zip(cols, (('removed', 'Paths removed'), ('inserted', 'Paths inserted'),
                                    ('retained', 'Paths retained'), ('layer_count', 'Layers'),
                                    ('layers_preserved', 'Layers preserved'),
                                    ('reopened_without_repair', 'Reopens without repair'))):
        col.metric(lab, ('yes' if n[k] else 'NO') if isinstance(n[k], bool) else n[k])

# =================================================================== 10. revalidate
step(10, 'Revalidate the corrected drawing')
if not rv.corrections(S)['applied']:
    st.info('Nothing corrected yet.')
else:
    if st.button('Revalidate (recognition, association and validation on the corrected copy)'):
        with st.spinner('Revalidating the corrected copy (about 30 s)...'):
            try:
                rv.revalidate(S)
            except rv.ReviewError as e:
                st.error(str(e))
        st.rerun()
    r = S.get('ev_revalidation')
    if r:
        st.markdown(f"Revalidation of {r['corrected_sha256'][:16]}…: {mark(r['passed'])} · unexpected changes: "
                    f"{len(r['unexpected'])} · new findings: {r['new_candidates']} · summary before "
                    f"{r['summary_before']} → after {r['summary_after']}", unsafe_allow_html=True)
        rows_ = [x for x in r['rows'] if x['corrected'] or x['before'] != x['after'] or not x['as_expected']]
        st.dataframe(pd.DataFrame([{'Valve': x['valve_number'], 'Before': f"{x['before']} ({x['symbol_before']})",
                                    'After': f"{x['after']} ({x['symbol_after']})", 'Corrected': x['corrected'],
                                    'Expected': x.get('expected', 'unchanged'),
                                    'As expected': x['as_expected']} for x in rows_]),
                     hide_index=True, width='stretch')
        st.caption(r['note'])

# =================================================================== 11. before / after
step(11, 'Before / after comparison')
applied = rv.corrections(S)['applied']
if not applied:
    st.info('Nothing corrected yet.')
else:
    cols = st.columns(min(len(applied), 3))
    for i, s_ in enumerate(applied):
        cnd = C[F[s_['finding_id']]['candidate_id']]
        b, a = ev.crop_pair(rv.paths(S)[0], rv.current_pdf(S), cnd['center'])
        with cols[i % len(cols)]:
            st.markdown(f"**{s_['valve_number']}**: {s_['from']} → {s_['to']} (same page rectangle, same zoom)")
            x, y = st.columns(2)
            x.image(b, caption='Original', width='stretch')
            y.image(a, caption='Corrected copy', width='stretch')
    png, changed = ev.fullpage_difference(rv.paths(S)[0], rv.current_pdf(S), scale=1.0,
                                          focus=[C[F[s_['finding_id']]['candidate_id']]['center'] for s_ in applied])
    st.image(png, caption=f'Full-page difference: red = removed, green = added, blue circles = corrected valves '
                          f'({changed:,} changed pixels at 1x, including the DEMO stamp)', width='stretch')

# =================================================================== 12. download
step(12, 'Download the corrected layered vector PDF')
if not applied:
    st.info('Nothing corrected yet.')
else:
    c1, c2, c3 = st.columns(3)
    c1.download_button('Corrected PDF (SIMULATED DEMO, NOT FOR ENGINEERING USE)', rv.corrected_pdf_bytes(S),
                       file_name='corrected_SIMULATED_DEMO_NOT_FOR_ENGINEERING_USE.pdf', mime='application/pdf')
    c2.download_button('Change report (JSON)', rv.change_report_json(S),
                       file_name='change_report_SIMULATED_DEMO.json', mime='application/json')
    c3.caption(rv.OUTPUT_NOTICE)

with st.expander('Audit trail'):
    st.dataframe(pd.DataFrame([{k: str(v) for k, v in e.items() if k in ('at', 'event', 'message')}
                               for e in S.get('ev_audit', [])]), hide_index=True, width='stretch')
with st.expander(f'SIMULATED reference registry ({len(reg.templates)} references; {len(reg.skipped)} skipped)'):
    st.dataframe(pd.DataFrame(reg.built), hide_index=True, width='stretch')
    st.dataframe(pd.DataFrame(reg.skipped), hide_index=True, width='stretch')
