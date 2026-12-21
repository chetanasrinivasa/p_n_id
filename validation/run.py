"""End-to-end engineering validation of one drawing against one specification (and optionally the PSM).

P3A: one-page drawings only (M-06: association, evidence and replacement cover one sheet; a multi-page
document is refused at ingestion instead of being half-evaluated). The specification's drawing scope is
established only by the drawing identifying itself in its own text or by an explicit engineer confirmation
(H-05 / section 6 of the independent review); the file name is reported but is not evidence.
"""
from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path

import fitz

from association import associate
from recognition import pipeline
from replacement.annotations import page_annots

from . import execute, psm as psm_mod, rules as rules_mod

VALVE_TYPES = ('butterfly', 'ball', 'globe', 'gate')
_PSM_CACHE = {}


def load_psm(path):
    key = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if key not in _PSM_CACHE:
        _PSM_CACHE.clear()
        _PSM_CACHE[key] = psm_mod.load(path)
    return _PSM_CACHE[key], key


class UnsupportedDrawing(ValueError):
    pass


def check_drawing(drawing):
    with fitz.open(drawing) as doc:
        if len(doc) != 1:
            raise UnsupportedDrawing(f'{len(doc)}-page document: engineering validation supports one-page drawings '
                                     'only (pipeline association, evidence and correction cover a single sheet)')


def drawing_scope(rs, drawing, confirmation=None):
    """Is the specification's stated drawing scope established for this drawing?"""
    stated = getattr(rs, 'drawing_scope', None)
    name = Path(drawing).name
    if not stated:
        return {'established': False, 'status': 'not_stated', 'stated': None,
                'note': 'the specification states no drawing scope'}
    if confirmation and confirmation.get('scope') == stated:
        return {'established': True, 'status': 'engineer_confirmed', 'stated': stated,
                'note': f"confirmed by {confirmation['reviewer']} at {confirmation['at']}",
                'confirmation': confirmation}
    with fitz.open(drawing) as doc:
        page = doc[0]
        texts = [page.get_text()] + [a.info.get('content', '') for a in page_annots(page)]
    pat = re.compile(rf'(?<![\w-]){re.escape(stated)}(?![\w-])(?!\s*\()')   # not a sheet reference 'X (F1)'
    refs = re.compile(rf'(?<![\w-]){re.escape(stated)}(?![\w-])\s*\(')
    if any(pat.search(t) for t in texts):
        return {'established': True, 'status': 'drawing_text', 'stated': stated,
                'note': f'the drawing identifies itself as {stated} in its own text'}
    if any(refs.search(t) for t in texts):
        return {'established': False, 'status': 'drawing_refers_to_it', 'stated': stated,
                'note': f'the drawing refers to {stated} as another sheet: the specification scope may not be this '
                        'drawing'}
    return {'established': False, 'status': 'not_confirmed', 'stated': stated,
            'note': f'the drawing does not identify itself as {stated}'
                    + (' (only the file name matches, which is not evidence)' if stated in name else '')
                    + '; an engineer must confirm the drawing scope'}


def analyze(drawing, spec, psm_path=None, detections=None, pipeline_result=None, scope_confirmation=None,
            resolutions=None):
    """resolutions: {candidate_id: {'line': {...engineer...}, 'valve_number': {...}}} engineer-resolved facts."""
    check_drawing(drawing)
    t0 = time.perf_counter()
    det = detections or pipeline.detect(str(drawing))
    t1 = time.perf_counter()
    pipe = pipeline_result or associate.public(associate.analyze(str(drawing), det['candidates']))
    t2 = time.perf_counter()
    rs = rules_mod.extract(spec)
    model, psm_sha = load_psm(psm_path) if psm_path else (None, None)
    t3 = time.perf_counter()
    tags_by_norm = {t['normalized']: t for t in pipe['line_tags'] if t['normalized']}
    assoc_by = {v['valve_id']: v for v in pipe['valves']}
    valves = [c for c in det['candidates'] if c['recognition_status'] in ('classified', 'ambiguous')
              and c['type'] in VALVE_TYPES]
    scope = drawing_scope(rs, drawing, scope_confirmation)
    facts = build_facts(valves, assoc_by, tags_by_norm, resolutions)
    findings = execute.evaluate(facts, rs, {'scope': scope})
    psm_lines = {}
    if model:
        for norm, t in sorted(tags_by_norm.items()):
            psm_lines[norm] = psm_mod.check_line(model, t['parsed'])
        for f in findings:
            line, cert = f['facts']['line']['line']
            f['psm'] = ({'line': line, 'certainty': cert, **psm_lines[line]}
                        if isinstance(line, str) and line in psm_lines else None)
    t4 = time.perf_counter()
    return {'drawing_sha256': hashlib.sha256(Path(drawing).read_bytes()).hexdigest(),
            'spec_sha256': rs.sha256, 'psm_sha256': psm_sha, 'ruleset': rs.as_dict(), 'findings': findings,
            'drawing_scope': scope, 'specification_completeness': rs.completeness,
            'psm_completeness': model.completeness if model else None,
            'summary': execute.summary(findings), 'psm_lines': psm_lines,
            'psm_issues': model.issues if model else None, 'psm_document': model.document if model else None,
            'detection': {'capability': det['capability'], 'library_version': det['library_version'],
                          'counts': pipeline.counts_by_type(det['candidates'])},
            'candidates': det['candidates'], 'pipeline': pipe,
            'timings': {'detection_s': round(t1 - t0, 2), 'pipeline_s': round(t2 - t1, 2),
                        'rules_and_psm_s': round(t3 - t2, 2), 'execution_s': round(t4 - t3, 3),
                        'total_s': round(t4 - t0, 2)}}


def build_facts(valves, assoc_by, tags_by_norm, resolutions=None):
    """Drawing facts per valve, with engineer resolutions applied as explicit, attributed facts."""
    out = []
    for c in valves:
        assoc = assoc_by.get(c['id'])
        res = (resolutions or {}).get(c['id']) or {}
        if res.get('line') and assoc is not None:
            assoc = {**assoc, 'automatic_state': assoc.get('automatic_state', assoc['state']),
                     'state': 'engineer_verified', 'engineer': res['line']}
        if res.get('valve_number') and assoc is not None:
            assoc = {**assoc, 'valve_label': {**(assoc.get('valve_label') or {}),
                                              'engineer_resolved': res['valve_number']}}
        f = execute.valve_facts(c, assoc, tags_by_norm)
        if res:
            f['engineer_resolutions'] = res
        out.append(f)
    return out
