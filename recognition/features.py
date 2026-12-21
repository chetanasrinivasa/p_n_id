"""Topological feature descriptors measured in the canonical frame.

The legend distinguishes inline valves by topology, not exact proportions:
bowtie vs single disc line, hollow ring vs filled centre, arrowhead at one end,
extra strokes, actuator stem, pipe connections at the ports. Project drawings
reuse that topology with different block proportions (e.g. compact 1-1/2" ball
valves), so these features generalise where exact templates do not. Each
symbol's expected signature is stored in the library and checked against its
own legend reference (tests).

Measurements are fractions in [0, 1] sampled on the canonical raster
(classify.rasterize) with page-isotropic radii, so circles stay circles; stem
and port connection are measured on the vector segments.
"""
from __future__ import annotations

import numpy as np

from . import classify

NAMES = ('bowtie', 'line_through', 'center_solid', 'ring', 'end_solid', 'residual', 'stem', 'port_connected')

_CORNERS = np.array([(-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)])
_T = np.linspace(.3, .85, 24)
_HALF = (_CORNERS[:, None, :] * _T[None, :, None])                       # (4, 24, 2) centre -> corner
_THETA = np.radians(np.arange(0, 180, 4))
_RADII_LINE = np.linspace(.18, .42, 10)
_ANG = np.linspace(0, 2 * np.pi, 48, endpoint=False)
_RADII_RING = np.linspace(.2, .55, 36)
_g = np.linspace(-1, 1, 9)
_DISK = np.stack(np.meshgrid(_g, _g), -1).reshape(-1, 2)
_DISK = _DISK[np.hypot(*_DISK.T) <= 1] * .14
_YY, _XX = np.mgrid[0:classify.GY, 0:classify.GX]
_CX = (_XX + .5) / classify.GX * 2 * classify.XR - classify.XR
_CY = (_YY + .5) / classify.GY * 2 * classify.YR - classify.YR
_INSIDE = (np.abs(_CX) <= .5) & (np.abs(_CY) <= .5)


def _sample(mask, pts):
    """Boolean ink lookup for canonical points of any shape (..., 2); off-canvas = False."""
    q = np.round(classify._px(pts)).astype(int)
    ok = (q[..., 0] >= 0) & (q[..., 0] < mask.shape[1]) & (q[..., 1] >= 0) & (q[..., 1] < mask.shape[0])
    out = np.zeros(q.shape[:-1], bool)
    out[ok] = mask[q[..., 1][ok], q[..., 0][ok]]
    return out


def _explained(k):
    """Pixels explained by an ideal valve body: end strokes, four half-diagonals and a centre ring/disc."""
    m = np.zeros((classify.GY, classify.GX), bool)
    pts = [np.stack([np.full(60, x), np.linspace(-.5, .5, 60)], 1) for x in (-.5, .5)]
    pts += [c * np.linspace(0, 1, 60)[:, None] for c in _CORNERS]
    q = np.round(classify._px(np.vstack(pts))).astype(int)
    ok = (q[:, 0] >= 0) & (q[:, 0] < classify.GX) & (q[:, 1] >= 0) & (q[:, 1] < classify.GY)
    m[q[ok, 1], q[ok, 0]] = True
    return classify.dilate(m[None])[0] | (np.hypot(_CX * k, _CY) <= .58)


def port_connections(segs, tol=0.12):
    return sum(port_flags(segs, tol))


def port_flags(segs, tol=0.12):
    """Number of ports (canonical (+-0.5, 0)) touched by geometry other than the end stroke itself:
    a pipe leaving along the axis, or an adjacent fitting/equipment edge passing through the port."""
    S = np.asarray(segs, float).reshape(-1, 4)
    flags = []
    for sx in (-.5, .5):
        if not len(S):
            flags.append(False)
            continue
        x0, y0, x1, y1 = S.T
        # The end stroke itself (collinear and within its own extent) is not a connection; a longer collinear
        # edge of an adjacent fitting/equipment that the valve is mounted against is.
        end_stroke = ((np.abs(x0 - sx) < .03) & (np.abs(x1 - sx) < .03) &
                      (np.maximum(np.abs(y0), np.abs(y1)) < .6))
        # distance from the port point to each segment (canonical units)
        p = np.array([sx, 0.0])
        a, b = S[:, :2], S[:, 2:]
        ab = b - a
        t = np.clip(((p - a) * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-12), 0, 1)
        dist = np.hypot(*(a + t[:, None] * ab - p).T)
        flags.append(bool(((dist < tol) & ~end_stroke).any()))
    return flags


def measure(mask, frame, local_segments_canonical):
    """mask: (2, GY, GX) canonical raster; frame: candidates.Frame; local_segments_canonical: (N, 4)."""
    stroke, solid = mask
    sd = classify.dilate(stroke[None])[0]
    k = frame.width / frame.height            # a page length r spans r/W in x and r/H in y
    half = _sample(sd, _HALF).mean(1)
    bowtie = float(np.sort(half)[1])          # 2nd-weakest of four: needs >= 3 of 4 present
    d = np.stack([np.cos(_THETA) / k, np.sin(_THETA)], 1)
    d /= np.hypot(d[:, 0] * k, d[:, 1])[:, None]
    pts = _RADII_LINE[None, :, None] * d[:, None, :]                    # (angles, radii, 2)
    line_through = float(np.minimum(_sample(sd, pts).mean(1), _sample(sd, -pts).mean(1)).max())
    center_solid = float(_sample(solid, _DISK * np.array([1 / k, 1])).mean())
    ring_pts = np.stack([np.cos(_ANG)[None] * _RADII_RING[:, None] / k, np.sin(_ANG)[None] * _RADII_RING[:, None]], -1)
    # Ring uses a 1-pixel tolerance: with the 3-pixel line tolerance, several radial strokes (e.g. a three-way
    # valve) would cover a small circle and fake a ring.
    s1 = stroke.copy()
    s1[1:] |= stroke[:-1]; s1[:-1] |= stroke[1:]; s1[:, 1:] |= stroke[:, :-1]; s1[:, :-1] |= stroke[:, 1:]
    ring = float(_sample(s1, ring_pts).mean(1).max())
    xs = _CX[solid]
    end_solid = float((np.abs(xs) > .22).mean()) if solid.sum() >= classify.MIN_SOLID else 0.0
    s_in = stroke & _INSIDE
    residual = float((s_in & ~_explained(k)).sum() / max(s_in.sum(), 1))
    S = np.asarray(local_segments_canonical, float).reshape(-1, 4)
    stem = 0.0
    if len(S):
        near_axis = (np.abs(S[:, 0]) < .1) & (np.abs(S[:, 2]) < .1)
        lo, hi = np.minimum(S[:, 1], S[:, 3]), np.maximum(S[:, 1], S[:, 3])
        reaches = np.minimum(np.abs(S[:, 1]), np.abs(S[:, 3])) < .35
        stem = float((near_axis & reaches & ((lo < -.6) | (hi > .6))).any())
    pflags = port_flags(S)
    ports = sum(pflags)
    return {'bowtie': round(bowtie, 3), 'line_through': round(line_through, 3),
            'center_solid': round(center_solid, 3), 'ring': round(ring, 3), 'end_solid': round(end_solid, 3),
            'residual': round(residual, 3), 'stem': stem, 'port_connected': float(ports > 0), 'ports': ports,
            'port_flags': pflags}


def match_signature(feats, signature, band):
    """signature: {feature: 'high'|'low'[@band]}. Returns (all_satisfied, uncertain, confidence 0-1)."""
    ok, uncertain, conf = True, False, 1.0
    for name, want in signature.items():
        v = feats[name]
        want, _, band_key = want.partition('@')   # e.g. 'low@ring_gate' uses band 'ring_gate'
        lo, hi = band.get(band_key or name, (0.35, 0.65))
        if want == 'high':
            if v < lo:
                ok = False
            elif v < hi:
                uncertain = True
            c = min(1.0, max(0.0, (v - lo) / max(1 - lo, 1e-6)))
        else:
            if v > hi:
                ok = False
            elif v > lo:
                uncertain = True
            c = min(1.0, max(0.0, (hi - v) / max(hi, 1e-6)))
        conf = min(conf, c)
    return ok, uncertain, round(conf, 3)


def decide(feats, lib):
    """Match feature values against every library signature and negative rule.

    classified: exactly one signature satisfied with no feature in its uncertain band
    ambiguous:  satisfied only with uncertain features, or several signatures satisfied
    rejected_lookalike: only reference negatives / negative rules matched
    unknown:    nothing satisfied (never forced into a class)
    """
    band = lib.config['classifier']['feature_bands']
    common = lib.config['classifier'].get('common_signature', {})
    hits = []
    for sym in lib.symbols:
        if sym.signature:
            ok, unc, conf = match_signature(feats, {**common, **sym.signature}, band)
            if ok:
                hits.append({'type': sym.type, 'supported': sym.supported, 'uncertain': unc, 'confidence': conf})
    for rule in lib.config.get('negative_rules', []):
        ok, unc, conf = match_signature(feats, rule['signature'], band)
        if ok:
            hits.append({'type': rule['name'], 'supported': False, 'uncertain': unc, 'confidence': conf})
    hits.sort(key=lambda h: (not h['uncertain'], h['confidence']), reverse=True)
    if not hits:
        return {'best': 'unknown', 'status': 'unknown', 'confidence': 0.0, 'matches': []}
    top = hits[0]
    if len(hits) > 1 or top['uncertain']:
        status = 'ambiguous'
    else:
        status = 'classified' if top['supported'] else 'rejected_lookalike'
    if status == 'ambiguous' and not any(h['supported'] for h in hits):
        status = 'rejected_lookalike'   # only negatives matched: never promote to a valve class
    return {'best': top['type'], 'status': status, 'confidence': top['confidence'],
            'matches': [h['type'] for h in hits]}
