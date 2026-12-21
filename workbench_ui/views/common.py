"""Shared view helpers: overlay shapes in displayed page coordinates."""
from __future__ import annotations

import base64

from workbench_ui import theme as T

RECOG_STYLE = {'classified': 'inst', 'ambiguous': 'amb', 'rejected_lookalike': 'rej', 'unknown': 'dim'}


def b64(png):
    return 'data:image/png;base64,' + base64.b64encode(png).decode()


def instance_label(i):
    return i['valve_number'] or i['instance_id']


def instance_shape(d, i, style=None, selected=False, label=True, tip_extra=''):
    b = d.rect_to_view(i['bbox'])
    tip = (f"{instance_label(i)} · {T.esc(i['type_id']).replace('_', ' ')} · "
           f"{T.RECOG.get(i['recognition_status'], (i['recognition_status'],))[0]}{tip_extra}")
    return {'id': i['instance_id'], 't': 'rect', 'b': b, 'pad': 3,
            'c': 'sel' if selected else (style or RECOG_STYLE.get(i['recognition_status'], 'inst')),
            'label': instance_label(i) if label else None, 'tip': tip}


def port_shapes(d, i):
    return [{'t': 'circle', 'x': d.to_view(p)[0], 'y': d.to_view(p)[1], 'r': 2, 'px': 3.5, 'c': 'port'}
            for p in i['ports']]


def halo(d, i):
    x0, y0, x1, y1 = d.rect_to_view(i['bbox'])
    return {'t': 'rect', 'b': [x0 - 14, y0 - 14, x1 + 14, y1 + 14], 'c': 'halo'}


LEGEND_RECOG = [{'color': T.TEAL, 'label': 'Confirmed'}, {'color': T.AMBER, 'label': 'Ambiguous', 'style': 'dash'},
                {'color': T.GREY, 'label': 'Rejected look-alike', 'style': 'dot'}]
