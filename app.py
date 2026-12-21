"""TENOVA P&ID Engineering Intelligence: Drawing review. Run locally: streamlit run app.py

Layout and interaction only. State and logic live in workbench.py; recognition in engine.py (baseline) or
recognition/ (generalized); validation and correction in engine.py; shared presentation in ui_shell.py.
All results shown are live engine output. Correction is gated by demo_mode.py (read-only by default).
"""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

import demo_mode
import ui_shell as ui
import workbench as wb

ui.setup()
S = st.session_state
S.setdefault('run_id', 0)
esc = ui.esc
LIVE = demo_mode.live_correction_enabled()


@st.cache_data(max_entries=24, show_spinner=False)
def pipeline_png(path, sha, pipeline_json, clip, scale, highlight, hide_layers):
    return wb.render_pipeline(path, json.loads(pipeline_json), clip, scale, highlight, hide_layers)


@st.cache_data(max_entries=4, show_spinner=False)
def layer_names(path, sha):
    return wb.drawing_layers(path)


@st.cache_data(max_entries=48, show_spinner=False)
def render(path, sha, marks, clip, scale, hide_layers=()):  # sha keys the cache to file content
    return wb.render_png(path, 0, marks, clip, scale, hide_layers)


@st.cache_data(max_entries=16, show_spinner=False)
def preview(path, sha, candidate_json, clip, scale, method='overlay', target_type='ball', detections_json=None):
    """(png, None) or (None, reason) when vector replacement is refused."""
    try:
        return wb.render_preview(path, json.loads(candidate_json), clip, scale, method, target_type,
                                 json.loads(detections_json) if detections_json else None), None
    except Exception as e:
        return None, str(e)


@st.cache_data(show_spinner=False)
def library_preview():
    from recognition import library
    lib = library.load()
    return lib.config['version'], lib.config['legend']['drawing_number'], [
        (s.label, s.supported, s.legend_label, lib.reference_png(s, 4)) for s in lib.symbols]


@st.cache_data(max_entries=8, show_spinner=False)
def evidence(path, sha, rule_json):
    return wb.spec_evidence(path, json.loads(rule_json))


@st.cache_data(show_spinner=False)
def layer_roles():
    """Actual layer-name -> role mapping from the association configuration (no names are invented)."""
    cfg = json.loads((Path(__file__).parent / 'association' / 'config.json').read_text())['layers']
    roles = {}
    for role, names in cfg.items():
        if isinstance(names, list):
            for n in names:
                roles.setdefault(n, role.replace('_', ' '))
    return roles


def ocr_text(raw):
    return '<code>' + esc(raw or '').replace('\n', ' &#x23CE; ') + '</code>' if raw else '<i>none</i>'


def to_zoom():
    """Selecting a valve focuses the drawing on it (zoom 4x around the valve) when the whole sheet is shown."""
    if S.get('extent', 'Fit page') == 'Fit page':
        S['extent'] = 'Zoom 4×'


ui.header('Drawing review')
ui.banner()
notice_slot = st.container()
kpi_slot = st.container()
left, centre, right = st.columns([16, 52, 32], gap='small')

# ----------------------------------------------------------------------------- left: documents, layers, settings
with left, st.container(border=True, key='card_docs'):
    ui.card_title('Documents')
    leg_no, lib_ver = ui.legend_identity()
    inp = S.get('inputs') or {}
    d_i, s_i = inp.get('drawing'), inp.get('spec')
    failed = bool(S.get('error'))
    ui.doc_row('P&ID drawing', d_i['name'] if d_i else 'not uploaded',
               ('unsupported' if failed else 'uploaded') if d_i else 'missing')
    ui.doc_row('Project legend', f'{leg_no} · library {lib_ver}', 'configured')
    ui.doc_row('Valve specification', s_i['name'] if s_i else 'not uploaded',
               ('unsupported' if failed else 'synthetic') if s_i else 'missing',
               'controlled synthetic demo format, not a customer requirement' if s_i else '')
    ui.doc_row('Piping Material Specification (PSM)', 'not used by this view', 'optional',
               'PSM line checks run on Engineering validation')
    with st.expander('Upload or replace documents', expanded=not S.get('input_key')):
        up_d = st.file_uploader('P&ID drawing (vector PDF)', type=['pdf'], key='up_drawing')
        up_s = st.file_uploader('Valve specification (PDF)', type=['pdf'], key='up_spec')
    status = wb.set_inputs(S, (up_d.name, up_d.getvalue()) if up_d else None,
                           (up_s.name, up_s.getvalue()) if up_s else None)
    if status in ('reset', 'cleared'):
        S['notice'] = 'Input documents changed: previous recognition results, decisions and outputs were discarded.'
    det = st.radio('Recognition method', list(wb.DETECTORS), format_func=wb.DETECTORS.get, key='detector_choice',
                   help='Generalized recognition reads legend symbols (butterfly, ball, globe, gate) in any '
                        'orientation and scale and traces pipeline context. The baseline calibrated detector '
                        '(same-size horizontal butterfly valves) is kept for comparison.')
    if wb.set_detector(S, det) and S.get('input_key'):
        S['notice'] = f'Recognition method changed to {wb.DETECTORS[det]}. Run the analysis again.'
    if LIVE:
        cm = st.radio('Correction method', list(wb.CORRECTION_METHODS), format_func=wb.CORRECTION_METHODS.get,
                      key='correction_choice', disabled=bool(S.get('decision')),
                      help='Vector replacement removes the symbol\'s own vector paths and inserts the replacement '
                           'in the same layer, verified before saving, with no overlay fallback.')
        if not S.get('decision'):
            wb.set_correction_method(S, cm)
    if st.button('Run recognition & validation', type='primary', width='stretch', disabled=not S.get('input_key')):
        with st.spinner('Extracting vector geometry, reading valve numbers, parsing specification…'):
            wb.run_validation(S)
        S.pop('notice', None)
        t = wb.target(S)
        S['focus_id'] = t['id'] if t else (S['report']['candidates'][0]['id'] if S.get('report') and S['report']['candidates'] else None)
    if S.get('report'):
        st.caption('Running again discards the current decision and outputs.')
    if not LIVE:
        st.caption('Correction method: not available in read-only mode.')

    if S.get('input_key'):
        dp0 = str(wb.paths(S)[0])
        roles = layer_roles()
        ui.sec('Layers')
        st.multiselect('Hidden layers (display only)', layer_names(dp0, S.inputs['drawing']['sha256']),
                       key='hide_layers', placeholder='all layers shown',
                       format_func=lambda n: f'{n} · {roles[n]}' if n in roles else n,
                       help='PDF optional-content layers of the drawing, with their role from the association '
                            'configuration. Hiding affects the rendered view only; the PDF is never changed.')
    with st.expander('Advanced settings'):
        if S.get('inputs'):
            for role, label in (('drawing', 'Drawing'), ('spec', 'Specification')):
                i = S.inputs[role]
                st.caption(f"{label}: {i['size'] / 1024:.0f} KB · sha256 {i['sha256'][:16]}…")
        st.markdown('<div class="tv-legend">' + ''.join(
            f'<div><b style="border-color:{c}"></b>{esc(lbl)}</div>' for c, lbl in wb.STATUS_STYLE.values())
            + '</div>', unsafe_allow_html=True)
        if S.get('detector', 'baseline') == 'generalized':
            st.caption('Generalized recognition: legend-driven library (PSO-0100), evaluated on one drawing only.')
            ver, legend_no, syms = library_preview()
            st.caption(f'Symbol library {ver} · references from {legend_no}')
            for label, supported, legend_label, png in syms:
                st.image(png, caption=f"{label} · {'supported' if supported else 'reference negative'}",
                         width='stretch')
        else:
            st.caption('Baseline calibrated detector: same-size horizontal butterfly valves (layer I15P FITTINGS), '
                       'single-rule synthetic specification format.')

if S.get('notice'):
    notice_slot.warning(S['notice'])


def stop_with(message, kind='info'):
    with centre, st.container(border=True, key='card_empty'):
        getattr(st, kind)(message)
    st.stop()


if not S.get('input_key'):
    with centre, st.container(border=True, key='card_empty'):
        ui.card_title('Drawing review', 'Single-rule valve check with the drawing, its symbols and pipeline context')
        st.info('Upload the P&ID drawing and the valve specification in the Documents panel to begin.')
        try:
            st.page_link('pages/1_Engineering_validation.py', label='Multi-rule engineering validation with PSM checks →')
        except Exception:   # page run on its own (unit tests): no page registry
            pass
    st.stop()
if S.get('error'):
    stop_with('Recognition or specification parsing failed. No results are shown and no document was changed.\n\n'
              f"**{S['error']}**\n\nCheck that the drawing is the original vector P&ID and that the specification "
              'is the controlled demo format, then run the analysis again.', 'error')
if not S.get('report'):
    stop_with('Documents loaded. Choose the recognition method and run the analysis from the Documents panel.')

r = S.report
generalized = r.get('detector') == 'generalized'
rule, finding = r['rule'], r['finding']
tgt = wb.target(S)
fs = wb.finding_state(S)
all_rows = wb.classify(S)
row_by_id = {row['id']: row for row in all_rows}
pipe = r.get('pipeline') if generalized else None
pipe_ok = bool(pipe and not pipe.get('error'))
dp, sp, op = (str(p) for p in wb.paths(S))
d_sha, s_sha = S.inputs['drawing']['sha256'], S.inputs['spec']['sha256']
hide = tuple(sorted(S.get('hide_layers') or ()))


def context(cid):
    """Pipeline, fluid and piping class from drawing-derived association; unknown values stay explicit."""
    a = wb.association_for(S, cid) if pipe_ok else None
    if not a:
        return {'Pipeline': 'not traced' if not generalized else 'not associated', 'Fluid': 'unknown',
                'Piping class': 'unknown', 'assoc': None}
    lt = a.get('line_tag')
    line = (a.get('engineer') or {}).get('confirmed_line') or (lt or {}).get('normalized')
    return {'Pipeline': f"{line or 'unknown'} ({wb.ASSOC_LABEL[a['state']].lower()})",
            'Fluid': (lt or {}).get('parsed', {}).get('fluid') or 'unknown',
            'Piping class': (lt or {}).get('parsed', {}).get('piping_class') or 'unknown', 'assoc': a}


ctx = {row['id']: context(row['id']) for row in all_rows}


def review_status(row):
    if tgt is not None and row['id'] == tgt['id']:
        return row['Correction']
    a = ctx[row['id']]['assoc']
    if a and a.get('engineer'):
        return f"Pipeline confirmed by {a['engineer']['reviewer']}"
    return 'no decision recorded'


# ---------------------------------------------------------------- inventory filters (widget values from last run)
keep = set(S.get(f'type_filter_{S.run_id}') or []) if generalized else None
f_val = set(S.get('inv_validation') or [])
f_unc = S.get('inv_uncertainty', 'All')
f_fluid = set(S.get('inv_fluid') or [])
f_q = (S.get('inv_search') or '').strip().lower()


def shown(row):
    if keep is not None and row['type_key'] not in keep and not (tgt and row['id'] == tgt['id']):
        return False
    if f_val and row['Validation'] not in f_val:
        return False
    if f_unc == 'Uncertain only' and row['style'] != 'ambiguous':
        return False
    if f_unc == 'Established only' and row['style'] == 'ambiguous':
        return False
    if f_fluid and ctx[row['id']]['Fluid'] not in f_fluid:
        return False
    return not f_q or f_q in f"{row['Valve no.']} {ctx[row['id']]['Pipeline']}".lower()


if generalized:   # default type filter: every recognised type except rejected lookalikes (as before)
    tc = wb.type_counts(S)
    S.setdefault(f'type_filter_{S.run_id}', [k for k in sorted(tc) if k != 'rejected_lookalike'])
    keep = set(S[f'type_filter_{S.run_id}'])
rows = [row for row in all_rows if shown(row)]
shown_ids = {row['id'] for row in rows}
cands = [c for c in r['candidates'] if c['id'] in shown_ids]
cand_by_id = {c['id']: c for c in cands}
sig = abs(hash((tuple(sorted(keep or ())), tuple(sorted(f_val)), f_unc, tuple(sorted(f_fluid)), f_q))) % 10 ** 8
inv_key = f'inventory_{S.run_id}_{sig}'
sel_rows = tuple((S.get(inv_key) or {}).get('selection', {}).get('rows', []))
if (inv_key, sel_rows) != S.get('_inv_rows'):
    S['_inv_rows'] = (inv_key, sel_rows)
    if sel_rows and sel_rows[0] < len(rows):
        S['focus_id'] = rows[sel_rows[0]]['id']
        to_zoom()
if cands and S.get('focus_id') not in cand_by_id:
    S['focus_id'] = tgt['id'] if tgt and tgt['id'] in cand_by_id else cands[0]['id']

# ----------------------------------------------------------------------------- KPI strip
m = wb.metrics(S)
n_lines = len({t['normalized'] for t in pipe['line_tags'] if t['normalized']}) if pipe_ok else None
with kpi_slot:
    ui.kpis([
        ('cand', 'Valve candidates', m['candidates'], ui.NAVY,
         'Valve symbols detected on the drawing (rejected lookalikes excluded). A detection count, not a finding.'),
        ('ids', 'IDs read (OCR)', f"{m['ids_read']} / {m['candidates']}", ui.NAVY,
         'Valve identification (OCR): candidates whose valve number was read as an exact 4-digit tag.'),
        ('lines', 'Identified pipelines', n_lines if n_lines is not None else 'n/a', ui.NAVY,
         'Distinct line numbers read from the drawing text (generalized recognition only). Not a count of '
         'verified pipe runs.'),
        ('unc', 'Uncertain IDs', m['uncertain'], ui.AMBER,
         'Candidates whose valve number is unread or duplicated, or whose symbol is ambiguous: review required.'),
        ('mm', 'Provisional mismatches', m['mismatches'], ui.RED,
         'Valves whose detected type differs from the single synthetic rule. Provisional until an engineer decides.'),
        ('open', 'Open findings', m['open'], ui.AMBER, 'Findings awaiting an engineer decision.'),
        ('rej', 'Rejected', m['rejected'], ui.GREY, 'Findings rejected by the engineer (drawing unchanged).'),
        ('res', 'Resolved', m['resolved'], ui.GREEN, 'Findings approved and corrected (live developer mode only).'),
    ])

# ----------------------------------------------------------------------------- centre: drawing + inventory
with centre:
    with st.container(border=True, key='card_drawing'):
        h1, h2 = st.columns([58, 42], vertical_alignment='bottom')
        h1.markdown(f'<div class="tv-card-title">{esc(Path(S.inputs["drawing"]["name"]).stem)}</div>'
                    f'<div class="tv-card-sub">{esc(wb.DETECTORS[r.get("detector", "baseline")])} · '
                    f'{len(cands)} of {len(all_rows)} components shown</div>', unsafe_allow_html=True)
        if cands:
            h2.selectbox('Selected valve', [c['id'] for c in cands], key='focus_id', on_change=to_zoom,
                         format_func=lambda i: f"{row_by_id[i]['Valve no.']} · {row_by_id[i]['Validation']}")
        t1, t2 = st.columns([55, 45], vertical_alignment='bottom')
        views = ['Original', 'Recognition overlay'] + (['Revised'] if S.get('change') else []) + \
            (['Pipeline context'] if pipe_ok else [])
        S.setdefault(f'view_{S.run_id}', 'Recognition overlay')
        if S[f'view_{S.run_id}'] not in views:
            S[f'view_{S.run_id}'] = 'Recognition overlay'
        view = t1.segmented_control('View', views, required=True,
                                    key=f'view_{S.run_id}',
                                    format_func=lambda v: 'Pipeline connectivity' if v == 'Pipeline context' else v)
        S.setdefault('extent', 'Fit page')
        mode = t2.segmented_control('Extent', ['Fit page', 'Zoom 2×', 'Zoom 4×', 'Zoom 8×', 'Focus'],
                                    required=True, key='extent',
                                    help='Zoom and Focus centre on the selected valve. Use the expand icon on the '
                                         'drawing for a full-screen view.')
        if not cands:
            st.warning('No component matches the inventory filters. Change the filters below. Unclassified '
                       'proposals are not listed as valves.')
        else:
            focus = cand_by_id[S.focus_id]
            page_box = wb.page_rect(dp)
            if mode == 'Fit page':
                clip, scale = None, 0.75
            elif mode.startswith('Zoom'):
                clip = wb.zoom_clip(page_box, focus['center'], int(mode.split()[1][:-1]))
                scale = 1800 / (clip[2] - clip[0])
            else:
                clip = wb.region(focus, 110, 70)
                scale = 1800 / (clip[2] - clip[0])
            clip = tuple(round(v, 2) for v in clip) if clip else None
            src_path, src_sha, marks = dp, d_sha, ()
            legend = ''
            if view == 'Recognition overlay':
                marks = tuple((tuple(c['bbox']), wb.STATUS_STYLE[row_by_id[c['id']]['style']][0],
                               row_by_id[c['id']]['Valve no.'], c['id'] == focus['id']) for c in cands)
                caption = 'Recognition overlay (display only, never written to the PDF). Selected valve: heavy frame.'
                legend = ''.join(f'<b style="border-color:{c}"></b>{esc(lbl)}' for c, lbl in wb.STATUS_STYLE.values()
                                 if lbl != 'Graphical correction applied' or S.get('change'))
            elif view == 'Revised':
                src_path, src_sha = op, S.change['output_sha256']
                marks = ((tuple(tgt['bbox']), wb.STATUS_STYLE['corrected'][0], 'corrected', True),)
                caption = 'Revised drawing: corrected DEMO ONLY copy (green frame is display only)'
            elif view == 'Pipeline context':
                caption = 'Pipeline connectivity (display only). Magenta: path traced for the selected valve.'
                legend = ('<b style="border-color:#1F5FA8"></b>pipe network<b style="border-color:#7B3FA0"></b>reducer'
                          '<b style="border-color:#E67E22"></b>unclassified in-line item'
                          '<b style="border-color:#1E7B34"></b>association supported'
                          '<b style="border-color:#A15C00"></b>provisional'
                          '<b style="border-color:#B42318"></b>ambiguous<b style="border-color:#8C96A5"></b>unresolved')
            else:
                caption = 'Original drawing (unchanged input)'
            if view == 'Pipeline context':
                st.image(pipeline_png(dp, d_sha, json.dumps(pipe), clip, round(scale, 3), focus['id'], hide),
                         caption=caption, width='stretch')
            else:
                st.image(render(src_path, src_sha, marks, clip, round(scale, 3), hide if src_path == dp else ()),
                         caption=caption, width='stretch')
            if legend:
                st.markdown(f'<div class="tv-legend">{legend}</div>', unsafe_allow_html=True)
            if hide:
                st.caption(f"Hidden layers: {', '.join(hide)}")

    with st.container(border=True, key='card_inventory'):
        i1, i2, i3 = st.columns([40, 32, 28], vertical_alignment='bottom')
        i1.markdown('<div class="tv-card-title">Component inventory</div>'
                    '<div class="tv-card-sub">Select a row to inspect and focus the drawing</div>',
                    unsafe_allow_html=True)
        i2.text_input('Search valve or pipeline', key='inv_search', placeholder='e.g. 4300 or QCW',
                      label_visibility='collapsed')
        n_active = sum(bool(x) for x in (f_val, f_unc != 'All', f_fluid))
        with i3.popover(f'Filters{f" ({n_active} active)" if n_active else ""}', width='stretch'):
            if generalized:
                st.multiselect('Valve type', sorted(tc, key=lambda k: (k == 'rejected_lookalike', k)),
                               key=f'type_filter_{S.run_id}',
                               format_func=lambda k: f"{k.replace('_', ' ')} ({tc[k]})")
            st.multiselect('Validation status', sorted({row['Validation'] for row in all_rows}),
                           key='inv_validation', placeholder='all')
            st.radio('Recognition uncertainty', ['All', 'Uncertain only', 'Established only'],
                     key='inv_uncertainty', horizontal=True)
            fluids = sorted({c['Fluid'] for c in ctx.values()})
            st.multiselect('Fluid service', fluids, key='inv_fluid', placeholder='all',
                           disabled=fluids == ['unknown'],
                           help=None if pipe_ok else 'Fluid comes from pipeline association (generalized only).')
        df = pd.DataFrame([{'Valve no.': row['Valve no.'], 'Type': row['Detected type'],
                            'Pipeline': ctx[row['id']]['Pipeline'], 'Fluid': ctx[row['id']]['Fluid'],
                            'Piping class': ctx[row['id']]['Piping class'], 'Recognition': row['Recognition'],
                            'Validation': row['Validation'], 'Review status': review_status(row),
                            'style': row['style']} for row in rows],
                          columns=['Valve no.', 'Type', 'Pipeline', 'Fluid', 'Piping class', 'Recognition',
                                   'Validation', 'Review status', 'style'])
        cols = [c for c in df.columns if c != 'style']
        styled = df[cols].style.apply(
            lambda col: [f'color: {ui.STYLE_COLOUR[s]}; font-weight: 600' for s in df['style']],
            subset=['Valve no.', 'Validation'])
        st.dataframe(styled, hide_index=True, on_select='rerun', selection_mode='single-row', key=inv_key,
                     height=min(36 + 35 * max(len(rows), 1), 300), width='stretch')
        if generalized:
            rec = r['recognition']
            st.caption(' · '.join(f"{k.replace('_', ' ')} {v}" for k, v in sorted(tc.items()))
                       + f" · unclassified proposals hidden {rec['unknown_candidates_hidden']}"
                       + f" · {rec['capability']['kind'].replace('_', ' ')} · library {rec['library_version']} · "
                       + f"{rec['timings'].get('page1_recognition_s', 0):.1f} s recognition + "
                       + f"{rec['timings'].get('page1_ocr_s', 0):.1f} s OCR")

        if generalized and st.toggle('Show symbol crops (actual drawing)', key=f'crops_{S.run_id}'):
            gcols = st.columns(6)
            for i, c in enumerate(cands[:60]):
                row = row_by_id[c['id']]
                gcols[i % 6].image(render(dp, d_sha, (), tuple(round(v, 2) for v in wb.region(c, 24, 18)), 5.0),
                                   caption=f"{row['Detected type']} · {row['Recognition']} · {row['Valve no.']}",
                                   width='stretch')
            if len(cands) > 60:
                st.caption(f'First 60 of {len(cands)} shown; narrow the filters to see others.')

        if pipe_ok:
            with st.expander(f"Line-tag inventory: {len(pipe['line_tags'])} line numbers read from the drawing text"):
                st.dataframe(pd.DataFrame([{
                    'Raw text (drawing)': t['raw_text'], 'Normalized': t['normalized'] or '',
                    'Fluid': t['parsed']['fluid'], 'Size (in)': t['parsed']['size_in'] or 'not defined',
                    'Piping class': t['parsed']['piping_class'], 'Unit': t['parsed']['plant_unit'],
                    'Sequence': t['parsed']['sequence'], 'Suffixes': ' '.join(t['parsed']['suffixes']),
                    'Attachment': t['attachment_status'] + (f" ({t['attachment']['kind']}, {t['attachment']['distance']} pt)"
                                                            if t['attachment'] else ''),
                    'Issues': '; '.join(t['parsed']['issues'] + t['parsed']['normalization']),
                    'Source': t['text_source']} for t in pipe['line_tags']]), hide_index=True, width='stretch',
                    height=260)
                n = pipe['summary']
                st.caption(f"Network: {n['pipe_edges']} pipe edges, {n['junctions']} junctions, {n['inline_edges']} "
                           f"in-line items, {n['crossings_not_connected']} crossings (not connected), terminals "
                           f"{n['terminals']}. Association: {pipe['state_counts']}. Parser: PSM Annex 1 format (raw "
                           f"text kept; nothing corrected against the PSM). Time {pipe['timings']['total_s']} s.")
        elif pipe and pipe.get('error'):
            st.warning(f"Pipeline context could not be extracted: {pipe['error']}. Association stays manual.")

        with st.expander('Technical evidence: raw OCR, coordinates, run log'):
            st.dataframe(pd.DataFrame([{
                'Ref': c['id'], 'Page': c['page'] + 1, 'Valve no. (parsed)': c['valve_number'] or '',
                'Raw OCR': (c['raw_ocr'] or '').replace('\n', ' ⏎ '), 'Bbox (PDF pt)': ', '.join(f'{v:.1f}' for v in c['bbox']),
                'Orientation': c['orientation'], 'Method': c['method'], 'Recognition status': c['recognition_status'],
                **({'Type': c['type'], 'Signature conf.': c['match_score'], 'Template': f"{c['template_best']} "
                    f"{c['template_score'] if c['template_score'] is not None else ''}".strip(),
                    'Angle': c['angle_deg'], 'Port spacing': c['scale']['port_spacing'],
                    'Generators': '+'.join(c['candidate_generators']), 'Layers': ', '.join(c['source_layers']),
                    'Ports (x, y, connected)': '; '.join(f"{p['x']:.1f},{p['y']:.1f},{'y' if p['connected'] else 'n'}"
                                                         for p in c['ports']),
                    'OCR status': (c['ocr'] or {}).get('status', 'not read'),
                    'OCR conf.': (c['ocr'] or {}).get('confidence')} if generalized else {}),
            } for c in cands]), hide_index=True, width='stretch', height=260)
            st.caption(f"Drawing sha256 {r['source_sha256']} · Spec sha256 {rule['spec_sha256']} · "
                       'Raw OCR is preserved verbatim; only an exact 4-digit trailing line is accepted as a valve number.')
            st.code('\n'.join(S.get('run_log', [])[-15:]) or 'No events', language=None)

if not cands:
    st.stop()

# ----------------------------------------------------------------------------- right: selected component inspector
with right, st.container(border=True, key='card_inspector'):
    frow = row_by_id[focus['id']]
    colour = ui.STYLE_COLOUR[frow['style']]
    is_target = tgt is not None and focus['id'] == tgt['id']
    c_ctx = ctx[focus['id']]
    arec = c_ctx['assoc']
    lt = (arec or {}).get('line_tag')
    size = (arec or {}).get('evidence', {}).get('size') or {}

    # 1. Component identity
    st.markdown(f"<div style='display:flex;justify-content:space-between;align-items:center'>"
                f"<span class='tv-big'>Valve {esc(frow['Valve no.'])}</span>"
                f"{ui.chip(frow['Validation'], colour)}</div>", unsafe_allow_html=True)
    o = focus.get('ocr') or {}
    id_state = (o.get('status') if generalized else ('read' if focus['valve_number'] else 'not read')) or 'not read'
    nominal = (f"{size['valve_label_size_in']} in (valve label)" if size.get('valve_label_size_in') else
               f"{lt['parsed']['size_in']} in (line number)" if lt and lt['parsed'].get('size_in') else
               'not read from the drawing')
    st.markdown(ui.kv([
        ('Detected type', f"<b>{esc(focus['type'].replace('_', ' ').capitalize())}</b>"),
        ('Nominal size', esc(str(nominal))),
        ('Classification', esc(frow['Recognition'])),
        ('Valve identification (OCR)', esc(f"{focus['valve_number'] or 'unread'} · {id_state}")
         + (f" · <span style='color:{ui.AMBER}'>uncertain</span>" if frow['style'] == 'ambiguous' else '')),
        ('Reference', esc(f"{focus['id']} · page {focus['page'] + 1}")),
    ]), unsafe_allow_html=True)

    # 2. Engineering context
    ui.sec('Engineering context')
    if fs == 'resolved' and is_target:
        a_state = f"<span style='color:{ui.GREEN}'>Engineer-confirmed (manual)</span>"
    elif arec:
        est = arec['state'] == 'algorithmically_supported' or arec.get('engineer')
        a_state = (f"<span style='color:{ui.GREEN if est else ui.AMBER}; font-weight:600'>"
                   f"{esc(wb.ASSOC_LABEL[arec['state']])}</span>"
                   + ('' if est else ' · established only after engineer confirmation'))
    else:
        a_state = f"<span style='color:{ui.AMBER}'>Not traced: engineer confirmation required</span>"
    line = (arec.get('engineer') or {}).get('confirmed_line') or (lt or {}).get('normalized') if arec else None
    st.markdown(ui.kv([
        ('Associated pipeline', f'<code>{esc(line)}</code>' if line else 'unknown'),
        ('Fluid service', esc(c_ctx['Fluid'])), ('Piping class', esc(c_ctx['Piping class'])),
        ('Association status', a_state),
    ]), unsafe_allow_html=True)

    # 3. Visual comparison
    ui.sec('Actual symbol vs required symbol')
    crop = wb.region(focus)
    c1, c2 = st.columns(2)
    c1.image(render(dp, d_sha, (), crop, 8.0), width=230,
             caption='Original input (unchanged)' if is_target and fs == 'resolved'
             else f"Drawing: {focus['type'].replace('_', ' ')} (actual)")
    if is_target and fs == 'resolved':
        c2.image(render(op, S.change['output_sha256'], (), crop, 8.0), caption='Corrected PDF (saved copy)',
                 width='stretch')
    elif is_target:
        req = ui.legend_symbol(rule['required_type'])
        if req:
            c2.image(req, width=230, caption=f"Required: {rule['required_type']} (legend {leg_no}) · "
                                                   'synthetic requirement')
        else:
            c2.caption(f"Required: {rule['required_type']} (no legend reference symbol available)")
    else:
        c2.markdown(f"<div class='tv-note' style='padding-top:1.5rem'>No requirement for this valve: rule "
                    f"{esc(rule['rule_id'])} applies to valve {esc(rule['valve_number'])} only.</div>",
                    unsafe_allow_html=True)
    if is_target and fs == 'open' and LIVE:
        with st.expander('Correction preview (unsaved, developer mode)'):
            method = S.get('correction_method', 'overlay')
            png, why = preview(dp, d_sha, json.dumps(focus), crop, 8.0, method, finding['expected'],
                               json.dumps(cands) if generalized else None)
            if png:
                st.image(png, width='stretch', caption=f"Proposed {finding['expected']} valve "
                         f"({'vector replacement' if method == 'vector' else 'overlay'} preview, unsaved)")
            else:
                st.warning(f'Vector replacement not possible for this symbol: {why}')

    # 4. Validation finding
    ui.sec('Validation finding')
    if is_target:
        ev = evidence(sp, s_sha, json.dumps(rule))
        st.markdown(ui.kv([
            ('Outcome', f"<b style='color:{colour}'>{esc(wb.FINDING_LABEL[fs])}</b>"),
            ('Reason', esc(finding.get('reason') or f"drawing {finding.get('actual')} vs required "
                                                      f"{finding.get('expected')}")),
            ('Rule', esc(f"{rule['rule_id']} · {rule['service']} · line {rule['line_tag']}")),
            ('Source', esc(f"{S.inputs['spec']['name']} · page {ev['page']} · §{ev['section_heading'] or rule['source_section']}")
             + ('' if ev['section_consistent'] else f" <b style='color:{ui.AMBER}'>(section mismatch)</b>")),
            ('Specification nature', f"<b style='color:{ui.AMBER}'>synthetic demo specification</b>"),
        ]), unsafe_allow_html=True)
    else:
        st.markdown(ui.kv([('Outcome', f"<b style='color:{colour}'>{esc(frow['Validation'])}</b>"),
                           ('Rule', esc(f"{rule['rule_id']} applies to valve {rule['valve_number']} only"))]),
                    unsafe_allow_html=True)
        if tgt is not None:
            st.button(f"Go to finding: valve {tgt['valve_number']}", on_click=lambda: S.update(focus_id=tgt['id']))
    if frow['style'] == 'ambiguous' and focus.get('recognition_status') == 'ambiguous':
        st.warning('Symbol classification is ambiguous: the feature signature is uncertain or matches several '
                   'classes, so no class is assigned. Inspect the drawing manually.')
    elif frow['style'] == 'ambiguous':
        st.warning('Valve number could not be read reliably by OCR, or is duplicated. It is shown unaltered '
                   'and excluded from automatic matching. Inspect the drawing manually.')

    # 5. Engineering evidence (collapsed)
    ui.sec('Engineering evidence')
    with st.expander('Recognition evidence and valve identification (OCR)'):
        ev_rows = [('Raw OCR (verbatim)', ocr_text(focus['raw_ocr'])),
                   ('Method', f"{esc(focus['method'])} + Tesseract OCR · {esc(focus['orientation'])}")]
        if 'match_score' in focus:
            ev_rows += [
                ('Classification', f"{esc(focus['type'])} · {esc(focus['recognition_status'])} · signature "
                                   f"confidence {focus['match_score']:.2f} · matched: "
                                   f"{esc(', '.join(focus['signature_matches']) or 'none')}"),
                ('Template (secondary)', f"{esc(str(focus['template_best']))} {focus['template_score'] or ''} "
                                         f"({esc(str(focus['template_status']))})"),
                ('Scale · angle', f"port spacing {focus['scale']['port_spacing']} pt · ratio {focus['scale']['ratio']}"
                                  f" · {focus['angle_deg']}°"),
                ('Source layers', esc(', '.join(focus['source_layers']))),
                ('Generators', esc(' + '.join(focus['candidate_generators']))),
                ('Ports (PDF pt)', '; '.join(f"({p['x']:.1f}, {p['y']:.1f}) {'connected' if p['connected'] else 'open'}"
                                             for p in focus['ports'])),
                ('OCR', f"{esc(o.get('status', 'not read'))}" + (f" · conf {o['confidence']}" if o.get('confidence') else '')
                        + (f" · alternatives {esc(', '.join(o['conflicting_values']))}" if o.get('conflicting_values')
                           else '')),
            ]
        st.markdown(ui.kv(ev_rows), unsafe_allow_html=True)
    if arec:
        with st.expander('Pipeline association evidence'):
            sides = arec['evidence'].get('sides') or []
            rows_pc = [('State', f"<b>{esc(wb.ASSOC_LABEL[arec['state']])}</b>"
                                 + (f" (automatic: {esc(wb.ASSOC_LABEL[arec['automatic_state']])})"
                                    if arec.get('automatic_state') else '')),
                       ('Line number (drawing text)', f"<code>{esc(lt['raw_text'])}</code>" if lt else 'none reached'),
                       ('Parsed', esc(f"fluid {lt['parsed']['fluid']} · {lt['parsed']['size_in'] or 'size not defined'}\" · "
                                      f"class {lt['parsed']['piping_class']} · unit {lt['parsed']['plant_unit']} · "
                                      f"seq {lt['parsed']['sequence']}") if lt else '—'),
                       ('Tag attachment', esc(f"{lt['attachment']['kind']} · {lt['attachment']['distance']} pt") if lt
                        else '—'),
                       ('Valve label (drawing text)', esc(' '.join((arec.get('valve_label') or {}).get('raw') or []) or 'none')),
                       ('Size check', esc(f"valve {size.get('valve_label_size_in')}\" vs line {size.get('line_size_in')}\": "
                                          f"{ {True: 'consistent', False: 'differs', None: 'not checkable'}[size.get('consistent')]}")
                        if size else '—'),
                       ('Traced', esc(' | '.join(f"side {i + 1}: {s['stop']}"
                                                 + (f" (crossed {', '.join(sorted({c['kind'] for c in s['crossed']}))})"
                                                    if s['crossed'] else '') for i, s in enumerate(sides))) or '—'),
                       ('Reasons', esc('; '.join(arec['reasons'])))]
            if arec.get('candidates'):
                rows_pc.append(('Candidates', esc(' vs '.join(arec['candidates']))))
            if arec.get('engineer'):
                e = arec['engineer']
                rows_pc.append(('Engineer', esc(f"{e['reviewer']} confirmed {e['confirmed_line']} at {e['at']}")))
            st.markdown(ui.kv(rows_pc), unsafe_allow_html=True)
    if is_target:
        with st.expander('Specification evidence'):
            if ev['statement']:
                st.caption(f"“{ev['statement']}”")
            if ev['png']:
                st.image(ev['png'], caption=f'{S.inputs["spec"]["name"]}, page {ev["page"]} (highlight is display only)',
                         width='stretch')

    # 6. Review decision
    ui.sec('Review decision')
    if arec and not arec.get('engineer'):
        with st.popover('Confirm pipeline (engineer)', width='stretch'):
            choices = sorted({t['normalized'] or t['raw_text'] for t in pipe['line_tags']})
            default = (lt or {}).get('normalized')
            pick = st.selectbox('Line number', choices, index=choices.index(default) if default in choices else 0,
                                key=f'assoc_line_{focus["id"]}_{S.run_id}')
            who = st.text_input('Engineer', key=f'assoc_who_{focus["id"]}_{S.run_id}')
            if st.button('Record engineer verification', key=f'assoc_ok_{focus["id"]}_{S.run_id}'):
                try:
                    wb.confirm_association(S, focus['id'], who, pick)
                    st.rerun()
                except wb.WorkflowError as e:
                    st.error(str(e))
    if S.get('action_error'):
        st.error(S['action_error'])
    if fs == 'unresolved':
        st.warning(f"{finding['reason']} for valve {rule['valve_number']} ({finding.get('matches', 0)} matches). "
                   'No correction is proposed. Check unread or duplicate IDs in the inventory and the drawing.')
    elif fs == 'match':
        st.success(f"Drawing type ({finding['actual']}) matches the required type ({finding['expected']}) for "
                   f"valve {rule['valve_number']}. No correction proposed.")
    elif fs == 'unsupported' and finding.get('correction_geometry') == 'not_calibrated':
        st.warning(f"Mismatch {finding['actual']} → {finding['expected']} recognised, but the correction overlay "
                   'is calibrated only for the baseline butterfly block. Record the finding manually.')
    elif fs == 'unsupported':
        st.warning(f"Mismatch {finding['actual']} → {finding['expected']} is outside this PoC's correction scope.")
    elif fs == 'uncertain':
        st.warning(f"{finding['reason']}. Valve {rule['valve_number']}: specification requires "
                   f"{finding['expected']}. Confirm the symbol type manually; no correction is proposed.")
    elif fs == 'open' and not is_target:
        st.info(f"Open finding on valve {tgt['valve_number']}. Select it to review and decide.")
    elif fs == 'open':
        st.markdown(f"<div class='tv-finding' style='border-color:{ui.RED}'>Drawing shows <b>{esc(finding['actual'])}</b>;"
                    f" specification requires <b>{esc(finding['expected'])}</b>. Provisional until confirmed.</div>",
                    unsafe_allow_html=True)
        name_hint = ('file name contains it' if rule['drawing_id'] in S.inputs['drawing']['name']
                     else f"<b style='color:{ui.RED}'>file name does not contain it</b>")
        st.markdown(
            "<div class='tv-check'>Confirm against the drawing:<br>"
            f"① Drawing identity {esc(rule['drawing_id'])} ({name_hint}; title block not machine-read)<br>"
            f"② Valve number {esc(rule['valve_number'])} &nbsp;③ Symbol type {esc(finding['actual'])}<br>"
            f"④ Valve lies on pipeline <code>{esc(rule['line_tag'])}</code></div>", unsafe_allow_html=True)
        confirmed = st.checkbox('I confirm items ①–④ as the reviewing engineer', key=f"confirm_{S.run_id}")
        reviewer = st.text_input('Reviewer (recorded in the decision log)', key=f'reviewer_{S.run_id}',
                                 placeholder='Name or initials')
        b1, b2 = st.columns(2)
        if not LIVE:   # read-only demonstration mode (demo_mode.py); the backend refuses as well
            st.warning('READ-ONLY: correction cannot be approved in this demonstration. Reject or leave the '
                       'finding open; the decision is recorded, the drawing is never changed.')
        elif b1.button('Approve & generate corrected copy', type='primary', disabled=not confirmed, width='stretch'):
            S.pop('action_error', None)
            try:
                with st.spinner('Re-detecting, replacing vectors, verifying vectors, layers and rendering…'
                                if S.get('correction_method') == 'vector' else
                                'Re-detecting, applying overlay, saving and verifying…'):
                    wb.approve(S, confirmed, reviewer)
            except Exception as e:
                S['action_error'] = f'Approval failed; no corrected PDF was produced. {e}'
            st.rerun()
        if (b2 if LIVE else b1).button('Reject', width='stretch'):
            S.pop('action_error', None)
            try:
                wb.reject(S, reviewer)
            except Exception as e:
                S['action_error'] = str(e)
            st.rerun()
        if LIVE and not confirmed:
            st.caption('Approve is enabled only after explicit confirmation. Reject does not modify the drawing.')
    elif fs in ('resolved', 'rejected'):
        d = S.decision
        who = 'reviewer not recorded' if d['reviewer'] == 'not recorded' else f"by {d['reviewer']}"
        if fs == 'resolved':
            how = ('symbol vectors replaced in their own layer' if d.get('correction_method') == 'vector'
                   else 'graphical overlay')
            st.success(f"Approved ({who}) at {d['time']}. Corrected DEMO ONLY copy generated ({how}); "
                       'original drawing retained unchanged.')
        else:
            st.info(f"Rejected ({who}) at {d['time']}. No corrected PDF generated; drawing unchanged.")
        integ = S.integrity
        n_ok = sum(ch.get('status', 'PASS' if ch['passed'] else 'FAIL') == 'PASS' for ch in integ['checks'])
        n_inc = sum(ch.get('status') == 'INCONCLUSIVE' for ch in integ['checks'])
        with st.expander(f"Integrity verification: {'PASS' if integ['passed'] else 'FAIL'} "
                         f"({n_ok}/{len(integ['checks'])} checks passed"
                         + (f", {n_inc} inconclusive (not counted)" if n_inc else '') + ')',
                         expanded=not integ['passed']):
            for ch in integ['checks']:
                inc = ch.get('status') == 'INCONCLUSIVE'
                mark = '?' if inc else '✔' if ch['passed'] else '✘'
                col = ui.AMBER if inc else ui.GREEN if ch['passed'] else ui.RED
                st.markdown(f"<div class='tv-check'><b style='color:{col}'>{mark}</b> {esc(ch['check'])}"
                            f"{' · ' + esc(ch['detail']) if ch['detail'] else ''}</div>", unsafe_allow_html=True)

    # 7. Reports (read-only reports only; no corrected PDF in read-only mode)
    ui.sec('Reports')
    e1, e2, e3 = st.columns(3)
    if not LIVE:
        e1.markdown("<div class='tv-note'>Corrected PDF: disabled (read-only)</div>", unsafe_allow_html=True)
    elif fs == 'resolved' and S.integrity['passed']:
        e1.download_button('Corrected PDF', Path(op).read_bytes(),
                           f"{S.inputs['drawing']['name'].removesuffix('.pdf')}_DEMO_ONLY_corrected.pdf",
                           'application/pdf', type='primary', width='stretch')
    elif fs == 'resolved':
        e1.error('Corrected PDF withheld: integrity verification failed.')
    else:
        e1.button('Corrected PDF', disabled=True, width='stretch', help='Available after approval and verification')
    if S.get('change_log'):
        e2.download_button('Change log' if fs == 'resolved' else 'Decision log',
                           json.dumps(S.change_log, indent=2), 'DEMO_ONLY_change_log.json', 'application/json',
                           width='stretch')
    else:
        e2.button('Change log', disabled=True, width='stretch', help='Available after a review decision')
    e3.download_button('Recognition report', json.dumps(wb.recognition_report(S), indent=2),
                       'DEMO_ONLY_recognition_report.json', 'application/json', width='stretch')
    st.caption(f"Analysed: {S.inputs['drawing']['name']} · specification {S.inputs['spec']['name']} "
               f"(synthetic, rule {rule['rule_id']})")
