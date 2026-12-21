"""Supplementary R2 raster audit of fill regions and stroke centre lines.
Not a proof of ownership or a saved-PDF verifier. No tolerance inflation.
"""
import numpy as np
from PIL import Image, ImageDraw
from . import geometry_exact as G


def disk_dilate(mask, radius):
    """Euclidean pixel-centre dilation, rounded down, with no wraparound."""
    k = int(np.floor(radius))
    h, w = mask.shape
    padded = np.pad(mask, k)
    result = np.zeros_like(mask)
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            if dx*dx + dy*dy <= radius*radius:
                result |= padded[k+dy:k+dy+h, k+dx:k+dx+w]
    return result


def audit_masks(expected, removed, radius_pt, tolerance_pt, px=32):
    """removed: iterable of (local subpaths, fill rule or None).
    Each subpath is (points, closed). Filled paths represent fill support,
    not physical stroke widths, consistent with the R2 template contract.
    """
    if not np.isfinite([radius_pt, tolerance_pt, px]).all() or radius_pt <= 0 or tolerance_pt < 0 or px <= 0:
        raise ValueError('invalid raster parameters')
    n = int(np.ceil(2*radius_pt*px))
    if n > 4096 or tolerance_pt*px > 64:
        raise ValueError('raster audit exceeds supported bounds')
    removed = list(removed)
    shape = (n,n)
    def draw(P, fill=False):
        P = np.asarray(P, float)
        if not np.isfinite(P).all() or np.any(np.abs(P) >= radius_pt):
            raise ValueError('geometry outside raster canvas')
        img = Image.new('L', shape, 0)
        d = ImageDraw.Draw(img)
        pts = [tuple(v) for v in (P+radius_pt)*px]
        if fill and len(pts)>=3:
            d.polygon(pts, fill=255)
        elif len(pts)>=2:
            d.line(pts, fill=255, width=1)
        return np.asarray(img)>0
    def region(positive, negative):
        count = np.zeros(shape, dtype=np.int32)
        for P in positive:
            count += draw(P, True)
        for P in negative:
            count -= draw(P, True)
        return count > 0
    T = np.zeros(shape, bool)
    C = np.zeros(shape, bool)
    X = np.zeros(shape, bool)
    fills = expected['fills']
    holes = expected.get('holes', [[] for _ in fills])
    if len(fills)!=len(holes):
        raise ValueError('mismatched template fill groups')
    for pos, neg in zip(fills, holes):
        T |= region(pos, neg)
    for P in expected['strokes']:
        C |= draw(P)
    T |= C
    for subs, rule in removed:
        if rule is not None:
            r = G.Region([P for P, _ in subs], rule)
            if r.unsupported:
                raise ValueError(r.unsupported)
            X |= region([P for P,s in r.signed if s>0], [P for P,s in r.signed if s<0])
        else:
            for P, closed in subs:
                X |= draw(np.vstack([P,P[:1]]) if closed else P)
    allowed = disk_dilate(T, tolerance_pt*px)
    outside = int((X & ~allowed).sum())
    covered = float((C & disk_dilate(X,tolerance_pt*px)).sum()/max(1,C.sum())) if C.any() else 1.0
    # Fill coverage is supplementary; the existing vector checks remain mandatory.
    fill_covered = float((T & disk_dilate(X,tolerance_pt*px)).sum()/max(1,T.sum()))
    from .vector_support import contains_support
    continuous_ok = contains_support(expected, removed, tolerance_pt)
    return bool(continuous_ok and T.any() and X.any() and outside==0 and covered>=.9 and fill_covered>=.9), (int(X.sum()),outside,covered,fill_covered)


def audit_paths(expected, removed, frame, tolerance_pt, px=32):
    """The same continuous/raster gate for reference selection and saved-file audit.

    Expected geometry is independently supplied by the approved template pose;
    only removed paths are converted from page to local coordinates here.
    """
    from . import template_library as TL, ownership
    paths = [(TL.subpaths_of(o, lambda P: ownership._local(frame, P), tol=1/(8*px)),
              TL.fill_rule(o.paint) if o.filled else None) for o in removed]
    radius = max(frame.width, frame.height)/2 + 2
    return audit_masks(expected, paths, radius, tolerance_pt, px)
