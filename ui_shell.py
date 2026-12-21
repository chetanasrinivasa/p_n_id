"""Shared presentation for the Streamlit pages: theme, header, navigation, status banner, KPI strip, status colours.

Presentation only. No recognition, association, validation or replacement logic lives here, and nothing here can
enable correction: the read-only gate is demo_mode.py, enforced in the backends.
"""
from __future__ import annotations

import html

import streamlit as st

import demo_mode

esc = html.escape

NAVY = '#14284B'
INK = '#1B2430'
MUTED = '#5A6577'
LINE = '#DDE3EA'
RED = '#B42318'
AMBER = '#A15C00'
GREEN = '#1E7B34'
BLUE = '#1F5FA8'
GREY = '#6B7280'

# One status palette for the whole application (label, colour). Engineering meaning is unchanged; only display.
STATUS = {
    'MISMATCH': ('Mismatch', RED),
    'CONFLICTING_RULES': ('Rule conflict', RED),
    'REVIEW_REQUIRED': ('Review required', AMBER),
    'COMPLIANT': ('Compliant', GREEN),
    'NOT_EVALUATED': ('Not evaluated', GREY),
}
# Drawing review (main page) row styles from workbench.classify -> colour
STYLE_COLOUR = {'recognized': BLUE, 'ambiguous': AMBER, 'mismatch': RED, 'rejected': GREY, 'corrected': GREEN}

PAGES = (('app.py', 'Drawing review'), ('pages/1_Engineering_validation.py', 'Engineering validation'),
         ('pages/2_Recognition_benchmark.py', 'Recognition benchmark'), ('pages/3_Ownership_review.py', 'Ownership review'))

LIMITATIONS = (
    '**Live correction is not authorised.** Independent re-verification (P3B) reproduced a replacement that deleted '
    'an unrelated filled mark while every integrity check passed (C-01, partially resolved). Corrected-PDF '
    'generation and download are disabled in this application.',
    '**Valve specifications are synthetic** (single-rule demo specification and SYN-VSS-001 rev A/B). They are not '
    'Tenova or customer requirements. The PSM is the actual project document; its index extraction is incomplete for '
    'some blocks, and the completeness is reported with each analysis.',
    '**One development drawing.** All results come from PSO-3005. Whole-sheet recognition recall has not been '
    'measured against engineer-annotated ground truth, and the pipeline-association reference annotation was '
    'AI-authored.',
    '**Pipeline association can be provisional or ambiguous.** Such findings stay *Review required* until an engineer '
    'resolves the specific uncertainty. Other open items from the independent re-verification include pipe-gap '
    'association, uncertain identity exclusion, drawing scope and clipping.',
    '**"Authoritative"** is this prototype\'s internal state for a finding based on established facts. It is not an '
    'engineering certification or release.',
    'Documents are processed locally on this machine and are not sent to any external service.',
)

CSS = f"""<style>
.stApp {{background:#F4F6F9;}}
[data-testid="stHeader"] {{background:transparent; height:2.2rem;}}
.block-container {{padding:0.9rem 1.5rem 1.2rem 1.5rem; max-width:100%;}}
h1, h2, h3, h4, h5 {{color:{NAVY}; letter-spacing:-.01em;}}
/* header */
.tv-head {{display:flex; justify-content:space-between; align-items:center; padding:.2rem 8.5rem .45rem 0;}}
.tv-title {{font-size:1.8rem; font-weight:700; color:{NAVY}; line-height:1.15;}}
.tv-title .sep {{color:#8C96A5; font-weight:400; margin:0 .35rem;}}
.tv-sub {{font-size:.84rem; color:{MUTED}; letter-spacing:.02em; margin-top:.1rem;}}
.tv-mode {{font-size:.74rem; font-weight:700; letter-spacing:.04em; padding:.32rem .8rem; border-radius:4px;
          white-space:nowrap;}}
.tv-mode.ro {{background:#FDF1DC; color:#8A5300; border:1px solid #F1D49A;}}
.tv-mode.live {{background:#FBE4E1; color:#8A1F11; border:1px solid #E8A9A0;}}
/* navigation */
.st-key-tv_nav {{border-bottom:1px solid {LINE}; margin:-.2rem 0 .1rem 0; gap:0;}}
.st-key-tv_nav [data-testid="stPageLink"] a {{padding:.25rem .1rem .45rem .1rem; border-radius:0; margin-right:2.4rem;
          border-bottom:3px solid transparent; background:transparent !important;}}
.st-key-tv_nav [data-testid="stPageLink"] a p {{font-size:1.05rem; color:{MUTED};}}
.st-key-tv_nav [class*="st-key-nav_active"] [data-testid="stPageLink"] a {{border-bottom-color:{NAVY};}}
.st-key-tv_nav [class*="st-key-nav_active"] [data-testid="stPageLink"] a p {{color:{NAVY}; font-weight:700;}}
[class*="st-key-nav_"] {{margin-right:2.2rem;}}
.tv-navnote {{font-size:.72rem; color:{MUTED}; text-align:right; padding-top:.45rem; letter-spacing:.02em;}}
/* status banner */
.tv-banner {{background:#FDF6E7; border:1px solid #F1D49A; border-radius:5px; color:#7A4A00; font-size:.86rem;
            padding:.45rem .8rem;}}
.tv-banner.live {{background:#FBEDEA; border-color:#E8A9A0; color:#8A1F11;}}
.st-key-tv_limits [data-testid="stExpander"] details {{border:none; background:transparent;}}
.st-key-tv_limits [data-testid="stExpander"] summary {{padding:.1rem .2rem; min-height:0;}}
.st-key-tv_limits [data-testid="stExpander"] summary p {{font-size:.76rem; color:#7A4A00;}}
/* KPI strip */
[data-testid="stMetric"] {{background:#fff; border-color:{LINE} !important; padding:.45rem .8rem .35rem .8rem;}}
[data-testid="stMetricLabel"] p {{font-size:.8rem; color:{MUTED};}}
[data-testid="stMetricValue"] {{font-size:1.75rem; font-weight:700; color:{NAVY}; line-height:1.15;}}
/* cards */
[class*="st-key-card"] {{background:#fff; border-radius:6px;}}
.tv-card-title {{font-size:1.12rem; font-weight:700; color:{NAVY}; margin:0 0 .1rem 0;}}
.tv-card-sub {{font-size:.8rem; color:{MUTED}; margin-bottom:.2rem;}}
.tv-sec {{font-size:.98rem; font-weight:700; color:{NAVY}; margin:.55rem 0 .2rem 0; padding-top:.35rem;
         border-top:1px solid {LINE};}}
.tv-sec.first {{border-top:none; padding-top:0; margin-top:.1rem;}}
.tv-chip {{display:inline-block; font-size:.76rem; font-weight:600; padding:.12rem .55rem; border-radius:4px;
          white-space:nowrap; vertical-align:middle;}}
.tv-big {{font-size:1.35rem; font-weight:700; color:{NAVY};}}
table.tv-kv {{width:100%; border-collapse:collapse; font-size:.84rem;}}
table.tv-kv td {{padding:.14rem .3rem .14rem 0; vertical-align:top; border:none;}}
table.tv-kv td:first-child {{color:{MUTED}; width:38%;}}
table.tv-kv code, .tv-code {{font-size:.78rem;}}
.tv-doc {{border-bottom:1px solid #EEF1F5; padding:.3rem 0 .32rem 0;}}
.tv-doc .k {{font-size:.72rem; color:{MUTED}; font-weight:600;}}
.tv-doc .v {{font-size:.84rem; color:{INK}; word-break:break-all; line-height:1.25;}}
.tv-doc .s {{font-size:.68rem; font-weight:700; letter-spacing:.03em; text-transform:uppercase;}}
.tv-note {{font-size:.76rem; color:{MUTED};}}
.tv-finding {{border-left:4px solid; padding:.35rem .65rem; background:#F7F8FA; font-size:.86rem; margin:.2rem 0 .35rem 0;}}
.tv-legend {{font-size:.72rem; color:{MUTED};}}
.tv-legend b {{display:inline-block; width:.7rem; height:.7rem; margin:0 .25rem -.08rem .6rem; border:2px solid;}}
.tv-check {{font-size:.8rem; margin:.05rem 0;}}
.tv-ro {{background:#FDF6E7; border:1px solid #F1D49A; border-radius:5px; padding:.45rem .7rem; font-size:.84rem;
        color:#7A4A00;}}
div[data-testid="stExpander"] details summary p {{font-size:.86rem;}}
[data-testid="stImageCaption"] {{font-size:.74rem;}}
</style>"""


def setup(page_title='TENOVA | P&ID Engineering Intelligence'):
    st.set_page_config(page_title=page_title, layout='wide', initial_sidebar_state='collapsed')
    st.markdown(CSS, unsafe_allow_html=True)


def header(active):
    """Application header, mode chip and page navigation. `active` is the page label."""
    live = demo_mode.live_correction_enabled()
    st.markdown(
        '<div class="tv-head"><div><div class="tv-title">TENOVA<span class="sep">|</span>P&amp;ID Engineering '
        'Intelligence</div><div class="tv-sub">CREATIVE · Engineering Review Workbench</div></div>'
        f'<div class="tv-mode {"live" if live else "ro"}">{esc(demo_mode.mode_label())}</div></div>',
        unsafe_allow_html=True)
    with st.container(key='tv_nav', horizontal=True, vertical_alignment='bottom', gap='large'):
        for path, label in PAGES:
            with st.container(key=f"nav_{'active' if label == active else 'x'}_{label.split()[0].lower()}",
                              width='content'):
                try:
                    st.page_link(path, label=label)
                except Exception:   # a page run on its own (unit tests) has no page registry: show the label
                    st.markdown(f'<span class="tv-note">{esc(label)}</span>', unsafe_allow_html=True)


def banner():
    """The single read-only status banner, with the limitations behind an expander."""
    if demo_mode.live_correction_enabled():
        st.markdown('<div class="tv-banner live"><b>LIVE CORRECTION ENABLED (developer mode).</b> Independent '
                    're-verification found an unresolved replacement-integrity defect (C-01): corrected output must '
                    'not be used. Valve specifications are synthetic; findings require engineering review.</div>',
                    unsafe_allow_html=True)
    else:
        st.markdown('<div class="tv-banner"><b>Read-only demonstration.</b> Corrected-PDF generation is disabled: '
                    'independent re-verification found an unresolved replacement-integrity defect (C-01). Valve '
                    'specifications are synthetic; every finding requires engineering review.</div>',
                    unsafe_allow_html=True)
    with st.container(key='tv_limits'):
        with st.expander('Limitations and open items'):
            st.markdown('\n'.join(f'- {x}' for x in LIMITATIONS))


def kpis(items):
    """KPI strip: items are (key, label, value, colour, help). Uses st.metric so values stay machine-readable."""
    st.markdown('<style>' + ''.join(
        f'.st-key-kpi_{k} [data-testid="stMetricValue"] {{color:{c};}}' for k, _, _, c, _ in items) + '</style>',
        unsafe_allow_html=True)
    for col, (k, label, value, colour, help_) in zip(st.columns(len(items), gap='small'), items):
        with col.container(key=f'kpi_{k}'):
            st.metric(label, value, help=help_, border=True)


def chip(text, colour):
    return (f'<span class="tv-chip" style="color:{colour}; background:{colour}1A; border:1px solid {colour}55">'
            f'{esc(text)}</span>')


def kv(rows):
    return '<table class="tv-kv">' + ''.join(f'<tr><td>{esc(k)}</td><td>{v}</td></tr>' for k, v in rows) + '</table>'


def sec(title, first=False):
    st.markdown(f'<div class="tv-sec{" first" if first else ""}">{esc(title)}</div>', unsafe_allow_html=True)


def card_title(title, sub=None):
    st.markdown(f'<div class="tv-card-title">{esc(title)}</div>'
                + (f'<div class="tv-card-sub">{sub}</div>' if sub else ''), unsafe_allow_html=True)


DOC_STATE = {'uploaded': GREEN, 'configured': BLUE, 'missing': GREY, 'unsupported': RED, 'optional': GREY,
             'synthetic': AMBER}


def doc_row(label, value, state, note=''):
    """One document line in the document panel: label, filename (or reason), status word."""
    colour = DOC_STATE.get(state, GREY)
    st.markdown(f'<div class="tv-doc"><div class="k">{esc(label)} · <span class="s" style="color:{colour}">'
                f'{esc(state)}</span></div><div class="v">{esc(value)}</div>'
                + (f'<div class="tv-note">{note}</div>' if note else '') + '</div>', unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def legend_symbol(label, scale=4):
    """Reference image of a legend symbol (project legend PSO-0100) by valve type label, or None."""
    from recognition import library
    lib = library.load()
    for s in lib.symbols:
        if s.supported and s.label.lower().startswith(label.lower()):
            return lib.reference_png(s, scale)
    return None


@st.cache_data(show_spinner=False)
def legend_identity():
    from recognition import library
    lib = library.load()
    return lib.config['legend']['drawing_number'], lib.config['version']
