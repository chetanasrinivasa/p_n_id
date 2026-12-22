"""Session state shared by all six workspaces: documents, analysis, selection, focus and navigation.

Selections are stored under plain session keys (not widget keys) so they survive switching workspaces.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import streamlit as st

import demo_mode
import review as rv
import simulated_demo as sd
from demo_correction import demo_spec
from workbench_ui import adapter as A, layered_adapter as LA, theme as T

ROOT = A.ROOT
DEV_DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
DEV_PSM = ROOT / 'inputs' / '214THP1-SPINM-PSM-1000-001-7P00.docx'
S = st.session_state
PAGES: dict = {}            # workspace id -> st.Page (set by app.py on every run)


# ------------------------------------------------------------------------------------------- persistence helpers

def keep(name, default=None):
    if name not in S:
        S[name] = default
    return S[name]


def wkey(name, default=None):
    """Widget key mirrored from a persistent value (restored before the widget is created)."""
    keep(name, default)
    S['_w_' + name] = S[name]
    return '_w_' + name


def synced(name, required=False):
    """on_change callback copying the widget value to its persistent key. With required=True a deselection (None, e.g.
    clicking the selected segment again) is ignored and the previous choice is restored on the next run."""
    def cb():
        v = S['_w_' + name]
        if v is not None or not required:
            S[name] = v
    return cb


def go(page_id, **values):
    for k, v in values.items():
        S[k] = v
    st.switch_page(PAGES[page_id])


def focus(bbox, view='*', zoom=0):
    n = S.get('wb_focus_n', 0) + 1
    S['wb_focus_n'] = n
    S['wb_focus'] = {'b': list(bbox), 'n': n, 'view': view, 'zoom': zoom}


def focus_for(view):
    f = S.get('wb_focus')
    if f and f['view'] in ('*', view):
        return {'b': f['b'], 'n': f['n'], 'zoom': f.get('zoom', 0)}
    return None


def select_instance(instance_id, view='*'):
    """Shared selection: the instance is highlighted (and focused) in every workspace."""
    S['sel_instance'] = instance_id
    d = drawing()
    if d is not None and instance_id:
        try:
            focus(d.rect_to_view(d.instance(instance_id)['bbox']), view)
        except A.AdapterError:
            pass


# ------------------------------------------------------------------------------------------- simulation / safety

def simulation_enabled():
    return sd.enabled() and not demo_mode.live_correction_enabled()


def guard():
    """The workbench refuses to run beside production correction."""
    if demo_mode.live_correction_enabled():
        st.error('This demonstration workbench refuses to run while production correction is enabled. '
                 f'Unset {demo_mode.ENV} and restart.')
        st.stop()


# ------------------------------------------------------------------------------------------- documents

def loaded():
    return bool(S.get('ev_analysis')) and S.get('wb_drawing_sha') is not None


def drawing():
    """The loaded ORIGINAL drawing (read-only adapter view)."""
    if not S.get('ev_key'):
        return None
    try:
        return A.load_drawing(rv.paths(S)[0])
    except Exception:
        return None


def current_drawing():
    """Read-only view of the working copy after corrections (the original when nothing was applied)."""
    return A.load_drawing(rv.current_pdf(S))


def analysis():
    return S.get('ev_analysis')


def ctx():
    """In-memory SIMULATED reference registry for the loaded drawing (built on first use)."""
    if not simulation_enabled() or not S.get('ev_key'):
        return None
    c = S.get('wb_ctx')
    if c is None or c[0] != S['ev_key']:
        with st.spinner('Preparing the in-memory SIMULATED reference registry for this drawing (about 20 s)…'):
            c = (S['ev_key'], sd.DemoContext.for_drawing(rv.paths(S)[0], S['ev_analysis']['candidates']))
        S['wb_ctx'] = c
    return c[1]


def _start_layered():
    """Start the provisional layer-aware inventory in the background (read-only; see layered_adapter). A failure here
    must never stop the documents from loading: it is recorded and the pages keep today's content."""
    try:
        S['wb_layered_key'] = LA.start(rv.paths(S)[0], S['ev_analysis']['candidates'])
    except Exception as e:
        S['wb_layered_key'] = None
        LA.LOG.warning('layered inventory not started: %s: %s', type(e).__name__, e)


def layered():
    """(status, result) of the provisional inventory for the loaded drawing; result is None until it is ready.
    status['state'] is absent, running, ready or failed. Never raises."""
    if not loaded():
        return {'state': 'absent', 'error': None, 'seconds': None}, None
    if 'wb_layered_key' not in S:
        _start_layered()
    key = S.get('wb_layered_key')
    if key is None:
        return {'state': 'failed', 'error': 'not started', 'seconds': None}, None
    st_ = LA.status(key)
    if st_['state'] == 'absent':           # dropped from the bounded cache: run again
        _start_layered()
        key = S.get('wb_layered_key')
        if key is None:
            return {'state': 'failed', 'error': 'not started', 'seconds': None}, None
        st_ = LA.status(key)
    return st_, (LA.result(key) if st_['state'] == 'ready' else None)


def studio_target(component):
    """(engine instance id, None) when this inventory component may open the Correction Studio, else (None, reason).
    Only the engine's classified instances qualify; the backend preview then decides eligibility (see layered_adapter)."""
    d = drawing()
    if d is None:
        return None, 'No drawing loaded'
    return LA.studio_target(component, d.instances(include_unidentified=True))


def layered_expected_seconds():
    return LA.EXPECTED_S


def _load(docs):
    for k in [k for k in S.keys() if k.startswith(('wb_', 'sel_', 'studio_', 'rec_', 'pipe_', 'val_', 'exp_', '_w_'))
              and k not in ('wb_src', '_w_wb_src', 'wb_autoloaded')]:
        del S[k]
    rv.set_inputs(S, *docs)
    with st.status('Loading documents and analysing the drawing…', expanded=True) as box:
        t = time.time()
        st.write('Recognising components, tracing pipelines and checking the specification…')
        ok = rv.analyze(S)
        if not ok:
            box.update(label='Analysis failed', state='error')
            return
        st.write('Preparing the drawing, legend inventory and layers…')
        d = A.load_drawing(rv.paths(S)[0])
        S['wb_drawing_sha'] = d.sha
        _start_layered()
        box.update(label=f'Documents loaded and analysed in {time.time() - t:.0f} s', state='complete', expanded=False)


def sidebar(compact=False):
    with st.sidebar:
        st.markdown('## Documents')
        src = st.radio('Drawing source', ['Development drawing (PSO-3005)', 'Upload documents'],
                       key=wkey('wb_src', 'Development drawing (PSO-3005)'), on_change=synced('wb_src'),
                       label_visibility='collapsed')
        docs = None
        if src.startswith('Upload'):
            ud = st.file_uploader('P&ID drawing (PDF)', type=['pdf'])
            us = st.file_uploader('Specification (PDF)', type=['pdf'])
            up = st.file_uploader('Piping material specification (DOCX, optional)', type=['docx'])
            if ud and us:
                docs = ((ud.name, ud.getvalue()), (us.name, us.getvalue()), (up.name, up.getvalue()) if up else None)
            elif ud:
                docs = ((ud.name, ud.getvalue()), (demo_spec.FILENAME, demo_spec.build_bytes()),
                        (DEV_PSM.name, DEV_PSM.read_bytes()) if DEV_PSM.exists() else None)
            st.caption('Without an uploaded specification the synthetic demo specification is used.')
        else:
            st.caption('PSO-3005 rev 02 · synthetic demo specification SYN-VSS-001 rev DEMO-1 · PSM 1000-001.')
            if DEV_DRAWING.exists():
                docs = ((DEV_DRAWING.name, DEV_DRAWING.read_bytes()), (demo_spec.FILENAME, demo_spec.build_bytes()),
                        (DEV_PSM.name, DEV_PSM.read_bytes()) if DEV_PSM.exists() else None)
        auto = (os.environ.get('TENOVA_WORKBENCH_AUTOLOAD') == '1' and not S.get('ev_key') and not S.get('wb_autoloaded')
                and src.startswith('Development') and docs is not None)
        if st.button('Load and analyse', type='primary', disabled=docs is None, use_container_width=True) or auto:
            S['wb_autoloaded'] = True
            _load(docs)
            st.rerun()
        if S.get('ev_error'):
            st.error(S['ev_error'])
        if S.get('ev_inputs'):
            rows = ''.join(f'<div class="wb-doc"><div class="k">{T.esc(k)}</div>{T.esc(v["name"])}'
                           f'<div class="h">SHA-256 {v["sha256"][:12]}… · {v["size"] / 1e6:.2f} MB</div></div>'
                           for k, v in S['ev_inputs'].items())
            with st.expander('Document details', expanded=False) if compact else st.container():
                st.markdown(rows, unsafe_allow_html=True)
                a = analysis()
                if a:
                    rs = a['ruleset']
                    st.caption(f"Specification {rs['document']} rev {rs['revision']}"
                               + (' · SYNTHETIC' if rs.get('synthetic') else '')
                               + f" · analysis {a['analysis_id'][:8]}")
            corr = rv.corrections(S)
            if corr.get('applied'):
                st.markdown(T.chip(f"{len(corr['applied'])} simulated correction(s) on the working copy", T.TEAL),
                            unsafe_allow_html=True)
        st.divider()
        st.caption('Local processing only. Documents never leave this computer. Originals are never modified.')


def require_documents():
    if not loaded():
        T.empty('No drawing loaded', 'Open the sidebar (» at the top left), choose the documents and press '
                '“Load and analyse”. Analysis takes about one minute on first load.')
        st.stop()
