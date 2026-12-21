"""Annotated renders of the pipeline network and valve association (review evidence; never saved into PDFs)."""
from __future__ import annotations

import fitz

STATE_COLOURS = {'algorithmically_supported': (0.05, 0.55, 0.2), 'provisional': (0.95, 0.6, 0.0),
                 'ambiguous': (0.85, 0.1, 0.1), 'unresolved': (0.45, 0.45, 0.45),
                 'engineer_verified': (0.1, 0.3, 0.9)}
EDGE_COLOURS = {'pipe': (0.1, 0.35, 0.95), 'valve': (0.05, 0.6, 0.2), 'reducer': (0.6, 0.2, 0.8),
                'unclassified': (0.95, 0.55, 0.0)}
TERMINAL_COLOURS = {'off_page_connector': (0.9, 0.4, 0.0), 'equipment': (0.5, 0.3, 0.1),
                    'instrument': (0.2, 0.7, 0.7), 'open_end': (0.6, 0.6, 0.6)}


def _edge_colour(e):
    if e['kind'] == 'pipe' or all(c['kind'] == 'flow_arrow' for c in e['contents']):
        return EDGE_COLOURS['pipe']
    kinds = [c['kind'] for c in e['contents']]
    for k in ('unclassified', 'reducer', 'valve'):
        if k in kinds:
            return EDGE_COLOURS[k]
    return EDGE_COLOURS['unclassified']


def render(pdf_path, result, clip=None, scale=2.0, highlight_valve=None, show_network=True, show_tags=True,
           page_no=0, hide_layers=()):
    """PNG bytes: drawing (optionally with layers hidden) + network, tag attachments and valve states.
    `result` is association.associate.public(...) output. highlight_valve draws the walked path."""
    doc = fitz.open(pdf_path)
    try:
        if hide_layers:
            ocgs = doc.get_ocgs()
            off = [x for x, o in ocgs.items() if o['name'] in hide_layers]
            doc.set_layer(-1, off=off)
            data = doc.tobytes()
            doc.close()
            doc = fitz.open('pdf', data)
        page = doc[page_no]
        sh = page.new_shape()
        edges = {e['id']: e for e in result['edges']}
        if show_network:
            for e in edges.values():
                sh.draw_line(e['p0'], e['p1'])
                sh.finish(color=_edge_colour(e), width=1.6 if e['kind'] == 'pipe' else 2.4, stroke_opacity=0.55)
            for t in result['terminals']:
                sh.draw_circle(t['point'], 2.2)
                sh.finish(color=TERMINAL_COLOURS.get(t['kind'], (0, 0, 0)), width=1)
            for c in result['crossings']:
                p = c['point']
                sh.draw_line((p[0] - 2.5, p[1] - 2.5), (p[0] + 2.5, p[1] + 2.5))
                sh.draw_line((p[0] - 2.5, p[1] + 2.5), (p[0] + 2.5, p[1] - 2.5))
                sh.finish(color=(0.8, 0, 0.6), width=0.8)
        if show_tags:
            for t in result['line_tags']:
                col = {'attached': (0.05, 0.55, 0.2), 'ambiguous': (0.85, 0.1, 0.1)}.get(t['attachment_status'],
                                                                                    (0.5, 0.5, 0.5))
                sh.draw_rect(fitz.Rect(t['rect']))
                sh.finish(color=col, width=0.9, dashes='[2 1] 0')
                if t['attached_edge'] in edges:
                    e = edges[t['attached_edge']]
                    r = fitz.Rect(t['rect'])
                    mid = ((e['p0'][0] + e['p1'][0]) / 2, (e['p0'][1] + e['p1'][1]) / 2)
                    sh.draw_line(r.tl + (r.br - r.tl) / 2, mid)
                    sh.finish(color=col, width=0.5, dashes='[1 1] 0')
        for v in result['valves']:
            col = STATE_COLOURS[v['state']]
            x, y = v['center']
            sh.draw_rect(fitz.Rect(x - 11, y - 9, x + 11, y + 9))
            sh.finish(color=col, width=1.4 if v['valve_id'] != highlight_valve else 2.6)
        if highlight_valve:
            v = next((v for v in result['valves'] if v['valve_id'] == highlight_valve), None)
            for s in (v or {}).get('evidence', {}).get('sides', []):
                for eid in s['path_edges']:
                    e = edges.get(eid)
                    if e:
                        sh.draw_line(e['p0'], e['p1'])
                        sh.finish(color=(1, 0.1, 0.6), width=3.2, stroke_opacity=0.6)
        sh.commit()
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip and fitz.Rect(clip), alpha=False)
        return pix.tobytes('png')
    finally:
        doc.close()
