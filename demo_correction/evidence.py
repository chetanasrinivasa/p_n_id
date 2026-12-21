"""Independent read-only evidence for the demonstration: native vector accounting of the saved corrected PDF against
the original, identical-zoom before/after crops, a full-page difference image and a drawing overview.

Nothing here edits a document or decides acceptance; the mandatory verification is the backend's own
(replacement.apply.verify, run inside review.apply_corrections). These are additional, independent views.
"""
from __future__ import annotations

import collections
import hashlib
import io
import json
from pathlib import Path

import fitz
import numpy as np
from PIL import Image, ImageDraw


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _clean(x):
    if isinstance(x, (fitz.Point, fitz.Rect, fitz.Quad)):
        return _clean(list(x))
    if isinstance(x, (tuple, list)):
        return [_clean(v) for v in x]
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    return x


def _sig(d):
    return json.dumps(_clean({k: v for k, v in d.items() if k not in ('seqno', 'rect')}), sort_keys=True)


def native_accounting(original, corrected):
    """Count drawn paths only in the original (removed), only in the corrected copy (inserted) and in both
    (retained), from the saved files themselves (not from the edit record); plus layer and reopen checks."""
    with fitz.open(original) as a, fitz.open(corrected) as b:
        ca = collections.Counter(map(_sig, a[0].get_drawings()))
        cb = collections.Counter(map(_sig, b[0].get_drawings()))
        return {'removed': sum((ca - cb).values()), 'inserted': sum((cb - ca).values()),
                'retained': sum((ca & cb).values()), 'original_paths': sum(ca.values()),
                'corrected_paths': sum(cb.values()),
                'layers_preserved': a.get_ocgs() == b.get_ocgs(), 'layer_count': len(b.get_ocgs()),
                'reopened_without_repair': not b.is_repaired, 'page_count_preserved': len(a) == len(b),
                'page_size_preserved': a[0].rect == b[0].rect,
                'demo_stamp_present': bool(b[0].search_for('DEMO ONLY')),
                'metadata_title': b.metadata.get('title')}


def _render(doc, scale=1.0, clip=None):
    p = doc[0].get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, alpha=False)
    return np.frombuffer(p.samples, np.uint8).reshape(p.height, p.width, 3).copy()


def _png(arr_or_img):
    img = arr_or_img if isinstance(arr_or_img, Image.Image) else Image.fromarray(arr_or_img)
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    return buf.getvalue()


def crop_pair(original, corrected, center, half=20.0, scale=10.0):
    """(before PNG, after PNG) of the same page rectangle at the same zoom."""
    x, y = center
    clip = fitz.Rect(x - half, y - half, x + half, y + half)
    with fitz.open(original) as a, fitz.open(corrected) as b:
        return _png(_render(a, scale, clip)), _png(_render(b, scale, clip))


def fullpage_difference(original, corrected, scale=1.0, focus=()):
    """Full-page difference: unchanged ink faded, red = ink only in the original (removed), green = ink only in
    the corrected copy (added). `focus` centres get a thin circle so small changes are findable on the page."""
    with fitz.open(original) as a, fitz.open(corrected) as b:
        ia, ib = _render(a, scale), _render(b, scale)
    diff = np.any(ia != ib, axis=2)
    gone = diff & (ia.min(2) < ib.min(2))
    vis = (255 - (255 - ia.astype(float)) * .25).astype(np.uint8)
    vis[gone] = (215, 30, 30)
    vis[diff & ~gone] = (20, 145, 55)
    img = Image.fromarray(vis)
    d = ImageDraw.Draw(img)
    for cx, cy in focus:
        r = 26 * scale
        d.ellipse((cx * scale - r, cy * scale - r, cx * scale + r, cy * scale + r), outline=(40, 90, 200), width=2)
    return _png(img), int(diff.sum())


def overview(pdf, marks, scale=0.9, around=None, half=(150, 80)):
    """Page view (or the region `around` a point, +-half) with coloured boxes: marks = [(bbox, rgb, label)]."""
    clip = None
    with fitz.open(pdf) as d:
        if around is not None:
            clip = fitz.Rect(around[0] - half[0], around[1] - half[1], around[0] + half[0], around[1] + half[1])
            clip &= d[0].rect
        img = Image.fromarray(_render(d, scale, clip))
    ox, oy = (clip.x0, clip.y0) if clip is not None else (0, 0)
    dr = ImageDraw.Draw(img)
    for bbox, col, label in marks:
        x0, y0, x1, y1 = ((v - o) * scale for v, o in zip(bbox, (ox, oy, ox, oy)))
        dr.rectangle((x0 - 4, y0 - 4, x1 + 4, y1 + 4), outline=col, width=3)
        if label:
            dr.text((x0, y0 - 16), label, fill=col)
    return _png(img)
