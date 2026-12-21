"""Continuous support containment for flattened paths; supplementary, not ownership proof."""
import numpy as np
from . import geometry_exact as G


def contains_support(expected, removed, tolerance):
    try:
        from shapely.geometry import LineString, Polygon
        from shapely.ops import unary_union, polygonize
        from shapely.errors import GEOSException
    except ImportError as exc:
        raise ValueError('continuous support audit requires Shapely >= 2') from exc

    def line(p, closed=False):
        p = np.asarray(p, float)
        if closed:
            p = np.vstack([p, p[:1]])
        return LineString(p)

    def region(pos, neg):
        # Signed faces preserve nested islands and overlapping positive contours.
        polys = [(Polygon(p), s) for group, s in ((pos, 1), (neg, -1)) for p in group]
        if any(not p.is_valid or p.is_empty for p, _ in polys):
            raise ValueError('invalid continuous fill contour')
        faces = polygonize(unary_union([p.boundary for p, _ in polys]))
        return unary_union([f for f in faces if sum(s for p,s in polys if p.covers(f.representative_point())) > 0])

    try:
        fills = expected['fills']
        holes = expected.get('holes', [[] for _ in fills])
        target = unary_union([line(p) for p in expected['strokes']] + [region(p,h) for p,h in zip(fills,holes)])
        if target.is_empty or not target.is_valid:
            return False
        # Round buffer chords are inscribed; never enlarge the nominal tolerance.
        # Small inward numerical margin; exact boundary cases may refuse safely.
        allowed = target.buffer(max(0., tolerance - 1e-9), quad_segs=64) if tolerance else target
        for subs, rule in removed:
            if rule is None:
                parts = [line(p,c) for p,c in subs]
            else:
                r = G.Region([p for p,_ in subs], rule)
                if r.unsupported:
                    raise ValueError(r.unsupported)
                parts = [region([p for p,s in r.signed if s>0], [p for p,s in r.signed if s<0])]
            if any(not p.is_valid or (not p.is_empty and not allowed.covers(p)) for p in parts):
                return False
        return True
    except GEOSException as exc:
        raise ValueError('continuous support geometry failed') from exc
