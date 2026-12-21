"""Review-workbench logic for the valve PoC.

Session state, status classification, specification evidence, rendering and
post-save integrity checks. Deliberately free of Streamlit so it can be tested
directly. Recognition is delegated to engine.py (baseline detector, default) or
recognition.pipeline (generalized legend-driven detector, optional); validation
and correction to engine.py. Nothing here produces or alters recognition results.

`state` is any mutable mapping (st.session_state in the app, a dict in tests).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
import tempfile
from collections import Counter
from pathlib import Path

import copy

import fitz

import engine
from recognition import pipeline, rendered
from association import associate as assoc_mod
from association import overlay as assoc_overlay
from association.scene import load_config as assoc_config
from recognition import library as reclib

DEMO_NOTICE = ('DEMO ONLY - NOT FOR ENGINEERING USE. Internal PoC using a synthetic customer specification. '
               'Corrections are graphical PDF overlays, not native CAD or engineering-data changes.')

# One colour per status, shared by drawing overlays, inventory and finding panel.
STATUS_STYLE = {
    'recognized': ('#1F4E8C', 'Recognized candidate'),
    'ambiguous': ('#B26A00', 'Review required: ID uncertain'),
    'mismatch': ('#C0392B', 'Provisional mismatch'),
    'rejected': ('#6B7280', 'Finding rejected'),
    'corrected': ('#2E7D32', 'Graphical correction applied'),
}

# Finding lifecycle: open -> approved (resolved) | rejected. Others need no decision.
FINDING_LABEL = {
    'open': 'Provisional mismatch: engineer review required',
    'unsupported': 'Mismatch outside supported correction scope',
    'unresolved': 'Review required: no unique valve-number match',
    'match': 'Provisional match: no correction proposed',
    'uncertain': 'Review required: symbol type uncertain',
    'rejected': 'Finding rejected: drawing unchanged',
    'resolved': 'Graphical correction applied and verified',
}

RESULT_KEYS = ('report', 'error', 'decision', 'change', 'integrity', 'change_log', 'action_error', 'assoc_verified')
ASSOC_LABEL = {'algorithmically_supported': 'Supported (automated)', 'provisional': 'Provisional',
               'ambiguous': 'Ambiguous: review', 'unresolved': 'Unresolved', 'engineer_verified': 'Engineer-verified'}

DETECTORS = {
    'baseline': 'Baseline calibrated detector (comparison)',
    'generalized': 'Generalized recognition (legend symbol library)',
}
VALVE_TYPES = ('butterfly', 'ball', 'globe', 'gate')

CORRECTION_METHODS = {
    'overlay': 'Baseline demo only: graphical overlay (not a true replacement)',
    'vector': 'Layer-preserving vector replacement',
}


class WorkflowError(ValueError):
    """A review action is not allowed in the current state."""


def now():
    return dt.datetime.now().astimezone().isoformat(timespec='seconds')


def sha256(data: bytes):
    return hashlib.sha256(data).hexdigest()


def rgb(hexstr):
    return tuple(int(hexstr[i:i + 2], 16) / 255 for i in (1, 3, 5))


def log(state, message):
    state.setdefault('run_log', []).append(f'{now()}  {message}')


# --------------------------------------------------------------------------- inputs and runs

def paths(state):
    root = Path(state['workdir'].name)
    return root / 'drawing.pdf', root / 'spec.pdf', root / 'corrected_DEMO_ONLY.pdf'


def _clear_results(state):
    if state.get('workdir'):
        out = paths(state)[2]
        if out.exists():
            out.unlink()
    for k in RESULT_KEYS:
        state.pop(k, None)


def _drop_workdir(state):
    wd = state.pop('workdir', None)
    if wd:
        wd.cleanup()


def set_inputs(state, drawing, spec):
    """Register uploaded documents. drawing/spec are (name, bytes) or None.

    Any change to either document (including removal) discards recognition
    results, decisions and generated outputs. Returns 'missing', 'unchanged',
    'loaded', 'reset' or 'cleared'.
    """
    if not (drawing and spec):
        if state.get('input_key'):
            _clear_results(state)
            _drop_workdir(state)
            state.pop('input_key', None)
            state.pop('inputs', None)
            state['run_id'] = state.get('run_id', 0) + 1
            log(state, 'Input document removed; results and decisions discarded')
            return 'cleared'
        return 'missing'
    info = {role: {'name': name, 'sha256': sha256(data), 'size': len(data)}
            for role, (name, data) in (('drawing', drawing), ('spec', spec))}
    key = info['drawing']['sha256'] + info['spec']['sha256']
    if state.get('input_key') == key:
        return 'unchanged'
    had_inputs = bool(state.get('input_key'))
    _clear_results(state)
    _drop_workdir(state)
    wd = tempfile.TemporaryDirectory(prefix='valve_review_')
    root = Path(wd.name)
    (root / 'drawing.pdf').write_bytes(drawing[1])
    (root / 'spec.pdf').write_bytes(spec[1])
    state.update(workdir=wd, input_key=key, inputs=info)
    state['run_id'] = state.get('run_id', 0) + 1  # new widget keys: confirmation resets
    log(state, f"Inputs {'changed' if had_inputs else 'loaded'}: drawing {info['drawing']['sha256'][:12]}, "
               f"spec {info['spec']['sha256'][:12]}")
    return 'reset' if had_inputs else 'loaded'


def set_detector(state, detector):
    """Select the recognizer. A change discards results and decisions made with the other detector."""
    if detector not in DETECTORS:
        raise WorkflowError(f'Unknown detector {detector!r}')
    if state.get('detector', 'baseline') == detector:
        return False
    state['detector'] = detector
    if state.get('report') or state.get('error'):
        _clear_results(state)
        state['run_id'] = state.get('run_id', 0) + 1
        log(state, f'Detector changed to {detector}; results and decisions discarded')
    return True


_GEN_CACHE = {}


def _detect_generalized(drawing):
    """pipeline.detect, cached by drawing content and library version (results are never mutated)."""
    import fingerprint
    lib = reclib.load()
    key = (engine.digest(drawing), lib.config['version'], fingerprint.recognition())   # content, not label (M-02)
    if key not in _GEN_CACHE:
        _GEN_CACHE.clear() if len(_GEN_CACHE) >= 4 else None
        _GEN_CACHE[key] = pipeline.detect(drawing, lib)
    return copy.deepcopy(_GEN_CACHE[key])


def validate_generalized(candidates, rule, baseline):
    """Validation for generalized results. Only a uniquely matched, *classified* symbol can give MATCH or
    MISMATCH (via engine.validate); an ambiguous symbol yields UNCERTAIN and no mismatch is asserted.
    correction_geometry records whether the symbol is the baseline-calibrated block the overlay supports."""
    matched = [c for c in candidates if c['valve_number'] == rule['valve_number']
               and c['recognition_status'] in ('classified', 'ambiguous')]
    if len(matched) != 1:
        return {'status': 'REVIEW_REQUIRED', 'reason': 'No unique OCR valve-number match', 'matches': len(matched)}
    c = matched[0]
    if c['recognition_status'] != 'classified':
        return {'status': 'REVIEW_REQUIRED', 'candidate_id': c['id'], 'actual': c['type'],
                'expected': rule['required_type'], 'provisional_result': 'UNCERTAIN',
                'reason': f"Symbol classification is ambiguous ({', '.join(c['signature_matches'])}); "
                          'no mismatch is asserted'}
    f = engine.validate([c], rule)
    f['correction_geometry'] = ('calibrated' if any(b['bbox'] == c['bbox'] for b in baseline)
                                else 'not_calibrated')
    return f


def pipeline_context(drawing, candidates):
    """P2B drawing-derived pipeline network, line tags and valve association (cached by content + versions).
    Failure is reported, never hidden: the review continues without automated association."""
    cfg = assoc_config()
    import fingerprint
    key = ('pipeline', engine.digest(drawing), fingerprint.recognition(), fingerprint.association(),
           repr(sorted(cfg.items())))   # content of the configuration actually used, not its label (M-02)
    if key not in _GEN_CACHE:
        try:
            _GEN_CACHE[key] = assoc_mod.public(assoc_mod.analyze(str(drawing), candidates, cfg))
        except Exception as e:   # surfaced in the UI
            return {'error': f'{type(e).__name__}: {e}'}
    return copy.deepcopy(_GEN_CACHE[key])


def association_for(state, candidate_id):
    """Automated association record for a candidate, with any engineer verification applied."""
    p = (state.get('report') or {}).get('pipeline') or {}
    rec = next((v for v in p.get('valves', []) if v['valve_id'] == candidate_id), None)
    ver = (state.get('assoc_verified') or {}).get(candidate_id)
    return {**rec, **ver} if rec and ver else rec


def confirm_association(state, candidate_id, reviewer, confirmed_line, note=''):
    """Engineer confirms (or corrects) the pipeline of one valve. Stored separately from the automated result."""
    rec = association_for(state, candidate_id)
    if rec is None:
        raise WorkflowError('No automated pipeline context for this valve (generalized recognizer required)')
    try:
        out = assoc_mod.engineer_verify(rec, reviewer, (confirmed_line or '').strip(), note)
    except ValueError as e:
        raise WorkflowError(str(e)) from e
    state.setdefault('assoc_verified', {})[candidate_id] = {k: out[k] for k in ('state', 'automatic_state', 'engineer')}
    log(state, f"Pipeline association of {candidate_id} verified by {out['engineer']['reviewer']}: "
               f"{out['engineer']['confirmed_line']} (automatic state {out['automatic_state']})")
    return out


def render_pipeline(pdf_path, pipeline_result, clip=None, scale=1.0, highlight=None, hide_layers=()):
    return assoc_overlay.render(str(pdf_path), pipeline_result, clip=clip, scale=scale, highlight_valve=highlight,
                                hide_layers=tuple(hide_layers))


def drawing_layers(pdf_path):
    with fitz.open(pdf_path) as doc:
        return sorted({o['name'] for o in doc.get_ocgs().values()})


def inspect_generalized(drawing, spec):
    rule = engine.read_spec(spec)
    res = _detect_generalized(drawing)   # raises UnsupportedDocument with a diagnostic for unusable input
    pipe = pipeline_context(drawing, res['candidates'])
    shown = [c for c in res['candidates'] if c['recognition_status'] != 'unknown']
    baseline = engine.recognize(drawing)  # only to know which symbols the correction overlay is calibrated for
    return {'source_sha256': engine.digest(drawing), 'rule': rule, 'candidates': shown,
            'finding': validate_generalized(shown, rule, baseline), 'detector': 'generalized', 'pipeline': pipe,
            'recognition': {'capability': res['capability'], 'library_version': res['library_version'],
                            'counts': pipeline.counts_by_type(res['candidates']),
                            'unknown_candidates_hidden': len(res['candidates']) - len(shown),
                            'stats': res['stats'], 'timings': res['timings'], 'method': pipeline.METHOD}}


def run_validation(state):
    """Run recognition and validation with the selected detector. Clears any previous result and decision."""
    if not state.get('input_key'):
        raise WorkflowError('Upload the drawing and specification first')
    _clear_results(state)
    state['run_id'] = state.get('run_id', 0) + 1
    dp, sp, _ = paths(state)
    detector = state.get('detector', 'baseline')
    try:
        if detector == 'generalized':
            report = inspect_generalized(dp, sp)
        else:
            report = {**engine.inspect(dp, sp), 'detector': 'baseline'}
    except Exception as e:  # surfaced to the engineer; nothing is guessed
        state['error'] = f'{type(e).__name__}: {e}'
        log(state, f"Validation failed: {state['error']}")
        return False
    state['report'] = report
    f = report['finding']
    log(state, f"Validation run {state['run_id']} ({detector}): {len(report['candidates'])} candidates, "
               f"{sum(bool(c['valve_number']) for c in report['candidates'])} IDs read, "
               f"finding {f.get('provisional_result', f['status'])}")
    return True


# --------------------------------------------------------------------------- classification

def target(state):
    r = state.get('report')
    if not r:
        return None
    cid = r['finding'].get('candidate_id')
    return next((c for c in r['candidates'] if c['id'] == cid), None)


def _supported(f, method='overlay'):
    if method == 'vector':   # any pair of supported library symbols; feasibility is checked when applied
        return (f.get('actual') in VALVE_TYPES and f.get('expected') in VALVE_TYPES
                and f.get('actual') != f.get('expected'))
    return (f.get('actual') == 'butterfly' and f.get('expected') == 'ball'
            and f.get('correction_geometry', 'calibrated') == 'calibrated')


def set_correction_method(state, method):
    """Choose how an approved correction is produced. Not changeable once a decision is recorded."""
    if method not in CORRECTION_METHODS:
        raise WorkflowError(f'Unknown correction method {method!r}')
    if state.get('correction_method', 'overlay') == method:
        return False
    if state.get('decision'):
        raise WorkflowError('A decision is already recorded; rerun validation to change the correction method')
    state['correction_method'] = method
    log(state, f'Correction method set to {method}')
    return True


def finding_state(state):
    r = state.get('report')
    if not r:
        return None
    f = r['finding']
    if 'candidate_id' not in f:
        return 'unresolved'
    if f['provisional_result'] == 'UNCERTAIN':
        return 'uncertain'
    if f['provisional_result'] == 'MATCH':
        return 'match'
    d = state.get('decision')
    if d and d['action'] == 'approved' and state.get('change'):
        return 'resolved'
    if d and d['action'] == 'rejected':
        return 'rejected'
    return 'open' if _supported(f, state.get('correction_method', 'overlay')) else 'unsupported'


_TARGET = {  # finding state -> (status style, correction status)
    'open': ('mismatch', 'Awaiting engineer decision'),
    'unsupported': ('mismatch', 'Not supported by PoC'),
    'rejected': ('rejected', 'Rejected: drawing unchanged'),
    'resolved': ('corrected', 'Applied (graphical overlay)'),
    'match': ('recognized', 'None required'),
    'uncertain': ('ambiguous', 'Not proposed: symbol uncertain'),
}


def classify(state):
    """One inventory row per detected candidate, derived only from engine output and review decisions."""
    r = state['report']
    f = r['finding']
    fs = finding_state(state)
    counts = Counter(c['valve_number'] for c in r['candidates'] if c['valve_number'])
    rows = []
    for c in r['candidates']:
        if c['id'] == f.get('candidate_id'):
            validation = {'resolved': 'Mismatch: engineer-confirmed', 'rejected': 'Finding rejected',
                          'match': 'Provisional match', 'uncertain': 'Symbol uncertain: review'
                          }.get(fs, 'Provisional mismatch')
            style, correction = _TARGET[fs]
            association = ('Engineer-confirmed (manual)' if fs == 'resolved'
                           else 'Not confirmed' if fs == 'rejected' else 'Requires engineer confirmation')
            a = association_for(state, c['id']) if r.get('pipeline') else None
            if a:
                association += f" · automated: {ASSOC_LABEL[a['state']]}" + (
                    f" ({a['line_tag']['normalized']})" if a.get('line_tag') else '')
        else:
            correction, association = 'Not applicable', 'Not assessed (not automated)'
            if r.get('pipeline') and not r['pipeline'].get('error'):
                a = association_for(state, c['id'])
                association = (f"{ASSOC_LABEL[a['state']]}" + (f" · {a['line_tag']['normalized']}" if a.get('line_tag')
                               else f" · {a['engineer']['confirmed_line']}" if a.get('engineer') else '')
                               if a else 'Not a valve in the pipe network')
            rs = c.get('recognition_status')
            if rs == 'rejected_lookalike':
                validation, style = 'Not a manual valve (lookalike)', 'rejected'
            elif rs == 'ambiguous':
                validation, style = 'Symbol uncertain: review', 'ambiguous'
            elif c['valve_number'] is None:
                validation, style = 'ID unread: review', 'ambiguous'
            elif counts[c['valve_number']] > 1:
                validation, style = 'Duplicate ID: review', 'ambiguous'
            else:
                validation, style = 'Not in rule scope', 'recognized'
        rows.append({
            'id': c['id'],
            'Valve no.': c['valve_number'] or ('(not read)' if c.get('recognition_status') == 'rejected_lookalike'
                                               else '(unread)'),
            'Detected type': c['type'].replace('_', ' ').capitalize(),
            'Recognition': _recognition_label(c),
            'Pipeline association': association,
            'Validation': validation,
            'Correction': correction,
            'style': style,
            'type_key': c['type'] if c.get('recognition_status') != 'rejected_lookalike' else 'rejected_lookalike',
        })
    return rows


def _recognition_label(c):
    if 'match_score' not in c:   # baseline detector
        return 'Vector signature + OCR'
    st = {'classified': 'Classified', 'ambiguous': 'Ambiguous', 'rejected_lookalike': 'Rejected'}.get(
        c['recognition_status'], c['recognition_status'])
    return f"{st} · {c['match_score']:.2f}"


def type_counts(state):
    """Counts by detected type over the shown inventory (rejected lookalikes counted together)."""
    return dict(Counter(row['type_key'] for row in classify(state)))


def metrics(state):
    r = state.get('report')
    if not r:
        return None
    rows = classify(state)
    fs = finding_state(state)
    valves = [c for c in r['candidates'] if c.get('recognition_status') != 'rejected_lookalike']
    return {
        'candidates': len(valves),
        'ids_read': sum(bool(c['valve_number']) for c in valves),
        'uncertain': sum(row['style'] == 'ambiguous' for row in rows),
        'mismatches': int(r['finding'].get('provisional_result') == 'MISMATCH'),
        'open': int(fs in ('open', 'unsupported', 'unresolved', 'uncertain')),
        'rejected': int(fs == 'rejected'),
        'resolved': int(fs == 'resolved'),
    }


def stages(state):
    """Workflow stage status: pending | active | done | attention | error."""
    if not state.get('input_key'):
        return {'Documents': 'active', 'Recognition': 'pending', 'Review': 'pending', 'Export': 'pending'}
    rec = 'error' if state.get('error') else 'done' if state.get('report') else 'active'
    fs = finding_state(state)
    review = 'pending' if rec != 'done' else {
        'open': 'active', 'unsupported': 'attention', 'unresolved': 'attention', 'uncertain': 'attention',
        'match': 'done', 'rejected': 'done', 'resolved': 'done'}[fs]
    export = 'done' if fs in ('resolved', 'rejected') else 'active' if fs == 'match' else 'pending'
    return {'Documents': 'done', 'Recognition': rec, 'Review': review, 'Export': export}


# --------------------------------------------------------------------------- decisions

def _check_inputs_current(state):
    r = state['report']
    dp, sp, _ = paths(state)
    if (engine.digest(dp) != r['source_sha256'] or engine.digest(sp) != r['rule']['spec_sha256']
            or state['inputs']['drawing']['sha256'] != r['source_sha256']
            or state['inputs']['spec']['sha256'] != r['rule']['spec_sha256']):
        raise WorkflowError('Input documents changed after validation; rerun recognition and validation')


def approve(state, confirmed, reviewer=''):
    """Apply the graphical correction to a new PDF copy after explicit confirmation."""
    import demo_mode
    try:   # read-only demonstration mode unless live correction is deliberately enabled (demo_mode.py)
        demo_mode.require_live_correction()
    except demo_mode.CorrectionDisabled as e:
        raise WorkflowError(str(e)) from e
    if state.get('decision') or state.get('change'):
        raise WorkflowError('A decision is already recorded for this finding; rerun validation to review again')
    fs = finding_state(state)
    if fs != 'open':
        raise WorkflowError(f'No open, supported finding to approve ({fs or "not validated"})')
    if confirmed is not True:
        raise WorkflowError('Explicit engineer confirmation is required before approval')
    _check_inputs_current(state)
    dp, sp, op = paths(state)
    method = state.get('correction_method', 'overlay')
    if method == 'vector':
        from replacement.apply import apply_vector
        from replacement.vector_replace import ReplacementError
        try:   # verified before the file is written; never falls back to the overlay
            change = apply_vector(dp, sp, state['report'], op, confirm=True)
        except ReplacementError as e:
            log(state, f'Vector replacement refused or failed verification: {e}')
            raise WorkflowError(f'Vector replacement not applied (no overlay fallback): {e}') from e
        checks = change['verification']['checks'] + [
            _check('Saved PDF matches change record (SHA-256)', engine.digest(op) == change['output_sha256'],
                   change['output_sha256'][:16])]
        from replacement.apply import accepted, tally   # P3A M-01: PASS / FAIL / INCONCLUSIVE
        integrity = {'passed': accepted(checks), 'checks': checks, 'tally': tally(checks), 'time': now()}
    else:
        change = engine.apply(dp, sp, state['report'], op, confirm=True)  # re-detects and verifies internally
        integrity = None
    change['correction_method'] = method
    state['change'] = change
    state['decision'] = {'action': 'approved', 'time': now(), 'reviewer': reviewer.strip() or 'not recorded',
                         'correction_method': method,
                         'confirmed': ['drawing identity', 'valve number', 'symbol type', 'pipeline association']}
    state['integrity'] = integrity or verify_output(dp, op, change, state['report']['source_sha256'], target(state))
    state['change_log'] = build_change_log(state)
    log(state, f"Approved by {state['decision']['reviewer']} ({method}); corrected PDF {change['output_sha256'][:12]}; "
               f"integrity {'PASS' if state['integrity']['passed'] else 'FAIL'}")
    return change


def reject(state, reviewer='', reason=''):
    """Record rejection. Never writes a PDF."""
    if state.get('decision') or state.get('change'):
        raise WorkflowError('A decision is already recorded for this finding; rerun validation to review again')
    fs = finding_state(state)
    if fs not in ('open', 'unsupported'):
        raise WorkflowError(f'No open finding to reject ({fs or "not validated"})')
    dp, _, op = paths(state)
    state['decision'] = {'action': 'rejected', 'time': now(), 'reviewer': reviewer.strip() or 'not recorded',
                         'reason': reason.strip() or 'not recorded'}
    checks = [_check('No corrected PDF generated', not op.exists()),
              _check('Original drawing unchanged (SHA-256 matches validated input)',
                     engine.digest(dp) == state['report']['source_sha256'])]
    state['integrity'] = {'passed': all(c['passed'] for c in checks), 'checks': checks, 'time': now()}
    state['change_log'] = build_change_log(state)
    log(state, f"Rejected by {state['decision']['reviewer']}; drawing unchanged")


def _check(name, ok, detail=''):
    return {'check': name, 'passed': bool(ok), 'detail': detail}


def verify_output(original, output, change, source_sha, candidate=None):
    """Independent re-check of the saved corrected PDF against the original."""
    checks = [
        _check('Original drawing unchanged (SHA-256 matches validated input)',
               engine.digest(original) == source_sha, source_sha[:16]),
        _check('Corrected PDF is a separate file',
               Path(original).resolve() != Path(output).resolve()),
        _check('Saved PDF matches change record (SHA-256)',
               engine.digest(output) == change['output_sha256'], change['output_sha256'][:16]),
    ]
    with fitz.open(original) as a, fitz.open(output) as b:
        checks.append(_check('Page count preserved', len(a) == len(b), f'{len(a)} -> {len(b)}'))
        checks.append(_check('Page size preserved', all(a[i].rect == b[i].rect for i in range(min(len(a), len(b))))))
        checks.append(_check('Marked DEMO ONLY (metadata and stamp)',
                             'DEMO ONLY' in (b.metadata.get('title') or '') and bool(b[0].search_for('DEMO ONLY'))))
        try:
            n = engine.verify_diff(engine.render(a[0]), engine.render(b[0]),
                                   [change['approved_region'], change['stamp_region']])
            checks.append(_check('No rendered change outside approved valve region and stamp',
                                 True, f'{n} changed pixels at 2x, all inside approved regions'))
        except ValueError as e:
            checks.append(_check('No rendered change outside approved valve region and stamp', False, str(e)))
    if candidate is not None:
        checks.append(rendered_recheck(original, output, candidate, change['to']))
    return {'passed': all(c['passed'] for c in checks), 'checks': checks, 'time': now()}


def rendered_recheck(original, output, candidate, expected):
    """Classify the corrected region from its rendering only (no vector extraction of the corrected PDF:
    the original butterfly vectors remain beneath the overlay)."""
    name = f'Corrected region re-recognised from rendering as {expected} (raster only)'
    try:
        lib = reclib.load()
        before = rendered.classify_rendered_pdf(original, candidate, lib)
        after = rendered.classify_rendered_pdf(output, candidate, lib)
    except Exception as e:   # verification must not be skipped silently
        return _check(name, False, f'{type(e).__name__}: {e}')
    ok = after['status'] == 'classified' and after['type'] == expected
    return {**_check(name, ok, f"original renders as {before['type']} ({before['status']}); corrected renders as "
                               f"{after['type']} ({after['status']}, signature confidence {after['confidence']:.2f})"),
            'before': {k: before[k] for k in ('type', 'status', 'confidence')},
            'after': {k: after[k] for k in ('type', 'status', 'confidence', 'features', 'template_best',
                                            'template_score')}}


# --------------------------------------------------------------------------- exports

LIMITATIONS = [
    'Correction method "vector" edits the PDF content stream in the symbol\'s own layer and is verified before '
    'saving; it refuses (no overlay fallback) when the symbol cannot be isolated or no replacement geometry fits.',
    'Baseline detector: calibrated same-size horizontal butterfly detector; no general recall measured.',
    'Generalized detector: legend-driven library evaluated on annotated regions of one drawing only; '
    'see VERIFICATION_P2A.md. Graphical correction is supported only for the baseline-calibrated butterfly block.',
    'Valve numbers read by OCR; raw OCR preserved and never corrected to the required ID.',
    'Pipeline association and drawing identity are confirmed manually by the engineer, not automated.',
    'Correction is a graphical overlay; underlying vectors and valve identification codes are unchanged.',
    'Specification is a controlled synthetic demo format.',
]


def recognition_report(state):
    return {'notice': DEMO_NOTICE, 'generated': now(), 'inputs': state.get('inputs'),
            'run_id': state.get('run_id'), **state['report'],
            'inventory': [{k: v for k, v in row.items() if k != 'style'} for row in classify(state)],
            'limitations': LIMITATIONS}


def build_change_log(state):
    r = state['report']
    c = target(state)
    d = state['decision']
    return {
        'notice': DEMO_NOTICE,
        'generated': now(),
        'inputs': state['inputs'],
        'rule': r['rule'],
        'finding': r['finding'],
        'finding_state': finding_state(state),
        'detector': r.get('detector', 'baseline'),
        'automated_recognition': {k: c[k] for k in ('id', 'page', 'bbox', 'type', 'method', 'valve_number',
                                                    'raw_ocr', 'recognition_status', 'match_score',
                                                    'signature_matches', 'source_layers', 'candidate_generators',
                                                    'ports', 'ocr') if k in c},
        'pipeline_association': ('engineer-confirmed (manual); not automatically verified'
                                 if d['action'] == 'approved' else 'not confirmed'),
        'pipeline_context_automated': association_for(state, c['id']) if c else None,
        'pipeline_associations_engineer_verified': state.get('assoc_verified', {}),
        'decision': d,
        'correction_method': state.get('correction_method', 'overlay'),
        'change': state.get('change'),
        'integrity_verification': state.get('integrity'),
        'limitations': LIMITATIONS,
    }


# --------------------------------------------------------------------------- evidence

SPEC_LABELS = ('Rule ID', 'Drawing ID', 'Service', 'Line tag', 'Valve number', 'Required valve type')


def _nearest(rects, ref):
    return min(rects, key=lambda r: abs((r.y0 + r.y1) / 2 - (ref.y0 + ref.y1) / 2)) if rects else None


def spec_evidence(spec_path, rule, scale=2.0):
    """Locate the rule in the specification page: verbatim section heading, statement and a highlighted crop."""
    with fitz.open(stream=Path(spec_path).read_bytes(), filetype='pdf') as doc:  # in memory, never saved
        page = doc[rule['source_page'] - 1]
        lines = [s.strip() for s in page.get_text().splitlines() if s.strip()]
        i = lines.index('Rule ID')
        hi = next((j for j in range(i - 1, -1, -1) if re.match(r'^\d+(\.\d+)+\s+\S', lines[j])), None)
        heading = lines[hi] if hi is not None else None
        statement = ' '.join(lines[hi + 1:lines.index('Parameter')]) if hi is not None and 'Parameter' in lines else ''
        boxes, highlights = [], []
        if heading:
            boxes += page.search_for(heading)[:1]
        for label in SPEC_LABELS:
            lr = page.search_for(label)
            lr = lr[0] if lr else None
            value = lines[lines.index(label) + 1]
            vr = _nearest(page.search_for(value), lr) if lr else None
            for r in (lr, vr):
                if r:
                    boxes.append(r)
            if vr and label in ('Valve number', 'Required valve type'):
                highlights.append(vr)
        png = None
        if boxes:
            clip = fitz.Rect(boxes[0])
            for b in boxes[1:]:
                clip |= b
            clip = (clip + (-8, -6, 8, 6)) & page.rect
            for h in highlights:
                page.draw_rect(h + (-2, -1, 2, 1), color=rgb('#B26A00'), fill=rgb('#FFE7A8'),
                               fill_opacity=.45, width=.8, overlay=True)
            png = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, alpha=False).tobytes('png')
    return {'page': rule['source_page'], 'section_heading': heading, 'statement': statement, 'png': png,
            'section_consistent': bool(heading and heading.split()[0] == rule['source_section'])}


# --------------------------------------------------------------------------- rendering (display only)

def _open_copy(pdf_path):
    """Open an in-memory copy: display overlays can never reach the file on disk."""
    return fitz.open(stream=Path(pdf_path).read_bytes(), filetype='pdf')


def page_rect(pdf_path, page_no=0):
    with fitz.open(pdf_path) as doc:
        return tuple(doc[page_no].rect)


def render_png(pdf_path, page_no=0, marks=(), clip=None, scale=1.0, hide_layers=()):
    """Render a page (or clip) with display-only marks: (bbox, hex colour, label, emphasised).
    hide_layers: optional content group names switched off in the in-memory copy (display only)."""
    src = _open_copy(pdf_path)
    if hide_layers:   # as association.overlay.render: the layer state takes effect after an in-memory reload
        with src:
            src.set_layer(-1, off=[x for x, o in src.get_ocgs().items() if o['name'] in hide_layers])
            data = src.tobytes()
        src = fitz.open('pdf', data)
    with src as doc:
        page = doc[page_no]
        # Sizes in PDF points chosen so strokes and labels stay a constant size on screen at any zoom.
        font = min(22, max(1.5, 12 / scale))
        pad = 4 if scale >= 2 else 14  # keep marks visible when the whole sheet is shown
        for bbox, colour, label, emph in marks:
            r = fitz.Rect(bbox) + (-pad, -pad, pad, pad)
            page.draw_rect(r, color=rgb(colour), width=(3.0 if emph else 1.8) / scale, overlay=True)
            if label:
                page.insert_text((r.x0, r.y0 - 2), label, fontsize=font * (1.15 if emph else 1), color=rgb(colour),
                                 overlay=True)
        clip = fitz.Rect(clip) & page.rect if clip else None
        return page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, alpha=False).tobytes('png')


def render_preview(pdf_path, candidate, clip, scale, method='overlay', target_type='ball', detections=None):
    """Unsaved preview of the proposed correction on an in-memory copy: the engine's overlay routine, or the
    P2D vector replacement (content-stream edit). Raises the replacement's refusal reason if not possible."""
    with _open_copy(pdf_path) as doc:
        page = doc[candidate['page']]
        if method == 'vector':
            from replacement.vector_replace import edit_document
            edit_document(doc, candidate['page'], candidate, target_type, reclib.load(), detections)
            page = doc[candidate['page']]
        else:
            engine.draw_ball_overlay(page, candidate['bbox'], candidate['center'])
        return page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=fitz.Rect(clip) & page.rect,
                               alpha=False).tobytes('png')


def region(candidate, half_w=42, half_h=26):
    x, y = candidate['center']
    return (x - half_w, y - half_h, x + half_w, y + half_h)


def zoom_clip(page_box, center, zoom):
    """Clip of 1/zoom of the page, centred on `center` and kept inside the page."""
    px0, py0, px1, py1 = page_box
    w, h = (px1 - px0) / zoom, (py1 - py0) / zoom
    x0 = min(max(center[0] - w / 2, px0), px1 - w)
    y0 = min(max(center[1] - h / 2, py0), py1 - h)
    return (x0, y0, x0 + w, y0 + h)
