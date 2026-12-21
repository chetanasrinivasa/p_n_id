"""Ownership review (P4 Phase 2B-R2): read-only ownership evidence and the engineer review prototype (Approach D).

Nothing on this page modifies a PDF. The ownership engine is run on the fixed local drawing; its evidence is drawn
read-only. Engineer authorizations and template approvals are recorded in the local, git-ignored store
(local_ownership/). Authorizations are not applied: live correction stays gated (C-01 open, Phase 2C blocked).
"""
from pathlib import Path

import fitz
import pandas as pd
import streamlit as st

import ui_shell as ui
from replacement import ownership_review as R
from replacement import ownership_viz as V
from replacement import template_library as TL

ROOT = Path(__file__).resolve().parents[1]
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'

ui.setup()
esc = ui.esc
ui.header('Ownership review')
ui.banner()
st.markdown('<div class="tv-banner"><b>Ownership verification prototype (Phase 2B-R2).</b> Automatic ownership is '
            'established only against <b>approved templates</b>; anything else is refused or routed to engineer '
            'review. Nothing on this page modifies a PDF. Engineer authorizations are recorded locally and are '
            '<b>not applied</b>: C-01 remains open and corrected-PDF generation stays disabled.</div>',
            unsafe_allow_html=True)

store = TL.TemplateStore()
templates = store.all()


def library_section():
    with st.container(border=True, key='card_tpl'):
        ui.card_title('Template library', esc(f'{len(templates)} template version(s) · store {store.root}'))
        if not templates:
            st.info('No templates in the local store. Create pending legend templates with '
                    '`python tools/templates.py extract-legend`; approval is a separate, named step.')
            return
        st.dataframe(pd.DataFrame([{
            'Template': t['template_id'], 'Version': t['version'], 'Type': t['component_type'],
            'Variant': t['variant'], 'Source': t['provenance'].get('kind'), 'Status': t['approval']['status'],
            'Used by the engine': 'yes' if TL.is_approved(t) else 'no',
            'Approved by': t['approval'].get('approved_by', ''), 'Tolerance': t['tolerance'].get('basis')}
            for t in templates]), hide_index=True, width='stretch')
        pending = [t for t in templates if t['approval']['status'] == 'pending']
        if pending:
            ui.sec('Approve a pending template (named engineer)')
            choice = st.selectbox('Pending template', [f"{t['template_id']} v{t['version']}" for t in pending],
                                  key='tpl_pending')
            t = pending[[f"{t['template_id']} v{t['version']}" for t in pending].index(choice)]
            probs = TL.validate(t)
            st.markdown('Validation: ' + ('complete, no foreign geometry' if not probs else
                                          '<b>does not validate</b>: ' + esc('; '.join(probs))),
                        unsafe_allow_html=True)
            who = st.text_input('Approving engineer (full name)', key='tpl_approver')
            note = st.text_input('Approval note', key='tpl_note')
            if st.button('Approve template version', key='tpl_approve', disabled=bool(probs)):
                try:
                    store.approve(t['template_id'], t['version'], who, note)
                    st.success(f"{t['template_id']} v{t['version']} approved by {who}.")
                except TL.TemplateError as e:
                    st.error(f'Not approved: {e}')


if not DRAWING.exists():
    st.info('The fixed local drawing (inputs/) is not present; only the template library is shown.')
    library_section()
    st.stop()


@st.cache_data(show_spinner='Recognising candidates (read-only)…')
def candidates(mtime):
    from recognition import library, pipeline
    res = pipeline.detect(str(DRAWING), library.load(), ocr=False)
    return [c for c in res['candidates'] if c['recognition_status'] == 'classified' and c['type'] in TL.KNOWN_TYPES]


cands = candidates(DRAWING.stat().st_mtime)
approved = {vt: len(store.approved_for(vt)) for vt in TL.KNOWN_TYPES}
ui.kpis([('cand', 'Classified candidates', len(cands), ui.NAVY, 'Ball, butterfly, globe and gate candidates.'),
         ('tpl', 'Approved templates', sum(approved.values()), ui.GREEN if sum(approved.values()) else ui.AMBER,
          ', '.join(f'{k}: {v}' for k, v in approved.items())),
         ('mode', 'Correction', 'disabled', ui.AMBER, 'Authorizations are recorded, never applied (Phase 2C).')])

left, right = st.columns([55, 45], gap='small')
with left, st.container(border=True, key='card_own'):
    ui.card_title('Ownership evidence', 'Run the engine on one candidate (read-only)')
    labels = [f"{c['id']} · {c['type']}" for c in cands]
    pick = st.selectbox('Candidate', labels, key='own_cand') if labels else None
    if pick and st.button('Verify ownership', key='own_run'):
        from replacement.vector_replace import frame_from_candidate
        from recognition import library
        c = cands[labels.index(pick)]
        lib = library.load()
        with fitz.open(DRAWING) as doc:
            pkg = R.review_package(doc, doc[0], frame_from_candidate(c), c['type'], lib, store)
            img = V.render(doc, doc[0], frame_from_candidate(c), pkg)
        st.session_state['own_pkg'] = (pick, pkg, img)
    if st.session_state.get('own_pkg') and st.session_state['own_pkg'][0] == pick:
        _, pkg, img = st.session_state['own_pkg']
        colour = {'automatic': ui.GREEN, 'review': ui.AMBER, 'refused': ui.NAVY}[pkg['decision']]
        st.markdown(ui.chip({'automatic': 'Ownership established (automatic)', 'review': 'Engineer review required',
                             'refused': 'Refused'}[pkg['decision']], colour), unsafe_allow_html=True)
        st.markdown(esc(pkg['reason'][:1500]))
        st.image(img, width='stretch')
        rows = pkg['rows']
        st.dataframe(pd.DataFrame([{'Path (stream:start-end)': f"{r['span'][0]}:{r['span'][1]}-{r['span'][2]}",
                                    'State': r['state'], 'Reason': r['reason'], 'Paint': r['paint'],
                                    'Layer': r['layer']} for r in rows]), hide_index=True, width='stretch')

with right, st.container(border=True, key='card_rev'):
    ui.card_title('Engineer review (prototype)', 'Path-level confirmation; recorded locally, never applied')
    entry = st.session_state.get('own_pkg')
    if not entry or entry[0] != pick:
        st.markdown('Verify a candidate first.')
    elif entry[1]['decision'] != 'review':
        st.markdown('Only <b>review</b> outcomes can be authorized. Automatic results need no authorization; '
                    'refusals cannot be overridden (Shared, Ambiguous, Unsupported or Protected paths are never '
                    'removable).', unsafe_allow_html=True)
    else:
        pkg = entry[1]
        i = st.selectbox('Proposal', range(len(pkg['proposals'])), key='rev_prop',
                         format_func=lambda k: f"{k}: {pkg['proposals'][k]['template']['template_id']} "
                                               f"v{pkg['proposals'][k]['template']['version']}")
        p = pkg['proposals'][i]
        st.markdown('Waivable reasons: ' + esc('; '.join(p['reasons'])))
        if p['graphics_state_problems']:
            st.error('Not authorizable: ' + '; '.join(p['graphics_state_problems']))
        confirmed = [s for s in p['owned_spans']
                     if st.checkbox(f'Confirm path {s[0]}:{s[1]}-{s[2]} belongs to the symbol', key=f'rev_{i}_{s}')]
        who = st.text_input('Engineer (full name)', key='rev_who')
        note = st.text_input('Note', key='rev_note')
        if st.button('Record authorization (not applied)', key='rev_record'):
            try:
                rec = R.authorize(pkg, i, confirmed, who, DRAWING, 0, note)
                st.success(f"Authorization recorded ({rec['record_sha256'][:12]}). It is not applied.")
            except R.AuthorizationError as e:
                st.error(f'Not authorized: {e}')

library_section()
