"""Exact planar geometry for ownership verification (P4 Phase 2B-R2). numpy only; no raster evidence.

Promoted from the R1 research module (evaluation/ownership_r1/geometry.py) and extended:

* Curves: Bezier segments are flattened adaptively from the exact path items, with a stated flatness bound, so the
  evidence does not depend on how many curve segments or polyline vertices encode the same ink.
* Redundant vertices: consecutive duplicates (zero-length segments) and collinear interior vertices are removed
  before any measurement or structural signature.
* Fill semantics (PDF 32000-1 8.5.3.3): a filled path's region is computed EXACTLY for both the nonzero winding and
  the even-odd rule when its contours are simple and pairwise either disjoint, nested without contact, or adjacent
  (sharing boundary only). Holes and double coverage are handled through the nesting tree. Contours that cross,
  touch while nested (tangent holes) or self-intersect make the region UNSUPPORTED: the caller must refuse.
* Areas and overlaps are computed by polygon clipping in double precision, never by raster masks; there is no
  resolution below which a thin shape is ignored.
"""
from __future__ import annotations

import numpy as np

EPS = 1e-12
CONTACT_TOL = 1e-7          # contour contact distance (in the caller's units; iso units = fractions of W)
MAX_VERTICES = 4000         # larger contours are refused (complexity bound), never approximated
MAX_TRIANGULATE = 800       # non-convex polygons above this size are refused when a triangulation is required
CORNER_DEG = 30.0           # turning angle above which a vertex is a structural corner


# ------------------------------------------------------------------------------------------------ polylines

def clean(P, closed=True, tol=1e-9, collinear=True):
    """Remove zero-length segments and (optionally) collinear interior vertices; for closed rings also the repeated
    start vertex. The result encodes the same ink with the fewest vertices."""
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
    if not collinear or len(Q) < 3:
        return Q
    changed = True
    while changed and len(Q) >= 3:
        changed = False
        n = len(Q)
        rng = range(n) if closed else range(1, n - 1)
        for i in rng:
            a, b, c = Q[i - 1], Q[i], Q[(i + 1) % n]
            ab, bc = b - a, c - b
            L = np.hypot(*ab) * np.hypot(*bc)
            if L > 0 and abs(ab[0] * bc[1] - ab[1] * bc[0]) <= 1e-9 * L and ab @ bc > 0:
                Q = np.delete(Q, i, axis=0)
                changed = True
                break
    return Q


def corners(P, closed, deg=CORNER_DEG):
    """Number of vertices whose turning angle exceeds `deg` (endpoints of open polylines excluded)."""
    Q = clean(P, closed=closed)
    n = len(Q)
    if n < 3:
        return 0
    c = 0
    rng = range(n) if closed else range(1, n - 1)
    for i in rng:
        a, b = Q[i] - Q[i - 1], Q[(i + 1) % n] - Q[i]
        na, nb = np.hypot(*a), np.hypot(*b)
        if na > 0 and nb > 0:
            cosang = np.clip(a @ b / (na * nb), -1, 1)
            if np.degrees(np.arccos(cosang)) > deg:
                c += 1
    return c


def perimeter(P, closed=True):
    P = np.asarray(P, float)
    if len(P) < 2:
        return 0.0
    Q = np.vstack([P, P[:1]]) if closed else P
    return float(np.hypot(*np.diff(Q, axis=0).T).sum())


def resample(poly, step, closed=False):
    """Arc-length resampling: weight follows ink length, never vertex count."""
    P = clean(poly, closed=closed, collinear=False)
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


def seg_dist_matrix(P, A, B):
    """Distances (len(P), len(A)) from points P to segments A[k]B[k]."""
    P = np.asarray(P, float)
    d = B - A
    L = (d * d).sum(1)
    w = P[:, None, :] - A[None, :, :]
    t = np.where(L > 0, (w * d[None]).sum(2) / np.where(L > 0, L, 1), 0.0)
    t = np.clip(t, 0, 1)
    proj = A[None] + t[..., None] * d[None]
    return np.hypot(*(P[:, None, :] - proj).transpose(2, 0, 1))


def polyline_dist(P, poly, closed=False, chunk=4000):
    """Distance from each point of P to the polyline `poly` (vectorised, chunked)."""
    P = np.asarray(P, float).reshape(-1, 2)
    poly = np.asarray(poly, float).reshape(-1, 2)
    if len(poly) == 0:
        return np.full(len(P), np.inf)
    if len(poly) == 1:
        return np.hypot(*(P - poly[0]).T)
    Q = np.vstack([poly, poly[:1]]) if closed else poly
    A, B = Q[:-1], Q[1:]
    out = np.empty(len(P))
    step = max(1, chunk * 64 // max(1, len(A)))
    for i in range(0, len(P), step):
        out[i:i + step] = seg_dist_matrix(P[i:i + step], A, B).min(1)
    return out


def point_in_polygon(P, Q):
    """Crossing-number test, vectorised over points P for one polygon Q (boundary points are undefined)."""
    P = np.asarray(P, float).reshape(-1, 2)
    x, y = Q[:, 0], Q[:, 1]
    xn, yn = np.roll(x, -1), np.roll(y, -1)
    px, py = P[:, 0:1], P[:, 1:2]
    dy = np.where(yn - y == 0, EPS, yn - y)
    c = ((y > py) != (yn > py)) & (px < (xn - x) * (py - y) / dy + x)
    return (c.sum(1) % 2).astype(bool)


# ------------------------------------------------------------------------------------------------ curves

def _flat_enough(p0, p1, p2, p3, tol):
    d = p3 - p0
    L = np.hypot(*d)
    if L <= EPS:
        return max(np.hypot(*(p1 - p0)), np.hypot(*(p2 - p0))) <= tol
    n = np.array([-d[1], d[0]]) / L
    return max(abs((p1 - p0) @ n), abs((p2 - p0) @ n)) <= tol


def flatten_cubic(p0, p1, p2, p3, tol, depth=0):
    """Points after p0 of a cubic Bezier, subdivided until each piece's control polygon is within tol of its chord
    (the curve then lies within tol of the polyline)."""
    if depth >= 18 or _flat_enough(p0, p1, p2, p3, tol):
        return [p3]
    p01, p12, p23 = (p0 + p1) / 2, (p1 + p2) / 2, (p2 + p3) / 2
    p012, p123 = (p01 + p12) / 2, (p12 + p23) / 2
    m = (p012 + p123) / 2
    return flatten_cubic(p0, p01, p012, m, tol, depth + 1) + flatten_cubic(m, p123, p23, p3, tol, depth + 1)


def flatten_items(items, transform, tol):
    """Exact path items ('m'|'l'|'c'|'h', points) -> list of (subpath array, closed flag), after applying
    `transform` (a function on (k,2) arrays; must be affine so that Bezier control points map exactly)."""
    subs, cur, closed, start = [], [], False, None
    for op, pts in items:
        pts = [np.asarray(transform(np.asarray(p, float).reshape(1, 2))[0]) for p in pts]
        if op == 'm':
            if len(cur) > 0:
                subs.append((np.array(cur), closed))
            cur, closed, start = [pts[0]], False, pts[0]
        elif op == 'l':
            if not cur:
                cur, start = [pts[0]], pts[0]
            else:
                cur.append(pts[0])
        elif op == 'c':
            if not cur:
                cur = [pts[0]]
                start = pts[0]
            cur.extend(flatten_cubic(cur[-1], pts[0], pts[1], pts[2], tol))
        elif op == 'h':
            if cur:
                closed = True
                if np.hypot(*(cur[-1] - start)) > 1e-12:
                    cur.append(start)
                subs.append((np.array(cur), True))
                cur, closed = [], False
    if len(cur) > 0:
        subs.append((np.array(cur), closed))
    return subs


# ------------------------------------------------------------------------------------------------ polygons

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
    """Simple subject polygon intersected with a convex clip polygon (ccw): Sutherland-Hodgman. The area of the
    result is exact for any simple subject (degenerate connecting edges carry no area)."""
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


def _in_tri(p, a, b, c):
    d1 = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
    d2 = (c[0] - b[0]) * (p[1] - b[1]) - (c[1] - b[1]) * (p[0] - b[0])
    d3 = (a[0] - c[0]) * (p[1] - c[1]) - (a[1] - c[1]) * (p[0] - c[0])
    return d1 >= -EPS and d2 >= -EPS and d3 >= -EPS


def triangulate(P):
    """Ear-clipping triangulation of a simple polygon. Returns a list of ccw (3,2) arrays."""
    P = ccw(clean(P))
    n = len(P)
    if n < 3:
        return []
    if is_convex(P):
        return [np.array([P[0], P[i], P[i + 1]]) for i in range(1, n - 1)]
    if n > MAX_TRIANGULATE:
        raise ValueError(f'non-convex polygon with {n} vertices exceeds the supported size')
    idx = list(range(n))
    tris = []
    while len(idx) > 3:
        m = len(idx)
        for k in range(m):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % m]
            a, b, c = P[i0], P[i1], P[i2]
            if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) <= EPS:
                continue
            if any(_in_tri(P[j], a, b, c) for j in idx if j not in (i0, i1, i2)):
                continue
            tris.append(np.array([a, b, c]))
            idx.pop(k)
            break
        else:
            raise ValueError('polygon could not be triangulated (not simple)')
    tris.append(P[idx])
    return tris


def bbox_overlap(P, Q, pad=0.0):
    return not ((P[:, 0].max() + pad < Q[:, 0].min()) or (Q[:, 0].max() + pad < P[:, 0].min()) or
                (P[:, 1].max() + pad < Q[:, 1].min()) or (Q[:, 1].max() + pad < P[:, 1].min()))


def poly_inter_area(P, Q):
    """Exact intersection area of two simple polygons."""
    P, Q = ccw(P), ccw(Q)
    if not bbox_overlap(P, Q):
        return 0.0
    if is_convex(Q):
        return abs(area(clip_convex(P, Q)))
    if is_convex(P):
        return abs(area(clip_convex(Q, P)))
    small, big = (P, Q) if len(P) <= len(Q) else (Q, P)
    return float(sum(abs(area(clip_convex(big, t))) for t in triangulate(small)))


def _segments(P):
    return P, np.roll(P, -1, 0)


def _seg_seg_min_dist(A1, B1, A2, B2):
    """Minimum distance between every segment of set 1 and every segment of set 2 (0 if they intersect)."""
    def orient(a, b, c):
        return (b[..., 0] - a[..., 0]) * (c[..., 1] - a[..., 1]) - (b[..., 1] - a[..., 1]) * (c[..., 0] - a[..., 0])
    a, b = A1[:, None, :], B1[:, None, :]
    c, d = A2[None, :, :], B2[None, :, :]
    d1, d2, d3, d4 = orient(c, d, a), orient(c, d, b), orient(a, b, c), orient(a, b, d)
    cross = (np.sign(d1) * np.sign(d2) < 0) & (np.sign(d3) * np.sign(d4) < 0)
    m = np.minimum(np.minimum(seg_dist_matrix(A1, A2, B2), seg_dist_matrix(B1, A2, B2)),
                   np.minimum(seg_dist_matrix(A2, A1, B1).T, seg_dist_matrix(B2, A1, B1).T))
    return np.where(cross, 0.0, m)


def contact(P, Q, tol=CONTACT_TOL):
    """Do the boundaries of two closed polygons cross or come within tol of each other?"""
    if not bbox_overlap(P, Q, tol):
        return False
    A1, B1 = _segments(P)
    A2, B2 = _segments(Q)
    return bool((_seg_seg_min_dist(A1, B1, A2, B2) <= tol).any())


def self_intersects(P, tol=CONTACT_TOL):
    """Crossing or contact (within tol) between non-adjacent edges of a closed polygon."""
    n = len(P)
    if n < 4:
        return False
    A, B = _segments(P)
    D = _seg_seg_min_dist(A, B, A, B)
    i, j = np.triu_indices(n, 2)
    keep = ~((i == 0) & (j == n - 1))
    return bool((D[i[keep], j[keep]] <= tol).any())


class Region:
    """Exact filled region of one path under its fill rule ('nonzero' or 'evenodd').

    Representation: signed simple polygons [(polygon ccw, +1 | -1)] whose signed indicator sum is the region's
    indicator (faces of the contour nesting tree: a filled face is its contour minus its immediate children).
    `unsupported` is a reason string when the region cannot be computed exactly; such a region must not be used as
    evidence. Zero-area contours paint no area; they are kept in `degenerate` for distance checks."""

    def __init__(self, contours, rule='nonzero', tol=CONTACT_TOL):
        if rule not in ('nonzero', 'evenodd'):
            raise ValueError(rule)
        self.rule, self.signed, self.degenerate, self.contours, self.unsupported = rule, [], [], [], None
        for c in contours:
            Q = clean(c, closed=True)
            if len(Q) > MAX_VERTICES:
                self.unsupported = f'fill contour with {len(Q)} vertices exceeds the supported size'
                return
            if len(Q) >= 4 and self_intersects(Q, tol):   # before the area test: a bow-tie has zero signed area
                self.unsupported = 'self-intersecting or self-touching fill contour (fill-rule dependent region)'
                return
            if len(Q) >= 3 and abs(area(Q)) > EPS:
                self.contours.append(Q)
            elif len(Q):
                self.degenerate.append(Q)
        n = len(self.contours)
        parent = [None] * n
        try:
            for i in range(n):
                for j in range(i + 1, n):
                    Pi, Pj = self.contours[i], self.contours[j]
                    if not bbox_overlap(Pi, Pj, tol):
                        continue
                    if contact(Pi, Pj, tol):
                        ov = poly_inter_area(Pi, Pj)
                        if ov > 1e-9 * min(abs(area(Pi)), abs(area(Pj))):
                            self.unsupported = ('fill contours that cross or touch while overlapping (e.g. a tangent '
                                                'hole): region not computed')
                            return
                        continue          # adjacent: boundary contact only, disjoint interiors
            for i in range(n):
                best = None
                for j in range(n):
                    if i == j:
                        continue
                    Pi, Pj = self.contours[i], self.contours[j]
                    if abs(area(Pj)) > abs(area(Pi)) and bbox_overlap(Pi, Pj) and point_in_polygon(Pi[:1], Pj)[0] \
                            and not contact(Pi, Pj, tol):
                        if best is None or abs(area(Pj)) < abs(area(self.contours[best])):
                            best = j
                parent[i] = best
        except ValueError as e:
            self.unsupported = str(e)
            return
        sign = [1 if area(Q) > 0 else -1 for Q in self.contours]

        def chain(i):
            out = []
            while i is not None:
                out.append(i)
                i = parent[i]
            return out

        children = {i: [j for j in range(n) if parent[j] == i] for i in range(n)}
        for i in range(n):
            anc = chain(i)
            filled = (sum(sign[k] for k in anc) != 0) if rule == 'nonzero' else (len(anc) % 2 == 1)
            if filled:
                self.signed.append((ccw(self.contours[i]), 1))
                for k in children[i]:
                    self.signed.append((ccw(self.contours[k]), -1))

    @property
    def area(self):
        return float(sum(s * abs(area(P)) for P, s in self.signed))

    def inter(self, other: 'Region'):
        """Exact intersection area of two regions."""
        tot = 0.0
        for P, s in self.signed:
            for Q, t in other.signed:
                if bbox_overlap(P, Q):
                    tot += s * t * poly_inter_area(P, Q)
        return max(0.0, float(tot))

    def contains(self, pts):
        pts = np.asarray(pts, float).reshape(-1, 2)
        acc = np.zeros(len(pts))
        for P, s in self.signed:
            acc += s * point_in_polygon(pts, P)
        return acc > 0.5

    def boundary(self):
        """Closed polygons whose edges contain the region boundary."""
        return [P for P, _ in self.signed]

    def distance(self, pts):
        """Distance from points to the filled region (0 inside)."""
        pts = np.asarray(pts, float).reshape(-1, 2)
        if not self.signed:
            return np.full(len(pts), np.inf)
        d = np.min([polyline_dist(pts, P, closed=True) for P in self.boundary()], axis=0)
        return np.where(self.contains(pts), 0.0, d)

    @property
    def perimeter(self):
        return float(sum(perimeter(P) for P, _ in self.signed))


def union_area(regions):
    """Area of the union of regions that are pairwise interior-disjoint (caller checks disjointness)."""
    return float(sum(r.area for r in regions))


# ------------------------------------------------------------------------------------------------ alignment

def umeyama(src, dst):
    """Similarity (s, R, t) minimising |s R src + t - dst|^2 (proper rotation, no reflection)."""
    mu_s, mu_d = src.mean(0), dst.mean(0)
    S, D = src - mu_s, dst - mu_d
    U, sig, Vt = np.linalg.svd(D.T @ S / len(src))
    d = np.sign(np.linalg.det(U @ Vt)) or 1.0
    E = np.diag([1, d])
    R = U @ E @ Vt
    var = (S ** 2).sum() / len(src)
    s = float((sig * np.diag(E)).sum() / var) if var > 0 else 1.0
    return s, R, mu_d - s * R @ mu_s
