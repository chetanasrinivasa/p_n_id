"""2. Drawing Explorer: the drawing with its actual PDF layers (optional content groups) and a component overlay.

Refreshed CAD-style layout: a layer tree grouped by layer role (from the layer-aware profile once it is available),
the drawing with an overview, and a docked component overlay with category filters, search, zoom-to-instance and
"Fit highlighted". The docks can be resized and collapsed. Visibility and overlays change this view only; the PDF is
never modified.
"""
from __future__ import annotations

import streamlit as st

from workbench_ui import design as D, inventory_view as IV, state
from workbench_ui.viewer import viewer
from workbench_ui.listview import listview
from workbench_ui.views import workspace as W

S = state.S
ROLE = {   # layer role (layer-aware profile) -> (label, colour)
    'process': ('Process lines', D.BLUE), 'fittings': ('Piping fittings', D.BLUE),
    'instruments': ('Instruments', D.PURPLE), 'signals': ('Instrument signals', D.PURPLE),
    'impulse': ('Impulse lines', D.PURPLE), 'connectors': ('Connectors', D.PURPLE),
    'equipment': ('Equipment', D.AMBER), 'hatch': ('Hatching', D.MUTED), 'text': ('Text', D.MUTED),
    'annotation': ('Annotation and dimensions', D.MUTED), 'tables': ('Tables', D.MUTED),
    'frame': ('Sheet frame and title block', D.MUTED)}


def _groups(layers, res):
    """[(group label, colour, [layer dicts])] by layer role; one flat group until the inventory is available."""
    if not res:
        return [('All layers', D.TEAL, sorted(layers, key=lambda l: l['name'].lower()))]
    prof = {x['layer']: x for x in (res.get('layers') or {}).get('layers') or []}
    out = {}
    for l in layers:
        role = (prof.get(l['name']) or {}).get('role') or 'unassigned'
        out.setdefault(role, []).append(l)
    order = list(ROLE) + sorted(set(out) - set(ROLE))
    return [(ROLE.get(r, (r.replace('_', ' ').capitalize(), D.MUTED))[0], ROLE.get(r, (None, D.MUTED))[1],
             sorted(out[r], key=lambda l: l['name'].lower())) for r in order if r in out]


def render():
    W.header('Drawing Explorer', 'Original drawing · layers and component overlay · read-only', refreshed=True)
    state.require_documents()
    d = state.drawing()
    D.body_height('calc(100dvh - 168px)')
    layers = d.layers()
    ids = [l['id'] for l in layers]
    hidden = set(state.keep('exp_hidden', [l['id'] for l in layers if not l['visible']]))
    left, canvas, right = D.docked('explorer', (0.95, 2.6, 0.95), dock_px={'left': 340, 'right': 380})
    with st.container(key='tn_bottom'):
        status, res = IV.status_bar('on this drawing')
    ready = status['state'] == 'ready' and res is not None
    rows = IV.visible(IV.rows(d, res if ready else None))   # engine look-alikes: see Component Recognition
    prof = {x['layer']: x for x in ((res or {}).get('layers') or {}).get('layers') or []}
    on_layer = {}
    for r in rows:
        for x in r['symbol_layers']:
            on_layer[x] = on_layer.get(x, 0) + 1

    # ------------------------------------------------------------------ left dock: layer tree
    with left:
        D.dock_title('Layers', 'layers', f'{len(ids) - len(hidden)} of {len(ids)} visible')
        with st.container(key='tn_lscroll'):
            iso = st.selectbox('Isolate one layer', ids, index=None, format_func={l['id']: l['name'] for l in layers}.get,
                               placeholder='Choose a layer…', key=state.wkey('exp_iso'),
                               on_change=state.synced('exp_iso'))
            if st.button('Show only this layer', disabled=iso is None, use_container_width=True):
                S['exp_hidden'] = [i for i in ids if i != iso]
                st.rerun()
            D.section('Layer tree' + (' · by role' if ready else ''))
            new_hidden = []
            stamp = '-'.join(map(str, sorted(hidden)))
            for label, colour, group in _groups(layers, res if ready else None):
                vis = sum(l['id'] not in hidden for l in group)
                paths = sum((prof.get(l['name']) or {}).get('paths') or 0 for l in group)
                head = f'{label} · {vis}/{len(group)}' + (f' · {paths:,} paths' if paths else '')
                with st.expander(head, expanded=len(group) <= 3 and label not in ('Sheet frame and title block',)):
                    for l in group:
                        n = on_layer.get(l['name'])
                        on = st.checkbox(l['name'] + (f"  ·  {n} component{'s' if n > 1 else ''}" if n else ''),
                                         value=l['id'] not in hidden, key=f"exp_l_{l['id']}_{stamp}")
                        if not on:
                            new_hidden.append(l['id'])
            if set(new_hidden) != hidden:
                S['exp_hidden'] = new_hidden
                st.rerun()
        with st.container(key='tn_lfoot'):
            b1, b2 = st.columns(2, gap='small')
            if b1.button('Show all', use_container_width=True, type='primary' if hidden else 'secondary'):
                S['exp_hidden'] = []
                st.rerun()
            if b2.button('Hide all', use_container_width=True):
                S['exp_hidden'] = list(ids)
                st.rerun()

    # ------------------------------------------------------------------ right dock: component overlay
    names = {l['id']: l['name'] for l in layers}
    hidden_names = {names[i] for i in hidden if i in names}
    sel = IV.find(rows, row_id=S.get('exp_comp'))
    with right:
        D.dock_title('Component overlay', 'search', 'provisional' if ready else 'engine only')
        with st.container(key='tn_rscroll'):
            per_kind = {k: sum(r['kind'] == k for r in rows) for k in IV.KINDS}
            kinds = [k for k in IV.KINDS if per_kind[k]]
            on = st.pills('Show on drawing', kinds, selection_mode='multi', key=state.wkey('exp_kinds', list(kinds)),
                          on_change=state.synced('exp_kinds'),
                          format_func=lambda k: f"{D.CATEGORY[k][0].split(' ')[0]} {per_kind[k]}")
            on = [k for k in (on or []) if k in kinds]
            query = st.text_input('Find a component', key=state.wkey('exp_query', ''),
                                  on_change=state.synced('exp_query'), placeholder='Tag, number, ID or layer')
            shown = sorted([r for r in rows if r['kind'] in on and IV.matches(r, query=query)], key=IV.sort_key)
            if query and len(shown) == 1 and S.get('_exp_auto') != (query, shown[0]['id']):
                S['_exp_auto'] = (query, shown[0]['id'])          # a search that finds one component goes to it
                sel = shown[0]
                S['exp_comp'] = sel['id']
                IV.focus(d, sel, 'explorer')
            st.markdown(f'<div class="tn-list-note">{len(shown)} shown · select one to zoom to it</div>',
                        unsafe_allow_html=True)
            picked = listview('exp_list', IV.LIST_COLUMNS[:3], [IV.list_row(r) for r in shown],
                              sel['id'] if sel else None, height='max(200px, calc(var(--tn-body-h) - 470px))',
                              empty='No component matches.')
            if picked:
                S['exp_comp'] = picked
                IV.focus(d, IV.find(rows, row_id=picked), 'explorer')
                st.rerun()
            if sel:
                label, colour, _, ic = D.CATEGORY[sel['kind']]
                lay = ', '.join(sel['symbol_layers']) or '—'
                st.markdown(f'<div class="tn-box" style="border-left:4px solid {colour}"><div class="tn-insp"><h4 '
                            f'style="font-size:16px">{D.icon(ic, 18, colour)}{IV.esc(sel["label"])}</h4></div>'
                            f'<dl class="tn-kv"><dt>Tag / number</dt><dd>{IV.esc(sel["tag"] or "not read")}</dd>'
                            f'<dt>Confidence</dt><dd>{D.confidence_html(sel["grade"]) if sel["grade"] else "—"}</dd>'
                            f'<dt>Source layers</dt><dd>{IV.esc(lay)}</dd></dl></div>', unsafe_allow_html=True)
                if hidden_names and sel['symbol_layers'] and set(sel['symbol_layers']) <= hidden_names:
                    st.markdown('<div class="tn-list-note">Its layers are hidden in this view.</div>',
                                unsafe_allow_html=True)
            st.markdown(f'<div class="tn-list-note" style="margin-top:4px">{IV.esc(IV.PROVISIONAL)}</div>'
                        if ready else '', unsafe_allow_html=True)
        with st.container(key='tn_rfoot'):
            if st.button('Inspect in Component Recognition', use_container_width=True, type='primary',
                         icon=':material/frame_inspect:', disabled=sel is None):
                IV.focus(d, sel, 'recognition')
                state.go('recognition', rec_comp=sel['id'], sel_instance=sel['engine_id'],
                         _rec_ext_seen=sel['engine_id'], rec_kind=sel['kind'], rec_family='', rec_query='')
            if st.button('Clear', use_container_width=True, disabled=sel is None):
                S['exp_comp'] = None
                st.rerun()

    # ------------------------------------------------------------------ drawing
    with canvas:
        (fit,) = W.canvas_heading('Drawing', f'{len(ids) - len(hidden)} of {len(ids)} layers visible · '
                                  f'{len(shown)} components highlighted', (0.55,))
        narrowed = bool((query or '').strip()) or len(on) != len(kinds)
        if fit.button('Fit highlighted', icon=':material/fit_screen:', disabled=not (narrowed and shown),
                      use_container_width=True, key='exp_fit',
                      help='Zoom to every highlighted component (chosen categories or search)'):
            IV.fit_highlighted(d, shown, 'explorer')
        shapes = [IV.shape(d, r, label=False, dim=bool(r['symbol_layers']) and set(r['symbol_layers']) <= hidden_names)
                  for r in shown if not sel or r['id'] != sel['id']]
        if sel:
            shapes += [IV.halo(d, sel), IV.shape(d, sel, selected=True)]
        clicked = viewer('explorer', d.render(tuple(sorted(hidden)), scale=3.0), shapes,
                         focus=state.focus_for('explorer'), legend=IV.legend() if shown else (),
                         height='calc(var(--tn-body-h) - 50px)', min_height=300, cad=True, minimap=True)
        if clicked and clicked.get('id') and clicked['id'] != S.get('exp_comp'):
            S['exp_comp'] = clicked['id']
            st.rerun()
