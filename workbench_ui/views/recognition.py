"""3. Component Recognition: every recognised component, linked between drawing, list and inspector.

Refreshed CAD-style layout: category counters, a docked component browser (category, symbol family, search, engine
filter) that can be resized and collapsed, the drawing with category colours and an overview, and an inspector that
keeps PROVISIONAL recognition (the layer-aware inventory) apart from replacement status. Replacement status comes in
three tiers, all decided outside this page: what the replacement engine recognised, whether the Correction Studio can
open it (engine decision), and the backend eligibility check for a chosen replacement symbol, run on request through
the Correction Studio's own preview (read-only, on its disposable working copy, results shared with the Studio).
While the inventory runs, or if it is unavailable, the page shows the replacement engine's instances as before.
"""
from __future__ import annotations

import streamlit as st

from workbench_ui import adapter as A, design as D, inventory_view as IV, state
from workbench_ui.listview import listview
from workbench_ui.viewer import viewer
from workbench_ui.views import studio as base
from workbench_ui.views import workspace as W

S = state.S
ALL = 'all'


def _linked_type():
    """A link from another workspace (Symbol Library, Studio) names an engine type or an inventory family."""
    t = S.get('rec_type')
    if t and t != S.get('_rec_type_seen'):
        S['_rec_type_seen'] = t
        S['rec_kind'], S['rec_family'], S['rec_query'] = 'valve', IV.engine_family(t), ''
    elif not t:
        S['_rec_type_seen'] = None
    f = S.pop('rec_link_family', None)
    if f:
        S['rec_kind'], S['rec_family'], S['rec_query'] = f[0], f[1], ''
        S['_rec_fit'] = True


def _select(d, r):
    S['rec_comp'] = r['id'] if r else None
    S['sel_instance'] = r['engine_id'] if r else None       # shared selection uses engine ids
    S['_rec_ext_seen'] = S['sel_instance']
    if r:
        IV.focus(d, r, 'recognition')


def render():
    W.header('Component Recognition', 'Recognised components, linked between drawing, list and inspector',
             refreshed=True)
    state.require_documents()
    d = state.drawing()
    _linked_type()
    top = st.container(key='tn_top')
    left, canvas, right = D.docked('recognition')
    bottom = st.container(key='tn_bottom')
    with bottom:
        status, res = IV.status_bar('on this drawing')
    ready = status['state'] == 'ready' and res is not None
    all_rows = IV.rows(d, res if ready else None)
    n_look = sum(r['lookalike'] for r in all_rows)
    show_look = bool(S.get('rec_look', False))
    rows = IV.visible(all_rows, show_look)

    ext = S.get('sel_instance')                               # selection made in another workspace
    if ext != S.get('_rec_ext_seen'):
        S['_rec_ext_seen'] = ext
        r = IV.find(all_rows, engine_id=ext) if ext else None
        if r and r['lookalike'] and not show_look:
            S['rec_look'] = show_look = True
            rows = IV.visible(all_rows, True)
        S['rec_comp'] = r['id'] if r else (None if ext else S.get('rec_comp'))
    sel = IV.find(rows, row_id=S.get('rec_comp'))

    with top:
        n_conf = sum(r['engine_status'] == 'classified' for r in rows)
        if ready:
            c = IV.counts(res)
            D.counters([('valve', c['valve'], f'{n_conf} engine-confirmed'),
                        ('piping', c['piping'], 'provisional'), ('instrument', c['instrument'], 'provisional'),
                        ('equipment', c['equipment'], 'provisional')])
        else:
            wait = '…' if status['state'] == 'running' else '—'
            D.counters([('valve', len(rows), f'{n_conf} engine-confirmed · engine only'),
                        ('piping', wait, 'layer-aware pass'), ('instrument', wait, 'layer-aware pass'),
                        ('equipment', wait, 'layer-aware pass')])

    # ------------------------------------------------------------------ left dock: component browser
    with left:
        D.dock_title('Components', 'search', f'{len(rows)} listed')
        with st.container(key='tn_lscroll'):
            per_kind = {k: sum(r['kind'] == k for r in rows) for k in IV.KINDS}
            kinds = [ALL] + [k for k in IV.KINDS if per_kind[k]]
            if state.keep('rec_kind', ALL) not in kinds:
                S['rec_kind'] = ALL
            kind = st.segmented_control(
                'Category', kinds, key=state.wkey('rec_kind'), on_change=state.synced('rec_kind', required=True),
                format_func=lambda k: f'All {len(rows)}' if k == ALL else
                f"{D.CATEGORY[k][0].split(' ')[0]} {per_kind[k]}")
            kind = None if kind in (None, ALL) else kind
            fams = {}
            for r in rows:
                if kind is None or r['kind'] == kind:
                    fams.setdefault(r['family'], [r['label'], 0])[1] += 1
            options = [''] + sorted(fams, key=lambda f: (-fams[f][1], fams[f][0]))
            if state.keep('rec_family', '') not in options:
                S['rec_family'] = ''
            family = st.selectbox('Symbol family', options, key=state.wkey('rec_family'),
                                  on_change=state.synced('rec_family'),
                                  format_func=lambda f: 'All families' if not f else f'{fams[f][0]} ({fams[f][1]})')
            query = st.text_input('Search', key=state.wkey('rec_query', ''), on_change=state.synced('rec_query'),
                                  placeholder='Tag, valve number, ID or layer')
            confirmed = st.checkbox('Engine-confirmed only', key=state.wkey('rec_confirmed', False),
                                    on_change=state.synced('rec_confirmed'),
                                    help='Components the replacement engine classifies; only these can open the '
                                         'Correction Studio.')
            if n_look:
                st.checkbox(f'Show engine look-alikes ({n_look})', key=state.wkey('rec_look', False),
                            on_change=state.synced('rec_look'),
                            help='Shapes the replacement engine considered and rejected as valves.')
            shown = sorted([r for r in rows if IV.matches(r, kind, family or None, query, confirmed)], key=IV.sort_key)
            if query and len(shown) == 1 and S.get('_rec_auto') != (query, shown[0]['id']):
                S['_rec_auto'] = (query, shown[0]['id'])          # a search that finds one component goes to it
                sel = shown[0]
                _select(d, sel)
            recon = IV.recon_html(all_rows, res if ready else None, show_look)
            if recon:
                st.markdown(recon, unsafe_allow_html=True)
            st.markdown(f'<div class="tn-list-note">{len(shown)} of {len(rows)} components'
                        + ('' if ready else ' · engine results only') + '</div>', unsafe_allow_html=True)
            picked = listview('rec_list', IV.LIST_COLUMNS, [IV.list_row(r) for r in shown],
                              sel['id'] if sel else None, height='max(260px, calc(var(--tn-body-h) - 500px))',
                              empty='No component matches these filters.')
            if picked:
                _select(d, IV.find(rows, row_id=picked))
                st.rerun()

    # ------------------------------------------------------------------ drawing
    with canvas:
        t1, t2, t3, t4 = W.canvas_heading('Drawing', 'Original drawing · click a component to inspect it',
                                          (0.42, 0.62, 0.45, 0.78))
        show_ids = t1.toggle('Tags', value=state.keep('rec_ids', True), key='_t_rec_ids')
        show_hl = t2.toggle('Highlights', value=state.keep('rec_hl', True), key='_t_rec_hl')
        show_ports = t3.toggle('Ports', value=state.keep('rec_ports', False), key='_t_rec_ports')
        S['rec_ids'], S['rec_hl'], S['rec_ports'] = show_ids, show_hl, show_ports
        narrowed = bool(kind or family or (query or '').strip())
        if t4.button('Fit highlighted', icon=':material/fit_screen:', disabled=not (narrowed and shown),
                     use_container_width=True, key='rec_fit',
                     help='Zoom to every component of the chosen category, family or search') or (
                S.pop('_rec_fit', False) and shown):
            IV.fit_highlighted(d, shown, 'recognition')
        shapes = []
        if show_hl:
            for r in shown:
                if sel and r['id'] == sel['id']:
                    continue
                sh = IV.shape(d, r, label=show_ids)
                if not narrowed and r['kind'] != 'valve':
                    sh['minz'] = 1.6                     # other tags appear when zooming in (and where they fit)
                shapes.append(sh)
        if show_ports:
            for r in shown:
                shapes += IV.ports(d, r)
        if sel:
            shapes += [IV.halo(d, sel), IV.shape(d, sel, selected=True, label=True)]
        clicked = viewer('recognition', d.render((), 3.0), shapes, focus=state.focus_for('recognition'),
                         legend=IV.legend() if show_hl else (), show_labels=show_ids,
                         height='calc(var(--tn-body-h) - 50px)', min_height=300, cad=True, minimap=True)
        if clicked and clicked.get('id') and clicked['id'] != S.get('rec_comp'):
            r = IV.find(rows, row_id=clicked['id'])
            if r:
                _select(d, r)
                st.rerun()

    # ------------------------------------------------------------------ right dock: inspector
    with right:
        D.dock_title('Inspector', 'valve')
        eid = None
        with st.container(key='tn_rscroll'):
            if sel is None:
                st.markdown('<div class="tn-list-note">Select a component in the list or on the drawing: it is '
                            'highlighted and zoomed, and its recognition details appear here.</div>',
                            unsafe_allow_html=True)
                if ready:
                    st.markdown(IV.provisional_box({'source': 'inventory'}), unsafe_allow_html=True)
            else:
                _inspector(sel)
                box, eid = IV.eligibility_box(sel, _checks(sel['engine_id']) if sel['engine_id'] else ())
                st.markdown(box, unsafe_allow_html=True)
                if eid:
                    _check_control(sel, eid)
                if sel['lookalike']:
                    st.markdown(_lookalike_box(sel), unsafe_allow_html=True)
                st.markdown(IV.provisional_box(sel), unsafe_allow_html=True)
        with st.container(key='tn_rfoot'):
            if st.button('Open in Correction Studio', type='primary', use_container_width=True,
                         icon=':material/build:', disabled=eid is None,
                         help='Only components the replacement engine confirms can be opened'):
                state.go('studio', studio_type=sel['engine_type'], studio_iid=eid, studio_result=None,
                         studio_from_link=True)
            if st.button('Clear selection', use_container_width=True, disabled=sel is None):
                _select(d, None)
                st.rerun()


def _checks(eid):
    """Backend eligibility results already computed for this engine instance on the current working copy (the
    Correction Studio's preview cache, shared with it)."""
    cache = S.get('studio_cache') or {}
    head = (cache.get('head') or (None, None))[1]
    return [(tgt, pv) for (h, iid, tgt), pv in (cache.get('previews') or {}).items() if h == head and iid == eid]


def _check_control(sel, eid):
    """Run the backend eligibility check (the Studio's read-only preview) for one replacement symbol."""
    if not state.simulation_enabled():
        st.markdown('<div class="tn-list-note">Eligibility checks run in the simulated demonstration only.</div>',
                    unsafe_allow_html=True)
        return
    job = S.get('studio_job')
    busy = bool(job and job['state'] == 'running')
    cur = S.get('wb_sim')
    if cur is None or cur[0] != S.get('ev_key'):
        if st.button('Prepare eligibility check', use_container_width=True, icon=':material/fact_check:',
                     help="Prepares the Correction Studio's disposable working copy (about 20 s); the original "
                          'drawing is not touched'):
            base.sim_session()
            st.rerun()
        return
    if busy:
        st.markdown('<div class="tn-list-note">A correction is running in the Correction Studio; checks are '
                    'available when it finishes.</div>', unsafe_allow_html=True)
        return
    sim = base.sim_session()
    head = base._head(sim)
    inv = base._inventory(sim, head)
    targets = [t for t, r in inv.items() if r['replacement_target_supported'] and t != sel['engine_type']]
    if not targets:
        return
    c1, c2 = st.columns([1.5, 1], vertical_alignment='bottom', gap='small')
    tgt = c1.selectbox('Replace with', targets, format_func=A.type_label, key=f'rec_chk_tgt_{eid}')
    if c2.button('Check', use_container_width=True, key=f'rec_chk_{eid}',
                 help='Runs the backend preview: geometry ownership and insertion of the chosen symbol (10–30 s)'):
        base._preview(sim, head, eid, tgt)
        st.rerun()
    if S.get('studio_applied'):
        st.markdown(f'<div class="tn-list-note">Checked on the current working copy '
                    f'({len(S["studio_applied"])} correction(s) applied in the Correction Studio).</div>',
                    unsafe_allow_html=True)


def _lookalike_box(r):
    cov = ', '.join(f"{IV.esc(c['label'].lower())} <code>{IV.esc(c['tag'] or c['id'])}</code>" for c in r['covered_by'])
    return ('<div class="tn-box none"><div class="hd">Engine look-alike · not a valve</div><p>The replacement engine '
            'considered this shape and rejected it as a valve. '
            + (f'The layer-aware inventory has it as {cov}, so it is not counted again.' if cov else
               'No inventory component is at this place.') + '</p></div>')


def _inspector(r):
    label, colour, _, ic = D.CATEGORY[r['kind']]
    if r['lookalike']:
        label, colour = 'Engine look-alike', D.MUTED
    badges = D.badge(label, colour)
    if r['source'] == 'inventory':
        badges += ' ' + D.badge('Provisional', D.AMBER)
    if r['engine_status']:
        badges += ' ' + D.badge(f"Engine: {IV.ENGINE_WORD[r['engine_status']]}",
                                D.TEAL if r['engine_status'] == 'classified' else D.AMBER)
    conf = '—'
    if r['grade']:
        conf = D.confidence_html(r['grade'])
        if r['confirmations']:
            conf += '<br><span style="color:#64748B;font-size:13.5px">' + IV.esc('; '.join(r['confirmations'])) + '</span>'
    kv = [('Tag / number', IV.esc(r['tag'] or 'not read')),
          ('Confidence', conf),
          ('Shape score', IV.esc(f"{r['score']:.2f} · {r['score_basis']}") if r['score'] is not None else '—'),
          ('Source layers', ' '.join(f'<code>{IV.esc(x)}</code>' for x in r['symbol_layers']) or '—'),
          ('Connected layers', ' '.join(f'<code>{IV.esc(x)}</code>' for x in r['connected_layers']) or '—'),
          ('Ports', f"{r['ports_connected']} of {len(r['ports'])} connected" if r['ports_connected'] is not None
           else (str(len(r['ports'])) if r['ports'] else '—')),
          ('Actuator', IV.esc(r['actuator'] or '—')),
          ('Inventory ID', f"<code>{IV.esc(r['id'])}</code>" if r['source'] == 'inventory' else '—'),
          ('Engine instance', f"<code>{IV.esc(r['engine_id'])}</code> · {IV.esc(A.type_label(r['engine_type']))}"
           if r['engine_id'] else 'none at this place')]
    st.markdown(f'<div class="tn-insp"><h4>{D.icon(ic, 20, colour)}{IV.esc(r["label"])}</h4>'
                f'<div style="margin:0 0 9px">{badges}</div><dl class="tn-kv">'
                + ''.join(f'<dt>{k}</dt><dd>{v}</dd>' for k, v in kv) + '</dl></div>', unsafe_allow_html=True)
