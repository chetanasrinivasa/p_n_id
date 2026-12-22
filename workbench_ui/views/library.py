"""1. Symbol Library: a compact, category-based catalogue of the engineering symbols of the project legend.

Each entry shows the symbol as drawn (legend sheet crop; a drawing crop for the few families without a legend region),
its name, how often it is detected on the loaded drawing and whether it is supported for replacement. Three things
are kept apart, in the list and in the inspector:
- in the legend: the symbol appears on the project legend sheet;
- detected on this drawing: the replacement engine's recognition (confirmed / ambiguous / rejected look-alike) and the
  PROVISIONAL layer-aware inventory, which is not checked by a Tenova engineer;
- supported for replacement: a type the replacement engine can insert; each instance is still decided by the engine
  and its backend checks in the Correction Studio.
"""
from __future__ import annotations

import streamlit as st

from workbench_ui import adapter as A, design as D, inventory_view as IV, state
from workbench_ui.listview import tiles
from workbench_ui.views.common import b64
from workbench_ui.views import workspace as W

S = state.S
ALL = 'all'
EXTRA = {'actuator': ('Actuators', '#0E7490'), 'line_style': ('Line styles', '#475569'),
         'other': ('Other legend entries', '#94A3B8')}
ORDER = list(IV.KINDS) + list(EXTRA)


def _cat(k):
    return D.CATEGORY[k][:2] if k in D.CATEGORY else EXTRA.get(k, (k.replace('_', ' ').capitalize(), D.MUTED))


def _support(e):
    """(label, colour) of replacement support: the engine's type capability, never a per-instance decision."""
    if e['engine'] and e['engine']['replacement_target_supported']:
        return 'Replaceable', D.TEAL
    if e['engine'] and e['engine']['recognition_supported']:
        return 'Recognition only', D.AMBER
    if e['engine']:
        return 'Reference negative', D.MUTED
    return 'Not replaceable', D.MUTED


def catalogue(inv, res):
    """One entry per symbol: the engine's legend symbols merged with the layer-aware families of the same name.
    Without the inventory (running or unavailable): the engine's symbols and the other legend entries only."""
    out = {}
    thumbs = (res or {}).get('thumbnails') or {}
    for c in (res or {}).get('legend_coverage') or []:
        t = thumbs.get(c['family'])
        out[c['family']] = {'id': c['family'], 'kind': c['kind'], 'label': IV.family_label(c['family'], res),
                            'legend_label': c['label'], 'in_legend': c['in_legend'],
                            'detected': c['found_on_drawing'], 'engine': None,
                            'img': ('data:image/png;base64,' + t['png']) if t else None,
                            'img_source': t['source'] if t else None}
    for r in inv['components']:
        fam = IV.engine_family(r['type_id'])
        e = out.setdefault(fam, {'id': fam, 'kind': 'valve', 'label': r['display_name'], 'legend_label': r['legend_label'],
                                 'in_legend': True, 'detected': None, 'img': None, 'img_source': None})
        e['engine'] = r
        e['label'] = r['display_name']
        e['legend_label'] = r['legend_label']
        e['img'], e['img_source'] = b64(r['preview_png']), 'legend'
    if not res:
        for k, u in enumerate(inv['unextracted']):
            out[f'other-{k}'] = {'id': f'other-{k}', 'kind': 'other', 'label': u['display_name'],
                                 'legend_label': u['display_name'], 'in_legend': True, 'detected': None, 'engine': None,
                                 'img': b64(u['crop_png']), 'img_source': 'legend'}
    return list(out.values())


def _engine_counts(e):
    r = e['engine']
    return (r['recognized_instance_count'], r['ambiguous_instance_count'], r['rejected_lookalike_count']) if r else None


def _tile(e):
    sup, colour = _support(e)
    bits = []
    if e['detected'] is not None:
        bits.append(f"{e['detected']} detected")
    if e['engine']:
        n, amb, rej = _engine_counts(e)
        bits.append(f'{n} confirmed' + (f' · {amb} ambiguous' if amb else ''))
    if not bits:
        bits.append('in legend' if e['in_legend'] else 'drawing only')
    badges = D.badge(sup, colour) if sup != 'Not replaceable' else ''
    if not e['in_legend']:
        badges += D.badge('Not in legend', D.MUTED)
    return {'id': e['id'], 'title': e['label'], 'sub': ' · '.join(bits), 'img': e['img'], 'badges': badges,
            'color': _cat(e['kind'])[1], 'group': _cat(e['kind'])[0],
            'dim': not (e['detected'] or (e['engine'] and sum(_engine_counts(e)))),
            'tip': e['legend_label']}


def render():
    W.header('Symbol Library', 'Engineering symbol catalogue from the project legend sheet', refreshed=True)
    state.require_documents()
    d = state.drawing()
    D.body_height('calc(100dvh - 168px)')
    inv = d.legend_inventory()
    src = inv['source']
    left, centre, right = D.docked('library', (0.8, 2.5, 1.0), dock_px={'left': 300, 'right': 400})
    with st.container(key='tn_bottom'):
        status, res = IV.status_bar('on this drawing')
    ready = status['state'] == 'ready' and res is not None
    entries = catalogue(inv, res if ready else None)
    per = {k: sum(e['kind'] == k for e in entries) for k in ORDER}
    sel = next((e for e in entries if e['id'] == S.get('lib_sym')), None)

    # ------------------------------------------------------------------ left dock: categories and filters
    with left:
        D.dock_title('Categories', 'layers', f'{len(entries)} symbols')
        with st.container(key='tn_lscroll'):
            kinds = [ALL] + [k for k in ORDER if per[k]]
            if state.keep('lib_kind', ALL) not in kinds:
                S['lib_kind'] = ALL
            kind = st.radio('Category', kinds, key=state.wkey('lib_kind'), on_change=state.synced('lib_kind'),
                            format_func=lambda k: f'All symbols  ·  {len(entries)}' if k == ALL
                            else f'{_cat(k)[0]}  ·  {per[k]}', label_visibility='collapsed')
            query = st.text_input('Search', key=state.wkey('lib_query', ''), on_change=state.synced('lib_query'),
                                  placeholder='e.g. reducer, solenoid, butterfly')
            detected_only = st.checkbox('Detected on this drawing', key=state.wkey('lib_found', False),
                                        on_change=state.synced('lib_found'))
            replaceable = st.checkbox('Replaceable only', key=state.wkey('lib_repl', False),
                                      on_change=state.synced('lib_repl'),
                                      help='Types the replacement engine can insert as a replacement')
            st.markdown('<div class="tn-section" style="margin-top:6px">Legend source</div>'
                        f'<div class="tn-list-note">{IV.esc(src["document"])}<br>“{IV.esc(src["panel"])}” panel, '
                        f'sheet {src["page"] + 1}</div>', unsafe_allow_html=True)
            if ready:
                st.markdown('<div class="tn-list-note" style="margin-top:6px">“Detected” counts come from the '
                            'provisional layer-aware inventory; “confirmed” from the replacement engine.</div>',
                            unsafe_allow_html=True)

    q = (query or '').strip().lower()
    shown = [e for e in entries if (kind in (None, ALL) or e['kind'] == kind)
             and (not detected_only or e['detected'] or (e['engine'] and sum(_engine_counts(e))))
             and (not replaceable or _support(e)[0] == 'Replaceable')
             and (not q or q in f"{e['label']} {e['legend_label']} {e['id']}".lower())]
    shown.sort(key=lambda e: (ORDER.index(e['kind']) if e['kind'] in ORDER else 99,
                              -(e['detected'] or 0) - (sum(_engine_counts(e)) if e['engine'] else 0), e['label']))

    # ------------------------------------------------------------------ centre: catalogue
    with centre:
        W.canvas_heading('Symbols', f'{len(shown)} of {len(entries)} · grouped by category'
                         + ('' if ready else ' · layer-aware families appear when recognition completes'))
        with st.container(key='lib_grid'):
            picked = tiles('lib_tiles', [_tile(e) for e in shown], sel['id'] if sel else None,
                           height='calc(var(--tn-body-h) - 64px)', tile_width=232,
                           empty='No symbol matches these filters.')
        if picked:
            S['lib_sym'] = picked
            st.rerun()

    # ------------------------------------------------------------------ right dock: symbol inspector
    with right:
        D.dock_title('Symbol', 'valve')
        with st.container(key='tn_rscroll'):
            if sel is None:
                st.markdown('<div class="tn-list-note">Select a symbol to see where it comes from, how often it is '
                            'detected on this drawing and whether it can be used for replacement.</div>',
                            unsafe_allow_html=True)
                _limitations(inv)
            else:
                _inspector(sel, ready, status)
        with st.container(key='tn_rfoot'):
            n_draw = (sel['detected'] or 0) if sel else 0
            if sel and sel['engine']:
                n_draw = max(n_draw, sum(_engine_counts(sel)))
            can = bool(sel and sel['kind'] in IV.KINDS and n_draw)
            if st.button('Show on drawing', type='primary', use_container_width=True, icon=':material/frame_inspect:',
                         disabled=not can, help='Opens Component Recognition filtered to this symbol family'):
                state.go('recognition', rec_link_family=(sel['kind'], sel['id']), rec_comp=None, sel_instance=None)
            if st.button('Clear selection', use_container_width=True, disabled=sel is None):
                S['lib_sym'] = None
                st.rerun()


def _inspector(e, ready, status):
    label, colour = _cat(e['kind'])
    sup, sup_c = _support(e)
    img = f'<img src="{e["img"]}" alt=""/>' if e['img'] else '<span class="tn-list-note">no glyph</span>'
    src = {'legend': 'as drawn on the legend sheet', 'drawing': 'as drawn on this drawing (no legend region)'}.get(
        e['img_source'], '')
    kv = [('Legend entry', IV.esc(e['legend_label']) if e['in_legend'] else 'not in the legend'),
          ('Category', IV.esc(label))]
    if e['detected'] is not None:
        kv.append(('Detected', f"<b>{e['detected']}</b> on this drawing · provisional (layer-aware)"))
    elif e['kind'] != 'other':
        kv.append(('Detected', 'layer-aware pass ' + ('has no pass for this symbol' if ready else
                                                      ('running…' if status['state'] == 'running' else 'unavailable'))))
    if e['engine']:
        n, amb, rej = _engine_counts(e)
        kv.append(('Replacement engine', f'<b>{n}</b> confirmed' + (f' · {amb} ambiguous' if amb else '')
                   + (f' · {rej} rejected look-alike{"s" if rej != 1 else ""}' if rej else '')))
        kv.append(('Engine type', f"<code>{IV.esc(e['engine']['type_id'])}</code>"))
    kv.append(('Replacement', D.badge(sup, sup_c)))
    note = {'Replaceable': 'The replacement engine can insert this symbol and replace it. Each instance is still '
                           'decided by the engine and the backend checks in the Correction Studio.',
            'Recognition only': 'Recognised by the replacement engine, but not available as a replacement.',
            'Reference negative': 'Used by the replacement engine to reject look-alikes; neither recognised as a '
                                  'valve nor inserted.' + (' Its rejected look-alikes are the shapes listed in '
                                                           'Component Recognition under “engine look-alikes”.'
                                                           if e['engine'] and e['engine']['rejected_lookalike_count']
                                                           else ''),
            'Not replaceable': 'Recognised by the provisional layer-aware passes only; the replacement engine '
                               'neither recognises nor inserts it.'}[sup]
    st.markdown(f'<div class="tn-sym">{img}</div><div class="tn-insp"><h4>{IV.esc(e["label"])}</h4>'
                f'<div style="margin:0 0 9px">{D.badge(label, colour)}'
                + (' ' + D.badge('Provisional count', D.AMBER) if e['detected'] is not None else '') + '</div>'
                f'<dl class="tn-kv">' + ''.join(f'<dt>{k}</dt><dd>{v}</dd>' for k, v in kv) + '</dl></div>'
                f'<div class="tn-box {"elig" if sup == "Replaceable" else "none"}" style="margin-top:8px">'
                f'<div class="hd">Replacement support</div><p>{note}</p></div>'
                + (f'<div class="tn-list-note" style="margin-top:6px">Image {src}.</div>' if src else ''),
                unsafe_allow_html=True)
    if e['detected'] is not None:
        st.markdown(IV.provisional_box({'source': 'inventory'}), unsafe_allow_html=True)


def _limitations(inv):
    cov = inv['coverage']
    st.markdown('<div class="tn-section" style="margin-top:8px">Coverage and limitations</div>'
                '<div class="tn-list-note"><ul style="margin:4px 0 0 16px;padding:0">'
                f"<li>Replacement engine: {cov['configured_reference_count']} configured legend references "
                f"({IV.esc(', '.join(A.type_label(t) for t in cov['supported_type_ids']))}).</li>"
                '<li>Check and plug valves are reference negatives: used to reject look-alikes, neither recognised '
                'nor inserted.</li>'
                '<li>Layer-aware families are provisional recognition, not checked by a Tenova engineer.</li>'
                '<li>Counts are recognition results on this drawing, not verified detection accuracy.</li>'
                '</ul></div>', unsafe_allow_html=True)
