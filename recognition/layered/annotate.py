"""Review copy of a drawing with the layered findings marked. The input file is opened read-only; a new file is written."""
from __future__ import annotations

from pathlib import Path

import fitz
import numpy as np

COLOUR = {'valve': (.85, .1, .1), 'actuated': (.8, 0, .8), 'piping': (0, .45, .85), 'instrument': (0, .55, .2),
          'equipment': (.85, .45, 0)}


def label(c):
    n = (c.get('number') or {}).get('value')
    name = c['family'].replace('_valve', '').replace('_', ' ')
    if c.get('actuator'):
        name += ' + ' + c['actuator']['type'].replace('_', ' ')
    parts = [n, name] if n else [name]
    if c['status'] != 'recognised':
        parts.append(f"({c['status']})")
    return ' '.join(parts)


def _place(box, w, h, taken, dark):
    """Free spot for a label near its box: above, below, right, left, then further out. dark: 1 where the drawing has ink,
    so that a label does not cover the drawing's own text and lines."""
    x0, y0, x1, y1 = box
    spots = [fitz.Rect(x, y, x + w, y + h) for k in (0, 1, 2, 3, 5, 7) for x, y in (
        (x0, y0 - h - 1 - k * h), (x0, y1 + 1 + k * h), (x1 + 1 + k * h, (y0 + y1 - h) / 2), (x0 - w - 1 - k * h, (y0 + y1 - h) / 2),
        (x1 - w, y0 - h - 1 - k * h), (x1 - w, y1 + 1 + k * h))]

    def cost(r):
        a = dark[max(0, int(r.y0)):int(r.y1) + 1, max(0, int(r.x0)):int(r.x1) + 1]
        return 3 * sum((r & t).get_area() for t in taken if r.intersects(t)) + float(a.sum())
    return min(spots, key=cost)                                 # the nearest of the least covered spots


def render(pdf, result, out, zoom=2.5, size=5.2):
    """out: .png or .pdf"""
    out = Path(out)
    if out.resolve() == Path(pdf).resolve():
        raise ValueError('the review copy must not replace the drawing')
    with fitz.open(pdf) as doc:
        page = doc[result['page']]
        back = page.derotation_matrix
        g = page.get_pixmap(matrix=fitz.Matrix(2, 2), colorspace=fitz.csGRAY, alpha=False, annots=False)
        ink = np.frombuffer(g.samples, np.uint8).reshape(g.height, g.stride)[:g.height // 2 * 2, :g.width // 2 * 2] < 170
        dark = (ink[::2, ::2] | ink[1::2, ::2] | ink[::2, 1::2] | ink[1::2, 1::2]).astype(float)       # one cell per point
        shown = [(c, COLOUR['actuated' if c.get('actuator') else c['kind']],
                  fitz.Rect(c['box']) + (-2.5, -2.5, 2.5, 2.5)) for c in result['components']]
        for c, col, r in shown:
            page.draw_rect(r * back, color=col, width=.9)
        taken = [r for _, _, r in shown]
        for c, col, r in shown:
            if c['family'] in ('discrete_instrument', 'shared_display', 'safety_system'):
                continue                                        # their tag is already printed inside the symbol
            t = label(c)
            q = _place(r, fitz.get_text_length(t, fontsize=size) + 1, size + .8, [x for x in taken if x is not r], dark)
            taken.append(q)
            if min(abs(q.y1 - r.y0), abs(q.y0 - r.y1), abs(q.x0 - r.x1), abs(q.x1 - r.x0)) > 2:
                a = fitz.Point(min(max(r.x0, q.x0), q.x1), (q.y0 + q.y1) / 2)
                page.draw_line(a * back, fitz.Point(min(max(a.x, r.x0), r.x1), min(max(a.y, r.y0), r.y1)) * back, color=col, width=.4)
            page.insert_text(fitz.Point(q.x0 + .5, q.y1 - 1.4) * back, t, fontsize=size, color=col, rotate=page.rotation)
        y = 45
        for t, col in (('RECOGNITION REVIEW COPY - NOT AN ENGINEERING DOCUMENT', (0, 0, 0)), ('manual or self-acting valve', COLOUR['valve']),
                       ('valve body + actuator', COLOUR['actuated']), ('piping component', COLOUR['piping']),
                       ('instrument', COLOUR['instrument']), ('equipment', COLOUR['equipment'])):
            page.insert_text(fitz.Point(75, y) * back, t, fontsize=9, color=col, rotate=page.rotation)
            y += 11
        if out.suffix == '.pdf':
            doc.save(out, garbage=3, deflate=True)
        else:
            page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False, annots=False).save(out)
