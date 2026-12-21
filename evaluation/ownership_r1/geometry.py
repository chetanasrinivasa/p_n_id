"""Exact planar geometry for ownership feasibility experiments (P4 Phase 2B-R1). No dependencies beyond numpy.

Fills are evaluated by AREA, never by vertex statistics or raster masks:
- polygon area: shoelace;
- intersection area with a convex polygon: Sutherland-Hodgman clipping (valid for any simple subject polygon);
- general intersection: the second polygon is triangulated by ear clipping;
- fill-rule semantics: a compound fill is accepted only when its subpaths are simple and interior-disjoint (then the
  nonzero and even-odd rules both give their union); anything else is reported so the caller can refuse.
Strokes are compared by arc-length resampling, so repeated vertices and zero-length segments carry no weight.
"""
from __future__ import annotations

import numpy as np

EPS = 1e-12
MAX_VERTICES = 4000          # polygons larger than this are refused (complexity bound), never approximated


def clean(P, closed=True, tol=1e-9):
    """Remove consecutive duplicate vertices (zero-length segments) and, for closed rings, the repeated start."""
    P = np.asarray(P, float).reshape(-1, 2)
    if len(P) == 0:
        return P
    keep = [0]
    for i in range(1, len(P)):
        if np.hypot(*(P[i] - P[keep[-1]])) > tol:
            keep.append(i)
    Q = P[keep]
    if closed and len(Q) > 1 and np.hypot(*(Q[0] - Q[-1])) <= tol:
        Q = Q[:-1]
    return Q


def area(P):
    if len(P) < 3:
        return 0.0
    x, y = P[:, 0], P[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def ccw(P):
    return P if area(P) >= 0 else P[::-1]


def is_convex(P, tol=1e-12):
    n = len(P)
    if n < 4:
        return True
    d = np.roll(P, -1, 0) - P
    cr = d[:, 0] * np.roll(d, -1, 0)[:, 1] - d[:, 1] * np.roll(d, -1, 0)[:, 0]
    return bool((cr >= -tol).all() or (cr <= tol).all())


def clip_convex(subject, clip):
    """subject polygon (any simple) intersected with convex clip polygon (ccw). Returns polygon (may be empty)."""
    out = subject
    m = len(clip)
    for i in range(m):
        if len(out) == 0:
            break
        a, b = clip[i], clip[(i + 1) % m]
        e = b - a
        side = e[0] * (out[:, 1] - a[1]) - e[1] * (out[:, 0] - a[0])
        res = []
        n = len(out)
        for k in range(n):
            p, q = out[k], out[(k + 1) % n]
            sp, sq = side[k], side[(k + 1) % n]
            if sp >= 0:
                res.append(p)
            if (sp >= 0) != (sq >= 0):
                t = sp / (sp - sq)
                res.append(p + t * (q - p))
        out = np.array(res) if res else np.zeros((0, 2))
    return out


def triangulate(P):
    """Ear-clipping triangulation of a simple polygon (ccw). Returns list of (3,2) arrays."""
    P = ccw(clean(P))
    n = len(P)
    if n < 3:
        return []
    if n > MAX_VERTICES:
        raise ValueError(f'polygon with {n} vertices exceeds the supported size')
    if is_convex(P):
        return [np.array([P[0], P[i], P[i + 1]]) for i in range(1, n - 1)]
    idx = list(range(n))
    tris = []
    guard = 0
    while len(idx) > 3 and guard < 10 * n * n:
        guard += 1
        found = False
        m = len(idx)
        for k in range(m):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % m]
            a, b, c = P[i0], P[i1], P[i2]
            if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) <= EPS:
                continue   # reflex or degenerate
            ok = True
            for j in idx:
                if j in (i0, i1, i2):
                    continue
                if _in_tri(P[j], a, b, c):
                    ok = False
                    break
            if ok:
                tris.append(np.array([a, b, c]))
                idx.pop(k)
                found = True
                break
        if not found:
            raise ValueError('polygon could not be triangulated (not simple)')
    if len(idx) == 3:
        tris.append(P[idx])
    return tris


def _in_tri(p, a, b, c):
    d1 = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
    d2 = (c[0] - b[0]) * (p[1] - b[1]) - (c[1] - b[1]) * (p[0] - b[0])
    d3 = (a[0] - c[0]) * (p[1] - c[1]) - (a[1] - c[1]) * (p[0] - c[0])
    return d1 >= -EPS and d2 >= -EPS and d3 >= -EPS


def self_intersects(P):
    """Proper crossing between non-adjacent edges of a closed polygon (fill-rule dependent region). Vectorised."""
    n = len(P)
    if n < 4:
        return False
    A, B = P, np.roll(P, -1, 0)
    for i in range(n - 2):
        j = np.arange(i + 2, n if i > 0 else n - 1)
        if not len(j):
            continue
        a, b, c, d = A[i], B[i], A[j], B[j]
        d1 = (d[:, 0] - c[:, 0]) * (a[1] - c[:, 1]) - (d[:, 1] - c[:, 1]) * (a[0] - c[:, 0])
        d2 = (d[:, 0] - c[:, 0]) * (b[1] - c[:, 1]) - (d[:, 1] - c[:, 1]) * (b[0] - c[:, 0])
        d3 = (b[0] - a[0]) * (c[:, 1] - a[1]) - (b[1] - a[1]) * (c[:, 0] - a[0])
        d4 = (b[0] - a[0]) * (d[:, 1] - a[1]) - (b[1] - a[1]) * (d[:, 0] - a[0])
        hit = (((d1 > EPS) & (d2 < -EPS)) | ((d1 < -EPS) & (d2 > EPS))) & \
              (((d3 > EPS) & (d4 < -EPS)) | ((d3 < -EPS) & (d4 > EPS)))
        if hit.any():
            return True
    return False


def _orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _cross(p1, p2, p3, p4):
    d1, d2 = _orient(p3, p4, p1), _orient(p3, p4, p2)
    d3, d4 = _orient(p1, p2, p3), _orient(p1, p2, p4)
    return ((d1 > EPS and d2 < -EPS) or (d1 < -EPS and d2 > EPS)) and ((d3 > EPS and d4 < -EPS) or (d3 < -EPS and d4 > EPS))


MAX_TRIANGULATE = 600         # non-convex polygons above this size are refused when a triangulation is required


def poly_inter_area(P, Q):
    """Exact intersection area of two simple polygons (ccw). Clips against whichever is convex; triangulates the
    smaller one only if neither is (bounded size, else ValueError)."""
    if is_convex(Q):
        return abs(area(clip_convex(P, Q)))
    if is_convex(P):
        return abs(area(clip_convex(Q, P)))
    small, big = (P, Q) if len(P) <= len(Q) else (Q, P)
    if len(small) > MAX_TRIANGULATE:
        raise ValueError('overlap of two large non-convex polygons is not supported')
    return float(sum(abs(area(clip_convex(big, ccw(t)))) for t in triangulate(small)))


def _bbox_overlap(P, Q):
    return not ((P[:, 0].max() < Q[:, 0].min()) or (Q[:, 0].max() < P[:, 0].min()) or
                (P[:, 1].max() < Q[:, 1].min()) or (Q[:, 1].max() < P[:, 1].min()))


class Region:
    """Filled region of one path: simple, interior-disjoint polygons, or the reason it is unsupported."""

    def __init__(self, subpaths):
        self.polys, self.unsupported = [], None
        for sp in subpaths:
            P = clean(sp)
            if len(P) >= 3 and abs(area(P)) > EPS:
                self.polys.append(ccw(P))
        if any(len(P) > MAX_VERTICES for P in self.polys):
            self.unsupported = 'fill subpath exceeds the supported vertex count'
            return
        if any(self_intersects(P) for P in self.polys):
            self.unsupported = 'self-intersecting fill subpath (region depends on the fill rule)'
            return
        try:
            for i in range(len(self.polys)):
                for j in range(i + 1, len(self.polys)):
                    Pi, Pj = self.polys[i], self.polys[j]
                    if _bbox_overlap(Pi, Pj) and poly_inter_area(Pi, Pj) > 1e-9 * min(abs(area(Pi)), abs(area(Pj))):
                        self.unsupported = ('compound fill with overlapping subpaths (holes or overlaps: the region '
                                            'depends on the fill rule)')
                        return
        except ValueError as e:
            self.unsupported = str(e)

    @property
    def area(self):
        return float(sum(abs(area(P)) for P in self.polys))

    def inter(self, other: 'Region'):
        """Exact intersection area (both regions are unions of interior-disjoint simple polygons)."""
        tot = 0.0
        for P in self.polys:
            for Q in other.polys:
                if _bbox_overlap(P, Q):
                    tot += poly_inter_area(P, Q)
        return float(tot)


def resample(poly, step, closed=False):
    """Arc-length resampling of a polyline: weight follows ink length, not vertex count."""
    P = clean(poly, closed=closed)
    if closed and len(P) > 1:
        P = np.vstack([P, P[:1]])
    if len(P) < 2:
        return P
    seg = np.hypot(*np.diff(P, axis=0).T)
    L = seg.sum()
    if L <= EPS:
        return P[:1]
    s = np.concatenate([[0], np.cumsum(seg)])
    t = np.linspace(0, L, max(2, int(np.ceil(L / step)) + 1))
    return np.column_stack([np.interp(t, s, P[:, 0]), np.interp(t, s, P[:, 1])])


def seg_dist(P, A, B):
    d = B - A
    L = float(d @ d)
    t = np.zeros(len(P)) if L == 0 else np.clip((P - A) @ d / L, 0, 1)
    return np.hypot(*(P - (A + t[:, None] * d)).T)


def polyline_dist(P, poly):
    if len(poly) == 1:
        return np.hypot(*(P - poly[0]).T)
    return np.min([seg_dist(P, a, b) for a, b in zip(poly[:-1], poly[1:])], axis=0)


def point_in_polys(P, polys):
    inside = np.zeros(len(P), bool)
    for Q in polys:
        x, y = Q[:, 0], Q[:, 1]
        xn, yn = np.roll(x, -1), np.roll(y, -1)
        for k in range(len(P)):
            px, py = P[k]
            c = ((y > py) != (yn > py)) & (px < (xn - x) * (py - y) / np.where(yn - y == 0, EPS, yn - y) + x)
            if c.sum() % 2:
                inside[k] = True
    return inside


def umeyama(src, dst):
    """Similarity (s, R, t) minimising |s R src + t - dst|^2."""
    mu_s, mu_d = src.mean(0), dst.mean(0)
    S, D = src - mu_s, dst - mu_d
    U, sig, Vt = np.linalg.svd(D.T @ S / len(src))
    d = np.sign(np.linalg.det(U @ Vt))
    E = np.diag([1, d])
    R = U @ E @ Vt
    var = (S ** 2).sum() / len(src)
    s = float((sig * np.diag(E)).sum() / var) if var > 0 else 1.0
    return s, R, mu_d - s * R @ mu_s
