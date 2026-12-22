"""Generalized, legend-driven target geometry with one uniform scale (Phase 3).

The two connection ports of the source valve are fixed anchors. The target template (the qualified legend
symbol, or a qualified block of the target type in the same drawing) is placed by translation, rotation and ONE
uniform scale factor that takes the template's own end-stroke midpoints exactly onto the source's end-stroke
midpoints. Width and height are never fitted independently, so the template's proportions are preserved by
construction; there is no reflection, so the template's handedness is kept.

Whether a placement is acceptable is decided by an explicit, configurable policy (scale_policy.json):

* size class: source and template must belong to the same configured class (end length / port spacing), so a
  compact valve is never enlarged to standard size, nor a standard one reduced;
* scale: the port-spacing difference must be within the class's approved tolerance (none is approved for
  compact valves);
* connection: each port must have exactly one pipeline segment ending on the source end stroke; the pipeline is
  never extended, shortened or moved, so the target's end strokes must land on those pipe ends;
* collision: the placed target must not touch any path, word or SHX annotation box that the original symbol
  did not already touch at the same place.

Every function here is pure geometry on parsed paths; nothing writes a document. Any failed condition raises
ReplacementError with the named condition. The policy values are provisional engineering assumptions taken from
the Phase 2 measurements, not customer standards.
"""
from __future__ import annotations

import copy
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Polygon, box as _box
from shapely.ops import unary_union

from .errors import ReplacementError

POLICY_PATH = Path(__file__).with_name('scale_policy.json')
PERP_COS = 1e-3          # an end stroke is perpendicular to the axis within 0.06 degrees
AXIAL_COS = 0.9999       # a pipe segment runs along the axis within 0.8 degrees
_KEYS = ('policy_id', 'status', 'size_classes', 'require_same_size_class', 'end_stroke_equal_length_tol_pt',
         'source_frame_consistency_tol_pt', 'require_pipe_at_both_ports', 'pipe_search_radius_pt',
         'pipe_endpoint_axial_tol_pt', 'port_alignment_tol_pt', 'collision', 'verification')


# --------------------------------------------------------------------------- policy

def validate_policy(policy):
    missing = [k for k in _KEYS if k not in policy]
    if missing:
        raise ReplacementError(f'Scale policy incomplete: missing {missing}')
    bands = []
    for name, c in policy['size_classes'].items():
        lo, hi = c['end_length_over_port_spacing']
        if not 0 < lo < hi:
            raise ReplacementError(f'Scale policy: invalid band for size class {name!r}')
        d = c.get('max_port_spacing_delta_pt')
        if d is not None and not d >= 0:
            raise ReplacementError(f'Scale policy: invalid port-spacing tolerance for size class {name!r}')
        bands.append((lo, hi, name))
    bands.sort()
    for (lo1, hi1, a), (lo2, hi2, b) in zip(bands, bands[1:]):
        if lo2 <= hi1:
            raise ReplacementError(f'Scale policy: size classes {a!r} and {b!r} overlap')
    return policy


@lru_cache(maxsize=4)
def _load(path, mtime):
    return validate_policy(json.loads(Path(path).read_text()))


def load_policy(path=None):
    """The configured policy (a deep copy, so callers cannot change the cached one)."""
    p = Path(path or POLICY_PATH)
    return copy.deepcopy(_load(str(p), p.stat().st_mtime_ns))


def size_class(height, spacing, policy):
    r = height / spacing
    for name, c in policy['size_classes'].items():
        lo, hi = c['end_length_over_port_spacing']
        if lo <= r <= hi:
            return name
    return None


# --------------------------------------------------------------------------- geometry of parsed paths

def _items(p):
    return p['items'] if isinstance(p, dict) else p.items


def _stroked(p):
    return p['stroked'] if isinstance(p, dict) else p.stroked


def _filled(p):
    return p['filled'] if isinstance(p, dict) else p.filled


def straight_segments(items):
    """Straight segments of a path in page coordinates (m/l/h; curves only move the current point)."""
    out, cur, start = [], None, None
    for op, pts in items:
        if op == 'm':
            cur = start = np.asarray(pts[0], float)
        elif op == 'l':
            p = np.asarray(pts[0], float)
            if cur is not None:
                out.append((cur, p))
            cur = p
        elif op in ('c', 'v', 'y'):
            cur = np.asarray(pts[-1], float)
        elif op == 'h':
            if cur is not None and start is not None and np.linalg.norm(cur - start) > 1e-9:
                out.append((cur, start))
            cur = start
    return out


def flatten(items, n=16):
    """Subpaths as point arrays (cubic curves sampled), page coordinates."""
    subs, cur = [], None
    for op, pts in items:
        if op == 'm':
            cur = [np.asarray(pts[0], float)]
            subs.append(cur)
        elif op == 'l' and cur is not None:
            cur.append(np.asarray(pts[0], float))
        elif op == 'c' and cur is not None:
            p0 = cur[-1]
            p1, p2, p3 = (np.asarray(q, float) for q in pts)
            for t in np.linspace(0, 1, n + 1)[1:]:
                cur.append((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3)
        elif op == 'h' and cur is not None:
            cur.append(cur[0])
    return [np.array(s) for s in subs if len(s)]


def unit(angle_deg):
    a = math.radians(angle_deg)
    return np.array([math.cos(a), math.sin(a)])


def normal(u):
    return np.array([-u[1], u[0]])


def end_strokes(paths, center, u, spacing, what='source', equal_tol=None):
    """The symbol's own end-stroke pair, measured from its stroked paths.

    An end stroke is a straight segment perpendicular to the axis, at least a quarter of the port spacing long,
    that crosses the axis line near one port (within 10 % of the nominal port spacing). On each side the outermost
    such line is taken; every perpendicular piece on that line (of any length) is merged, and a gap between pieces
    is refused as ambiguous. The port is the stroke's midpoint.
    Returns ports (minus side first along u), lengths, spacing and height (mean length)."""
    u = np.asarray(u, float) / np.linalg.norm(u)
    n = normal(u)
    c = np.asarray(center, float)
    found = {-1: [], 1: []}
    for p in paths:
        if not _stroked(p):
            continue
        for a, b in straight_segments(_items(p)):
            v = b - a
            L = float(np.linalg.norm(v))
            if L < 1e-6 or abs(v @ u) / L > PERP_COS:
                continue
            t = float(((a + b) / 2 - c) @ u)
            if abs(abs(t) - spacing / 2) > 0.1 * spacing:
                continue
            na, nb = float((a - c) @ n), float((b - c) @ n)
            crosses = min(na, nb) <= 1e-6 and max(na, nb) >= -1e-6 and L >= 0.25 * spacing
            found[1 if t > 0 else -1].append((t, min(na, nb), max(na, nb), crosses))
    ports, lengths = [], []
    for side in (-1, 1):
        cand = found[side]
        crossing = [abs(t) for t, _, _, x in cand if x]
        if not crossing:
            if cand:
                raise ReplacementError(f'{what}: the end stroke on the {"minus" if side < 0 else "plus"} side is '
                                       'interrupted at the axis; connection port is ambiguous')
            raise ReplacementError(f'{what}: no end stroke found on the {"minus" if side < 0 else "plus"} side '
                                   'of the axis; connection port cannot be established')
        outer = max(crossing)   # the outermost perpendicular line through the axis; all its pieces are merged
        line = sorted((lo, hi, t) for t, lo, hi, _ in cand if abs(abs(t) - outer) <= 1e-3)
        lo, hi = line[0][0], line[0][1]
        for a, b, _ in line[1:]:
            if a > hi + 1e-3:
                raise ReplacementError(f'{what}: the end stroke is interrupted; connection port is ambiguous')
            hi = max(hi, b)
        t = float(np.mean([x[2] for x in line]))
        ports.append(c + t * u + (lo + hi) / 2 * n)
        lengths.append(hi - lo)
    if equal_tol is not None and abs(lengths[0] - lengths[1]) > equal_tol:
        raise ReplacementError(f'{what}: end strokes have different lengths ({lengths[0]:.3f} and '
                               f'{lengths[1]:.3f} pt); symbol size is not established')
    return {'ports': ports, 'lengths': lengths, 'spacing': float(np.linalg.norm(ports[1] - ports[0])),
            'height': float(np.mean(lengths)), 'axis': u}


def similarity(src_ports, dst_ports):
    """Row-vector 3x3 transform: one uniform scale, a rotation and a translation taking src ports onto dst ports.
    No reflection. Returns (T, scale, rotation_deg)."""
    a0, a1 = (np.asarray(p, float) for p in src_ports)
    b0, b1 = (np.asarray(p, float) for p in dst_ports)
    va, vb = a1 - a0, b1 - b0
    s = float(np.linalg.norm(vb) / np.linalg.norm(va))
    th = math.atan2(vb[1], vb[0]) - math.atan2(va[1], va[0])
    R = s * np.array([[math.cos(th), math.sin(th)], [-math.sin(th), math.cos(th)]])
    T = np.eye(3)
    T[:2, :2] = R
    T[2, :2] = b0 - a0 @ R
    return T, s, math.degrees(th)


def apply(T, p):
    return (np.array([p[0], p[1], 1.0]) @ T)[:2]


def transform_paths(paths, T, line_scale_from):
    """Template paths placed by T, in the dict form vector_replace.emit() takes. Stroke widths of stroked paths
    come from the source symbol at emission; filled paths keep the template's own (unscaled) fill state."""
    out = []
    for o in paths:
        items = [(op, [apply(T, q) for q in pts]) for op, pts in o.items]
        out.append({'paint': o.paint, 'items': items, 'line_width_pt': o.state['w'] * line_scale_from(o),
                    'J': o.state['J'], 'j': o.state['j'], 'stroked': o.stroked, 'filled': o.filled})
    return out


# --------------------------------------------------------------------------- policy evaluation

def evaluate_scale(src, tpl, policy):
    """Policy decision for placing template measurement tpl at source measurement src (both from end_strokes)."""
    s = src['spacing'] / tpl['spacing']
    out = {'scale': s, 'source_class': size_class(src['height'], src['spacing'], policy),
           'template_class': size_class(tpl['height'], tpl['spacing'], policy),
           'port_spacing_delta_pt': abs(src['spacing'] - tpl['spacing']),
           'source_port_spacing_pt': src['spacing'], 'source_end_length_pt': src['height'],
           'template_port_spacing_pt': tpl['spacing'], 'template_end_length_pt': tpl['height'],
           'target_end_length_pt': tpl['height'] * s,
           'end_length_change_per_side_pt': (tpl['height'] * s - src['height']) / 2,
           'template_proportion': tpl['height'] / tpl['spacing'],
           'policy_id': policy['policy_id']}
    if out['source_class'] is None:
        return dict(out, accepted=False, reason=f'source proportions (end length / port spacing '
                    f'{src["height"] / src["spacing"]:.3f}) are outside every configured size class')
    if out['template_class'] is None:
        return dict(out, accepted=False, reason='template proportions are outside every configured size class')
    if policy['require_same_size_class'] and out['source_class'] != out['template_class']:
        return dict(out, accepted=False, reason=f'size class differs (source {out["source_class"]}, template '
                    f'{out["template_class"]}); valves are not enlarged or reduced across size classes')
    lim = policy['size_classes'][out['source_class']].get('max_port_spacing_delta_pt')
    if lim is None:
        return dict(out, accepted=False, reason=f'no approved scale tolerance for size class '
                    f'{out["source_class"]!r}')
    if out['port_spacing_delta_pt'] > lim + 1e-6:
        return dict(out, accepted=False, reason=f'port spacing differs by {out["port_spacing_delta_pt"]:.3f} pt '
                    f'(policy allows {lim} pt for {out["source_class"]} valves)')
    return dict(out, accepted=True, reason='within policy')


# --------------------------------------------------------------------------- pipeline connections

def pipe_connections(objs, exclude_ids, src, layers, policy):
    """The non-owned stroked segments that end at each source port and run outward along the axis.

    Returns per port a list of contacts (layer, endpoint, axial and perpendicular offsets from the port)."""
    u = src['axis']
    n = normal(u)
    r = policy['pipe_search_radius_pt']
    out = [[], []]
    ports = [np.asarray(p, float) for p in src['ports']]
    for o in objs:
        if id(o) in exclude_ids or o.clip or not o.stroked:
            continue
        # Exact pre-test (performance): every straight-segment endpoint is a vertex of the path's subpaths, so a
        # path whose bounding box is farther than r from both ports cannot contribute. Margin covers rounding.
        bb = o.bbox()
        if bb is None or all(_box_distance(bb, p) > r + BBOX_PRETEST_MARGIN_PT for p in ports):
            continue
        for a, b in straight_segments(o.items):
            for k, (port, outward) in enumerate(zip(src['ports'], (-1, 1))):
                for e, f in ((a, b), (b, a)):
                    if np.linalg.norm(e - port) > r:
                        continue
                    v = f - e
                    L = float(np.linalg.norm(v))
                    if L < 1e-9 or abs(v @ u) / L < AXIAL_COS or (v @ u) * outward <= 0:
                        continue
                    out[k].append({'object': o, 'layer': layers.get(o.oc) if o.oc else None,
                                   'endpoint': e, 'far': f, 'axial_offset_pt': float((e - port) @ u),
                                   'perpendicular_offset_pt': float((e - port) @ n)})
    return out


def _distinct(contacts):
    """Contacts that are different pipe ends. The same path reaching the same endpoint twice (a two-point subpath
    closed back on itself, i.e. one stroke) is one connection; different paths, or different endpoints, are not."""
    seen = {}
    for c in contacts:
        seen.setdefault((id(c['object']), *np.round(c['endpoint'], 6)), c)
    return list(seen.values())


def check_connections(conns, src, policy, what='source'):
    """Each port: exactly one pipeline segment, ending on the end-stroke line within the stroke."""
    for k, cs_ in enumerate(conns):
        if not cs_:
            if policy['require_pipe_at_both_ports']:
                raise ReplacementError(f'{what}: no pipeline segment ends at port {k + 1}; both ports must be '
                                       'connected for the target to be aligned without changing the pipeline')
            continue
        distinct = _distinct(cs_)
        if len(distinct) > 1:
            raise ReplacementError(f'{what}: {len(distinct)} pipeline segments end at port {k + 1}; connection '
                                   'is ambiguous')
        c = distinct[0]
        if abs(c['axial_offset_pt']) > policy['pipe_endpoint_axial_tol_pt']:
            raise ReplacementError(f'{what}: pipe at port {k + 1} ends {c["axial_offset_pt"]:.3f} pt from the end '
                                   'stroke; the port is not where the pipeline ends')
        if abs(c['perpendicular_offset_pt']) > src['lengths'][k] / 2:
            raise ReplacementError(f'{what}: pipe at port {k + 1} meets the end-stroke line outside the stroke')


def _point_segment(p, a, b):
    v = b - a
    t = min(1.0, max(0.0, float((p - a) @ v / (v @ v))))
    return float(np.linalg.norm(p - (a + t * v)))


def port_alignment(target_paths, src, conns, policy, what='target'):
    """Measured on the placed target: its end-stroke midpoints against the source ports, and each pipe end
    against the target end stroke."""
    tgt = end_strokes(target_paths, (src['ports'][0] + src['ports'][1]) / 2, src['axis'], src['spacing'], what)
    errs = [float(np.linalg.norm(t - s)) for t, s in zip(tgt['ports'], src['ports'])]
    n = normal(src['axis'])
    pipe = []
    for k, cs_ in enumerate(conns):
        for c in _distinct(cs_):
            half = tgt['lengths'][k] / 2
            a, b = tgt['ports'][k] - half * n, tgt['ports'][k] + half * n
            pipe.append({'port': k + 1, 'layer': c['layer'], 'distance_to_target_end_stroke_pt':
                         _point_segment(c['endpoint'], a, b),
                         'within_stroke': bool(abs(float((c['endpoint'] - tgt['ports'][k]) @ n)) <= half + 1e-9)})
    return {'target': tgt, 'port_error_pt': errs, 'max_port_error_pt': max(errs), 'pipe_ends': pipe}


def check_alignment(al, policy):
    if al['max_port_error_pt'] > policy['port_alignment_tol_pt']:
        raise ReplacementError(f'target ports miss the source ports by {al["max_port_error_pt"]:.4f} pt '
                               f'(policy {policy["port_alignment_tol_pt"]} pt)')
    for p in al['pipe_ends']:
        if p['distance_to_target_end_stroke_pt'] > policy['pipe_endpoint_axial_tol_pt'] or not p['within_stroke']:
            raise ReplacementError(f'pipe at port {p["port"]} does not end on the target end stroke '
                                   f'({p["distance_to_target_end_stroke_pt"]:.4f} pt)')


# --------------------------------------------------------------------------- collision

BBOX_PRETEST_MARGIN_PT = 1e-6   # pre-tests keep a superset; the exact tests are unchanged


def _box_distance(bb, p):
    dx = max(bb[0] - p[0], 0.0, p[0] - bb[2])
    dy = max(bb[1] - p[1], 0.0, p[1] - bb[3])
    return math.hypot(dx, dy)


def _bounds_disjoint(bb, rb, margin):
    return bb[0] - margin > rb[2] or bb[2] + margin < rb[0] or bb[1] - margin > rb[3] or bb[3] + margin < rb[1]


def path_ink(p, half_width, min_half):
    half = max(half_width, min_half)
    geoms = []
    subs = flatten(_items(p))
    if _stroked(p):
        for s in subs:
            if len(s) >= 2:
                geoms.append(LineString(s).buffer(half))
            elif len(s) == 1:
                geoms.append(LineString([s[0], s[0] + 1e-6]).buffer(half))
    if _filled(p):
        for s in subs:
            if len(s) >= 3:
                geoms.append(Polygon(s).buffer(0))
    return unary_union(geoms) if geoms else None


def _obj_half_width(o):
    return o.state.get('w', 0) * math.sqrt(abs(np.linalg.det(o.ctm[:2, :2]))) / 2


def collisions(target_paths, target_half_width, source_objs, foreign_objs, boxes, layers, policy):
    """Contacts of the placed target with everything that is not the removed source symbol.

    A contact is allowed only where the original symbol already touched the same object (within the allowance,
    e.g. the pipe ends at the ports). Anything else is a new contact. Returns new contacts, allowed contacts and
    the clearance (smallest distance to an object the target does not touch)."""
    col = policy['collision']
    mh, allow, eps = col['min_half_width_pt'], col['preexisting_contact_allowance_pt'], col['new_contact_area_eps_pt2']
    tink = unary_union([g for g in (path_ink(p, target_half_width if _stroked(p) and not _filled(p) else 0, mh)
                                    for p in target_paths) if g is not None])
    sink = unary_union([g for g in (path_ink(o, _obj_half_width(o), mh) for o in source_objs) if g is not None])
    region = _box(*tink.bounds).buffer(col['search_margin_pt'])
    rb = region.bounds
    items = []
    for o in foreign_objs:
        if o.clip or o.paint == 'n' or not o.subpaths:
            continue
        bb = o.bbox()
        # exact pre-test (performance): geometries whose bounds are disjoint cannot intersect; the exact test
        # below still decides every remaining object
        if bb is None or _bounds_disjoint(bb, rb, 1e-6 + BBOX_PRETEST_MARGIN_PT) or \
                not region.intersects(_box(*bb).buffer(1e-6)):
            continue
        g = path_ink(o, _obj_half_width(o), mh)
        if g is not None:
            items.append(('path', layers.get(o.oc) if o.oc else None, [round(float(v), 2) for v in bb], g))
    for kind, bb in boxes:
        if _bounds_disjoint(bb, rb, BBOX_PRETEST_MARGIN_PT):
            continue
        g = _box(*bb)
        if region.intersects(g):
            items.append((kind, None, [round(float(v), 2) for v in bb], g))
    report_only = set(col.get('report_only_box_kinds', ()))
    new, kept, near, clear = [], [], [], math.inf
    for kind, layer, bb, g in items:
        hit = tink.intersection(g)
        if hit.is_empty or hit.area <= eps:
            if kind not in report_only:
                clear = min(clear, float(tink.distance(g)))
            continue
        before = sink.intersection(g)
        extra = hit.difference(before.buffer(allow)) if not before.is_empty else hit
        rec = {'kind': kind, 'layer': layer, 'bbox': bb, 'area_pt2': round(float(hit.area), 6)}
        if extra.is_empty or extra.area <= eps:
            kept.append(rec)
        elif kind in report_only:
            near.append(dict(rec, new_area_pt2=round(float(extra.area), 6)))
        else:
            new.append(dict(rec, new_area_pt2=round(float(extra.area), 6)))
    return {'new_contacts': new, 'allowed_contacts': kept, 'report_only_overlaps': near,
            'clearance_pt': None if clear == math.inf else round(clear, 4), 'objects_checked': len(items)}


def check_collisions(col):
    if col['new_contacts']:
        what = ', '.join(sorted({f"{c['kind']}:{c['layer']}" if c['layer'] else c['kind'] for c in col['new_contacts']}))
        raise ReplacementError(f'target geometry would touch {len(col["new_contacts"])} object(s) the original '
                               f'symbol did not touch ({what}); no safe placement')
