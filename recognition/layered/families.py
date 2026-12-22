"""Piping, instrument and equipment symbols of the legend, one layer role at a time.

Rules describe topology and proportions (what is parallel, equal, open, touched by a pipe), never a position or a size on
a particular drawing. Families whose drawn form is distinctive enough are matched with the legend glyph itself."""
from __future__ import annotations

import numpy as np

from . import shapes as sh
from .sheet import touches


def _item(family, kind, c, box, status='recognised', **evidence):
    return {'family': family, 'pass': kind, 'center': np.asarray(c, float), 'box': [float(x) for x in box],
            'status': status, 'ports': [], 'evidence': evidence}


def _bounds(P):
    P = np.asarray(P, float)
    return [*P.min(0), *P.max(0)]


def _outside(S, box, pad=.4):
    """Segments that are not completely inside the box: what comes from elsewhere."""
    if not len(S):
        return S
    lo, hi = np.array(box[:2]) - pad, np.array(box[2:]) + pad
    inn = ((S[:, :2] >= lo) & (S[:, :2] <= hi) & (S[:, 2:] >= lo) & (S[:, 2:] <= hi)).all(1)
    return S[~inn]


def _on_axis(S, p, n, depth, lateral=.7):
    """Does a stroke that comes from the +n side stop on the axis through p, not further than depth from p?"""
    t = np.array([-n[1], n[0]])
    for a, b in ((S[:, :2], S[:, 2:]), (S[:, 2:], S[:, :2])):
        s, k, far = (a - p) @ n, np.abs((a - p) @ t), (b - p) @ n
        if ((k <= lateral) & (s >= -1) & (s <= depth) & (far > s + 1)).any():
            return True
    return False


def _arrivals(S, p, tol=1.3):
    """Directions (unit vectors, away from p) of the strokes that END at p."""
    out = []
    for a, b in ((S[:, :2], S[:, 2:]), (S[:, 2:], S[:, :2])):
        for i in np.where(np.hypot(*(a - p).T) <= tol)[0]:
            v = b[i] - a[i]
            if np.hypot(*v) > 1.5:
                out.append(sh.unit(v))
    return out


# --- piping ----------------------------------------------------------------------------------------------------

def reducers(S, C):
    out = []
    for f in sh.faces(S):
        q = f['corners']
        if len(q) != 4:
            continue
        for i in (0, 1):
            a, b, c, d = np.roll(q, -i, axis=0)             # sides ab and cd are the candidates for the parallel pair
            u, v, l1, l2 = b - a, d - c, b - c, a - d
            A, B = np.hypot(*u), np.hypot(*v)
            big, small = max(A, B), min(A, B)
            if abs(sh.cross(sh.unit(u), sh.unit(v))) > .04 or not 3 <= big <= 60 or not .25 <= small / big <= .9:
                continue
            if abs(sh.cross(sh.unit(l1), sh.unit(l2))) < .08:
                continue                                      # a parallelogram
            m1, m2 = (a + b) / 2, (c + d) / 2
            h = abs(sh.cross(sh.unit(u), m2 - m1))
            if not .35 <= h / big <= 2.2:
                continue
            legs = [abs(sh.unit(x) @ sh.unit(u)) for x in (l1, l2)]
            family = 'eccentric_reducer' if min(legs) < .03 else 'concentric_reducer' if abs(legs[0] - legs[1]) < .06 else None
            if family is None:
                continue
            box = _bounds(q)
            far = _outside(C, box)
            conn = [touches(far, m, 1.2) for m in (m1, m2)]
            out.append({**_item(family, 'piping', (m1 + m2) / 2, box, 'recognised' if any(conn) else 'unconfirmed',
                                size_ratio=round(float(small / big), 2)),
                        'ports': [{'at': [round(float(x), 2) for x in m], 'connected': k} for m, k in zip((m1, m2), conn)]})
            break
    return out


def open_boxes(paths, S, C):
    """U shapes: a pipe ending at the base from inside is a cap, a pipe meeting the base from outside a hose connection."""
    out = []
    for p in paths:
        if p.filled:
            continue
        for s in p.polys:
            if len(s) != 4:
                continue
            a, b, c, d = s
            u, base, v = a - b, c - b, d - c
            U, W, V = np.hypot(*u), np.hypot(*base), np.hypot(*v)
            if min(U, V, W) < 1.5 or abs(U - V) > .1 * max(U, V) or not .2 <= U / W <= 1.1 or W > 40 or \
                    abs(sh.unit(u) @ sh.unit(base)) > .05 or abs(sh.unit(v) @ sh.unit(base)) > .05 or u @ v <= 0:
                continue
            mid, n = (b + c) / 2, sh.unit(u)
            box = _bounds(s)
            others = np.vstack([_outside(C, box, .1), _outside(S, box, .1)])
            arr = [d @ n for d in _arrivals(others, mid)]
            if _on_axis(others, mid, n, 1.15 * U):
                out.append(_item('female_cap', 'piping', mid, box, pipe='ends at the base from inside'))
            elif any(x < -.95 for x in arr):
                out.append(_item('hose_connection', 'piping', mid, box, pipe='meets the base from outside'))
    return out


def weld_caps(paths, C):
    out = []
    pieces = [np.hstack([s[:-1], s[1:]]) for p in paths if not p.filled for s in p.polys if len(s) > 1]
    if not pieces:
        return out
    S = np.vstack(pieces)
    for a in sh.arcs(paths):
        chord = np.hypot(*(a['p1'] - a['p0']))
        if not 100 <= a['span'] <= 200 or not 4 <= chord <= 40:
            continue
        m = (a['p0'] + a['p1']) / 2
        closed = ((np.hypot(*(S[:, :2] - a['p0']).T) < .8) & (np.hypot(*(S[:, 2:] - a['p1']).T) < .8) |
                  (np.hypot(*(S[:, 2:] - a['p0']).T) < .8) & (np.hypot(*(S[:, :2] - a['p1']).T) < .8)).any()
        box = _bounds([a['p0'], a['p1'], a['mid']])
        out_dir = sh.unit(m - a['mid'])
        if closed and any(d @ out_dir > .95 for d in _arrivals(_outside(C, box, .1), m)):
            out.append(_item('weld_cap', 'piping', (m + a['mid']) / 2, box, pipe='ends at the flat side'))
    return out


def chevrons(paths, S, C):
    """Two equal strokes meeting at a point: a stem between them is a vent, a stem behind the point an open discharge."""
    out = []
    for p in paths:
        if p.filled:
            continue
        for s in p.polys:
            if len(s) != 3:
                continue
            a, v, b = s
            A, B = np.hypot(*(a - v)), np.hypot(*(b - v))
            if min(A, B) < 5 or max(A, B) > 40 or abs(A - B) > .06 * max(A, B):
                continue
            opening = np.degrees(np.arccos(np.clip(sh.unit(a - v) @ sh.unit(b - v), -1, 1)))
            if not 70 <= opening <= 110:
                continue
            own = _outside(S, _bounds(s), .1)
            if any(touches(own, e, .5) for e in (a, b)):      # its ends are free: otherwise it is part of a larger shape
                continue
            n = sh.unit((a + b) / 2 - v)
            box = _bounds(s)
            mine = np.vstack([np.hstack([s[:-1], s[1:]])])
            rest = np.vstack([C, S[~((S[:, None] == mine[None]).all(2).any(1))]])   # never its own strokes
            arr = [d @ n for d in _arrivals(rest, v, 1.8)]
            if any(x < -.95 for x in arr):
                out.append(_item('open_discharge', 'piping', v, box, stem='behind the point'))
            elif _on_axis(rest, v, n, 1.1 * A * np.cos(np.radians(opening / 2))):
                out.append(_item('atmospheric_vent', 'piping', v, box, stem='between the strokes'))
    return out


def _bars(paths):
    """Single straight strokes, also when drawn as a thin filled strip: (middle, direction, length)."""
    out = []
    for p in paths:
        P = np.vstack(p.polys)
        if len(P) < 2 or (not p.filled and (len(p.polys) != 1 or len(P) != 2)):
            continue
        m = P.mean(0)
        w, v = np.linalg.eigh(np.cov((P - m).T) if len(P) > 2 else np.outer(P[1] - P[0], P[1] - P[0]))
        t, k = (P - m) @ v[:, 1], (P - m) @ v[:, 0]
        L, W = np.ptp(t), np.ptp(k)
        c = m + v[:, 1] * (t.max() + t.min()) / 2
        if 4 <= L <= 40 and W <= .1 * L + .1 and not any(             # the same bar may be drawn as stroke and as fill
                np.hypot(*(c - b[0])) < .03 * L + .1 and abs(b[2] - L) < .05 * L and abs(b[1] @ v[:, 1]) > .998 for b in out):
            out.append((m + v[:, 1] * (t.max() + t.min()) / 2, v[:, 1], float(L)))
    return out


def flanges(paths, C, plates):
    """Two equal parallel bars close together across a pipe. plates: spectacle plates that own their bars."""
    B, out = _bars(paths), []
    for i, (m, u, L) in enumerate(B):
        for m2, u2, L2 in B[i + 1:]:
            n = np.array([-u[1], u[0]])
            gap, slide = abs((m2 - m) @ n), abs((m2 - m) @ u)
            if abs(u @ u2) < .998 or abs(L - L2) > .08 * L or not .06 * L <= gap <= .5 * L or slide > .06 * L:
                continue
            c = (m + m2) / 2
            box = _bounds([m - u * L / 2, m + u * L / 2, m2 - u * L / 2, m2 + u * L / 2])
            if any(np.hypot(*(c - p['bars'])) < .5 * L for p in plates):
                continue
            far = _outside(C, box)
            s = np.sign((m2 - m) @ n) or 1
            conn = [any(d @ (k * s * n) > .9 for d in _arrivals(far, q, 1.3)) or touches(far, q + k * s * n * .6, 1.0)
                    for q, k in ((m, -1), (m2, 1))]
            if not any(conn):
                continue                                      # two bars without a pipe are no evidence of a flange
            fam = 'flange_pair' if all(conn) else 'blind_flange'
            out.append({**_item(fam, 'piping', c, box, pipe='both sides' if all(conn) else 'one side'),
                        'ports': [{'at': [round(float(x), 2) for x in q], 'connected': bool(k)}
                                  for q, k in zip((m, m2), conn)]})
    return out


def expansion_joints(paths, least=5):
    """Five or more parallel bars at equal spacing along one axis."""
    B, out, used = _bars(paths), [], set()
    for i, (m, u, L) in enumerate(B):
        n = np.array([-u[1], u[0]])
        row = sorted((float((q - m) @ n), j) for j, (q, v, K) in enumerate(B)
                     if j not in used and abs(u @ v) > .998 and abs((q - m) @ u) < .08 * L and .4 * L < K < 2.5 * L)
        run = row                                            # sorted along the axis, starting at its first bar
        if i in used or len(run) < least:
            continue
        d = np.diff([k[0] for k in run])
        k = 1
        while k < len(d) and abs(d[k] - d[0]) < .1 * d[0]:
            k += 1
        if d[0] > .1 * L and k + 1 >= least:
            mem = [B[j] for _, j in run[:k + 1]]
            used |= {j for _, j in run[:k + 1]}
            P = np.array([q + s * v * K / 2 for q, v, K in mem for s in (-1, 1)])
            out.append(_item('expansion_joint', 'piping', (P.min(0) + P.max(0)) / 2, _bounds(P), bars=k + 1))
    return out


def strainers(S):
    """A pipe piece between two equal end bars with an inclined leg that ends in a short cross bar."""
    L = np.hypot(S[:, 2] - S[:, 0], S[:, 3] - S[:, 1])
    ink, out = sh.Ink(S), []
    for i in np.where((L >= 6) & (L <= 80))[0]:                  # the axis: ends at the middle of both end bars
        a, b = S[i, :2], S[i, 2:]
        u = sh.unit(b - a)
        n = np.array([-u[1], u[0]])
        half = [next((float(h) for h in np.linspace(.8, .15, 14) * L[i]
                      if ink.line(p - h * n, p + h * n) > .97), 0) for p in (a, b)]
        if min(half) < .15 * L[i] or abs(half[0] - half[1]) > .12 * max(half):
            continue
        for j in range(len(S)):
            for p, q in ((S[j, :2], S[j, 2:]), (S[j, 2:], S[j, :2])):
                s, v = (p - a) @ u, q - p
                if L[j] < .25 * L[i] or abs((p - a) @ n) > .5 or not .15 * L[i] < s < .85 * L[i]:
                    continue
                w = sh.unit(v)
                if not .35 < abs(w @ u) < .94:
                    continue
                t = np.array([-w[1], w[0]])
                bar = max((float(h) for h in np.linspace(.05, .3, 6) * L[i] if ink.line(q - h * t, q + h * t) > .97), default=0)
                c = (a + b) / 2
                if bar and not any(np.hypot(*(o['center'] - c)) < .3 * L[i] for o in out):
                    out.append(_item('strainer', 'piping', c, _bounds([a - half[0] * n, a + half[0] * n, b - half[1] * n,
                                                                       b + half[1] * n, q - bar * t, q + bar * t]),
                                     leg_angle=round(float(np.degrees(np.arccos(abs(w @ u)))), 0)))
    return out


def hexagons(sheet, role, items, inside):
    """Regular hexagons: a take over point on the fittings layer, a computer function on the instrument layer."""
    out = []
    for f in sh.faces(sheet.segments((role,))):
        q = f['corners']
        if len(q) != 6:
            continue
        d, c = np.hypot(*(q - np.roll(q, 1, axis=0)).T), q.mean(0)
        r = np.hypot(*(q - c).T)
        if np.ptp(d) < .25 * d.mean() and np.ptp(r) < .15 * r.mean() and 5 < r.mean() < 40:
            out.append(_item('take_over_point' if role == 'fittings' else 'computer_function', 'instrument', c, _bounds(q),
                             text=[t['text'] for t in inside(items, _bounds(q))]))
    return out


def spectacle_plates(paths):
    """A filled and a hollow disc of equal size side by side, pointing at two parallel bars. The disc nearer the bars is
    the one in the line: hollow = open, filled = closed."""
    out = []
    D, B = sh.discs(paths), _bars(paths)
    H = [c for c in sh.circles(paths, (1.5, 12)) if not any(np.hypot(*(c['c'] - d['c'])) < .5 * d['r'] for d in D)]
    for d in D:
        for h in H:
            sep = np.hypot(*(d['c'] - h['c']))
            if abs(d['r'] - h['r']) > .2 * d['r'] or not 1.6 * d['r'] <= sep <= 2.6 * d['r']:
                continue
            ax = sh.unit(h['c'] - d['c'])
            pair = []
            for i, (m, u, L) in enumerate(B):
                for m2, u2, L2 in B[i + 1:]:
                    c = (m + m2) / 2
                    v = c - (d['c'] + h['c']) / 2
                    if abs(u @ u2) > .998 and abs(L - L2) < .08 * L and 2 * d['r'] < np.hypot(*v) < 12 * d['r'] and \
                            abs(sh.cross(ax, sh.unit(v))) < .12 and abs((m2 - m) @ u) < .1 * L < np.hypot(*(m2 - m)) < .5 * L:
                        pair.append((np.hypot(*v), c, L))
            if not pair:
                continue
            _, c, L = min(pair, key=lambda x: x[0])
            near_hollow = np.hypot(*(c - h['c'])) < np.hypot(*(c - d['c']))
            r = d['r']
            box = _bounds([d['c'] - r, d['c'] + r, h['c'] - r, h['c'] + r, c - L / 2, c + L / 2])
            out.append({**_item('spectacle_plate', 'piping', c, box, state='open' if near_hollow else 'closed'), 'bars': c})
    return out


# --- instruments -----------------------------------------------------------------------------------------------

def _free_corners(q, ink):
    """The sides stop at the corners. In a hatched area they run on, so a square between hatch lines is no symbol."""
    k, runs = q['corners'], 0
    for i in range(4):
        a, b = k[i], k[(i + 1) % 4]
        for p, d in ((a, a - b), (b, b - a)):
            runs += bool(ink(p + d * np.linspace(.08, .16, 5)[:, None]).mean() > .7)
    return runs <= 2


def letter_in(S, lo, hi, letters):
    """Letter drawn inside a box, by the form of its strokes. None if no legend letter fits."""
    m = .06 * (np.asarray(hi) - lo)
    inn = S[((S[:, :2] > lo + m) & (S[:, :2] < hi - m) & (S[:, 2:] > lo + m) & (S[:, 2:] < hi - m)).all(1)]
    if not len(inn):
        return None
    best = max(((sh.same_glyph(inn, g), k) for k, forms in letters.items() for g in forms if len(g)), default=(0, None))
    return best[1] if best[0] >= .9 else None


LETTER_FAMILY = {'S': 'solenoid', 'M': 'magnetic_flow_meter', 'C': 'coriolis_flow_meter', 'I/P': 'electropneumatic_converter'}


def instruments(sheet, items, letters, inside):
    out = []
    for role in sheet.profile.search('instrument'):
        S = sheet.segments((role,))
        if not len(S):
            continue
        ink = sh.Ink(S)
        Q = sh.squares(S, ink)
        circ = [c for c in sh.circles(sheet.by_role((role,)), (6., 40.))]
        used = set()
        for c in circ:
            r, m = c['r'], c['c']
            texts = [t['text'] for t in inside(items, (*(m - r), *(m + r)))]
            if not texts and role != 'instruments':
                continue
            sq = next((i for i, q in enumerate(Q) if q['angle'] < 5 and np.hypot(*(q['c'] - m)) < .15 * r and
                       abs(q['side'] / 2 - r) < .12 * r), None)
            if sq is not None:
                used.add(sq)
            line = ink.line(m - [.95 * r, 0], m + [.95 * r, 0]) > .95
            wedge = any(len(s) == 3 and max(abs(np.hypot(*(s[k] - m)) - r) for k in (0, 2)) < .1 * r and
                        1.3 * r < np.hypot(*(s[1] - m)) < 2.3 * r and
                        abs(np.hypot(*(s[1] - s[0])) - np.hypot(*(s[1] - s[2]))) < .08 * r
                        for p in sheet.by_role((role,)) if not p.filled for s in p.polys)
            out.append(_item('shared_display' if sq is not None else 'rotameter' if wedge else 'discrete_instrument',
                             'instrument', m,
                             (*(m - r), *(m + r)), 'recognised' if texts else 'unconfirmed', text=texts,
                             location='primary location' if line else 'field mounted'))
        for i, q in enumerate(Q):
            if i in used or q['angle'] < 40:
                continue
            lo, hi = q['corners'].min(0), q['corners'].max(0)
            texts = [t['text'] for t in inside(items, (*lo, *hi))]
            outer = next((j for j, o in enumerate(Q) if o['angle'] < 5 and np.hypot(*(o['c'] - q['c'])) < .1 * o['side'] and
                          abs(o['side'] - q['side'] * np.sqrt(2)) < .1 * o['side']), None)
            if outer is not None:
                used.add(outer)
                line = ink.line(q['c'] - [.45 * Q[outer]['side'], 0], q['c'] + [.45 * Q[outer]['side'], 0]) > .95
                out.append(_item('safety_system', 'instrument', q['c'], (*lo, *hi), 'recognised' if texts else 'unconfirmed',
                                 text=texts, location='primary location' if line else 'field mounted'))
            elif role == 'fittings' and _free_corners(q, ink):
                inn = S[((S[:, :2] > lo + 3) & (S[:, :2] < hi - 3) & (S[:, 2:] > lo + 3) & (S[:, 2:] < hi - 3)).all(1)]
                out.append(_item('interlock', 'instrument', q['c'], (*lo, *hi), 'recognised' if len(inn) else 'unconfirmed',
                                 text=texts or (['I'] if len(inn) == 1 else [])))
        for i, q in enumerate(Q):
            if i in used or q['angle'] > 5:
                continue
            lo, hi = q['corners'].min(0), q['corners'].max(0)
            k = next((t['text'] for t in inside(items, (*lo, *hi)) if t['text'] in LETTER_FAMILY), None) or \
                letter_in(S, lo, hi, letters)
            if k:
                out.append(_item(LETTER_FAMILY[k], 'instrument', q['c'], (*lo, *hi), letter=k))
    return out


# --- equipment -------------------------------------------------------------------------------------------------

def capsules(sheet, role, letters):
    """Two opposite round ends joined by straight sides: an electric motor if it holds an M, else a vessel outline."""
    S = sheet.segments((role,))
    A = [a for a in sh.arcs(sheet.by_role((role,)), tol=.06) if 90 <= a['span'] <= 200]
    out, ink = [], sh.Ink(S)
    for i, a in enumerate(A):
        for b in A[i + 1:]:
            ma, mb = (a['p0'] + a['p1']) / 2, (b['p0'] + b['p1']) / 2
            w, wb, d = np.hypot(*(a['p1'] - a['p0'])), np.hypot(*(b['p1'] - b['p0'])), np.hypot(*(ma - mb))
            if w < 5 or abs(w - wb) > .06 * w or not .4 * w < d < 12 * w:
                continue
            ax = sh.unit(mb - ma)
            if abs(sh.unit(a['p1'] - a['p0']) @ ax) > .05 or (ma - a['mid']) @ ax < 0 or (b['mid'] - mb) @ ax < 0:
                continue                                     # ends must bulge outwards, square to the axis
            pairs = [(p, min((b['p0'], b['p1']), key=lambda q: np.hypot(*(q - p)))) for p in (a['p0'], a['p1'])]
            if all(ink.line(p, q) > .9 for p, q in pairs):
                P = np.array([a['p0'], a['p1'], b['p0'], b['p1'], a['mid'], b['mid']])
                lo, hi = P.min(0), P.max(0)
                rect = np.array([a['p0'], a['p1'], b['p0'], b['p1']])
                r0, r1 = rect.min(0), rect.max(0)
                k = letter_in(S, r0, r1, letters)
                filled = ink.points[((ink.points > r0 + .12 * (r1 - r0)) & (ink.points < r1 - .12 * (r1 - r0))).all(1)]
                out.append(_item('electric_motor' if k == 'M' else 'vessel_outline', 'equipment', (lo + hi) / 2, (*lo, *hi),
                                 'recognised' if k == 'M' or not len(filled) else 'ambiguous', letter=k))
    return out


def by_glyph(sheet, legend, roles=('fittings', 'instruments', 'equipment'), proportions=(1.0, .75)):
    """All 'glyph' families of the legend, one layer role at a time: {family item with its legend kind}.

    proportions: project blocks may be drawn lower than the legend symbol (the compact valve blocks are 0.75 of its
    height), so each glyph is tried in both forms, always with uniform scale, any rotation and mirroring."""
    out = []
    for role in roles:
        S = sheet.segments((role,), filled=True)
        if not len(S):
            continue
        ink, hits, solid = sh.Ink(S), [], sh.discs(sheet.by_role((role,)))
        for f in legend.families(method='glyph'):
            for k in proportions:
                g = legend.glyph(f['family'], k)
                hits += [(len(g.points), h, f, k) for h in g.find(S, ink)
                         if not any(np.hypot(*(h['c'] - d['c'])) < d['r'] and max(h['box'][2] - h['box'][0], h['box'][3] -
                                    h['box'][1]) < 2.4 * d['r'] for d in solid)]   # strips that fill a dot
        kept = []
        for n, h, f, k in sorted(hits, key=lambda x: -x[1]['rev'] * x[1]['fwd'] * x[1]['scale'] * x[0]):
            if any(o['box'][0] - 1 <= h['c'][0] <= o['box'][2] + 1 and o['box'][1] - 1 <= h['c'][1] <= o['box'][3] + 1
                   for o in kept):
                continue
            kept.append({**_item(f['family'], 'glyph', h['c'], h['box'], legend_strokes_found=round(h['fwd'], 2),
                                 strokes_explained=round(h['rev'], 2), scale=round(h['scale'], 2), proportions=k,
                                 angle=round(h['angle'], 1), mirrored=h['mirrored'], searched_role=role), 'kind': f['kind']})
        out += kept
    return out


