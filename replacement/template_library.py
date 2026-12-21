"""Independent, versioned template library for ownership verification (P4 Phase 2B-R2).

A template is the expected geometry of one component variant, fixed before any candidate is examined:

* ``template_id``, ``component_type``, ``variant``, ``version`` (an approved version is immutable; any change is a
  new version that needs its own approval);
* ``provenance``: where the geometry came from (legend region, or an engineer-selected drawing instance with its
  path spans), the source document's SHA-256 and the extraction code;
* ``paths``: the geometry, in stream order, normalised so that the linework spans x = -0.5 .. +0.5 (the ports) and
  is centred on the axis (units: fractions of the port spacing W);
* ``structure``: the serialization signature (path class, fill rule, per-subpath closure and corner count),
  recomputed and checked on validation;
* ``tolerance``: eps_line / eps_touch / delta_area (default x1; 'calibrated' only from engineer-confirmed genuine
  instances, never above x2);
* ``approval``: status (pending, approved, rejected, revoked), history, and the content hash the approval binds.

Templates are NEVER approved automatically. Extraction (legend) and enrolment (drawing instance) create PENDING
templates. `TemplateStore.approve` requires a named human approver and re-validates; an approval is valid only while
the template content still hashes to the approved value. Only valid approved templates are used by the engine.

Customer-derived templates are stored outside version control (default ``local_ownership/templates``, ignored by
Git and refused by the pre-commit guard); ``TENOVA_OWNERSHIP_STORE`` overrides the location.
"""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path

import numpy as np

from . import geometry_exact as G

SCHEMA = 'tenova-ownership-template/1'
KNOWN_TYPES = ('butterfly', 'ball', 'globe', 'gate')
DEFAULT_TOLERANCE = {'eps_line': 0.006, 'eps_touch': 0.012, 'delta_area': 0.01}
MAX_TOLERANCE_FACTOR = 2.0                  # template-specific tolerance never exceeds x2 of the default
FLAT_TOL = 1e-4                             # Bezier flattening bound (fraction of W)
STATUSES = ('pending', 'approved', 'rejected', 'revoked')
RESERVED_APPROVERS = {'', 'auto', 'automatic', 'system', 'engine', 'tenova', 'claude', 'test'}
ID_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{2,80}$')
ROOT = Path(__file__).resolve().parents[1]
CODE_VERSION = 'template_library R2'


class TemplateError(ValueError):
    pass


def now():
    return dt.datetime.now().astimezone().isoformat(timespec='seconds')


def default_store_root():
    env = os.environ.get('TENOVA_OWNERSHIP_STORE')
    return Path(env) / 'templates' if env else ROOT / 'local_ownership' / 'templates'


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ------------------------------------------------------------------------------------------------ geometry

def path_class(o):
    return 'fill' if o.filled else ('stroke' if o.stroked else 'none')


def fill_rule(paint):
    return 'evenodd' if paint.endswith('*') else 'nonzero'


CLOSE_TOL = 1e-6   # an open subpath whose ends coincide (fraction of W) is the same contour as a closed one


def subpaths_of(o, transform, tol=FLAT_TOL):
    """Canonical flattened subpaths [(points, closed)] of a parsed PathObject. Equivalent encodings give the same
    result: curves are flattened adaptively from the exact items, repeated and collinear vertices are removed, a fill
    closes every subpath, and an open subpath that returns to its start is treated as closed."""
    out = []
    for P, closed in G.flatten_items(o.items, transform, tol):
        closed = closed or bool(o.filled)
        P = np.asarray(P, float)
        if not closed and len(P) > 3 and np.hypot(*(P[0] - P[-1])) <= CLOSE_TOL:
            closed, P = True, P[:-1]
        Q = G.clean(P, closed=closed)
        if len(Q):
            out.append((Q, closed))
    return out


def path_geometry(o, transform, tol=FLAT_TOL):
    """One parsed PathObject as template-style geometry (flattened adaptively from its exact items)."""
    entry = {'class': path_class(o), 'subpaths': []}
    if o.filled:
        entry['rule'] = fill_rule(o.paint)
    for Q, closed in subpaths_of(o, transform, tol):
        entry['subpaths'].append({'points': Q.tolist(), 'closed': closed})
    return entry


def signature_of(paths):
    """Serialization signature: per path (class, fill rule, ((closed, corners), ...))."""
    out = []
    for p in paths:
        subs = tuple((bool(s['closed']) or p['class'] == 'fill',
                      G.corners(np.asarray(s['points'], float), bool(s['closed']) or p['class'] == 'fill'))
                     for s in p['subpaths'])
        out.append([p['class'], p.get('rule'), [list(x) for x in subs]])
    return out


def normalise(paths):
    """Translate/scale so the stroke linework spans x = -0.5 .. 0.5 and is centred; returns (paths, record)."""
    S = [np.asarray(s['points'], float) for p in paths if p['class'] == 'stroke' for s in p['subpaths']]
    if not S:
        raise TemplateError('template has no stroked linework to define its port spacing')
    P = np.vstack(S)
    c = np.array([(P[:, 0].min() + P[:, 0].max()) / 2, (P[:, 1].min() + P[:, 1].max()) / 2])
    span = P[:, 0].max() - P[:, 0].min()
    if span <= 0:
        raise TemplateError('degenerate linework')
    k = 1.0 / span
    out = copy.deepcopy(paths)
    for p in out:
        for s in p['subpaths']:
            s['points'] = ((np.asarray(s['points'], float) - c) * k).round(9).tolist()
    return out, {'centre_offset': c.tolist(), 'scale': float(k)}


def new_template(template_id, component_type, variant, paths, provenance, mirror_allowed=True, version=1,
                 tolerance=None):
    paths, norm = normalise(paths)
    t = {'schema': SCHEMA, 'template_id': template_id, 'component_type': component_type, 'variant': variant,
         'version': int(version), 'provenance': {**provenance, 'normalisation': norm, 'extracted_by': CODE_VERSION,
                                                 'extracted_at': now()},
         'paths': paths, 'structure': signature_of(paths), 'mirror_allowed': bool(mirror_allowed),
         'tolerance': dict(tolerance or {**DEFAULT_TOLERANCE, 'basis': 'default', 'calibration': None}),
         'approval': {'status': 'pending', 'history': [{'action': 'created', 'by': provenance.get('created_by'),
                                                        'at': now()}]}}
    return t


def content_hash(t):
    keys = ('schema', 'template_id', 'component_type', 'variant', 'version', 'provenance', 'paths', 'structure',
            'mirror_allowed', 'tolerance')
    blob = json.dumps({k: t.get(k) for k in keys}, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(blob.encode()).hexdigest()


# ------------------------------------------------------------------------------------------------ compiled form

class Compiled:
    """Geometry of a template prepared for the engine (and for validation)."""

    def __init__(self, t, mirrored=False):
        self.t = t
        self.mirrored = mirrored
        m = np.array([1.0, -1.0]) if mirrored else np.array([1.0, 1.0])
        self.strokes, self.fills, self.fill_rules = [], [], []
        for p in t['paths']:
            if p['class'] == 'stroke':
                for s in p['subpaths']:
                    P = np.asarray(s['points'], float) * m
                    closed = bool(s['closed'])
                    self.strokes.append((np.vstack([P, P[:1]]) if closed and len(P) > 2 else P, closed))
            elif p['class'] == 'fill':
                contours = [np.asarray(s['points'], float) * m for s in p['subpaths']]
                self.fills.append(G.Region(contours, p.get('rule', 'nonzero')))
                self.fill_rules.append(p.get('rule', 'nonzero'))
        tol = t['tolerance']
        self.eps_line, self.eps_touch, self.delta_area = tol['eps_line'], tol['eps_touch'], tol['delta_area']

    @property
    def id(self):
        return f"{self.t['template_id']}@v{self.t['version']}" + (' (mirrored)' if self.mirrored else '')

    @property
    def fill_area(self):
        return float(sum(r.area for r in self.fills))

    @property
    def half_height(self):
        ys = [abs(v) for P, _ in self.strokes for v in P[:, 1]]
        return max(ys) if ys else 0.5

    def stroke_samples(self, step):
        if not self.strokes:
            return np.zeros((0, 2))
        return np.vstack([G.resample(P, step, closed=closed) for P, closed in self.strokes])

    def ink_distance(self, pts):
        """Distance to template ink (stroke centrelines and fill regions)."""
        pts = np.asarray(pts, float).reshape(-1, 2)
        d = [G.polyline_dist(pts, P, closed=closed) for P, closed in self.strokes]
        d += [r.distance(pts) for r in self.fills if not r.unsupported]
        return np.min(d, axis=0) if d else np.full(len(pts), np.inf)

    def stroke_distance(self, pts):
        pts = np.asarray(pts, float).reshape(-1, 2)
        d = [G.polyline_dist(pts, P, closed=closed) for P, closed in self.strokes]
        return np.min(d, axis=0) if d else np.full(len(pts), np.inf)

    def fill_distance(self, pts):
        pts = np.asarray(pts, float).reshape(-1, 2)
        d = [r.distance(pts) for r in self.fills if not r.unsupported]
        return np.min(d, axis=0) if d else np.full(len(pts), np.inf)


# ------------------------------------------------------------------------------------------------ validation

def _finite_points(pts, k):
    a = np.asarray(pts, float)
    return a.ndim == 2 and a.shape[1] == 2 and len(a) >= k and np.isfinite(a).all()


def validate(t):
    """List of problems (empty if the template is complete, consistent and free of foreign geometry)."""
    probs = []
    req = ('schema', 'template_id', 'component_type', 'variant', 'version', 'provenance', 'paths', 'structure',
           'mirror_allowed', 'tolerance', 'approval')
    missing = [k for k in req if k not in t]
    if missing:
        return [f'missing fields: {missing}']
    if t['schema'] != SCHEMA:
        probs.append(f"unknown schema {t['schema']!r}")
    if not isinstance(t['template_id'], str) or not ID_RE.match(t['template_id']):
        probs.append('template_id must match [a-z0-9][a-z0-9_-]{2,80}')
    if t['component_type'] not in KNOWN_TYPES:
        probs.append(f"unknown component type {t['component_type']!r}")
    if not isinstance(t['variant'], str) or not t['variant'].strip():
        probs.append('variant must be a non-empty string')
    if not isinstance(t['version'], int) or isinstance(t['version'], bool) or t['version'] < 1:
        probs.append('version must be an integer >= 1')
    prov = t['provenance']
    if not isinstance(prov, dict) or prov.get('kind') not in ('legend', 'drawing_instance', 'synthetic'):
        probs.append("provenance.kind must be 'legend', 'drawing_instance' or 'synthetic'")
    elif prov['kind'] in ('legend', 'drawing_instance') and not prov.get('document_sha256'):
        probs.append('provenance must record the source document SHA-256')
    if isinstance(prov, dict) and prov.get('fill_policy') not in (None, 'reference_paths'):
        probs.append('unknown fill overlap policy')
    refs = prov.get('reference_instances') if isinstance(prov, dict) else None
    if refs is not None:
        try:
            ids = [(r['document_sha256'], r['instance']) for r in refs]
            q = prov['quantization']
            widths = q['source_port_spacings_pt']
            if len(refs) < 2 or len(set(ids)) != len(ids) or any(not a or not b for a, b in ids) or \
                    any(np.asarray(r['center']).shape != (2,) or not np.isfinite(r['center']).all() for r in refs) or \
                    len(widths) != len(refs) or not np.isfinite(widths).all() or min(widths) <= 0 or \
                    not np.isfinite(q['grid_pt']) or q['grid_pt'] <= 0:
                raise ValueError('invalid consensus provenance')
        except (KeyError, TypeError, ValueError):
            probs.append('consensus requires >=2 distinct source identities, finite centres, widths and grid')
    if t.get('approval', {}).get('status') not in STATUSES:
        probs.append('approval.status invalid')
    # tolerance
    tol = t['tolerance']
    try:
        e, et, da = float(tol['eps_line']), float(tol['eps_touch']), float(tol['delta_area'])
        lim = MAX_TOLERANCE_FACTOR
        if not (0 < e <= DEFAULT_TOLERANCE['eps_line'] * lim + 1e-12):
            probs.append(f'eps_line {e} outside (0, {DEFAULT_TOLERANCE["eps_line"] * lim}]')
        if not (e <= et <= DEFAULT_TOLERANCE['eps_touch'] * lim + 1e-12):
            probs.append('eps_touch must be >= eps_line and within x2 of the default')
        if not (0 < da <= DEFAULT_TOLERANCE['delta_area'] * lim + 1e-12):
            probs.append('delta_area outside the supported range')
        if tol.get('basis') == 'default':
            if (e, et, da) != tuple(DEFAULT_TOLERANCE[k] for k in ('eps_line', 'eps_touch', 'delta_area')):
                probs.append("tolerance basis 'default' must use the default values (x1)")
        elif tol.get('basis') == 'calibrated':
            cal = tol.get('calibration') or {}
            if len(cal.get('instances', [])) < 2 or not cal.get('confirmed_by') or \
                    cal.get('measured_max_deviation') is None or cal['measured_max_deviation'] > e:
                probs.append('calibrated tolerance needs >= 2 engineer-confirmed genuine instances whose measured '
                             'deviation is within eps_line')
        else:
            probs.append("tolerance basis must be 'default' or 'calibrated'")
    except (KeyError, TypeError, ValueError):
        probs.append('tolerance must give numeric eps_line, eps_touch, delta_area')
    # paths
    paths = t['paths']
    if not isinstance(paths, list) or not paths:
        return probs + ['no paths']
    for i, p in enumerate(paths):
        if p.get('class') not in ('stroke', 'fill'):
            probs.append(f'path {i}: class must be stroke or fill')
            continue
        if p['class'] == 'fill' and p.get('rule') not in ('nonzero', 'evenodd'):
            probs.append(f'path {i}: fill rule must be nonzero or evenodd')
        if not p.get('subpaths'):
            probs.append(f'path {i}: no subpaths')
        for s in p.get('subpaths', []):
            # k >= 2 for fills too: a zero-area fill contour (collinear after cleaning) paints no area and is kept as
            # a degenerate contour so that the template reproduces the source path structure exactly
            if not _finite_points(s.get('points', []), 2):
                probs.append(f'path {i}: subpath points must be a finite (k, 2) array with k >= 2')
    if probs:
        return probs
    if probs:
        return probs
    if signature_of(paths) != t['structure']:
        probs.append('recorded structure does not match the geometry')
    c = Compiled(t)
    S = [P for P, _ in c.strokes]
    if not S:
        return probs + ['no stroked linework']
    allp = np.vstack(S + [np.vstack(r.contours) for r in c.fills if r.contours])
    xs = np.vstack(S)[:, 0]
    if abs(xs.min() + 0.5) > 1e-6 or abs(xs.max() - 0.5) > 1e-6:
        probs.append('linework is not normalised to the ports (x = -0.5 .. 0.5)')
    if (np.abs(allp[:, 0]) > 0.5 + 1e-6).any() or (np.abs(allp[:, 1]) > 1.0).any():
        probs.append('geometry extends beyond the port lines or the symbol height')
    ports = np.array([[-0.5, 0.0], [0.5, 0.0]])
    if (c.stroke_distance(ports) > 1e-3).any():
        probs.append('linework does not pass through both ports (incomplete template)')
    for i, r in enumerate(c.fills):
        if r.unsupported:
            probs.append(f'fill {i}: {r.unsupported}')
    if any(r.unsupported for r in c.fills):
        return probs
    for i in range(len(c.fills)):
        for j in range(i + 1, len(c.fills)):
            a, b = c.fills[i], c.fills[j]
            if prov.get('fill_policy') != 'reference_paths' and a.area > 0 and b.area > 0 and a.inter(b) > 1e-6 * min(a.area, b.area):
                probs.append(f'fills {i} and {j} overlap (overlaid or duplicated body geometry)')
    # duplicated linework
    for i in range(len(S)):
        for j in range(i + 1, len(S)):
            si = G.resample(S[i], 0.004)
            if (G.polyline_dist(si, S[j]) <= 1e-4).mean() >= 0.5:
                probs.append(f'strokes {i} and {j} draw the same linework')
    # component-type completeness
    vt = t['component_type']
    closed_smooth = [P for P, cl in c.strokes if cl and G.corners(P, True) == 0]
    origin = np.zeros((1, 2))
    if vt in ('butterfly', 'globe') and not (c.fills and c.fill_area > 0):
        probs.append(f'{vt} template has no body fill')
    if vt == 'butterfly' and not (c.stroke_distance(origin) <= 0.02).all():
        probs.append('butterfly template has no stem through the body centre')
    if vt == 'ball' and not any(G.point_in_polygon(origin, P[:-1])[0] for P in closed_smooth):
        probs.append('ball template has no closed ring around the centre')
    if vt == 'gate' and (c.fills or closed_smooth):
        probs.append('gate template must not contain a body fill or ring')
    # foreign geometry: every primitive must be anchored, directly or through a chain of touching primitives, at a
    # port or at the symbol centre (valve primitives hang off the port lines or the body centre), and nothing may
    # extend above or below the linework that passes through the ports
    # each primitive as polylines (fills: every contour, degenerate ones included, closed) plus its region
    prims = [([(P, False)], None) for P in S] + \
        [([(np.vstack([Q, Q[:1]]), True) for Q in r.contours + r.degenerate], r) for r in c.fills]

    def dist(a, b):
        (la, ra), (lb, rb) = a, b
        if ra is not None and rb is not None and ra.inter(rb) > 0:
            return 0.0
        d = np.inf
        for P, _ in la:
            for Q, _ in lb:
                d = min(d, float(G.polyline_dist(G.resample(P, 0.004), Q).min()),
                        float(G.polyline_dist(G.resample(Q, 0.004), P).min()))
        for (lx, _), (_, ry) in ((a, b), (b, a)):
            if ry is not None and ry.signed:
                for P, _ in lx:
                    if ry.contains(P).any():
                        return 0.0
        return d

    def anchored(k):
        lines, _ = prims[k]
        for P, closed in lines:
            if closed:
                if G.polyline_dist(origin, P).min() <= 0.02 or (prims[k][1] is not None and prims[k][1].signed and
                                                                prims[k][1].contains(origin).any()):
                    return True
            elif G.polyline_dist(ports, P).min() <= 1e-3 or G.polyline_dist(origin, P).min() <= 0.02:
                return True
        return False
    n = len(prims)
    seen = {i for i in range(len(prims)) if anchored(i)}
    frontier = list(seen)
    while frontier:
        i = frontier.pop()
        for j in range(n):
            if j not in seen and dist(prims[i], prims[j]) <= 1e-3:
                seen.add(j)
                frontier.append(j)
    stray = [i for i in range(n) if i not in seen]
    if stray:
        probs.append(f'{len(stray)} primitive(s) not anchored at a port or the symbol centre (stray or foreign '
                     'geometry)')
    port_lines = [P for P in S if G.polyline_dist(ports, P).min() <= 1e-3]
    if port_lines:
        hmax = max(np.abs(P[:, 1]).max() for P in port_lines)
        if (np.abs(allp[:, 1]) > hmax + 1e-6).any():
            probs.append('geometry extends above or below the linework through the ports')
    return probs


_VALID = {}   # (content hash, status) -> validation problems; the hash covers every validated field but the status


def is_approved(t):
    """An approval counts only if the status is approved, the content still hashes to the approved value and the
    template validates."""
    a = t.get('approval', {})
    if a.get('status') != 'approved' or not a.get('approved_by'):
        return False
    h = content_hash(t)
    if a.get('content_sha256') != h:
        return False
    key = (h, a.get('status'))
    if key not in _VALID:
        _VALID[key] = validate(t)
    return not _VALID[key]


# ------------------------------------------------------------------------------------------------ store

class TemplateStore:
    """Directory of template JSON files, one per (template_id, version)."""

    def __init__(self, root=None):
        self.root = Path(root) if root else default_store_root()

    def _file(self, tid, version):
        return self.root / f'{tid}.v{int(version)}.json'

    def all(self):
        if not self.root.exists():
            return []
        out = []
        for f in sorted(self.root.glob('*.v*.json')):
            try:
                out.append(json.loads(f.read_text()))
            except (OSError, ValueError):
                continue
        return out

    def get(self, tid, version=None):
        vs = [t for t in self.all() if t.get('template_id') == tid and (version is None or t.get('version') == version)]
        if not vs:
            raise TemplateError(f'no template {tid!r}' + (f' version {version}' if version else ''))
        return max(vs, key=lambda t: t['version'])

    def save(self, t):
        """Store a NEW template version (pending). Never overwrites an existing version."""
        probs = [p for p in validate(t) if not p.startswith('approval')]
        if t.get('approval', {}).get('status') != 'pending':
            raise TemplateError('only pending templates can be saved; approval is a separate, explicit step')
        f = self._file(t['template_id'], t['version'])
        if f.exists():
            raise TemplateError(f'{f.name} exists: templates are immutable, create a new version')
        self.root.mkdir(parents=True, exist_ok=True)
        t = copy.deepcopy(t)
        t['validation'] = {'problems': probs, 'at': now()}
        f.write_text(json.dumps(t, indent=1))
        return t

    def _rewrite_status(self, tid, version, action, by, note, status):
        f = self._file(tid, version)
        if not f.exists():
            raise TemplateError(f'no template {tid!r} version {version}')
        t = json.loads(f.read_text())
        t['approval']['history'].append({'action': action, 'by': by, 'at': now(), 'note': note,
                                         'content_sha256': content_hash(t)})
        t['approval']['status'] = status
        f.write_text(json.dumps(t, indent=1))
        return t

    def approve(self, tid, version, approver, note=''):
        """Explicit human approval. Re-validates; binds the approval to the current content hash."""
        who = (approver or '').strip()
        if who.lower() in RESERVED_APPROVERS:
            raise TemplateError('approval requires a named human approver')
        f = self._file(tid, version)
        if not f.exists():
            raise TemplateError(f'no template {tid!r} version {version}')
        t = json.loads(f.read_text())
        if t['approval']['status'] != 'pending':
            raise TemplateError(f"template is {t['approval']['status']}, not pending")
        probs = validate(t)
        if probs:
            raise TemplateError('template does not validate: ' + '; '.join(probs))
        t['approval'].update({'status': 'approved', 'approved_by': who, 'approved_at': now(),
                              'content_sha256': content_hash(t), 'note': note})
        t['approval']['history'].append({'action': 'approved', 'by': who, 'at': t['approval']['approved_at'],
                                         'note': note, 'content_sha256': t['approval']['content_sha256']})
        f.write_text(json.dumps(t, indent=1))
        return t

    def reject(self, tid, version, by, note=''):
        return self._rewrite_status(tid, version, 'rejected', by, note, 'rejected')

    def revoke(self, tid, version, by, note=''):
        return self._rewrite_status(tid, version, 'revoked', by, note, 'revoked')

    def approved_for(self, component_type):
        """Latest valid approved version of each template of this type."""
        best = {}
        for t in self.all():
            if t.get('component_type') == component_type and is_approved(t):
                if t['template_id'] not in best or t['version'] > best[t['template_id']]['version']:
                    best[t['template_id']] = t
        return [best[k] for k in sorted(best)]


# ------------------------------------------------------------------------------------------------ creation

def iso_transform(frame):
    from .ownership import _local
    return lambda P: _local(frame, P) / frame.width


def template_from_paths(template_id, component_type, variant, objs, frame, provenance, mirror_allowed=True):
    """Pending template from explicitly selected source paths (stream order)."""
    if not objs:
        raise TemplateError('no source paths')
    tr = iso_transform(frame)
    paths = [path_geometry(o, tr) for o in sorted(objs, key=lambda o: (o.stream, o.start))]
    prov = {**provenance, 'paths': [[o.stream, o.start, o.end] for o in sorted(objs, key=lambda o: (o.stream, o.start))],
            'frame': {'center': [float(v) for v in frame.center], 'angle_deg': float(frame.angle),
                      'port_spacing': float(frame.width), 'end_length': float(frame.height)}}
    return new_template(template_id, component_type, variant, paths, prov, mirror_allowed)


def templates_from_legend(lib, created_by=None):
    """Pending templates from the legend regions of the symbol library (one per supported type)."""
    import fitz
    from . import contentstream as cs
    path = lib.legend_path
    digest = sha256_file(path)
    ex = tuple(lib.config['legend']['exclude_layers'])
    with fitz.open(path) as doc:
        objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
    out = []
    for spec in lib.config['symbols']:
        vt = spec['type']
        if vt not in KNOWN_TYPES or not spec.get('legend_region'):
            continue
        x0, y0, x1, y1 = spec['legend_region']
        sel = [o for o in objs if not o.clip and o.subpaths and layers.get(o.oc) not in ex and o.bbox() is not None
               and x0 <= o.bbox()[0] and y0 <= o.bbox()[1] and o.bbox()[2] <= x1 and o.bbox()[3] <= y1]
        prov = {'kind': 'legend', 'document': Path(path).name, 'document_sha256': digest,
                'legend_region': list(spec['legend_region']), 'created_by': created_by}
        out.append(template_from_paths(f'{vt}-legend', vt, 'legend', sel, lib.by_type[vt].frame, prov))
    return out


# ------------------------------------------------------------------------------------------------ calibration

def calibrate(t, measurements, confirmed_by):
    """New pending version of `t` with a template-specific tolerance derived from engineer-confirmed genuine
    instances. `measurements`: list of {'instance': {...provenance...}, 'max_deviation': float (fraction of W)}
    produced by ownership_engine.measure_instance. Refuses if variation exceeds the x2 maximum (enrol a separate
    variant instead) or if fewer than two instances are given."""
    if len(measurements) < 2:
        raise TemplateError('calibration needs at least two engineer-confirmed genuine instances')
    if not (confirmed_by or '').strip() or confirmed_by.strip().lower() in RESERVED_APPROVERS:
        raise TemplateError('calibration instances must be confirmed by a named engineer')
    m = max(float(x['max_deviation']) for x in measurements)
    cap = DEFAULT_TOLERANCE['eps_line'] * MAX_TOLERANCE_FACTOR
    if m > cap:
        raise TemplateError(f'genuine variation {m:.4f} W exceeds the maximum supported tolerance {cap:.4f} W; '
                            'enrol a separate variant')
    e = float(np.clip(np.ceil(m * 1.25 * 1e4) / 1e4, DEFAULT_TOLERANCE['eps_line'], cap))
    k = e / DEFAULT_TOLERANCE['eps_line']
    n = copy.deepcopy(t)
    n['version'] = t['version'] + 1
    n['tolerance'] = {'eps_line': e, 'eps_touch': round(DEFAULT_TOLERANCE['eps_touch'] * k, 6),
                      'delta_area': round(DEFAULT_TOLERANCE['delta_area'] * k, 6), 'basis': 'calibrated',
                      'calibration': {'instances': [x['instance'] for x in measurements],
                                      'deviations': [float(x['max_deviation']) for x in measurements],
                                      'measured_max_deviation': m, 'margin': 1.25, 'confirmed_by': confirmed_by,
                                      'at': now(), 'method': 'ownership_engine.measure_instance'}}
    n['approval'] = {'status': 'pending', 'history': [{'action': 'calibrated from v%d' % t['version'],
                                                       'by': confirmed_by, 'at': now()}]}
    n.pop('validation', None)
    return n
