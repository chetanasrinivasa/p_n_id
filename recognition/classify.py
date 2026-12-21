"""Classification in the canonical frame by rendered-template comparison.

Candidate primitives are mapped into the canonical frame (see candidates.Frame)
and rasterised with a fixed stroke width, which removes position, scale,
rotation, aspect and stroke-width differences. The raster is compared with each
library reference raster using a tolerance-dilated F1 score:

    precision = candidate ink explained by the template
    recall    = template ink present in the candidate
    score     = 2PR / (P + R)

Filled versus hollow centres, bowtie versus single diagonal, and extra strokes
(e.g. actuator stems) all change the score, so similar symbols separate without
class-specific code. The best class is accepted only above `accept` and ahead of
the runner-up by `margin`; otherwise the candidate is ambiguous or unknown.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

GX, GY = 96, 64          # canvas pixels
XR, YR = 0.56, 0.62      # canonical half-extent rendered (x: port spacing units, y: end-length units)
STROKE = 2
TOL = 3                  # dilation radius (pixels) for tolerance


def _px(pts):
    p = np.asarray(pts, float)
    return np.stack([(p[..., 0] + XR) / (2 * XR) * GX, (p[..., 1] + YR) / (2 * YR) * GY], axis=-1)


def rasterize(segments, fills=()):
    """segments: (N, 4) canonical coords; fills: list of (M, 2) canonical polygons.

    Returns bool (2, GY, GX): channel 0 strokes, channel 1 solid (filled) areas.
    """
    stroke, solid = Image.new('L', (GX, GY), 0), Image.new('L', (GX, GY), 0)
    ds, df = ImageDraw.Draw(stroke), ImageDraw.Draw(solid)
    for poly in fills:
        p = np.asarray(poly, float)
        if len(p) >= 3 and not ((p[:, 0] > XR).all() or (p[:, 0] < -XR).all() or (p[:, 1] > YR).all()
                                or (p[:, 1] < -YR).all()):
            df.polygon([tuple(x) for x in _px(p).tolist()], fill=255, outline=255)
    S = np.asarray(segments, float).reshape(-1, 4)
    if len(S):
        x0, y0, x1, y1 = S.T   # drop segments entirely off-canvas on one side
        off = ((x0 > XR) & (x1 > XR)) | ((x0 < -XR) & (x1 < -XR)) | ((y0 > YR) & (y1 > YR)) | ((y0 < -YR) & (y1 < -YR))
        S = S[~off]
        a, b = _px(S[:, :2]).tolist(), _px(S[:, 2:]).tolist()
        for pa, pb in zip(a, b):
            ds.line([tuple(pa), tuple(pb)], fill=255, width=STROKE)
    return np.stack([np.asarray(stroke) > 0, np.asarray(solid) > 0])


_DISK = [(dy, dx) for dy in range(-TOL, TOL + 1) for dx in range(-TOL, TOL + 1) if dx * dx + dy * dy <= TOL * TOL]


def dilate(m):
    out = np.zeros_like(m)
    H, W = m.shape[-2:]
    for dy, dx in _DISK:
        out[..., max(dy, 0):H + min(dy, 0), max(dx, 0):W + min(dx, 0)] |= \
            m[..., max(-dy, 0):H - max(dy, 0), max(-dx, 0):W - max(dx, 0)]
    return out


MIN_SOLID = 12   # pixels; smaller solid areas are treated as absent


def combined(cand, cand_dil, tmpl, tmpl_dil):
    """Stroke F1 scaled by solid-channel agreement. Returns (score, stroke_precision, stroke_recall, solid_factor)."""
    s, p, r = f1(cand[0], cand_dil[0], tmpl[0], tmpl_dil[0])
    has_c, has_t = cand[1].sum() >= MIN_SOLID, tmpl[1].sum() >= MIN_SOLID
    if not has_c and not has_t:
        solid = 1.0
    elif has_c != has_t:
        solid = 0.5       # filled versus hollow/empty: strong penalty
    else:
        solid = 0.5 + 0.5 * f1(cand[1], cand_dil[1], tmpl[1], tmpl_dil[1])[0]
    return s * solid, p, r, solid


def f1(cand, cand_dil, tmpl, tmpl_dil):
    nc, nt = cand.sum(), tmpl.sum()
    if not nc or not nt:
        return 0.0, 0.0, 0.0
    p = (cand & tmpl_dil).sum() / nc
    r = (tmpl & cand_dil).sum() / nt
    return (2 * p * r / (p + r) if p + r else 0.0), float(p), float(r)


def variants(mask, mirror):
    """Raster variants permitted by the symbol definition: identity and 180 deg; plus mirrors if allowed."""
    out = {'0': mask, '180': mask[:, ::-1, ::-1]}
    if mirror:
        out['mirror-y'] = mask[:, ::-1, :]
        out['mirror-x'] = mask[:, :, ::-1]
    return out


def canonical_primitives(prims, frame):
    S = prims.segments
    segs = np.concatenate([frame.to_canonical(S[:, :2]), frame.to_canonical(S[:, 2:])], axis=1) if len(S) else S
    fills = [frame.to_canonical(f) for f in prims.fills]
    return segs, fills


def score_all(cand_mask, library):
    """Best score per library class over permitted transforms."""
    cd = dilate(cand_mask)
    scores = {}
    for sym in library.symbols:
        best = (0.0, 0.0, 0.0, 0.0, '0')
        for name, (t, td) in sym.variants().items():
            s, p, r, sol = combined(cand_mask, cd, t, td)
            if s > best[0]:
                best = (s, p, r, sol, name)
        scores[sym.type] = {'score': round(float(best[0]), 4), 'stroke_precision': round(best[1], 4),
                            'stroke_recall': round(best[2], 4), 'solid_agreement': round(best[3], 4),
                            'transform': best[4]}
    return scores


def decide(scores, library, accept, margin):
    ranked = sorted(scores.items(), key=lambda kv: -kv[1]['score'])
    (best, bs), (second, ss) = ranked[0], ranked[1] if len(ranked) > 1 else (None, {'score': 0.0})
    status = 'unknown'
    if bs['score'] >= accept:
        status = 'classified' if bs['score'] - ss['score'] >= margin else 'ambiguous'
    sym = library.by_type[best]
    if status == 'classified' and not sym.supported:
        status = 'rejected_lookalike'   # confidently a reference negative (e.g. check valve)
    return {'best': best, 'score': bs['score'], 'runner_up': second, 'runner_up_score': ss['score'],
            'margin': round(bs['score'] - ss['score'], 4), 'status': status, 'transform': bs['transform']}
