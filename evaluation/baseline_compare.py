"""Strict comparison of two baseline_dump.py outputs (P4 Phase 2.0, IV-01).

Usage: python evaluation/baseline_compare.py <before.json> <after.json> [--json <report.json>]
Exit status: 0 if there is no unexcluded difference, 1 otherwise.

Differences are typed and never collapsed:

* missing_key      the key exists on one side only; an explicit null is a value, not a missing key
* type             JSON types differ: bool vs int vs float vs str vs null vs list vs dict. Python equality is not
                   used across types, so True != 1 and 1 != 1.0
* value            same type, different value; floats are compared exactly, with no tolerance
* length           list lengths differ; the common prefix is still compared element by element

Each difference is also categorised by its path: geometry (coordinates, boxes, ports, angles, scale), evidence
(OCR, provenance, layers, attribution, traces, sources) or result (everything else).

EXCLUSIONS lists every field that is not compared: each entry is an exact location in the baseline_dump.py schema,
with a reason and a required value shape (B2-04). A field of the same name anywhere else, or a listed field whose
value lacks the runtime shape, is compared normally. Excluded paths are counted and reported, never dropped
silently. Nothing else is excluded, rounded or normalised here; see baseline_dump.py and typed_json.py for the
supported equivalences applied before comparison (root-path substitution; set/frozenset and bytes/bytearray).
"""
from __future__ import annotations

import argparse
import json
import re
import sys

def _is_duration_map(v):
    """A runtime timing record: {'<stage>_s': seconds, ...} with numeric, non-boolean values."""
    return (isinstance(v, dict) and bool(v) and all(isinstance(k, str) and re.fullmatch(r'[a-z0-9_]+_s', k)
                                                    and type(x) in (int, float) for k, x in v.items()))


def _is_seconds(v):
    return type(v) in (int, float) and v >= 0


def _is_timestamp(v):
    return isinstance(v, str) and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d{4}', v) is not None


def _is_str(v):
    return isinstance(v, str)


# Schema-specific runtime exclusions (B2-04): (anchored regular expression over the full path, reason, validator).
# Each entry names exact locations in the baseline_dump.py schema; a field named `time`, `timings` or similar
# anywhere else is compared like any other field.  An exclusion applies only if BOTH values at that location have
# the documented runtime shape (validator); otherwise the field is compared and any change is reported.  Keys that
# contain '.', '[', ']', '"' or '\\' are rendered quoted (["a.time"]), so a literal key cannot impersonate a path.
EXCLUSIONS = [
    (r'^recognition\.timings$', 'recognition stage wall-clock durations (seconds)', _is_duration_map),
    (r'^legend\.recognition\.timings$', 'legend recognition wall-clock durations (seconds)', _is_duration_map),
    (r'^association\.timings$', 'association stage wall-clock durations (seconds)', _is_duration_map),
    (r'^validation\.(A_with_psm|A_without_psm|B_with_psm)\.timings$',
     'validation run wall-clock durations (seconds)', _is_duration_map),
    (r'^validation\.(A_with_psm|A_without_psm|B_with_psm)\.pipeline\.timings$',
     'validation pipeline wall-clock durations (seconds)', _is_duration_map),
    (r'^meta\.created$', 'time at which the dump was written', _is_timestamp),
    (r'^meta\.source_root$', 'location of the compared source tree; differs by construction', _is_str),
    (r'^meta\.runtime_s$', 'total runtime of the dump (seconds)', _is_seconds),
]

GEOMETRY_KEYS = {'bbox', 'box', 'rect', 'center', 'centre', 'centers', 'points', 'subpaths', 'path', 'ports', 'port',
                 'angle', 'angle_deg', 'orientation', 'scale', 'frame', 'coords', 'x', 'y', 'x0', 'y0', 'x1', 'y1',
                 'width', 'height', 'clip', 'geometry', 'polyline', 'segments', 'segment', 'endpoints', 'region',
                 'crop', 'crop_box', 'search_box', 'port_spacing', 'end_length', 'radius', 'body_radius_pt'}
EVIDENCE_KEYS = {'ocr', 'evidence', 'provenance', 'source', 'sources', 'raw', 'raw_text', 'confidence', 'conf',
                 'layer', 'layers', 'layer_attribution', 'attribution', 'trace', 'traces', 'path_trace', 'reason',
                 'reasons', 'basis', 'result_basis', 'facts', 'source_row', 'source_table', 'notes', 'issues',
                 'index_issues', 'readings', 'crops', 'text', 'tags', 'line_tag', 'line_tags', 'state'}


def _seg_names(path):
    return re.findall(r'[A-Za-z_][A-Za-z0-9_]*', path)


def category(path):
    names = set(_seg_names(path))
    if names & GEOMETRY_KEYS:
        return 'geometry'
    if names & EVIDENCE_KEYS:
        return 'evidence'
    return 'result'


def _tname(v):
    return {type(None): 'null', bool: 'bool', int: 'int', float: 'float', str: 'str', list: 'list',
            dict: 'dict'}.get(type(v), type(v).__name__)


_MISSING = object()


def _excluded(path, exclusions, a=_MISSING, b=_MISSING):
    """Reason if `path` is a schema-listed runtime field whose present values have the documented shape."""
    for rule in exclusions:
        rx, reason = rule[0], rule[1]
        ok = rule[2] if len(rule) > 2 else (lambda v: True)
        if re.search(rx, path):
            vals = [v for v in (a, b) if v is not _MISSING]
            return reason if all(ok(v) for v in vals) else None
    return None


def _key(path, k):
    """Path of key k under `path`. Keys that could be read as path syntax are quoted."""
    if not isinstance(k, str) or k == '' or any(c in k for c in '.[]"\\'):
        return f'{path}[{json.dumps(k)}]'
    return f'{path}.{k}' if path else k


def diff(a, b, path='', exclusions=EXCLUSIONS, excluded=None):
    """List of differences between JSON values a and b. `excluded` (optional dict) collects excluded paths."""
    out = []
    reason = _excluded(path, exclusions, a, b) if path else None
    if reason is not None:
        if excluded is not None:
            excluded.setdefault(reason, []).append(path)
        return out
    if type(a) is not type(b):
        out.append({'path': path, 'kind': 'type', 'before': a, 'after': b,
                    'detail': f'{_tname(a)} -> {_tname(b)}', 'category': category(path)})
        return out
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            p = _key(path, k)
            if k not in a or k not in b:
                r = _excluded(p, exclusions, a.get(k, _MISSING), b.get(k, _MISSING))
                if r is not None:
                    if excluded is not None:
                        excluded.setdefault(r, []).append(p)
                    continue
                out.append({'path': p, 'kind': 'missing_key', 'before': a.get(k, '<absent>') if k in a else '<absent>',
                            'after': b[k] if k in b else '<absent>',
                            'detail': 'absent after' if k in a else 'absent before', 'category': category(p)})
            else:
                out += diff(a[k], b[k], p, exclusions, excluded)
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            out.append({'path': path, 'kind': 'length', 'before': len(a), 'after': len(b),
                        'detail': f'{len(a)} -> {len(b)} elements', 'category': category(path)})
        for i, (x, y) in enumerate(zip(a, b)):
            out += diff(x, y, f'{path}[{i}]', exclusions, excluded)
        return out
    if a != b:
        out.append({'path': path, 'kind': 'value', 'before': a, 'after': b, 'detail': '', 'category': category(path)})
    return out


def compare(a, b, exclusions=EXCLUSIONS):
    excluded = {}
    d = diff(a, b, '', exclusions, excluded)
    by_kind, by_cat = {}, {}
    for x in d:
        by_kind[x['kind']] = by_kind.get(x['kind'], 0) + 1
        by_cat[x['category']] = by_cat.get(x['category'], 0) + 1
    return {'differences': d, 'count': len(d), 'by_kind': by_kind, 'by_category': by_cat,
            'excluded': {r: {'count': len(p), 'paths': p[:50]} for r, p in excluded.items()},
            'exclusion_rules': [{'pattern': e[0], 'reason': e[1],
                                 'requires': e[2].__doc__ or e[2].__name__ if len(e) > 2 else None}
                                for e in exclusions]}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('before')
    ap.add_argument('after')
    ap.add_argument('--json', help='write the full comparison report here (outside the repository)')
    args = ap.parse_args(argv)
    with open(args.before) as f:
        a = json.load(f)
    with open(args.after) as f:
        b = json.load(f)
    rep = compare(a, b)
    for x in rep['differences'][:200]:
        print(f"{x['kind'].upper():11} [{x['category']}] {x['path']}  {x['detail']}\n"
              f"    before: {json.dumps(x['before'])[:300]}\n    after:  {json.dumps(x['after'])[:300]}")
    for reason, e in rep['excluded'].items():
        print(f"excluded {e['count']} path(s): {reason}")
    print(f"{rep['count']} difference(s); by kind {rep['by_kind']}; by category {rep['by_category']}")
    if args.json:
        with open(args.json, 'w') as f:
            json.dump(rep, f, indent=1)
    return 1 if rep['count'] else 0


if __name__ == '__main__':
    sys.exit(main())
