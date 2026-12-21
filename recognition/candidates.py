"""Candidate generation for inline two-port valve symbols.

Every inline valve in the Tenova legend (ball, globe, gate, butterfly, check,
plug) is closed by two equal, parallel port-end strokes whose spacing is a
fixed multiple of their length. Finding such pairs is independent of position,
scale and rotation, and fixes a canonical frame for classification:
origin at the symbol centre, x along the pipe axis (unit = port spacing),
y across it (unit = end-stroke length).

Pairs are proposals only; whether a pair is a valve is decided by the classifier.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np


@dataclass
class Frame:
    center: np.ndarray   # page coordinates
    u: np.ndarray        # unit vector along the pipe axis
    n: np.ndarray        # unit normal (u rotated +90 deg in page coordinates)
    width: float         # port spacing
    height: float        # end-stroke length
    ends: np.ndarray     # (2, 4) the two end segments (or the facing pipe endpoints for pipe-gap frames)
    generators: tuple = ('end_pair',)
    height_estimated: bool = False

    @property
    def ratio(self):
        return self.width / self.height

    @property
    def angle(self):
        """Axis angle in degrees, folded into [0, 180)."""
        return float(np.degrees(np.arctan2(self.u[1], self.u[0])) % 180)

    @property
    def orientation(self):
        a = self.angle
        if a < 2 or a > 178:
            return 'horizontal'
        if abs(a - 90) < 2:
            return 'vertical'
        return 'rotated'

    def to_canonical(self, pts):
        d = np.asarray(pts, float) - self.center
        return np.stack([d @ self.u / self.width, d @ self.n / self.height], axis=-1)

    def to_page(self, pts):
        p = np.asarray(pts, float)
        return self.center + p[..., :1] * self.width * self.u + p[..., 1:2] * self.height * self.n

    def ports(self):
        """Connection-port page coordinates (canonical (-0.5, 0) and (0.5, 0))."""
        return self.to_page(np.array([[-.5, 0.], [.5, 0.]]))

    def bbox(self):
        e = self.ends.reshape(-1, 2)
        return [float(e[:, 0].min()), float(e[:, 1].min()), float(e[:, 0].max()), float(e[:, 1].max())]

    def search_box(self, margin=0.6):
        corners = self.to_page(np.array([[-margin, -margin], [margin, -margin], [margin, margin], [-margin, margin]]))
        return (*corners.min(0), *corners.max(0))


DEFAULTS = dict(end_ratio=(1.3, 2.2), end_length=(4.0, 40.0), length_tol=0.06, parallel_tol=0.002, perp_tol=0.03)


def merge_collinear(S, tol=0.02, cos_tol=1e-4):
    """Strokes exported as several collinear pieces joined end to end, merged into one segment each.

    Returns only the merged strokes (two or more pieces); the input pieces are left as they are. Pieces must share
    an endpoint (within tol, PDF points) and have the same direction; overlapping or gapped pieces are not merged."""
    if len(S) < 2:
        return np.zeros((0, 4))
    v = S[:, 2:] - S[:, :2]
    L = np.hypot(v[:, 0], v[:, 1])
    ok = L > 1e-6
    d = np.zeros_like(v)
    d[ok] = v[ok] / L[ok, None]
    flip = (d[:, 0] < -1e-9) | ((np.abs(d[:, 0]) <= 1e-9) & (d[:, 1] < 0))
    A = np.where(flip[:, None], S[:, 2:], S[:, :2])
    B = np.where(flip[:, None], S[:, :2], S[:, 2:])
    d = np.where(flip[:, None], -d, d)
    key = lambda p: (int(round(p[0] / tol)), int(round(p[1] / tol)))
    starts = defaultdict(list)
    for i in np.where(ok)[0]:
        starts[key(A[i])].append(i)

    def nxt(i):
        hits = [j for j in starts.get(key(B[i]), ()) if j != i and 1 - d[j] @ d[i] <= cos_tol]
        return hits[0] if len(hits) == 1 else None
    has_prev = set()
    for i in np.where(ok)[0]:
        j = nxt(i)
        if j is not None:
            has_prev.add(j)
    out = []
    for i in np.where(ok)[0]:
        if i in has_prev:
            continue
        end, n, j, seen = B[i], 1, nxt(i), {i}
        while j is not None and j not in seen:
            seen.add(j)
            end, n, j = B[j], n + 1, nxt(j)
        if n > 1:
            out.append((*A[i], *end))
    return np.array(out, float).reshape(-1, 4)


def generate(prims, end_ratio=DEFAULTS['end_ratio'], end_length=DEFAULTS['end_length'],
             length_tol=DEFAULTS['length_tol'], parallel_tol=DEFAULTS['parallel_tol'], perp_tol=DEFAULTS['perp_tol'],
             merge_pieces=True):
    """Return Frames for every pair of equal, parallel, facing segments with spacing/length in end_ratio.
    merge_pieces: also consider end strokes drawn as collinear pieces joined end to end (merge_collinear)."""
    S = prims.segments
    if merge_pieces and len(S):
        M = merge_collinear(S)
        if len(M):
            S = np.vstack([S, M])
    if not len(S):
        return []
    v = S[:, 2:] - S[:, :2]
    L = np.hypot(v[:, 0], v[:, 1])
    mid = (S[:, :2] + S[:, 2:]) / 2
    idx = np.where((L >= end_length[0]) & (L <= end_length[1]))[0]
    if not len(idx):
        return []
    dirs = v[idx] / L[idx, None]
    cell = end_length[1] * end_ratio[1]
    grid = defaultdict(list)
    for j, i in enumerate(idx):
        grid[(int(mid[i, 0] // cell), int(mid[i, 1] // cell))].append(j)
    cells = {key: np.array(v) for key, v in grid.items()}
    cm = mid[idx]
    Lk = L[idx]
    frames, seen = [], set()
    for j, i in enumerate(idx):
        gx, gy = int(mid[i, 0] // cell), int(mid[i, 1] // cell)
        K = [cells[c] for c in ((gx + dx, gy + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)) if c in cells]
        K = np.concatenate(K)
        K = K[K > j]
        if not len(K):
            continue
        # vectorised tests, identical to the pairwise definitions
        K = K[np.abs(Lk[K] - L[i]) <= length_tol * np.maximum(Lk[K], L[i])]
        K = K[1 - np.abs(dirs[K] @ dirs[j]) <= parallel_tol]
        if not len(K):
            continue
        d = cm[K] - mid[i]
        dist = np.hypot(d[:, 0], d[:, 1])
        h = (L[i] + Lk[K]) / 2
        ok = (dist >= end_ratio[0] * h) & (dist <= end_ratio[1] * h) & (np.abs(d @ dirs[j]) <= perp_tol * dist)
        for k in K[ok]:
            i2 = idx[k]
            dk = mid[i2] - mid[i]
            dist_k = float(np.hypot(*dk))
            key = (round(mid[i, 0] + mid[i2, 0], 1), round(mid[i, 1] + mid[i2, 1], 1), round(dist_k, 1))
            if key in seen:   # duplicated strokes (same geometry drawn twice)
                continue
            seen.add(key)
            u = dk / dist_k
            if u[0] < -1e-9 or (abs(u[0]) <= 1e-9 and u[1] < 0):  # canonical direction: left->right / top->bottom
                u, a, b = -u, i2, i
            else:
                a, b = i, i2
            frames.append(Frame(center=(mid[i] + mid[i2]) / 2, u=u, n=np.array([-u[1], u[0]]),
                                width=dist_k, height=(L[i] + L[i2]) / 2, ends=S[[a, b]]))
    return frames


def generate_pipe_gaps(prims, pipe_layers=(), gap=(8.0, 40.0), perp_tol=0.3, min_pipe=6.0, default_ratio=1.5):
    """Second candidate generator: two collinear pipe segments whose facing endpoints leave a gap.

    An inline valve interrupts its pipeline, and pipe segments end exactly at the symbol's ports. The gap length
    gives the port spacing; the end-stroke length (height) is taken from perpendicular strokes that pass through
    both gap endpoints, or estimated from the legend ratio when there are none.
    """
    S, lay = prims.segments, prims.seg_layer
    if not len(S):
        return []
    pipe = np.array([str(l) in pipe_layers for l in lay]) if pipe_layers else np.ones(len(S), bool)
    v = S[:, 2:] - S[:, :2]
    L = np.hypot(v[:, 0], v[:, 1])
    idx = np.where(pipe & (L >= min_pipe))[0]
    ends = []   # (point, outward direction)
    for i in idx:
        d = v[i] / L[i]
        ends.append((S[i, 2:], d))
        ends.append((S[i, :2], -d))
    if not ends:
        return []
    P = np.array([e[0] for e in ends])
    D = np.array([e[1] for e in ends])
    cell = gap[1]
    grid = defaultdict(list)
    for k, p in enumerate(P):
        grid[(int(p[0] // cell), int(p[1] // cell))].append(k)
    # short strokes usable as end strokes
    sv = S[:, 2:] - S[:, :2]
    sl = np.hypot(sv[:, 0], sv[:, 1])
    short = np.where((sl > 3) & (sl < 45))[0]
    frames, seen = [], set()
    for a in range(len(P)):
        gx, gy = int(P[a, 0] // cell), int(P[a, 1] // cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for b in grid.get((gx + dx, gy + dy), ()):
                    if b <= a:
                        continue
                    if D[a] @ D[b] > -0.999:          # must point at each other
                        continue
                    w = P[b] - P[a]
                    g = float(np.hypot(*w))
                    if not (gap[0] <= g <= gap[1]) or w @ D[a] < 0:
                        continue
                    if abs(D[a][0] * w[1] - D[a][1] * w[0]) > perp_tol:   # collinear
                        continue
                    key = (round(P[a, 0] + P[b, 0], 1), round(P[a, 1] + P[b, 1], 1))
                    if key in seen:
                        continue
                    seen.add(key)
                    u = w / g
                    pa, pb = P[a], P[b]
                    if u[0] < -1e-9 or (abs(u[0]) <= 1e-9 and u[1] < 0):
                        u, pa, pb = -u, pb, pa
                    n = np.array([-u[1], u[0]])
                    # perpendicular strokes through each gap end -> end-stroke length
                    hs = []
                    sd = sv[short] / sl[short, None]
                    perp = np.abs(sd @ u) <= 0.05
                    for p in (pa, pb):
                        q0, q1 = S[short, :2] - p, S[short, 2:] - p
                        on = perp & (np.abs(q0 @ u) <= 0.3) & (np.abs(q1 @ u) <= 0.3)
                        t0, t1 = np.minimum(q0 @ n, q1 @ n), np.maximum(q0 @ n, q1 @ n)
                        through = on & (t0 < -0.3 * sl[short]) & (t1 > 0.3 * sl[short])
                        hs.append(float(sl[short][through].max()) if through.any() else 0.0)
                    est = not (hs[0] and hs[1] and abs(hs[0] - hs[1]) < 0.1 * max(hs))
                    h = g / default_ratio if est else (hs[0] + hs[1]) / 2
                    seg = lambda p: np.concatenate([p - n * h / 2, p + n * h / 2])
                    frames.append(Frame(center=(pa + pb) / 2, u=u, n=n, width=g, height=h,
                                        ends=np.stack([seg(pa), seg(pb)]), generators=('pipe_gap',),
                                        height_estimated=est))
    return frames


def merge(primary, secondary, tol=0.25):
    """Union of two frame lists; frames describing the same symbol keep the primary geometry, both generators."""
    out = list(primary)
    for f in secondary:
        hit = next((p for p in out if np.hypot(*(p.center - f.center)) < tol * max(p.width, f.width)
                    and abs(p.width - f.width) < 0.2 * max(p.width, f.width)), None)
        if hit is not None:
            hit.generators = tuple(sorted(set(hit.generators) | set(f.generators)))
        else:
            out.append(f)
    return out
