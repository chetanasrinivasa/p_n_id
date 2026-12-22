"""Shapes found in the strokes of selected layers. Every test is relative to the shape's own size and direction, so
position, scale, rotation and mirroring do not matter."""
from __future__ import annotations

from collections import defaultdict

import numpy as np
from shapely import STRtree, box as _box, union_all
from shapely.geometry import LineString, Polygon
from shapely.ops import polygonize


def unit(v):
    n = np.hypot(*v)
    return v / n if n else v


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def groups(boxes, gap):
    """Index groups of boxes closer than gap."""
    if not len(boxes):
        return []
    B = np.asarray(boxes, float)
    par = list(range(len(B)))

    def f(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    shp = [_box(*b) for b in B + np.array([-gap / 2, -gap / 2, gap / 2, gap / 2])]
    for i, j in STRtree(shp).query(shp, predicate='intersects').T:
        par[f(int(i))] = f(int(j))
    out = defaultdict(list)
    for i in range(len(B)):
        out[f(i)].append(i)
    return list(out.values())


# --- curves ----------------------------------------------------------------------------------------------------

def arcs(paths, min_points=8, tol=.035):
    """Circular arcs drawn as many short pieces: centre, radius, angular span (degrees), ends and middle."""
    out = []
    for p in paths:
        if p.filled:
            continue
        for s in p.polys:
            if len(s) < min_points:
                continue
            q = s[np.r_[True, np.hypot(*np.diff(s, axis=0).T) > 1e-6]]
            if len(q) < min_points:
                continue
            m = q.mean(0)
            A = np.c_[2 * (q - m), np.ones(len(q))]
            try:
                sol = np.linalg.lstsq(A, ((q - m) ** 2).sum(1), rcond=None)[0]
            except np.linalg.LinAlgError:
                continue
            r2 = sol[2] + sol[:2] @ sol[:2]
            if r2 <= .25 or r2 > 1e6:
                continue
            c, r = sol[:2] + m, float(np.sqrt(r2))
            if np.abs(np.hypot(*(q - c).T) - r).max() > tol * r + .15:
                continue
            a = np.unwrap(np.arctan2(*(q - c).T[::-1]))
            if (np.diff(a) > 0).any() and (np.diff(a) < 0).any() and np.abs(np.diff(a)).max() < 3 and \
                    abs(a[-1] - a[0]) < .8 * np.abs(np.diff(a)).sum():
                continue                       # goes back and forth: not one arc
            mid = c + r * np.array([np.cos((a[0] + a[-1]) / 2), np.sin((a[0] + a[-1]) / 2)])
            out.append({'c': c, 'r': r, 'span': float(np.degrees(abs(a[-1] - a[0]))), 'p0': q[0], 'p1': q[-1],
                        'mid': mid, 'path': p})
    return out


def circles(paths, r=(1.5, 60.)):
    """Full circles, also when drawn as two or more arcs. [{'c', 'r', 'paths'}]"""
    out = []
    for a in (x for x in arcs(paths) if r[0] <= x['r'] <= r[1]):
        for g in out:
            if np.hypot(*(g['c'] - a['c'])) < .06 * a['r'] + .2 and abs(g['r'] - a['r']) < .06 * a['r'] + .1:
                g['span'] += a['span']
                g['paths'].append(a['path'])
                break
        else:
            out.append({'c': a['c'], 'r': a['r'], 'span': a['span'], 'paths': [a['path']]})
    return [g for g in out if g['span'] >= 335]


def discs(paths, r=(1.0, 20.)):
    """Filled round shapes (exported as many small filled strips)."""
    F = [p for p in paths if p.filled]
    out = []
    for g in groups([p.box for p in F], .15):
        P = np.vstack([s for i in g for s in F[i].polys])
        lo, hi = P.min(0), P.max(0)
        w, h = hi - lo
        if not (2 * r[0] <= max(w, h) <= 2 * r[1]) or abs(w - h) > .15 * max(w, h):
            continue
        c, rad = (lo + hi) / 2, (w + h) / 4
        d = np.hypot(*(P - c).T)
        a = np.degrees(np.arctan2(*(P - c)[d > .85 * rad].T[::-1]))
        if d.max() < 1.15 * rad and len(np.unique(a // 30)) >= 11:
            out.append({'c': c, 'r': float(rad)})
    return out


# --- closed faces ----------------------------------------------------------------------------------------------

def _merge_close(q, tol=.4):
    """Corners closer than tol are one drawn corner (strokes that miss a common point by the export grid)."""
    out = [q[0]]
    for p in q[1:]:
        if np.hypot(*(p - out[-1])) < tol:
            out[-1] = (out[-1] + p) / 2
        else:
            out.append(p)
    if len(out) > 1 and np.hypot(*(out[0] - out[-1])) < tol:
        out[0] = (out[0] + out.pop()) / 2
    return np.array(out)


def faces(S, max_area=4000.):
    """Closed faces formed by the strokes, also where strokes only cross. Corners with collinear points removed."""
    if not len(S):
        return []
    S = np.round(S, 2)
    lines = [LineString([s[:2], s[2:]]) for s in S if (s[:2] != s[2:]).any()]
    out = []
    for f in polygonize(getattr(union_all(lines, grid_size=.02), 'geoms', [])):
        f = Polygon(f.exterior)                    # what is drawn inside (letters) does not change the outline
        if .3 < f.area <= max_area:
            q = _merge_close(np.array(f.simplify(.12).exterior.coords)[:-1])
            if len(q) < 3:
                continue
            keep = [i for i in range(len(q))
                    if abs(cross(unit(q[i] - q[i - 1]), unit(q[(i + 1) % len(q)] - q[i]))) > .06]
            q = q[keep]
            if len(q) >= 3:
                out.append({'corners': q, 'area': float(f.area), 'polygon': f})
    return out


def triangles(face_list, aspect=(.55, 1.7), leg_tol=.08, size=(3., 40.)):
    """Isosceles triangles with their apex: {'apex', 'dir' (apex -> base), 'height', 'base', 'mid'}."""
    out = []
    for f in face_list:
        q = f['corners']
        if len(q) != 3:
            continue
        for i in range(3):
            a, b, c = q[i], q[(i + 1) % 3], q[(i + 2) % 3]
            lb, lc, base = np.hypot(*(b - a)), np.hypot(*(c - a)), np.hypot(*(c - b))
            h = np.hypot(*((b + c) / 2 - a))
            if abs(lb - lc) <= leg_tol * max(lb, lc) and size[0] <= h <= size[1] and aspect[0] <= base / h <= aspect[1]:
                out.append({'apex': a, 'dir': unit((b + c) / 2 - a), 'height': float(h), 'base': float(base),
                            'mid': (b + c) / 2, 'corners': np.array([b, c])})
    return out


def apex_groups(tris, tol=.6):
    """Triangles of equal size that meet at one point: [{'apex', 'arms': [...]}] with two or more arms."""
    left, out = list(tris), []
    while left:
        t = left.pop(0)
        g = [t]
        for x in list(left):
            if np.hypot(*(x['apex'] - t['apex'])) <= tol and abs(x['height'] - t['height']) <= .12 * t['height'] and \
                    abs(x['base'] - t['base']) <= .12 * t['base'] and all(x['dir'] @ y['dir'] < .5 for y in g):
                g.append(x)
                left = [y for y in left if y is not x]
        if len(g) > 1:
            out.append({'apex': np.mean([x['apex'] for x in g], axis=0), 'arms': g})
    return out


def spring(S, apex, size, min_ticks=3):
    """A stem leaving the apex with at least min_ticks short parallel strokes across it (relief-valve spring).
    Returns the stem direction or None."""
    if not len(S):
        return None
    a, b = S[:, :2], S[:, 2:]
    L = np.hypot(*(b - a).T)
    for e, o in ((a, b), (b, a)):
        for i in np.where((np.hypot(*(e - apex).T) < .08 * size + .2) & (L > .6 * size) & (L < 4 * size))[0]:
            u = unit(o[i] - apex)
            n = np.array([-u[1], u[0]])
            pa, pb = (a - apex) @ n, (b - apex) @ n
            m = ((a + b) / 2 - apex) @ u
            d = (b - a) / np.maximum(L, 1e-9)[:, None]
            tick = ((pa * pb < 0) & (np.abs(pa + pb) < .45 * L) & (L < 1.6 * size) & (L > .2 * size) &
                    (m > .15 * size) & (m < L[i] + .3) & (np.abs(d @ u) < .87))
            k = np.where(tick)[0]
            if len(k) >= min_ticks:
                ref = d[k[0]] * np.sign(d[k[0]] @ n)
                same = [j for j in k if abs(d[j] @ ref) > .95]
                if len(same) >= min_ticks and np.ptp(m[same]) > .15 * size:
                    return u
    return None


# --- boxes -----------------------------------------------------------------------------------------------------

class Ink:
    """Fast 'is there a stroke here' test for a set of segments."""

    def __init__(self, S, tol=.45, cell=.25):
        self.cell, self.tol, self.cells = cell, tol, None
        P = sample(S, cell)
        self.points = P
        r = int(np.ceil(tol / cell))
        off = np.array([(i, j) for i in range(-r, r + 1) for j in range(-r, r + 1) if np.hypot(i, j) * cell <= tol + .05])
        q = np.rint(P / cell).astype(int) if len(P) else np.zeros((0, 2), int)
        self.lo = q.min(0) - r - 1 if len(q) else np.zeros(2, int)
        shape = (q.max(0) - self.lo + r + 2) if len(q) else np.array([1, 1])
        self.mask = np.zeros(shape, bool)
        for o in off:
            k = q + o - self.lo
            self.mask[k[:, 0], k[:, 1]] = True

    def __call__(self, P):
        q = np.rint(np.asarray(P) / self.cell).astype(int) - self.lo
        ok = (q >= 0).all(-1) & (q < self.mask.shape).all(-1)
        out = np.zeros(q.shape[:-1], bool)
        out[ok] = self.mask[q[ok][:, 0], q[ok][:, 1]]
        return out

    def line(self, a, b, n=24):
        return float(self(a + (b - a) * np.linspace(.03, .97, n)[:, None]).mean())


def sample(S, step=.3):
    if not len(S):
        return np.zeros((0, 2))
    out = []
    for s in S:
        n = max(1, int(np.ceil(np.hypot(s[2] - s[0], s[3] - s[1]) / step)))
        out.append(s[:2] + (s[2:] - s[:2]) * np.linspace(0, 1, n + 1)[:, None])
    return np.vstack(out)


def squares(S, ink, side=(8., 50.), aspect=1.12):
    """Four equal sides at right angles, whatever strokes they are made of.
    [{'c', 'side', 'angle' (0 = sides along the page, 45 = diamond), 'corners'}]"""
    L = np.hypot(S[:, 2] - S[:, 0], S[:, 3] - S[:, 1]) if len(S) else np.zeros(0)
    out = []
    for i in np.where((L >= side[0]) & (L <= side[1]))[0]:
        a, b = S[i, :2], S[i, 2:]
        for n in (np.array([-(b - a)[1], (b - a)[0]]), np.array([(b - a)[1], -(b - a)[0]])):
            q = np.array([a, b, b + n, a + n])
            c = q.mean(0)
            if any(np.hypot(*(o['c'] - c)) < .1 * L[i] and abs(o['side'] - L[i]) < .12 * L[i] for o in out):
                continue
            if all(ink.line(q[k], q[(k + 1) % 4]) > .95 for k in (1, 2, 3)):
                ang = abs((np.degrees(np.arctan2(*(b - a)[::-1])) + 45) % 90 - 45)
                out.append({'c': c, 'side': float(L[i]), 'angle': round(float(ang), 1), 'corners': q})
    return out


# --- legend glyph matching -------------------------------------------------------------------------------------

def _z(P):
    return P[..., 0] + 1j * P[..., 1]


class Glyph:
    """A legend symbol used as a pattern. Matched under any rotation, mirroring and uniform scale in `scale`."""

    def __init__(self, S, scale=(.5, 2.2)):
        self.S = np.asarray(S, float)
        self.points = sample(self.S, .5)
        self.scale = scale
        L = np.hypot(self.S[:, 2] - self.S[:, 0], self.S[:, 3] - self.S[:, 1])
        order = np.argsort(-L)
        self.seeds = [i for i in order[:3] if L[i] >= 2.5]
        self.box = (*self.points.min(0), *self.points.max(0))
        self.size = float(max(self.box[2] - self.box[0], self.box[3] - self.box[1]))
        self.short = float(min(self.box[2] - self.box[0], self.box[3] - self.box[1]))

    def find(self, S, ink, fwd=.96, rev=.9, batch=4000):
        """Placements whose strokes are all present (fwd) and which explain the strokes in their own box (rev).
        A placement whose shorter side is less than ten times the matching tolerance has no reliable shape: skipped."""
        if not self.seeds or not len(S):
            return []
        L = np.hypot(S[:, 2] - S[:, 0], S[:, 3] - S[:, 1])
        T = _z(self.points)
        probe = T[np.linspace(0, len(T) - 1, 12).astype(int)]
        hits = []
        for i in self.seeds:
            a, b = _z(self.S[i, :2]), _z(self.S[i, 2:])
            ok = np.where((L >= self.scale[0] * abs(b - a)) & (L <= self.scale[1] * abs(b - a)))[0]
            c0, d0 = _z(S[ok, :2]), _z(S[ok, 2:])
            for mirror in (False, True):
                m = np.conj if mirror else (lambda x: x)
                for c, d in ((c0, d0), (d0, c0)):
                    k = (d - c) / (m(b) - m(a))
                    place = lambda P, r: (m(P)[None] - m(a)) * k[r, None] + c[r, None]
                    for s in range(0, len(k), batch):
                        r = np.arange(s, min(s + batch, len(k)))
                        X = place(probe, r)
                        r = r[ink(np.stack([X.real, X.imag], -1)).mean(1) >= .9]
                        if not len(r):
                            continue
                        X = place(T, r)
                        P = np.stack([X.real, X.imag], -1)
                        f = ink(P).mean(1)
                        for j in np.where(f >= fwd)[0]:
                            hits.append((float(f[j]), P[j], float(abs(k[r[j]])),
                                         float(np.degrees(np.angle(k[r[j]]))), mirror))
        out = []
        for f, P, sc, ang, mir in sorted(hits, key=lambda h: -h[0]):
            c = (P.min(0) + P.max(0)) / 2
            if any(np.hypot(*(o['c'] - c)) < .2 * self.size * sc for o in out) or self.short * sc < 10 * ink.tol:
                continue
            lo, hi = P.min(0) - .3, P.max(0) + .3
            q = ink.points[((ink.points >= lo) & (ink.points <= hi)).all(1)]
            if not len(q):
                continue
            own = Ink(np.hstack([P[:-1], P[1:]])[np.hypot(*(P[1:] - P[:-1]).T) < 1.2 * sc], tol=ink.tol + .25)
            back = float(own(q).mean())
            if back >= rev:
                out.append({'c': c, 'box': (*P.min(0), *P.max(0)), 'fwd': f, 'rev': back, 'scale': sc,
                            'angle': ang, 'mirrored': mir})
        return out


def same_glyph(A, B, tol=.12):
    """Do two small stroke sets (letters) have the same drawn form? Compared upright, each scaled to its own box."""
    if not len(A) or not len(B):
        return 0.

    def norm(S):
        P = sample(S, max(.1, .02 * np.ptp(S.reshape(-1, 2), axis=0).max()))
        lo, w = P.min(0), np.ptp(P, axis=0)
        return (P - lo - w / 2) / max(w.max(), 1e-6)
    P, Q = norm(np.asarray(A)), norm(np.asarray(B))
    D = np.hypot(P[:, None, 0] - Q[None, :, 0], P[:, None, 1] - Q[None, :, 1])
    return float(min((D.min(1) < tol).mean(), (D.min(0) < tol).mean()))
