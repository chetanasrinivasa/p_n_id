"""Engineer-assisted ownership fallback (Approach D, P4 Phase 2B-R2). Prototype: records authorizations only.

When the Approach C engine cannot establish ownership automatically it either REFUSES (a path is Shared, Ambiguous,
Unsupported, the geometry does not correspond to any approved template, or the page/graphics state is unsupported)
or requires REVIEW (geometric correspondence holds, but the path structure differs from the template, other paths are
interleaved with the symbol run, or approved variants compete). Only REVIEW outcomes can be authorized by an engineer.

Rules enforced here (contract N11):
* the engineer is named (not a reserved/system name) and confirms every proposed path individually;
* the authorized removal set must be EXACTLY one proposal's corresponding paths: no path may be added (Shared,
  Ambiguous, Unsupported, Protected and interleaved paths can never be approved) and none may be dropped (a partial
  removal would leave part of the symbol behind; enrol a template instead);
* only structure / interleaving / competing-variant reasons are waivable; a proposal with graphics-state problems is
  not authorizable;
* the authorization binds the document SHA-256, page, frame, component type, template id/version/content hash and
  the exact path spans; `manifest_from_authorization` re-derives everything from the document and refuses on any
  difference.

An authorization is NOT an instruction to modify a document. Nothing in this module edits a PDF, and nothing in the
application consumes authorizations while live correction is gated (Phase 2C). When it is consumed, the downstream
integrity checks (replacement/apply.py verification) apply unchanged: engineer approval does not bypass them.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path

from . import ownership as ow
from . import ownership_engine as E
from . import template_library as TL

SCHEMA = 'tenova-ownership-authorization/1'
ROOT = Path(__file__).resolve().parents[1]


class AuthorizationError(ValueError):
    pass


def default_root():
    env = os.environ.get('TENOVA_OWNERSHIP_STORE')
    return Path(env) / 'authorizations' if env else ROOT / 'local_ownership' / 'authorizations'


def span(o):
    return [int(o.stream), int(o.start), int(o.end)]


def _row(o, state, reason, layers, role=None):
    bb = o.bbox()
    return {'span': span(o), 'state': state, 'reason': reason, 'role': role, 'paint': o.paint,
            'layer': layers.get(o.oc), 'bbox': [round(float(v), 2) for v in bb] if bb is not None else None}


def review_package(doc, page, frame, vtype, lib, store=None):
    """Run the engine and describe the outcome for display and review. Never edits the document.

    Returns {'decision': 'automatic'|'review'|'refused', 'reason', 'state', 'rows', 'proposals', 'manifest',
    '_objs', '_layers'}; rows are per-path: span, state, reason (the ledger), plus the offending paths of a refusal."""
    import fitz  # noqa: F401  (documents are opened by the caller)
    pkg = {'type': vtype, 'frame': frame_record(frame), 'proposals': [], 'manifest': None, 'rows': []}
    try:
        m = E.establish(doc, page, frame, vtype, lib, store)
    except E.ReviewRequired as r:
        layers = getattr(r, 'layers', {})
        pkg.update(decision='review', state=E.REVIEW, reason=str(r), _objs=getattr(r, 'objs', []), _layers=layers)
        for i, p in enumerate(r.proposals):
            owned = {id(o) for o in p['owned']}
            inter = {id(o) for o in p['interleaved']}
            rows = [_row(o, E.ESTABLISHED, 'corresponds to the template (proposed)', layers) for o in p['owned']]
            rows += [_row(o, 'Interleaved', 'painted between symbol paths; never removable', layers)
                     for o in p['interleaved']]
            rows += [_row(e['path'], e['state'], e['reason'], layers) for e in p['ledger']
                     if id(e['path']) not in owned and id(e['path']) not in inter]
            pkg['proposals'].append({'index': i, 'template': p['template'], 'reasons': p['reasons'],
                                     'owned_spans': [span(o) for o in p['owned']], 'rows': rows,
                                     'waivable': p['waivable'],
                                     'graphics_state_problems': p.get('graphics_state_problems', []),
                                     'expected_geometry_pt': p['expected_geometry_pt'], 'owned': p['owned'],
                                     'interleaved': p['interleaved'], 'ledger': p['ledger']})
        pkg['rows'] = pkg['proposals'][0]['rows'] if pkg['proposals'] else []
        return pkg
    except ow.OwnershipError as e:
        from . import contentstream as cs
        layers = cs.oc_layers(doc, page)
        rows = [_row(x['path'], x['state'], x['reason'], layers) for x in (e.ledger or [])]
        listed = {tuple(r['span']) for r in rows}
        rows += [_row(o, e.state, 'reason for refusal: ' + str(e)[:300], layers) for o in (e.paths or [])
                 if tuple(span(o)) not in listed]
        pkg.update(decision='refused', state=e.state, reason=str(e), rows=rows, _objs=[], _layers=layers,
                   offending=[span(o) for o in (e.paths or [])])
        return pkg
    layers = m['_layers']
    rows = [_row(o, E.ESTABLISHED, 'corresponds to the template', layers, m['roles'].get(id(o))) for o in m['owned']]
    owned = {id(o) for o in m['owned']}
    rows += [_row(e['path'], e['state'], e['reason'], layers) for e in m['ledger'] if id(e['path']) not in owned]
    pkg.update(decision='automatic', state=E.ESTABLISHED, reason='ownership established automatically', rows=rows,
               manifest=m, _objs=m['_objs'], _layers=layers)
    return pkg


def frame_record(frame):
    import math
    ang = math.degrees(math.atan2(float(frame.u[1]), float(frame.u[0])))   # exact axis direction (not folded)
    return {'center': [float(v) for v in frame.center], 'angle_deg': ang,
            'port_spacing': float(frame.width), 'end_length': float(frame.height)}


def authorize(pkg, proposal_index, confirmed_spans, engineer, document_path, page_number=0, note='', root=None):
    """Record an engineer's path-level authorization of one review proposal. Returns the record (also written to
    `root`). Refuses with AuthorizationError and a reason when the rules are not met."""
    who = (engineer or '').strip()
    if who.lower() in TL.RESERVED_APPROVERS:
        raise AuthorizationError('authorization requires a named engineer')
    if pkg['decision'] == 'automatic':
        raise AuthorizationError('ownership is automatic; there is nothing to authorize')
    if pkg['decision'] != 'review':
        raise AuthorizationError(f"ownership was refused ({pkg['state']}): a refusal cannot be overridden by "
                                 f"engineer approval. Reason: {pkg['reason'][:400]}")
    try:
        p = pkg['proposals'][proposal_index]
    except (IndexError, TypeError):
        raise AuthorizationError('no such proposal') from None
    if not p['waivable']:
        raise AuthorizationError('the proposal has graphics-state problems and cannot be authorized: ' +
                                 '; '.join(p['graphics_state_problems']))
    want = {tuple(s) for s in p['owned_spans']}
    got = {tuple(s) for s in confirmed_spans}
    extra = got - want
    if extra:
        states = {tuple(r['span']): r['state'] for r in p['rows']}
        raise AuthorizationError('only corresponding paths can be authorized; not removable: ' + ', '.join(
            f'{list(s)} ({states.get(s, "not a candidate path")})' for s in sorted(extra)))
    missing = want - got
    if missing:
        raise AuthorizationError(f'{len(missing)} proposed path(s) not confirmed: the removal set must be exactly the '
                                 'paths that correspond to the template (enrol a template for a different variant)')
    doc_sha = hashlib.sha256(Path(document_path).read_bytes()).hexdigest()
    rec = {'schema': SCHEMA, 'status': 'authorized (gated: not applied; Phase 2C)',
           'document': Path(document_path).name, 'document_sha256': doc_sha, 'page': int(page_number),
           'type': pkg['type'], 'frame': pkg['frame'], 'template': p['template'],
           'owned_spans': sorted(p['owned_spans']), 'waived_reasons': p['reasons'], 'engineer': who, 'note': note,
           'at': dt.datetime.now().astimezone().isoformat(timespec='seconds'), 'engine': E.ENGINE}
    rec['record_sha256'] = hashlib.sha256(json.dumps(rec, sort_keys=True).encode()).hexdigest()
    root = Path(root) if root else default_root()
    root.mkdir(parents=True, exist_ok=True)
    f = root / f"{doc_sha[:12]}_p{page_number}_{rec['record_sha256'][:12]}.json"
    f.write_text(json.dumps(rec, indent=1))
    rec['_file'] = str(f)
    return rec


def manifest_from_authorization(rec, document_path, lib, store=None):
    """Re-derive and check an authorization against the document. Returns an engine-style manifest marked
    'engineer-authorized', or raises AuthorizationError. Read-only."""
    import fitz
    from .vector_replace import frame_from_candidate
    if rec.get('schema') != SCHEMA:
        raise AuthorizationError('not an ownership authorization record')
    body = {k: v for k, v in rec.items() if k not in ('record_sha256', '_file')}
    if hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest() != rec.get('record_sha256'):
        raise AuthorizationError('authorization record has been altered')
    if hashlib.sha256(Path(document_path).read_bytes()).hexdigest() != rec['document_sha256']:
        raise AuthorizationError('document differs from the authorized document')
    f = rec['frame']
    frame = frame_from_candidate({'center': f['center'], 'angle_deg': f['angle_deg'],
                                  'scale': {'port_spacing': f['port_spacing'], 'end_length': f['end_length']}})
    with fitz.open(document_path) as doc:
        pkg = review_package(doc, doc[rec['page']], frame, rec['type'], lib, store)
    if pkg['decision'] != 'review':
        raise AuthorizationError(f"engine outcome is now {pkg['decision']}, not review: authorization void")
    for p in pkg['proposals']:
        if p['template'] == rec['template'] and sorted(p['owned_spans']) == rec['owned_spans'] and p['waivable']:
            return {'engine': E.ENGINE, 'decision': 'engineer-authorized', 'type': rec['type'], 'owned': p['owned'],
                    'template': p['template'], 'expected_geometry_pt': p['expected_geometry_pt'],
                    'authorization': {k: rec[k] for k in ('engineer', 'at', 'record_sha256', 'waived_reasons')},
                    'ledger': p['ledger'], '_objs': pkg['_objs'], '_layers': pkg['_layers']}
    raise AuthorizationError('no current proposal matches the authorized template and path set: authorization void')
