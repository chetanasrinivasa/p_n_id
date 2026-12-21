"""Vector primitive extraction: PDF paths -> line segments and filled polygons.

Curves are flattened to short segments; rectangles and quads to their edges.
Zero-width (perfectly vertical/horizontal) paths are kept: fitz.Rect.intersects
treats them as empty, so spatial queries here use explicit coordinate tests.

Layer membership (P3A, review section 2): geometry comes from PyMuPDF get_drawings(), but get_drawings misattributes
layers on Autodesk exports (marked content spanning q/Q: about 8,300 sheet-frame and text paths on PSO-3005 are
reported with no layer). Layers are therefore taken from the same content-stream interpreter that association and
replacement use (replacement/contentstream.py), matched path by path on the bounding box. Paths the interpreter
cannot match keep the get_drawings layer and are counted in `layer_attribution`.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import numpy as np


@dataclass
class Primitives:
    segments: np.ndarray   # (N, 4) x0, y0, x1, y1
    seg_layer: np.ndarray  # (N,) layer name per segment
    fills: list            # list of (M, 2) polygon vertex arrays (filled paths)
    fill_layer: list
    layer_attribution: dict | None = None   # how layers were attributed (interpreter agreement counts)

    def __len__(self):
        return len(self.segments)


def _bezier(p0, c1, c2, p3, n=8):
    t = np.linspace(0, 1, n + 1)[:, None]
    P = np.array([p0, c1, c2, p3], float)
    return ((1 - t) ** 3 * P[0] + 3 * (1 - t) ** 2 * t * P[1] + 3 * (1 - t) * t ** 2 * P[2] + t ** 3 * P[3])


def _path_points(items):
    """Yield polylines (arrays of points) for one path's items."""
    for it in items:
        k = it[0]
        if k == 'l':
            yield np.array([tuple(it[1]), tuple(it[2])], float)
        elif k == 'c':
            yield _bezier(tuple(it[1]), tuple(it[2]), tuple(it[3]), tuple(it[4]))
        elif k == 're':
            r = it[1]
            yield np.array([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1), (r.x0, r.y0)], float)
        elif k == 'qu':
            q = it[1]
            yield np.array([tuple(q.ul), tuple(q.ur), tuple(q.lr), tuple(q.ll), tuple(q.ul)], float)


def _key(x0, y0, x1, y1):
    return (round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1))


def interpreter_layers(page):
    """{rounded bbox: set of layer names} for the drawn paths of a layered page, from the content-stream
    interpreter; None for a page without optional content."""
    from replacement import contentstream as cs
    doc = page.parent
    names = cs.oc_layers(doc, page)
    if not names:
        return None
    out = {}
    for o in cs.page_paths(doc, page):
        b = o.bbox()
        if o.clip or o.paint == 'n' or b is None:
            continue
        out.setdefault(_key(*b), set()).add(names.get(o.oc) or '')
    return out


def _attribute(lookup, rect, reported):
    found = lookup.get(_key(rect.x0, rect.y0, rect.x1, rect.y1))
    if not found:
        return reported, 'unmatched (get_drawings layer kept)'
    if len(found) == 1:
        layer = next(iter(found))
        return layer, 'agrees' if layer == reported else 'corrected by interpreter'
    return (reported, 'ambiguous (get_drawings layer kept)') if reported in found else \
        ('', 'ambiguous (no layer)')


def extract(page, exclude_layers=(), interpreter=True):
    segs, lays, fills, flays = [], [], [], []
    lookup = interpreter_layers(page) if interpreter else None
    counts = Counter()
    for d in page.get_drawings():
        layer = d.get('layer') or ''
        if lookup is not None:
            layer, how = _attribute(lookup, d['rect'], layer)
            counts[how] += 1
        if layer in exclude_layers:
            continue
        polys = list(_path_points(d['items']))
        kind = d.get('type') or ''
        if 'f' in kind:   # filled paths (incl. fill+stroke) form the solid channel only
            if polys:
                fills.append(np.vstack(polys))
                flays.append(layer)
        elif 's' in kind:
            for pl in polys:
                for a, b in zip(pl[:-1], pl[1:]):
                    segs.append((*a, *b))
                    lays.append(layer)
    attribution = ({'source': 'content-stream interpreter', **counts} if lookup is not None else
                   {'source': 'get_drawings (page has no optional content)'})
    return Primitives(np.array(segs, float).reshape(-1, 4), np.array(lays, dtype=object), fills, flays,
                      attribution)


def from_arrays(segments, fills=(), layer='synthetic'):
    segs = np.asarray(segments, float).reshape(-1, 4)
    return Primitives(segs, np.array([layer] * len(segs), dtype=object), [np.asarray(f, float) for f in fills],
                      [layer] * len(fills))


def _fill_boxes(prims):
    fb = getattr(prims, '_fill_boxes', None)
    if fb is None or len(fb) != len(prims.fills):
        fb = np.array([[f[:, 0].min(), f[:, 1].min(), f[:, 0].max(), f[:, 1].max()] for f in prims.fills]
                      ).reshape(-1, 4)
        prims._fill_boxes = fb
    return fb


def subset(prims: Primitives, box):
    """Primitives with any part inside axis-aligned box (x0, y0, x1, y1). Inclusive bounds."""
    x0, y0, x1, y1 = box
    S = prims.segments
    keep = ((np.minimum(S[:, 0], S[:, 2]) <= x1) & (np.maximum(S[:, 0], S[:, 2]) >= x0) &
            (np.minimum(S[:, 1], S[:, 3]) <= y1) & (np.maximum(S[:, 1], S[:, 3]) >= y0))
    fb = _fill_boxes(prims)
    fk = np.where((fb[:, 0] <= x1) & (fb[:, 2] >= x0) & (fb[:, 1] <= y1) & (fb[:, 3] >= y0))[0] if len(fb) else []
    return Primitives(S[keep], prims.seg_layer[keep], [prims.fills[i] for i in fk],
                      [prims.fill_layer[i] for i in fk])
