"""Raster-only classification of a rendered region (post-correction verification).

A DEMO correction is a graphical overlay: the original butterfly vectors stay
underneath, so vector extraction of the corrected PDF still "sees" a butterfly.
What a reader sees is the rendered page. This module classifies a region from
its rendering alone: the page is rasterised, dark pixels are sampled into the
same canonical frame used for vector candidates, and the same feature
signatures and templates are applied. No vector geometry of the rendered
document is read.

Raster stand-ins for the vector-only features: port connection is sampled on
the pipe axis just outside each port; the actuator stem is sampled on the
symbol's normal axis above and below the body.
"""
from __future__ import annotations

import fitz
import numpy as np

from . import classify, features
from .candidates import Frame

ZOOM = 10      # render scale; 1 px = 0.1 pt
DARK = 128


def frame_from_candidate(c):
    """Canonical frame of a recognised candidate (center, axis angle, port spacing, end length)."""
    a = np.radians(c.get('angle_deg', 0.0))
    u = np.array([np.cos(a), np.sin(a)])
    n = np.array([-u[1], u[0]])
    sc = c.get('scale') or {}
    x0, y0, x1, y1 = c['bbox']
    width = sc.get('port_spacing') or (x1 - x0 if abs(u[0]) > abs(u[1]) else y1 - y0)
    height = sc.get('end_length') or (y1 - y0 if abs(u[0]) > abs(u[1]) else x1 - x0)
    return Frame(np.asarray(c['center'], float), u, n, float(width), float(height), np.zeros((2, 4)))


def _render(page, frame, margin=1.6):
    clip = fitz.Rect(frame.search_box(margin)) & page.rect
    pix = page.get_pixmap(matrix=fitz.Matrix(ZOOM, ZOOM), clip=clip, alpha=False, colorspace=fitz.csGRAY)
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
    return img < DARK, clip


def _erode(m, r):
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                out &= np.roll(np.roll(m, dy, 0), dx, 1)
    return out


def _lookup(dark, clip, frame, canon):
    """Max-pool ink of the rendered image at canonical points (..., 2) using a 3x3 sub-grid per point."""
    px = 2 * classify.XR * frame.width / classify.GX / 3      # sub-sample offsets (page units, x)
    py = 2 * classify.YR * frame.height / classify.GY / 3
    pts = frame.to_page(canon)
    out = np.zeros(canon.shape[:-1], bool)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            q = pts + frame.u * i * px + frame.n * j * py
            c = np.round((q[..., 0] - clip.x0) * ZOOM).astype(int)
            r = np.round((q[..., 1] - clip.y0) * ZOOM).astype(int)
            ok = (c >= 0) & (c < dark.shape[1]) & (r >= 0) & (r < dark.shape[0])
            v = np.zeros_like(out)
            v[ok] = dark[r[ok], c[ok]]
            out |= v
    return out


def classify_rendered(page, frame, lib):
    """Classify the rendered symbol in `frame` on `page` (a fitz.Page) from pixels only."""
    dark, clip = _render(page, frame)
    # strokes are ~0.5 pt (5 px); a 4 px erosion leaves only filled areas
    solid = _erode(dark, 4)
    canon = np.stack([features._CX, features._CY], -1)
    mask = np.stack([_lookup(dark, clip, frame, canon), _lookup(solid, clip, frame, canon)])
    feats = features.measure(mask, frame, np.zeros((0, 4)))
    # raster stand-ins for the vector-only measurements
    xs = np.linspace(.56, .75, 8)
    port = [bool(_lookup(dark, clip, frame, np.stack([s * xs, np.zeros_like(xs)], -1)).mean() > .7) for s in (-1, 1)]
    ys = np.linspace(.65, 1.1, 10)
    stem = float(any(_lookup(dark, clip, frame, np.stack([np.zeros_like(ys), s * ys], -1)).mean() > .8
                     for s in (-1, 1)))
    feats.update(port_flags=port, ports=sum(port), port_connected=float(any(port)), stem=stem)
    dec = features.decide(feats, lib)
    cfg = lib.config['classifier']
    scores = classify.score_all(mask, lib)
    tdec = classify.decide(scores, lib, cfg['template_accept'], cfg['template_margin'])
    return {'method': 'rendered raster (zoom %d), canonical-frame feature signature' % ZOOM,
            'status': dec['status'], 'type': dec['best'], 'confidence': dec['confidence'],
            'matches': dec['matches'], 'features': feats, 'template_best': tdec['best'],
            'template_score': tdec['score'], 'template_status': tdec['status']}


def classify_rendered_pdf(pdf_path, candidate, lib):
    with fitz.open(pdf_path) as doc:
        return classify_rendered(doc[candidate['page']], frame_from_candidate(candidate), lib)
