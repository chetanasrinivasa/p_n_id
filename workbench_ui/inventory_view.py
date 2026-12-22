"""Presentation of the provisional layer-aware inventory in the workspaces (display only).

One list of components for the pages: every inventory component, plus every engine instance that no inventory
component is linked to (so nothing the replacement engine found disappears from view). When the inventory is not
available (still running, failed), the list is the engine's instances alone, exactly as before.

Two things are kept apart on every screen:
- provisional recognition (the layer-aware inventory: not checked by a Tenova engineer, confidence = evidence grade,
  not a measured accuracy), and
- replacement eligibility, which only the existing engine and backend checks decide (state.studio_target, then the
  Correction Studio preview).
The inventory is read through state.layered(); this module never starts or changes anything.
"""
from __future__ import annotations

import html

import streamlit as st

from workbench_ui import adapter as A, design as D, state

S = state.S
KINDS = ('valve', 'piping', 'instrument', 'equipment')
ENGINE_WORD = {'classified': 'Confirmed', 'ambiguous': 'Ambiguous', 'rejected_lookalike': 'Rejected look-alike',
               'unknown': 'Unidentified'}
ENGINE_SHORT = {'classified': 'Confirmed', 'ambiguous': 'Ambiguous', 'rejected_lookalike': 'Rejected',
                'unknown': 'Unidentified'}
COLUMNS = {'Tag / No.': st.column_config.TextColumn(width=68), 'Symbol': st.column_config.TextColumn(width=116),
           'Confidence': st.column_config.TextColumn('Conf.', width=58),
           'Engine': st.column_config.TextColumn(width=84)}
GRADE_WORD = {'A': 'High', 'B': 'Medium', 'C': 'Low'}
PROVISIONAL = ('Provisional recognition: layer-aware inventory, not checked by a Tenova engineer. Confidence is an '
               'evidence grade (independent confirmations), not a measured accuracy.')


def esc(s):
    return html.escape(str(s if s is not None else ''))


def family_label(family, res=None):
    labels = {c['family']: c['label'] for c in (res or {}).get('legend_coverage') or []}
    if family in labels:
        return labels[family].split(' (')[0]
    return family.replace('_', ' ').capitalize()


def engine_family(type_id):
    """Inventory family for an engine type id (butterfly -> butterfly_valve)."""
    return type_id if type_id.endswith(('_valve', '_body')) else f'{type_id}_valve'


# ------------------------------------------------------------------------------------------------ rows
def rows(d, res):
    """Unified component rows for drawing d (adapter view) and inventory result res (None: engine only)."""
    inst = d.instances(include_unidentified=False)
    by_engine = {i['instance_id']: i for i in inst}
    out, linked = [], set()
    for c in (res or {}).get('components') or []:
        det = (res.get('details') or {}).get(c['id']) or {}
        e = c.get('engine') or {}
        ei = by_engine.get(e.get('id'))
        if ei is not None:
            linked.add(ei['instance_id'])
        tag = det.get('tag') or (ei or {}).get('valve_number')
        out.append({'id': c['id'], 'kind': c['kind'], 'family': c['family'],
                    'label': family_label(c['family'], res), 'tag': tag, 'box': list(c['box']),
                    'ports': [p['at'] for p in c.get('ports') or []],
                    'ports_connected': sum(bool(p.get('connected')) for p in c.get('ports') or []),
                    'grade': det.get('grade'), 'score': det.get('score'), 'score_basis': det.get('score_basis'),
                    'confirmations': det.get('confirmations') or [], 'symbol_layers': det.get('symbol_layers') or [],
                    'connected_layers': det.get('connected_layers') or [],
                    'actuator': (c.get('actuator') or {}).get('type') if isinstance(c.get('actuator'), dict) else None,
                    'engine_id': ei['instance_id'] if ei else None,
                    'engine_type': ei['type_id'] if ei else None,
                    'engine_status': ei['recognition_status'] if ei else None,
                    'lookalike': False, 'covered_by': [], 'source': 'inventory', 'component': c})
    inv_rows = list(out)
    for i in inst:
        if i['instance_id'] in linked:
            continue
        look = i['recognition_status'] == 'rejected_lookalike'
        out.append({'id': i['instance_id'], 'kind': 'valve', 'family': engine_family(i['type_id']),
                    'lookalike': look, 'covered_by': _covering(i['bbox'], inv_rows) if look else [],
                    'label': A.type_label(i['type_id']), 'tag': i['valve_number'], 'box': list(i['bbox']),
                    'ports': [list(p) for p in i.get('ports') or []], 'ports_connected': None,
                    'grade': None, 'score': None, 'score_basis': None, 'confirmations': [],
                    'symbol_layers': list(i.get('source_layers') or []), 'connected_layers': [], 'actuator': None,
                    'engine_id': i['instance_id'], 'engine_type': i['type_id'],
                    'engine_status': i['recognition_status'], 'source': 'engine', 'component': None})
    return out


def _covering(box, inv_rows, margin=8.0):
    """Inventory components at the place of an engine look-alike (boxes overlapping within `margin` points)."""
    x0, y0, x1, y1 = box
    return [{'id': r['id'], 'label': r['label'], 'kind': r['kind'], 'tag': r['tag']} for r in inv_rows
            if r['box'][0] <= x1 + margin and x0 - margin <= r['box'][2]
            and r['box'][1] <= y1 + margin and y0 - margin <= r['box'][3]]


def visible(rows_, show_lookalikes=False):
    """The component list of the pages: engine-rejected look-alikes (not valves; the engine refuses them) are left
    out unless asked for, so the valve count is the inventory's."""
    return [r for r in rows_ if show_lookalikes or not r['lookalike']]


def recon_html(rows_, res, shown):
    """Why the counts differ from the engine's: one line, with the engine look-alikes and where they are covered."""
    looks = [r for r in rows_ if r['lookalike']]
    if not looks:
        return ''
    covered = sum(bool(r['covered_by']) for r in looks)
    by_kind = {}
    for r in looks:
        if r['covered_by']:
            kinds = [c['kind'] for c in r['covered_by']]
            k = max(set(kinds), key=kinds.count)
            by_kind[k] = by_kind.get(k, 0) + 1
    where = ' and '.join(f"{D.CATEGORY[k][0].lower()} ({n})" for k, n in sorted(by_kind.items(), key=lambda x: -x[1]))
    n = len([r for r in rows_ if not r['lookalike']])
    nv = sum(r['kind'] == 'valve' and not r['lookalike'] for r in rows_)
    nvs = f'{nv} valve{"s" if nv != 1 else ""}'
    head = f'<b>{n} components · {nvs}.</b> ' if res else f'<b>{nvs}.</b> '
    return (f'<div class="tn-recon">{head}The replacement engine also reports <b>{len(looks)} rejected '
            f'look-alike{"s" if len(looks) != 1 else ""}</b> (shapes resembling a valve that it refuses). '
            + (f'{"All" if covered == len(looks) else covered} of them are already in this list as {esc(where)}, '
               'so they are not counted twice. ' if res and covered else '')
            + ('They are shown on the drawing in grey.' if shown else 'They are hidden.') + '</div>')


def fit_highlighted(d, rows_, view):
    """Zoom to all highlighted components (a category or a family chosen): their joint extent with a margin."""
    if not rows_:
        return False
    boxes = [d.rect_to_view(r['box']) for r in rows_]
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    m = max(12.0, 0.04 * max(x1 - x0, y1 - y0))
    state.focus([x0 - m, y0 - m, x1 + m, y1 + m], view)
    return True


def find(rows_, row_id=None, engine_id=None):
    for r in rows_:
        if (row_id and r['id'] == row_id) or (engine_id and r['engine_id'] == engine_id):
            return r
    return None


def matches(r, kind=None, family=None, query='', engine_confirmed=False):
    if kind and r['kind'] != kind:
        return False
    if family and r['family'] != family:
        return False
    if engine_confirmed and r['engine_status'] != 'classified':
        return False
    q = (query or '').strip().lower()
    if q:
        hay = ' '.join(str(x or '') for x in (r['tag'], r['id'], r['engine_id'], r['label'], r['family'],
                                               ' '.join(r['symbol_layers']))).lower()
        return all(w in hay for w in q.split())
    return True


def sort_key(r):
    return (KINDS.index(r['kind']), r['label'], r['tag'] is None, str(r['tag'] or ''), r['id'])


def target(r):
    """(engine id, None) if this row may open the Correction Studio, else (None, reason). Engine decisions only."""
    if r['source'] == 'engine':
        if r['engine_status'] == 'classified':
            return r['engine_id'], None
        return None, f"Recognised only: the recognition engine reports it as {ENGINE_WORD.get(r['engine_status'], '?').lower()}"
    return state.studio_target(r['component'])


LIST_COLUMNS = [{'key': 'tag', 'label': 'Tag / No.', 'width': 96, 'mono': True},
                {'key': 'symbol', 'label': 'Symbol'},
                {'key': 'conf', 'label': 'Conf.', 'width': 64},
                {'key': 'engine', 'label': 'Engine', 'width': 92}]


def list_row(r):
    """A row of the engineering list (workbench_ui/listview.py)."""
    colour = '#94A3B8' if r['lookalike'] else D.CATEGORY[r['kind']][1]
    return {'id': r['id'], 'color': colour, 'dim': r['lookalike'],
            'cells': {'tag': r['tag'] or '—', 'symbol': r['label'],
                      'conf': GRADE_WORD.get(r['grade'], '—'),
                      'engine': ENGINE_SHORT.get(r['engine_status'], '—') if r['engine_status'] else '—'},
            'tip': f"{r['label']} · {r['id']}"}


def table_row(r):
    return {'Tag / No.': r['tag'] or '—', 'Symbol': r['label'],
            'Confidence': GRADE_WORD.get(r['grade'], '—'),
            'Engine': ENGINE_SHORT.get(r['engine_status'], '—') if r['engine_status'] else '—',
            'ID': r['id']}


# ------------------------------------------------------------------------------------------------ drawing shapes
def shape(d, r, selected=False, label=True, dim=False):
    _, _, cls, _ = D.CATEGORY[r['kind']]
    b = d.rect_to_view(r['box'])
    tip = (f"{r['tag'] or r['id']} · {r['label']} · {D.CATEGORY[r['kind']][0]}"
           + (f" · confidence {GRADE_WORD[r['grade']]}" if r['grade'] else '')
           + (f" · engine {ENGINE_WORD.get(r['engine_status'])}" if r['engine_status'] else ''))
    if r.get('lookalike'):
        tip += ' · not a valve: ' + ('also in the list as ' + ', '.join(c['label'].lower() for c in r['covered_by'])
                                     if r['covered_by'] else 'refused by the engine')
    return {'id': r['id'], 't': 'rect', 'b': b, 'padpx': 3,
            'c': 'cat-sel' if selected else ('cat-dim' if dim or r.get('lookalike') else cls),
            'label': (r['tag'] or None) if label else None, 'lc': 'l' + cls[-1], 'tip': tip,
            'pr': 100 if selected else (10 if r['kind'] == 'valve' else (5 if r['kind'] == 'instrument' else 0))}


def halo(d, r):
    return {'t': 'rect', 'b': d.rect_to_view(r['box']), 'padpx': 12, 'c': 'halo'}


def ports(d, r):
    return [{'t': 'circle', 'x': d.to_view(p)[0], 'y': d.to_view(p)[1], 'r': 2, 'px': 3.5, 'c': 'port'}
            for p in r['ports']]


def legend():
    return [{'color': c, 'label': lbl} for lbl, c, _, _ in D.CATEGORY.values()]


def focus(d, r, view):
    """Zoom to the component with enough of its surroundings (lines, tag) to read it in context."""
    x0, y0, x1, y1 = d.rect_to_view(r['box'])
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, h = max((x1 - x0) * 6, 150), max((y1 - y0) * 6, 100)
    state.focus([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], view)


# ------------------------------------------------------------------------------------------------ status and progress
def counts(res):
    return {k: (res or {}).get('counts', {}).get(k) for k in KINDS}


def _bar(message, colour, icon_name, extra=''):
    return (f'<div class="tn-bar" style="--c:{colour}">{D.icon(icon_name, 15, colour)}<span class="msg">{message}</span>'
            f'{extra}<span class="grow" style="flex:1"></span><span class="nt">{"".join(D.notices(True))}</span></div>')


def strip_html(status, res, scope=''):
    st_ = status['state']
    if st_ == 'ready':
        n = res['counts']
        return _bar(f'<b>Layer-aware recognition complete</b> · {n["total"]} components{(" " + esc(scope)) if scope else ""}'
                    f' · {status.get("seconds") or res.get("seconds") or "?"} s · Provisional: not checked by a Tenova '
                    'engineer · replacement eligibility: engine checks only', D.GREEN, 'check')
    if st_ == 'running':
        el = status.get('elapsed') or 0
        exp = state.layered_expected_seconds()
        w = min(92, el / exp * 92)
        return _bar(f'<b>Layer-aware recognition running</b> · {el:.0f} s of about {exp} s · showing the replacement '
                    "engine's results until it finishes", D.BLUE, 'clock',
                    f'<div style="flex:0 0 160px;height:6px;background:#E2E8F0;border-radius:3px;overflow:hidden;margin-left:8px">'
                    f'<div style="width:{w:.0f}%;height:100%;background:{D.TEAL};border-radius:3px"></div></div>')
    if st_ == 'failed':
        return _bar(f'<b>Layer-aware inventory unavailable</b> · {esc(status.get("error") or "unknown reason")} · showing '
                    "the replacement engine's results only; nothing else is affected", D.AMBER, 'alert')
    return _bar('<b>Layer-aware inventory not started</b>', D.MUTED, 'clock')


def status_bar(scope=''):
    """Inventory status for the page. While the run is going it refreshes itself every second and reruns the page
    when the result arrives; a failure is shown and the page keeps the engine's results."""
    status, res = state.layered()
    if status['state'] == 'running':
        _watch(scope)
    else:
        st.markdown(strip_html(status, res, scope), unsafe_allow_html=True)
    return status, res


@st.fragment(run_every=1.0)
def _watch(scope):
    status, res = state.layered()
    if status['state'] != 'running':
        st.rerun()
    st.markdown(strip_html(status, res, scope), unsafe_allow_html=True)


# ------------------------------------------------------------------------------------------------ inspector blocks
def provisional_box(r):
    if r['source'] == 'engine':
        return ('<div class="tn-box none"><div class="hd">Recognition</div><p>Found by the replacement engine only '
                'at this place; the layer-aware inventory has no component here.</p></div>')
    return f'<div class="tn-box prov"><div class="hd">Provisional recognition</div><p>{esc(PROVISIONAL)}</p></div>'


def eligibility_box(r, checked=()):
    """Replacement status in three tiers, kept apart from recognition: (1) what the replacement engine recognised,
    (2) whether the Correction Studio can open it (engine decision), (3) the backend eligibility check for a given
    replacement symbol (ownership, insertion), shown only once it has been run. checked: [(target type, preview)].
    Returns (html, engine id or None)."""
    eid, reason = target(r)
    status = r['engine_status']
    if status == 'classified':
        t1 = ('ok', '✓', f'Confirmed: {esc(A.type_label(r["engine_type"]).lower())} <code>{esc(r["engine_id"])}</code>')
    elif status in ('ambiguous', 'rejected_lookalike'):
        t1 = ('warn' if status == 'ambiguous' else 'no', '!' if status == 'ambiguous' else '–',
              f'{esc(ENGINE_WORD[status])} <code>{esc(r["engine_id"])}</code>')
    else:
        t1 = ('no', '–', 'Not found by the replacement engine at this place')
    t2 = ('ok', '✓', 'Yes: the replacement engine confirms it') if eid else ('no', '–', f'No: {esc(reason)}')
    if not eid:
        t3 = ('no', '–', 'Not applicable')
    elif not checked:
        t3 = ('todo', '?', 'Not checked yet. The backend decides it per replacement symbol (geometry ownership, '
                           'insertion and verification), as in the Correction Studio.')
    else:
        lines = []
        for tgt, pv in checked:
            if pv.get('eligible'):
                own = (pv.get('source_ownership') or {}).get('decision')
                lines.append(f'<b style="color:{D.GREEN}">→ {esc(A.type_label(tgt))}: permitted</b>'
                             + (f' · ownership {esc(own)}' if own else ''))
            else:
                why = str(pv.get('reason') or 'refused')
                lines.append(f'<b style="color:{D.RED}">→ {esc(A.type_label(tgt))}: refused</b> · '
                             f'{esc(why[:180] + ("…" if len(why) > 180 else ""))}')
        ok = any(pv.get('eligible') for _, pv in checked)
        t3 = ('ok' if ok else 'bad', '✓' if ok else '✕', '<br>'.join(lines))

    def tier(t, k):
        return f'<div class="tn-tier {t[0]}"><span class="i">{t[1]}</span><span class="k">{k}</span><span class="v">{t[2]}</span></div>'
    return ('<div class="tn-section">Replacement status</div><div class="tn-tiers">'
            + tier(t1, '1 · Engine recognition') + tier(t2, '2 · Correction Studio access')
            + tier(t3, '3 · Replacement eligibility (backend check)') + '</div>'), eid
