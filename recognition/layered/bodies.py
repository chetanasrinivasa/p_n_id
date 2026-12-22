"""Valve bodies on the fittings layer, relief and multi-port valves, and the actuators attached to them.

Bodies reuse the engine's own candidate generator and feature signatures (candidates.py, features.py). The difference is
the input: the SHAPE is measured on the search layers only, so an actuator stem drawn on another layer no longer hides
the body type; the other layers are then used as evidence (pipe connections, actuator). A body with an actuator is
reported as body type plus actuator type and is never presented as a manual valve.
"""
from __future__ import annotations

import numpy as np

from recognition import candidates, classify, features, pipeline
from recognition.primitives import Primitives, subset

from . import shapes as sh
from .sheet import near_segment, touches

RELIEF, ANGLE, THREE, FOUR, PV_RELIEF = ('pressure_safety_valve', 'angle_valve', 'three_way_valve', 'four_way_valve',
                                         'pressure_vacuum_relief_valve')


def _vec(v):
    return [round(float(x), 2) for x in v]


# --- inline bodies ---------------------------------------------------------------------------------------------

def outlined_arrowheads(prims, frame):
    """Small closed outlines near one end of the frame, as fill polygons (page coordinates). A legend arrowhead is a
    filled triangle; some project blocks draw only its outline. Faces are 0.5 % to 12 % of the frame area."""
    local = subset(prims, frame.search_box(.55))
    out = []
    for f in sh.faces(local.segments):
        share = f['area'] / (frame.width * frame.height)
        c = frame.to_canonical(np.array(f['polygon'].centroid.coords[0]))
        if .005 <= share <= .12 and .22 < abs(c[0]) <= .5 and abs(c[1]) <= .55:
            out.append(np.array(f['polygon'].exterior.coords))
    return out


def classify_body(shape, frame, lib, connect):
    """Engine signature decision with shape strokes and connection strokes kept apart. -> (decision, features, extra)"""
    def measure(p):
        local = subset(p, frame.search_box(1.25))
        segs, fills = classify.canonical_primitives(local, frame)
        mask = classify.rasterize(segs, fills)
        return features.measure(mask, frame, segs), mask, segs
    feats, mask, own = measure(shape)
    extra = {'arrowhead': None}
    if feats['line_through'] >= .5 and feats['bowtie'] <= .4 and feats['center_solid'] < .3:
        style = 'filled' if feats['end_solid'] >= .4 else None
        if style is None:
            heads = outlined_arrowheads(shape, frame)
            if heads:
                feats, mask, own = measure(Primitives(shape.segments, shape.seg_layer, shape.fills + heads,
                                                      shape.fill_layer + ['outline'] * len(heads)))
                style = 'outline' if feats['end_solid'] >= .4 else None
        xs = classify_solid_x(mask)
        if style and len(xs):
            side = float((xs > 0).mean())
            if side <= .1 or side >= .9:      # a check valve has its arrowhead at ONE end
                extra = {'arrowhead': style, 'arrow_end': 1 if side >= .9 else -1}
            else:
                feats = dict(feats, end_solid=0.0)
    near = subset(connect, frame.search_box(1.25))
    cs = np.concatenate([frame.to_canonical(near.segments[:, :2]), frame.to_canonical(near.segments[:, 2:])], axis=1) \
        if len(near.segments) else np.zeros((0, 4))
    flags = features.port_flags(np.vstack([own, cs]) if len(own) else cs)
    feats = dict(feats, stem=0.0, ports=int(sum(flags)), port_flags=flags, port_connected=float(any(flags)))
    dec = features.decide(dict(feats, port_connected=1.0), lib)     # connection is reported, not part of the shape
    return dec, feats, extra


def classify_solid_x(mask):
    ys, xs = np.nonzero(mask[1])
    return xs / classify.GX * 2 * classify.XR - classify.XR


def _pipe_primitives(sheet, roles):
    """Strokes of the connection layers; small fills (flow arrows) contribute their outline."""
    S = sheet.segments(roles, filled=True)
    return Primitives(S, np.array(['connect'] * len(S), dtype=object), [], [])


def inline_bodies(sheet, lib):
    prof = sheet.profile
    shape = sheet.primitives(prof.search('valve_body'))
    connect = _pipe_primitives(sheet, prof.connect('valve_body'))
    gen = {k: v for k, v in lib.config['candidate_generator'].items() if k != 'note'}
    items = []
    for fr in pipeline._unique_frames(candidates.generate(shape, **gen)):
        dec, feats, extra = classify_body(shape, fr, lib, connect)
        if dec['status'] != 'unknown':
            items.append({'frame': fr, 'decision': dec, 'features': feats, 'extra': extra})
    out = []
    for it in pipeline._suppress(items):
        fr, dec, f = it['frame'], it['decision'], it['features']
        certain = dec['status'] == 'classified' or dec['matches'] == [dec['best']] and dec['confidence'] > .5
        out.append({'family': f"{dec['best']}_valve", 'pass': 'valve_body', 'center': fr.center, 'box': fr.bbox(),
                    'axis': fr.u, 'width': fr.width, 'height': fr.height,
                    'status': ('ambiguous' if not certain else 'recognised' if f['ports'] else 'unconfirmed'),
                    'ports': [{'at': _vec(p), 'connected': bool(c)} for p, c in zip(fr.ports(), f['port_flags'])],
                    'evidence': {'signature': dec['matches'], 'confidence': dec['confidence'],
                                 'features': {k: v for k, v in f.items() if k not in ('stem', 'port_flags')},
                                 **({k: v for k, v in it['extra'].items() if v} if dec['best'] == 'check' else {}),
                                 'proportions': round(fr.ratio, 2)}})
    return out


# --- triangles meeting at a point ------------------------------------------------------------------------------

def multiport_bodies(sheet):
    prof, out = sheet.profile, []
    C = sheet.segments(prof.connect('multiport'), filled=True)
    for role in prof.search('multiport'):
        S = sheet.segments((role,))
        for g in sh.apex_groups(sh.triangles(sh.faces(S))):
            arms, apex = g['arms'], g['apex']
            D = np.array([a['dir'] for a in arms])
            cos = D @ D.T
            size = float(np.mean([a['height'] for a in arms]))
            sp = sh.spring(S, apex, size)
            right = np.abs(cos[np.triu_indices(len(arms), 1)])
            if len(arms) == 2 and right[0] < .1:
                family = RELIEF if sp is not None else ANGLE
            elif len(arms) == 3 and (np.sort(right) - [0, 0, 1] < .1).all() and (cos < -.95).any():
                family = PV_RELIEF if sp is not None else THREE
            elif len(arms) == 4 and (cos < -.95).sum() == 4:
                family = FOUR
            else:
                continue                      # two opposite triangles are an inline body: see inline_bodies
            P = np.vstack([apex] + [a['corners'] for a in arms])
            lo, hi = P.min(0), P.max(0)
            far = C[~(((C[:, :2] >= lo - .4) & (C[:, :2] <= hi + .4)).all(1) &
                      ((C[:, 2:] >= lo - .4) & (C[:, 2:] <= hi + .4)).all(1))] if len(C) else C
            conn = [touches(far, a['mid'], 1.2) for a in arms]
            out.append({'family': family, 'pass': 'multiport', 'center': apex, 'box': [*lo, *hi], 'axis': arms[0]['dir'],
                        'width': 2 * size, 'height': arms[0]['base'],
                        'status': 'recognised' if any(conn) else 'unconfirmed',
                        'ports': [{'at': _vec(a['mid']), 'connected': c} for a, c in zip(arms, conn)],
                        'evidence': {'triangles_at_one_point': len(arms), 'spring': sp is not None,
                                     'searched_role': role}})
    return out


def find(sheet, lib):
    """All valve bodies. A multi-port valve replaces the inline pair seen inside it."""
    multi = multiport_bodies(sheet)
    inline = [b for b in inline_bodies(sheet, lib)
              if not any(np.hypot(*(m['center'] - b['center'])) < .3 * m['width'] for m in multi)]
    return inline + multi


# --- actuators -------------------------------------------------------------------------------------------------

def _bars(L, half, tol=.5):
    """Strokes across the stem, joined per level: [(level, half width)], nearest first."""
    k = np.abs(L[:, 1] - L[:, 3]) < .3
    rows = {}
    for x0, y0, x1, y1 in L[k]:
        y = next((q for q in rows if abs(q - (y0 + y1) / 2) < tol), (y0 + y1) / 2)
        lo, hi = rows.get(y, (1e9, -1e9))
        rows[y] = (min(lo, x0, x1), max(hi, x0, x1))
    return sorted((y, (hi - lo) / 2) for y, (lo, hi) in rows.items()
                  if abs(hi + lo) < .2 * (hi - lo) and .3 * half <= (hi - lo) / 2 <= 1.6 * half)


def _covered(L, x, y0, y1, tol=.6):
    """Is there a stroke (in one or more pieces) along x from y0 to y1?"""
    at = y0 + tol
    for a, b in sorted((min(q[1], q[3]), max(q[1], q[3])) for q in L if abs(q[0] - x) < tol and abs(q[2] - x) < tol):
        if a <= at + tol:
            at = max(at, b)
    return at >= y1 - tol


def actuator(sheet, body, letters=None, reach=6.0):
    """What stands on the valve stem: the stem starts at the body centre, perpendicular to the pipe axis.

    -> None (no stem) or {'type', 'stem_length', 'detail'}; type 'unidentified' if a stem carries an unknown shape."""
    roles = sheet.profile.search('actuator')
    S, c, u = sheet.segments(roles), np.asarray(body['center'], float), body['axis']
    half, H = body['width'] / 2, body['height']
    R = reach * H
    S = S[(np.abs((S[:, :2] + S[:, 2:]) / 2 - c) < R + 10).all(1)]
    arcs = [a for a in sh.arcs(sheet.by_role(roles)) if np.hypot(*(a['c'] - c)) < R + 20]
    best = None
    for n in (np.array([-u[1], u[0]]), np.array([u[1], -u[0]])):
        loc = lambda P: np.stack([(P - c) @ u, (P - c) @ n], -1)
        L = np.hstack([loc(S[:, :2]), loc(S[:, 2:])])
        on = L[(np.abs(L[:, 0]) < .6) & (np.abs(L[:, 2]) < .6)]
        iv = sorted((min(a, b), max(a, b)) for a, b in on[:, [1, 3]])
        end = 0.0
        for a, b in iv:
            if a <= max(end, .36 * H if end == 0 else end) + .8 and b > end:
                end = b
        if end < .7 * H:
            continue                                      # no stem on this side
        for a, b in sorted((min(q[1], q[3]), max(q[1], q[3])) for q in L if max(abs(q[0]), abs(q[2])) < .3 * half):
            if a <= end + .8 and b > end:
                end = b                                   # an arrowhead drawn on the stem carries it further
        top = L[(L[:, [1, 3]].min(1) > .52 * H) & (np.abs(L[:, [0, 2]]).max(1) < 1.7 * half) & (L[:, [1, 3]].max(1) < R)]
        bars = _bars(top, half)
        bars = [b for b in bars if b[0] <= end + 4 * half]
        side = lambda w, y0, y1: all(_covered(top, x, y0, y1) for x in (-w, w))
        dome = None
        for a in arcs:
            p0, p1, m = loc(a['p0']), loc(a['p1']), loc(a['mid'])
            chord = np.hypot(*(p1 - p0))
            if 100 <= a['span'] <= 210 and abs(p0[1] - p1[1]) < .08 * chord and abs(p0[0] + p1[0]) < .15 * chord and \
                    .6 * half <= chord / 2 <= 1.6 * half and m[1] > p0[1] > .52 * H and p0[1] <= end + 1:
                dome = (float(p0[1]), float(chord))
        tip = [c + s * 1.2 * half * u + y * n for s in (-1, 1) for y in (.55 * H, max([end] + [b[0] for b in bars]) + half)]
        res = {'type': 'unidentified', 'stem_length': round(float(end), 1), 'detail': None,
               'box': [*np.min(tip, axis=0), *np.max(tip, axis=0)]}
        box = next(((y0, y1, w0) for i, (y0, w0) in enumerate(bars) for y1, w1 in reversed(bars[i + 1:])
                    if abs(w0 - w1) < .6 and 1.2 * w0 < y1 - y0 < 4 * w0 and y0 <= end + .8 and side(w0, y0, y1)), None)
        if dome and (box is None or dome[0] <= box[0]):
            extra = [b for b in bars if b[0] < dome[0] - 1]
            res.update(type='pneumatic_diaphragm', detail='two bars on the stem' if len(extra) == 2 else None)
        elif box:
            y0, y1, w = box
            mid = [b for b in bars if y0 + 1 < b[0] < y1 - 1 and abs(b[1] - w) < .6]
            q = [c + s * w * u + y * n for s in (-1, 1) for y in (y0, y1)]
            inner = top[(np.abs(top[:, [0, 2]]).max(1) < w - .5) & (top[:, [1, 3]].min(1) > y0 + .5) &
                        (top[:, [1, 3]].max(1) < y1 - .5)]
            if mid:
                res.update(type='pneumatic_cylinder')
            else:
                P = np.array(q)
                name = letters(P.min(0), P.max(0)) if letters else None
                res.update(type={'S': 'solenoid', 'M': 'electric_motor'}.get(name, 'unidentified'),
                           detail=f'box with letter {name}' if name else 'box' + (' with strokes' if len(inner) else ''))
        elif len(bars) and abs(bars[-1][0] - end) < .8:
            res.update(type='manual', detail='hand lever')
        elif end < 1.2 * H:
            continue                                      # a short tick, not a stem
        if best is None or (best['type'] == 'unidentified') > (res['type'] == 'unidentified'):
            best = res
    return best


def sensing_line(sheet, body):
    """A line from the body centre around to the top of its diaphragm: a self-acting pressure regulator."""
    c, act = np.asarray(body['center'], float), body.get('actuator')
    if not act or act['type'] != 'pneumatic_diaphragm':
        return False
    w = body['width']
    for p in sheet.by_role(sheet.profile.search('actuator')):
        for s in p.polys if not p.filled else ():
            for q in (s, s[::-1]):
                if 3 <= len(s) <= 6 and np.hypot(*(q[0] - c)) < .1 * w and abs((q[-1] - c) @ body['axis']) < .1 * w and \
                        act['stem_length'] < np.hypot(*(q[-1] - c)) < 3 * act['stem_length'] and \
                        np.abs((q - c) @ body['axis']).max() > .6 * w:
                    return True
    return False


def linked_solenoids(sheet, body, solenoids, tol=1.5):
    """Solenoid boxes joined to a multi-port valve by one straight line (such valves have no stem)."""
    S = np.vstack([sheet.segments((r,)) for r in ('fittings', 'instruments', 'impulse', 'signals', 'annotation')])

    def at(P, box):
        lo, hi = np.array(box[:2]) - tol, np.array(box[2:]) + tol
        return ((P >= lo) & (P <= hi)).all(1)
    a, b = S[:, :2], S[:, 2:]
    return [q for q in solenoids if (at(a, body['box']) & at(b, q['box']) | at(b, body['box']) & at(a, q['box'])).any()]


def leader_ends(sheet, body, reach=.62):
    """Far ends of instrument-layer lines that start at the body (tag leaders)."""
    S, c = sheet.segments(('instruments',)), np.asarray(body['center'], float)
    lo, hi = np.array(body['box'][:2]) - 1, np.array(body['box'][2:]) + 1
    out = []
    for a, b in ((S[:, :2], S[:, 2:]), (S[:, 2:], S[:, :2])):
        k = ((a >= lo) & (a <= hi)).all(1) & (np.hypot(*(a - c).T) <= reach * body['width']) & \
            (np.hypot(*(b - a).T) > .8 * body['width'])
        out += [(b[i], a[i]) for i in np.where(k)[0]]
    return out


__all__ = ['find', 'inline_bodies', 'multiport_bodies', 'actuator', 'leader_ends', 'near_segment']
