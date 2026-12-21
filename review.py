"""Multi-finding engineering validation workflow (P2C, hardened in P3A), shared by the 'Engineering validation'
page and tests.

State is a plain dict (Streamlit session_state in the app). Every result is tied to an analysis_id: the hash of
the drawing, specification and PSM contents as they are ON DISK, of the configuration and engine source by
content (fingerprint.py), and of the engineer resolutions in force (P3A, M-02). It is re-derived and compared at
every decision, correction and revalidation, so an approval can never outlive the evidence it was given on.

Decisions (P3A, M-05) keep three things apart:
- resolving a specific uncertainty: drawing scope (confirm_scope), pipeline context (resolve_line) or valve
  identity (resolve_identity). Each is attributed to a named engineer with a note, and the findings are
  re-evaluated; it replaces the automatic fact with an 'engineer_resolved' one, it never upgrades a state silently;
- acknowledging or rejecting a finding (decide 'acknowledge' / 'reject'): no correction;
- authorising a correction (decide 'approve'): only for an authoritative MISMATCH, or for CONFLICTING_RULES with a
  deliberately chosen type (no default) and a written rationale. A REVIEW_REQUIRED finding cannot authorise a
  correction: its uncertainty must be resolved first, which may turn it into a MISMATCH.
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import workbench as wb
from association.scene import load_config as assoc_config
from recognition import library as reclib
from validation import run as vrun

NOTICE = ('DEMO ONLY - internal PoC. Specifications used here are SYNTHETIC unless stated otherwise; '
          'findings are not engineering decisions until an engineer approves them.')
APPROVABLE = ('MISMATCH', 'REVIEW_REQUIRED', 'CONFLICTING_RULES')   # findings that take a decision
AUTHORISABLE = ('MISMATCH', 'CONFLICTING_RULES')                    # findings that can authorise a correction
KEYS = ('ev_analysis', 'ev_decisions', 'ev_assoc_verified', 'ev_batch', 'ev_revalidation', 'ev_error',
        'ev_corrections', 'ev_det', 'ev_resolutions', 'ev_scope_confirmation')
OUTPUT_NOTICE = ('The corrected PDF is a DEMO-stamped copy in which only the vector symbol geometry was replaced. '
                 'Valve identification codes, tags and native attributes are NOT updated, and it is NOT an updated '
                 'native Autodesk Intelligent P&ID project or an engineering release.')


class ReviewError(ValueError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def _bucket(state, key, factory):
    """state[key], created with factory() if missing (works on any mapping, e.g. Streamlit session state)."""
    if key not in state:
        state[key] = factory()
    return state[key]


def log(state, msg, event=None, **details):
    _bucket(state, 'ev_log', list).append(f'{now()}  {msg}')
    if event:   # structured audit trail; kept for the whole session (input changes are recorded, not erased)
        _bucket(state, 'ev_audit', list).append({'at': now(), 'event': event, 'message': msg, **details})


def _clear(state):
    for k in KEYS:
        state.pop(k, None)


def paths(state):
    root = Path(state['ev_workdir'].name)
    return root / 'drawing.pdf', root / 'spec.pdf', root / 'psm.docx'


def set_inputs(state, drawing, spec, psm=None):
    """(name, bytes) per document; PSM optional. Any change discards analysis, decisions and outputs."""
    if not (drawing and spec):
        if state.get('ev_key'):
            _clear(state)
            state.pop('ev_key', None)
            log(state, 'Input removed: analysis and decisions discarded', 'inputs_removed')
            return 'cleared'
        return 'missing'
    docs = {'drawing': drawing, 'spec': spec, **({'psm': psm} if psm else {})}
    info = {k: {'name': n, 'sha256': sha(b), 'size': len(b)} for k, (n, b) in docs.items()}
    key = '|'.join(info[k]['sha256'] for k in sorted(info))
    if state.get('ev_key') == key:
        return 'unchanged'
    changed = bool(state.get('ev_key'))
    _clear(state)
    if state.get('ev_workdir'):
        state['ev_workdir'].cleanup()
    state['ev_workdir'] = tempfile.TemporaryDirectory(prefix='ev_review_')
    d, s, p = paths(state)
    d.write_bytes(drawing[1])
    s.write_bytes(spec[1])
    if psm:
        p.write_bytes(psm[1])
    state.update(ev_key=key, ev_inputs=info)
    state['ev_run'] = state.get('ev_run', 0) + 1
    log(state, f"Inputs {'changed' if changed else 'loaded'}: " + ', '.join(f"{k} {v['sha256'][:10]}" for k, v in info.items()),
        'inputs_changed' if changed else 'inputs_loaded', inputs=info)
    return 'reset' if changed else 'loaded'


def input_hashes(state):
    """SHA-256 of every active input as it is on disk now (not as it was uploaded)."""
    d, s, p = paths(state)
    out = {'drawing': engine_digest(d), 'spec': engine_digest(s)}
    if 'psm' in state.get('ev_inputs', {}):
        out['psm'] = engine_digest(p) if p.exists() else 'missing'
    return out


def analysis_id(state):
    import fingerprint
    res = json.dumps({'scope': state.get('ev_scope_confirmation'), 'resolutions': state.get('ev_resolutions')},
                     sort_keys=True, default=str)
    disk = input_hashes(state)
    return sha(f"{'|'.join(disk[k] for k in sorted(disk))}|{fingerprint.engine()}|{res}".encode())[:16]


def analyze(state):
    if not state.get('ev_key'):
        raise ReviewError('Upload the drawing and the specification first')
    _clear(state)
    d, s, p = paths(state)
    try:
        vrun.check_drawing(d)   # M-06: multi-page documents are refused, not half-evaluated
        det = wb._detect_generalized(d)
        pipe = wb.pipeline_context(d, det['candidates'])
        if pipe.get('error'):
            raise RuntimeError(f"pipeline context failed: {pipe['error']}")
        state['ev_det'] = {'detections': det, 'pipeline': pipe}
        _evaluate(state)
    except Exception as e:   # shown to the engineer; nothing is guessed
        state.pop('ev_det', None)
        state['ev_error'] = f'{type(e).__name__}: {e}'
        log(state, f"Analysis failed: {state['ev_error']}", 'analysis_failed')
        return False
    res = state['ev_analysis']
    rs = res['ruleset']
    log(state, f"Analysis {res['analysis_id']}: {len(res['findings'])} valves, rules {len(rs['rules'])} "
               f"({rs['document']} rev {rs['revision']}, extraction {rs['completeness']}), drawing scope "
               f"{res['drawing_scope']['status']}, {res['summary']}",
        'analysis', analysis_id=res['analysis_id'], summary=res['summary'], input_hashes=res['input_hashes'])
    return True


def _evaluate(state):
    """(Re-)evaluate the findings from the stored detections/pipeline with the resolutions in force."""
    d, s, p = paths(state)
    det = state['ev_det']
    res = vrun.analyze(d, s, p if 'psm' in state['ev_inputs'] else None, detections=det['detections'],
                       pipeline_result=det['pipeline'], scope_confirmation=state.get('ev_scope_confirmation'),
                       resolutions=state.get('ev_resolutions'))
    res['analysis_id'] = analysis_id(state)
    res['input_hashes'] = input_hashes(state)
    res['document_described'] = 'original drawing (as uploaded)'
    state['ev_analysis'] = res
    state['ev_decisions'] = {}
    return res


def _resolution_allowed(state, reviewer, note):
    if not state.get('ev_analysis'):
        raise ReviewError('No current analysis')
    if (state.get('ev_corrections') or {}).get('applied'):
        raise ReviewError('Corrections were already applied on this analysis; rerun the validation to resolve '
                          'further uncertainty')
    if not reviewer or not reviewer.strip():
        raise ReviewError('Reviewer name is required')
    if not note or not note.strip():
        raise ReviewError('A note stating the basis of the resolution is required')
    check_current(state)


def _after_resolution(state, msg, event, **details):
    dropped = sorted(state.get('ev_decisions', {}))
    _evaluate(state)
    log(state, msg + (f'; earlier decisions discarded (made on other evidence): {dropped}' if dropped else ''),
        event, analysis_id=state['ev_analysis']['analysis_id'], discarded_decisions=dropped, **details)


def confirm_scope(state, reviewer, note):
    """Engineer confirms that the specification's stated drawing scope covers this drawing."""
    _resolution_allowed(state, reviewer, note)
    scope = state['ev_analysis']['drawing_scope']
    if not scope.get('stated'):
        raise ReviewError('The specification states no drawing scope; there is nothing to confirm')
    state['ev_scope_confirmation'] = {'scope': scope['stated'], 'reviewer': reviewer.strip(), 'note': note.strip(),
                                      'at': now(), 'automatic_status': scope['status']}
    _after_resolution(state, f"Drawing scope {scope['stated']} confirmed by {reviewer.strip()}: {note.strip()}",
                      'scope_confirmed', scope=scope['stated'])
    return state['ev_scope_confirmation']


def resolve_line(state, fid, reviewer, confirmed_line, note):
    """Engineer confirms the pipeline line of one valve (one of the line numbers extracted from the drawing)."""
    _resolution_allowed(state, reviewer, note)
    f = finding(state, fid)
    tags = {t['normalized'] for t in state['ev_analysis']['pipeline']['line_tags'] if t['normalized']}
    if confirmed_line not in tags:
        raise ReviewError('Choose one of the line numbers read from the drawing')
    _bucket(_bucket(state, 'ev_resolutions', dict), f['candidate_id'], dict)['line'] = {
        'reviewer': reviewer.strip(), 'confirmed_line': confirmed_line, 'note': note.strip(), 'at': now(),
        'automatic_state': f['facts']['association_state']}
    _after_resolution(state, f"{fid}: line {confirmed_line} confirmed by {reviewer.strip()}: {note.strip()}",
                      'line_resolved', finding_id=fid, line=confirmed_line)


def resolve_identity(state, fid, reviewer, valve_number, note):
    """Engineer resolves the valve number of one symbol (e.g. competing labels or an OCR conflict)."""
    _resolution_allowed(state, reviewer, note)
    f = finding(state, fid)
    if not valve_number or not str(valve_number).strip().isdigit():
        raise ReviewError('Enter the valve number as printed on the drawing')
    _bucket(_bucket(state, 'ev_resolutions', dict), f['candidate_id'], dict)['valve_number'] = {
        'reviewer': reviewer.strip(), 'valve_number': str(valve_number).strip(), 'note': note.strip(), 'at': now(),
        'automatic': list(f['facts']['valve_id'][:2])}
    _after_resolution(state, f"{fid}: valve number {valve_number} resolved by {reviewer.strip()}: {note.strip()}",
                      'identity_resolved', finding_id=fid, valve_number=str(valve_number).strip())


def finding(state, fid):
    a = state.get('ev_analysis')
    f = next((x for x in (a or {}).get('findings', []) if x['finding_id'] == fid), None)
    if f is None:
        raise ReviewError(f'Unknown finding {fid}')
    return f


def decide(state, fid, action, reviewer, note='', resolved_type=None):
    """Engineer decision on one finding, independent of all others.
    approve:     authorises a correction. Only an authoritative MISMATCH (correction to the required type), or a
                 CONFLICTING_RULES finding with a deliberately chosen type (no default) and a written rationale.
    acknowledge: the finding is noted; nothing is authorised (the only acceptance for REVIEW_REQUIRED).
    reject:      the finding is not accepted."""
    if action not in ('approve', 'acknowledge', 'reject'):
        raise ReviewError(f'Unknown action {action}')
    if not reviewer or not reviewer.strip():
        raise ReviewError('Reviewer name is required')
    f = finding(state, fid)
    if f['status'] not in APPROVABLE:
        raise ReviewError(f"{f['status']} findings need no decision")
    if action == 'approve' and f['status'] not in AUTHORISABLE:
        raise ReviewError(f"{f['status']}: a correction cannot be authorised while applicability is unresolved. "
                          'Resolve the specific uncertainty (drawing scope, pipeline line or valve number) first, '
                          'or acknowledge / reject the finding.')
    check_current(state)
    if fid in state.get('ev_decisions', {}):
        raise ReviewError(f'{fid} already decided; rerun the analysis to revise')
    required = None
    if action == 'approve':
        if f['status'] not in AUTHORISABLE:
            raise ReviewError(f"{f['status']}: a correction cannot be authorised while applicability is unresolved. "
                              'Resolve the specific uncertainty (drawing scope, pipeline line or valve number) first, '
                              'or acknowledge / reject the finding.')
        if f['status'] == 'CONFLICTING_RULES':
            if resolved_type not in f.get('required_types', []):
                raise ReviewError(f"Conflict: deliberately choose one of {f.get('required_types')}")
            if not note or not note.strip():
                raise ReviewError('Conflict: a written rationale for the chosen type is required')
            required = resolved_type
        else:
            required = f.get('required_type')
            if required is None:
                raise ReviewError('No single required type; this finding cannot authorise a correction')
    rec = {'finding_id': fid, 'candidate_id': f['candidate_id'], 'valve_number': f['valve_number'],
           'status_at_decision': f['status'], 'action': action, 'reviewer': reviewer.strip(), 'note': note,
           'at': now(), 'analysis_id': state['ev_analysis']['analysis_id'],
           'required_type': required, 'drawing_type': f['symbol_type'],
           'correction': ('vector replacement authorised' if action == 'approve' and required != f['symbol_type']
                          else 'none'),
           'resolutions_in_force': (state.get('ev_resolutions') or {}).get(f['candidate_id']),
           'scope': state['ev_analysis']['drawing_scope'].get('status')}
    state['ev_decisions'][fid] = rec
    log(state, f"{fid} {action}{'d' if action.endswith('e') else 'ed'} by {rec['reviewer']}"
        + (f" (required {required})" if required else ''),
        'decision', **{k: rec[k] for k in ('finding_id', 'valve_number', 'action', 'reviewer', 'required_type',
                                           'correction', 'analysis_id', 'note')})
    return rec


def check_current(state):
    """Raise unless the analysis still describes the inputs on disk, the engine/configuration by content and the
    resolutions in force, and every decision was made on it (M-02)."""
    a = state.get('ev_analysis')
    if not a:
        raise ReviewError('No current analysis')
    if not state.get('ev_workdir') or not state.get('ev_inputs'):
        raise ReviewError('The analysis is not bound to any uploaded inputs')
    disk = input_hashes(state)
    expected = {k: v['sha256'] for k, v in state['ev_inputs'].items()}
    changed = sorted(k for k in expected if disk.get(k) != expected[k])
    if changed:
        raise ReviewError(f"Input file(s) changed on disk since upload: {', '.join(changed)}; reload and rerun")
    if a['analysis_id'] != analysis_id(state):
        raise ReviewError('Inputs, configuration, engine or resolutions changed since the analysis; rerun it')
    stale = [d['finding_id'] for d in state.get('ev_decisions', {}).values() if d['analysis_id'] != a['analysis_id']]
    if stale:
        raise ReviewError(f'Stale decisions: {stale}')


def filtered(state, statuses=None):
    a = state.get('ev_analysis') or {}
    return [f for f in a.get('findings', []) if not statuses or f['status'] in statuses]


def rows(state, statuses=None):
    dec = state.get('ev_decisions', {})
    out = []
    for f in filtered(state, statuses):
        line, cert = f['facts']['line']['line']
        d = dec.get(f['finding_id'])
        vid, vc = f['facts']['valve_id'][:2]
        out.append({'Finding': f['finding_id'],
                    'Valve no.': (vid or '(unread)') + ('' if vc in ('certain',) or not vid else f' ({vc})')
                    + (' (conflicting)' if vc == 'conflicting' and not vid else ''),
                    'Drawing symbol': f['symbol_type'], 'Required': f.get('required_type') or
                    ' / '.join(f.get('required_types') or []) or '-',
                    'Status': f['status'], 'Rules': ', '.join(f.get('governing_rules') or []) or '-',
                    'Pipeline': (line if isinstance(line, str) else 'ambiguous' if line else '-')
                    + ('' if cert == 'certain' or not line else f' ({cert})'),
                    'Result basis': result_basis(f),
                    'PSM line check': (f.get('psm') or {}).get('status', '-'),
                    'Decision': (f"{d['action']} by {d['reviewer']}" + (' · correction authorised'
                                                                         if d['correction'] != 'none' else ''))
                    if d else ''})
    return out


def result_basis(f):
    """Plain statement of whether a finding is authoritative or rests on uncertain evidence."""
    st_ = f['status']
    if st_ == 'REVIEW_REQUIRED':
        why = '; '.join(x for x in [
            f"line {f['facts']['line']['line'][1]}" if f['facts']['line']['line'][1] not in ('certain', 'engineer_resolved')
            else '',
            f"valve number {f['facts']['valve_id'][1]}" if f['facts']['valve_id'][1] not in ('certain', 'engineer_resolved')
            else '',
            'specification incomplete' if f.get('incomplete_specification') else ''] if x)
        return f"UNCERTAIN ({why or 'see explanation'}); provisional: {f.get('provisional_result') or 'n/a'}"
    if st_ == 'NOT_EVALUATED':
        return 'no applicable rule established'
    return 'authoritative (established facts)'


def report(state):
    """Audit record of the review (inputs, rules, findings, decisions); P2E adds corrections and revalidation."""
    a = state['ev_analysis']
    strip = lambda f: {k: v for k, v in f.items() if k != 'facts'} | {'facts': {k: v for k, v in f['facts'].items()
                                                                                if k not in ('bbox',)}}
    return {'notice': NOTICE, 'generated': now(), 'analysis_id': a['analysis_id'], 'inputs': state['ev_inputs'],
            'document_described': a.get('document_described'), 'input_hashes_at_analysis': a.get('input_hashes'),
            'drawing_scope': a.get('drawing_scope'), 'specification_completeness': a.get('specification_completeness'),
            'psm_completeness': a.get('psm_completeness'), 'resolutions': {
                'scope': state.get('ev_scope_confirmation'), 'per_valve': state.get('ev_resolutions')},
            'ruleset': a['ruleset'], 'summary': a['summary'], 'findings': [strip(f) for f in a['findings']],
            'psm_lines': a['psm_lines'], 'psm_issues': a['psm_issues'], 'decisions': state.get('ev_decisions', {}),
            'corrections': (state.get('ev_corrections') or {}).get('applied', []),
            'last_transaction': state.get('ev_batch'), 'revalidation': state.get('ev_revalidation'),
            'audit': state.get('ev_audit', []), 'output_notice': OUTPUT_NOTICE,
            'log': state.get('ev_log', [])[-200:], 'timings': a['timings'],
            'limitations': [
                f"Specification provenance: {a['ruleset'].get('provenance')} (never assumed to be a customer "
                'requirement).',
                'Valve duty is not shown on P&IDs; duty-dependent rules stay REVIEW_REQUIRED.',
                'PSM size ranges are used only where the PSM table states them; operating conditions are not checked.',
                'Valve identification codes and other native attributes are not changed by any correction.',
                'One drawing (PSO-3005) was available for development and testing.']}


def report_json(state):
    return json.dumps(report(state), indent=1, default=str)


def rule_by_id(state, rid):
    return next((r for r in state['ev_analysis']['ruleset']['rules'] if r['rule_id'] == rid), None)


def spec_evidence_png(spec_path, rule, scale=1.6):
    """The specification page with the rule's table row highlighted (display only; the PDF is not changed)."""
    import fitz
    src = rule.get('source') or {}
    with fitz.open(spec_path) as doc:
        page = doc[(src.get('page') or 1) - 1]
        clip = None
        if src.get('row_bbox'):
            r = fitz.Rect(src['row_bbox'])
            page.draw_rect(r + (-2, -2, 2, 2), color=(0.9, 0.1, 0.1), width=1.6)
            clip = fitz.Rect(page.rect.x0, max(0, r.y0 - 90), page.rect.x1, min(page.rect.y1, r.y1 + 40))
        return page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, alpha=False).tobytes('png')


# --------------------------------------------------------------------------- P2E: approved corrections

def corrections(state):
    return _bucket(state, 'ev_corrections', lambda: {'applied': [], 'head': None, 'head_sha256': None, 'attempts': 0})


def current_pdf(state):
    """The latest verified corrected copy, or the original drawing when nothing has been applied."""
    c = state.get('ev_corrections') or {}
    return Path(c['head']) if c.get('head') else paths(state)[0]


def pending_corrections(state):
    """Approved decisions that propose a vector replacement and have not been applied yet."""
    done = {r['finding_id'] for r in corrections(state)['applied']}
    return [d for d in state.get('ev_decisions', {}).values()
            if d['action'] == 'approve' and d['correction'] == 'vector replacement authorised'
            and d['finding_id'] not in done]


def _check_correctable(state, fids):
    check_current(state)
    dec = state.get('ev_decisions', {})
    if not fids:
        raise ReviewError('No approved correction selected')
    if len(set(fids)) != len(fids):
        raise ReviewError('A finding is selected more than once')
    applied = {r['finding_id'] for r in corrections(state)['applied']}
    seen = set()
    for fid in fids:
        d = dec.get(fid)
        if d is None or d['action'] != 'approve':
            raise ReviewError(f'{fid} has no authorised correction')
        if d['correction'] != 'vector replacement authorised':
            raise ReviewError(f'{fid} needs no correction (the drawing already shows {d["required_type"]})')
        if d['status_at_decision'] not in AUTHORISABLE:
            raise ReviewError(f"{fid}: decided as {d['status_at_decision']}; only an authoritative mismatch or a "
                              'deliberately resolved conflict can be corrected')
        if fid in applied:
            raise ReviewError(f'{fid} was already corrected; duplicate correction refused')
        if d['candidate_id'] in seen:
            raise ReviewError(f"Two findings target the same symbol {d['candidate_id']}")
        seen.add(d['candidate_id'])
        f = finding(state, fid)
        if f['facts']['recognition_status'] != 'classified':
            raise ReviewError(f"{fid}: symbol is {f['facts']['recognition_status']}; only a classified symbol can be "
                              'replaced')
        if not f['valve_number'] or f['facts']['valve_id'][1] not in ('certain', 'engineer_resolved'):
            raise ReviewError(f'{fid}: valve number not established; the replacement guard needs it')
        if f['status'] != d['status_at_decision']:
            raise ReviewError(f'{fid}: the finding changed since the decision')


def apply_corrections(state, fids, confirm=False, reviewer='', progress=None, simulated=None):
    """Apply approved vector replacements to a new copy, one after the other, as ONE transaction.

    Each step is the verified P2D replacement (re-detection, layer-preserving edit, independent verification) on
    the previous step's output. If any step is refused or fails verification, every intermediate file is discarded,
    the current corrected PDF stays as it was and no correction is recorded as applied. Applying a single finding
    is the sequential case. Never falls back to a graphical overlay.

    `simulated`: a simulated_demo.DemoContext, only for the isolated simulated-approval demonstration
    (demo_correction/app.py). It replaces the production gate with the demo's own gate and in-memory test
    registry and marks every step as SIMULATED. Without it (every production caller) the gate is unchanged."""
    from replacement.apply import apply_vector
    import contextlib
    import demo_mode
    if simulated is None:
        try:   # read-only demonstration mode unless live correction is deliberately enabled (demo_mode.py)
            demo_mode.require_live_correction()
        except demo_mode.CorrectionDisabled as e:
            raise ReviewError(str(e)) from e
    else:
        import simulated_demo
        if not isinstance(simulated, simulated_demo.DemoContext):
            raise ReviewError('Only a simulated_demo.DemoContext may replace the production correction gate')
        try:
            simulated.authorise(reviewer)
        except Exception as e:
            raise ReviewError(str(e)) from e
    approval_mode = 'engineer' if simulated is None else 'SIMULATED (demo; not engineering approval)'
    if confirm is not True:
        raise ReviewError('Explicit engineer confirmation is required before applying corrections')
    if not reviewer or not reviewer.strip():
        raise ReviewError('Reviewer name is required')
    fids = list(fids)
    _check_correctable(state, fids)
    c = corrections(state)
    _, spec, _ = paths(state)
    base = current_pdf(state)
    expected = c['head_sha256'] or state['ev_inputs']['drawing']['sha256']
    if engine_digest(base) != expected:
        raise ReviewError('The working drawing changed outside the workflow; rerun the analysis')
    if engine_digest(spec) != state['ev_inputs']['spec']['sha256']:
        raise ReviewError('The specification changed outside the workflow; rerun the analysis')
    check_current(state)   # PSM, configuration and engine as well (M-02)
    c['attempts'] += 1
    root = Path(state['ev_workdir'].name)
    tx = root / f"tx_{c['attempts']}"
    tx.mkdir()
    cands = {x['id']: x for x in state['ev_analysis']['candidates']}
    dec = state['ev_decisions']
    steps, prev, failed = [], base, None
    log(state, f"Correction transaction {c['attempts']} started by {reviewer.strip()}: {fids}", 'correction_started',
        transaction=c['attempts'], findings=fids, base_sha256=expected)
    for i, fid in enumerate(fids):
        d, f = dec[fid], finding(state, fid)
        out = tx / f'step_{i + 1}.pdf'
        try:   # EVERYTHING per step (progress callback, request, replacement, ledger record) is inside the guard
            if progress:
                progress(i, len(fids), fid)
            rep = {'source_sha256': engine_digest(prev),
                   'rule': {'valve_number': f['valve_number'], 'spec_sha256': state['ev_inputs']['spec']['sha256']},
                   'finding': {'provisional_result': 'MISMATCH', 'status_at_decision': d['status_at_decision'],
                               'expected': d['required_type'],
                               'actual': f['symbol_type'], 'candidate_id': f['candidate_id']},
                   'candidates': [cands[f['candidate_id']]]}
            with (simulated.scope() if simulated is not None else contextlib.nullcontext()):
                ch = apply_vector(prev, spec, rep, out, confirm=True,
                                  **({'lib': simulated.lib} if simulated is not None else {}))
            step = {'finding_id': fid, 'valve_number': f['valve_number'], 'from': ch['from'], 'to': ch['to'],
                    'rules': f.get('governing_rules'), 'status_at_decision': d['status_at_decision'],
                    'approved_by': d['reviewer'], 'approved_at': d['at'], 'approval_mode': approval_mode,
                    'input_sha256': rep['source_sha256'], 'output_sha256': ch['output_sha256'],
                    'layer': ch['edit']['layer'], 'ocg_xref': ch['edit']['ocg_xref'],
                    'replacement_source': ch['edit']['replacement_source'].get('kind'),
                    'checks_passed': ch['verification']['tally']['pass'],
                    'checks_inconclusive': ch['verification']['tally']['inconclusive'],
                    'checks_total': ch['verification']['tally']['total'],
                    'ownership': ch['edit'].get('ownership'),
                    'verification': ch['verification']['checks'], 'time': ch['time']}
            if not out.exists() or engine_digest(out) != step['output_sha256']:
                raise ReviewError('step output missing or does not match its change record')
        except Exception as e:   # refusal, failed verification, malformed record or any error aborts everything
            ver = getattr(e, 'verification', None)
            failed = {'finding_id': fid, 'valve_number': f['valve_number'], 'stage': 'replacement',
                      'error': f'{type(e).__name__}: {e}',
                      'failed_checks': [x.get('check') for x in (ver or {}).get('checks', [])
                                        if isinstance(x, dict) and (
                                            x.get('status', 'PASS' if x.get('passed') else 'FAIL') == 'FAIL'
                                            or (x.get('mandatory', True) and not x.get('passed')))]}
            break
        steps.append(step)
        prev = out
    result = {'transaction': c['attempts'], 'requested': fids, 'by': reviewer.strip(), 'at': now(),
              'base_sha256': expected, 'approval_mode': approval_mode}
    final = root / f"corrected_v{len(c['applied']) + len(steps)}.pdf"
    pending = root / f".pending_tx_{c['attempts']}.pdf"
    final_sha = None
    if not failed:
        try:   # publication: copy to a pending name, check the hash, then rename into place (atomic on one fs)
            if final.exists():
                raise ReviewError(f'{final.name} already exists; refusing to overwrite')
            shutil.copyfile(prev, pending)
            final_sha = engine_digest(pending)
            if final_sha != steps[-1]['output_sha256']:
                raise ReviewError('corrected copy does not match the verified output')
            pending.replace(final)
        except Exception as e:
            for p_ in (pending, final):
                if p_.exists() and (p_ == pending or final_sha is not None):
                    p_.unlink()
            failed = {'finding_id': None, 'valve_number': None, 'stage': 'publication',
                      'error': f'{type(e).__name__}: {e}', 'failed_checks': []}
    shutil.rmtree(tx, ignore_errors=True)
    if failed:
        attempted = [s_['finding_id'] for s_ in steps]
        result.update(status='FAILED_NO_CHANGES', failure=failed,
                      outcomes={fid: ('verified in this transaction, rolled back' if fid in attempted else
                                      'refused or failed verification' if fid == failed['finding_id'] else
                                      'not attempted') for fid in fids},
                      head_unchanged=engine_digest(current_pdf(state)) == expected)
        state['ev_batch'] = result
        where = failed['finding_id'] or 'publication'
        log(state, f"Correction transaction {c['attempts']} FAILED at {where}: {failed['error']}; "
                   f"no correction applied", 'correction_failed', transaction=c['attempts'], failure=failed,
            outcomes=result['outcomes'])
        return result
    for s_ in steps:
        s_['transaction'] = c['attempts']
    c.update(applied=c['applied'] + steps, head=str(final), head_sha256=final_sha)   # one state update, last
    state.pop('ev_revalidation', None)   # earlier revalidation no longer describes the current copy
    result.update(status='APPLIED', steps=steps, output_sha256=final_sha,
                  outcomes={s_['finding_id']: 'applied and verified' for s_ in steps},
                  original_unchanged=engine_digest(paths(state)[0]) == state['ev_inputs']['drawing']['sha256'])
    state['ev_batch'] = result
    log(state, f"Correction transaction {c['attempts']} APPLIED {[s_['valve_number'] for s_ in steps]}; corrected PDF "
               f"{final_sha[:12]}", 'correction_applied', transaction=c['attempts'],
        steps=[{k: v for k, v in s_.items() if k != 'verification'} for s_ in steps], output_sha256=final_sha)
    return result


def engine_digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


COMPARED = ('valve_number', 'valve_number_certainty', 'line', 'line_certainty', 'association_state', 'fluid',
            'piping_class', 'valve_size', 'governing_rules', 'required_type', 'required_types', 'psm_status',
            'drawing_scope')


def material(f, scope=None):
    """The facts a finding rests on, for comparing an original with a revised finding (M-03)."""
    facts = f['facts']
    line, lc = facts['line']['line']
    return {'valve_number': f['valve_number'], 'valve_number_certainty': facts['valve_id'][1],
            'line': line if isinstance(line, str) or line is None else sorted(line), 'line_certainty': lc,
            'association_state': facts['association_state'], 'fluid': facts['line']['fluid'][0],
            'piping_class': facts['line']['piping_class'][0], 'valve_size': facts.get('valve_size_raw'),
            'governing_rules': sorted(f.get('governing_rules') or []), 'required_type': f.get('required_type'),
            'required_types': sorted(f.get('required_types') or []),
            'psm_status': (f.get('psm') or {}).get('status'), 'drawing_scope': scope,
            'status': f['status'], 'symbol_type': f['symbol_type']}


def revalidate(state):
    """Re-run recognition, pipeline association and validation on the current corrected copy with the same
    specification, PSM and engineer resolutions, persist the complete revised findings, and compare every
    material fact with the original findings (M-03). Only the symbol type of a corrected valve (and the status
    that follows from it) may change."""
    c = corrections(state)
    if not c['applied']:
        raise ReviewError('No correction applied yet')
    check_current(state)
    head = current_pdf(state)
    if engine_digest(head) != c['head_sha256']:
        raise ReviewError('Corrected copy changed outside the workflow')
    _, spec, psm = paths(state)
    det = wb._detect_generalized(head)
    pipe = wb.pipeline_context(head, det['candidates'])
    if pipe.get('error'):
        raise ReviewError(f"Pipeline context failed on the corrected copy: {pipe['error']}")
    orig = state['ev_analysis']

    def near(cands, centre):
        hits = [x for x in cands if abs(x['center'][0] - centre[0]) <= 1 and abs(x['center'][1] - centre[1]) <= 1]
        return hits[0] if len(hits) == 1 else None
    # engineer resolutions are tied to a symbol; carry them to the same symbol (by position) in the corrected copy
    by_id = {x['id']: x for x in orig['candidates']}
    res_after, lost = {}, []
    for cid, r in (state.get('ev_resolutions') or {}).items():
        g = near(det['candidates'], by_id[cid]['center']) if cid in by_id else None
        if g is None:
            lost.append(cid)
        else:
            res_after[g['id']] = r
    res = vrun.analyze(head, spec, psm if 'psm' in state['ev_inputs'] else None, detections=det,
                       pipeline_result=pipe, scope_confirmation=state.get('ev_scope_confirmation'),
                       resolutions=res_after)
    corrected = {s_['finding_id']: s_ for s_ in c['applied']}
    after = res['findings']
    scope0, scope1 = orig['drawing_scope']['status'], res['drawing_scope']['status']

    def match(f):
        hits = [g for g in after if abs(g['facts']['center'][0] - f['facts']['center'][0]) <= 1
                and abs(g['facts']['center'][1] - f['facts']['center'][1]) <= 1]
        return hits[0] if len(hits) == 1 else None
    rows_, unexpected, matched = [], [], set()
    for f in orig['findings']:
        g = match(f)
        before = material(f, scope0)
        now_ = material(g, scope1) if g else None
        if g:
            matched.add(g['finding_id'])
        r = {'finding_id': f['finding_id'], 'revised_finding_id': g['finding_id'] if g else None,
             'valve_number': f['valve_number'], 'before': f['status'], 'symbol_before': f['symbol_type'],
             'after': g['status'] if g else 'NOT FOUND', 'symbol_after': g['symbol_type'] if g else None,
             'corrected': f['finding_id'] in corrected,
             'code_consistency_after': g['code_consistency']['status'] if g else None,
             'provisional_after': g.get('provisional_result') if g else None}
        if r['corrected']:
            # a MISMATCH becomes COMPLIANT. A conflict is a property of the specification, not of the symbol: it
            # persists, and the symbol now has the type the engineer chose (the specification is not changed).
            to = corrected[f['finding_id']]['to']
            exp_status = 'COMPLIANT' if f['status'] == 'MISMATCH' else f['status']
            expected = {**before, 'status': exp_status, 'symbol_type': to}
            r['expected'] = f'{exp_status} with {to}'
        else:
            expected = before
        r['changed_facts'] = ({k: {'original': expected[k], 'revised': now_[k]} for k in expected
                               if now_[k] != expected[k]} if now_ else {'finding': 'not found'})
        r['as_expected'] = bool(g) and not r['changed_facts']
        if not r['as_expected']:
            unexpected.append(f['finding_id'])
        rows_.append(r)
    new = [g['finding_id'] for g in after if g['finding_id'] not in matched]
    strip = lambda f: {k: v for k, v in f.items() if k != 'facts'} | {'facts': {k: v for k, v in f['facts'].items()
                                                                                if k != 'bbox'}}
    out = {'at': now(), 'document_described': 'corrected copy (revised findings)',
           'corrected_sha256': c['head_sha256'], 'original_analysis_id': orig['analysis_id'],
           'input_hashes': {**input_hashes(state), 'corrected': c['head_sha256']},
           'engine_fingerprint': __import__('fingerprint').engine(),
           'resolutions_carried': res_after and sorted(res_after), 'resolutions_lost': lost,
           'compared_facts': list(COMPARED) + ['status', 'symbol_type'],
           'summary_before': orig['summary'], 'summary_after': res['summary'], 'rows': rows_,
           'unexpected': unexpected, 'new_candidates': len(new), 'new_findings': new,
           'revised_findings': [strip(g) for g in after],
           'passed': not unexpected and not new and not lost and len(after) == len(orig['findings']),
           'note': 'Valve codes are not changed by the correction, so corrected valves now show a valve-code / '
                   'symbol inconsistency (expected; the code must be revised in the native model).',
           'timings': res['timings']}
    state['ev_revalidation'] = out
    log(state, f"Revalidation of {c['head_sha256'][:12]}: {'PASS' if out['passed'] else 'UNEXPECTED ' + str(unexpected)}"
               f"; {res['summary']}", 'revalidation', passed=out['passed'], unexpected=unexpected,
        new_findings=new, resolutions_lost=lost, summary_after=res['summary'])
    return out


def corrected_pdf_bytes(state):
    c = corrections(state)
    if not c['head']:
        raise ReviewError('No corrected PDF')
    data = Path(c['head']).read_bytes()
    if sha(data) != c['head_sha256']:
        raise ReviewError('Corrected copy changed outside the workflow')
    return data


def change_report(state):
    """Change report for the corrected PDF: inputs, approved corrections with verification, revalidation, audit."""
    c = corrections(state)
    simulated = any(str(s_.get('approval_mode', '')).startswith('SIMULATED') for s_ in c['applied'])
    return {'notice': NOTICE, 'output_notice': OUTPUT_NOTICE, 'generated': now(),
            **({'simulated_approval_notice': 'SIMULATED APPROVAL - DEMONSTRATION ONLY - NOT FOR ENGINEERING USE. '
                                             'Approvals and reference templates are simulated, in memory.'}
               if simulated else {}),
            'analysis_id': (state.get('ev_analysis') or {}).get('analysis_id'), 'inputs': state.get('ev_inputs'),
            'original_drawing_unchanged': engine_digest(paths(state)[0]) == state['ev_inputs']['drawing']['sha256'],
            'corrected_pdf_sha256': c['head_sha256'], 'corrections': c['applied'],
            'last_transaction': state.get('ev_batch'), 'revalidation': state.get('ev_revalidation'),
            'decisions': state.get('ev_decisions', {}), 'audit': state.get('ev_audit', [])}


def change_report_json(state):
    return json.dumps(change_report(state), indent=1, default=str)
