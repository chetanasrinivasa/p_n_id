"""Read-only ownership evidence rendering (P4 Phase 2B-R2).

Renders the page region around a candidate (PyMuPDF, read-only) and draws, in separate colours, the paths the engine
proposes to own, the retained (protected) paths, the paths that block automatic ownership (Shared / Ambiguous /
Interleaved), Unsupported paths, and the expected template geometry under the linework pose. Returns PNG bytes.
"""
from __future__ import annotations

import io

import numpy as np

COLOURS = {  # RGBA
    'Established': (0, 150, 70, 255), 'Protected': (40, 90, 200, 255), 'Shared': (230, 120, 0, 255),
    'Ambiguous': (210, 30, 30, 255), 'Interleaved': (200, 0, 160, 255), 'Unsupported': (120, 40, 170, 255),
    'Review': (0, 150, 70, 255), 'template': (0, 0, 0, 160)}
LEGEND = (('Established', 'owned / proposed for removal'), ('Protected', 'retained'), ('Shared', 'shared: blocks'),
          ('Ambiguous', 'ambiguous: blocks'), ('Interleaved', 'interleaved: never removable'),
          ('Unsupported', 'unsupported'), ('template', 'approved template (expected)'))


def render(doc, page, frame, pkg, proposal=0, scale=8.0, margin=0.9):
    import fitz
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = frame.search_box(.5 + margin)
    clip = fitz.Rect(x0, y0, x1, y1)
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, alpha=False)
    base = Image.frombytes('RGB', (pix.width, pix.height), pix.samples).convert('RGBA')
    base = Image.blend(base, Image.new('RGBA', base.size, (255, 255, 255, 255)), 0.55)
    over = Image.new('RGBA', base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)

    def px(P):
        P = np.asarray(P, float).reshape(-1, 2)
        return [((x - x0) * scale, (y - y0) * scale) for x, y in P]

    objs = {tuple((o.stream, o.start, o.end)): o for o in pkg.get('_objs') or []}
    if pkg.get('manifest'):
        objs.update({(o.stream, o.start, o.end): o for o in pkg['manifest']['owned']})
    rows = pkg['proposals'][proposal]['rows'] if pkg.get('proposals') else pkg.get('rows', [])
    for p in (pkg.get('proposals') or []):
        objs.update({(o.stream, o.start, o.end): o for o in p['owned'] + p['interleaved']})
    for e in (pkg['proposals'][proposal]['ledger'] if pkg.get('proposals') else
              (pkg['manifest']['ledger'] if pkg.get('manifest') else [])):
        o = e['path']
        objs[(o.stream, o.start, o.end)] = o
    order = ('Protected', 'Unsupported', 'Shared', 'Ambiguous', 'Interleaved', 'Established')
    for state in order:
        col = COLOURS[state]
        for r in rows:
            if r['state'] != state:
                continue
            o = objs.get(tuple(r['span']))
            if o is None:
                continue
            for sp in o.subpaths:
                Q = px(sp)
                if o.filled and len(Q) >= 3:
                    d.polygon(Q, fill=col[:3] + (110,), outline=col, width=2)
                elif len(Q) >= 2:
                    d.line(Q, fill=col, width=max(2, int(scale * 0.35)))
    exp = None
    if pkg.get('manifest'):
        exp = pkg['manifest'].get('expected_geometry_pt')
    elif pkg.get('proposals'):
        exp = pkg['proposals'][proposal].get('expected_geometry_pt')
    if exp:
        W, H = frame.width, frame.height

        def page_pts(P):
            return frame.to_page(np.asarray(P, float) / np.array([W, H]))
        for P in exp['strokes']:
            Q = px(page_pts(P))
            for a, b in zip(Q[:-1:2], Q[1::2]):          # dashed outline
                d.line([a, b], fill=COLOURS['template'], width=1)
        for polys in exp['fills']:
            for P in polys:
                Q = px(page_pts(P))
                d.line(Q + Q[:1], fill=COLOURS['template'], width=1)
    img = Image.alpha_composite(base, over)
    leg = Image.new('RGBA', (img.width, 18 * len(LEGEND) + 8), (255, 255, 255, 255))
    ld = ImageDraw.Draw(leg)
    for i, (k, label) in enumerate(LEGEND):
        ld.rectangle([6, 6 + 18 * i, 20, 18 + 18 * i], fill=COLOURS[k])
        ld.text((28, 6 + 18 * i), label, fill=(30, 30, 30, 255))
    out = Image.new('RGBA', (img.width, img.height + leg.height), (255, 255, 255, 255))
    out.paste(img, (0, 0))
    out.paste(leg, (0, img.height))
    buf = io.BytesIO()
    out.convert('RGB').save(buf, 'PNG')
    return buf.getvalue()
