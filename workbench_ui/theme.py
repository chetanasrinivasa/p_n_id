"""Visual theme of the engineering workbench: light industrial palette, navy header, teal selection."""
from __future__ import annotations

import html

import streamlit as st

NAVY = '#102A43'
NAVY_2 = '#243B53'
TEAL = '#087F8C'
TEAL_BG = '#E6F4F5'
INK = '#1F2933'
MUTED = '#52606D'
LINE = '#D9E2EC'
BG = '#F5F7FA'
RED = '#C62828'
AMBER = '#B7791F'
GREEN = '#2E7D32'
PURPLE = '#6B3FA0'
GREY = '#7B8794'
FONT = 'Inter, "Segoe UI", "Source Sans", "Source Sans Pro", Roboto, "Helvetica Neue", Arial, sans-serif'

STATUS = {   # finding status -> (label, colour, viewer style)
    'MISMATCH': ('Mismatch', RED, 'mis'),
    'CONFLICTING_RULES': ('Rule conflict', PURPLE, 'con'),
    'REVIEW_REQUIRED': ('Review required', AMBER, 'rev'),
    'COMPLIANT': ('Compliant', GREEN, 'ok'),
    'NOT_EVALUATED': ('Not evaluated', GREY, 'ne'),
}
RECOG = {'classified': ('Confirmed', TEAL), 'ambiguous': ('Ambiguous', AMBER),
         'rejected_lookalike': ('Rejected look-alike', GREY), 'unknown': ('Unidentified', GREY)}

LIMITATIONS = (
    'SIMULATED DEMONSTRATION: approvals, the operator and the reference templates are simulated. No result is an '
    'engineering decision and no output is for engineering use.',
    'Production correction stays disabled (TENOVA_LIVE_CORRECTION unset). Corrections run only on a disposable '
    'working copy; the original PDF is never modified.',
    'Independent review item C-01 remains open; the correction capability is not qualified for production.',
    'The engineering specification used by default is SYNTHETIC (SYN-VSS-001 rev DEMO-1, including the invented rule '
    'SYN-D01). It is not a Tenova or customer requirement.',
    'Recognition covers the configured legend references only (butterfly, ball, globe, gate; check and plug as '
    'reference negatives). Other legend entries are shown but not recognized.',
    'Pipeline extents follow drawn vector connectivity only. Tees, reducers and ambiguous contacts are shown as '
    'uncertain; connectivity is not a complete engineering line definition.',
    'Correction is supported only for instances whose geometry the backend can isolate and verify. Ring-family '
    'butterflies, grid-sensitive butterflies, the lone gate 1086 and equipment-joined valves are routed to review.',
    'A corrected PDF changes symbol geometry only: valve codes, tags and the native Autodesk model are not updated.',
)


def esc(s):
    return html.escape(str(s if s is not None else ''))


CSS = f"""<style>
html, body, .stMarkdown, .stMarkdown p, button, input, textarea, select, label {{ font-family: {FONT}; }}
[data-testid="stIconMaterial"], .material-symbols-rounded {{ font-family: "Material Symbols Rounded" !important; }}
html {{ font-size: 16px; }}
.stApp {{ background: {BG}; color: {INK}; }}
.block-container {{ padding-top: 4.6rem !important; padding-bottom: 1.2rem !important; padding-left: 1.6rem !important;
                    padding-right: 1.6rem !important; max-width: none !important; }}
/* ---------------------------------------------------------------- header (Streamlit top navigation) */
header[data-testid="stHeader"] {{ background: {NAVY} !important; height: 64px !important; border-bottom: 3px solid {TEAL}; }}
header[data-testid="stHeader"] * {{ color: #FFFFFF; }}
header[data-testid="stHeader"] a, header[data-testid="stHeader"] [data-testid*="NavLink"] span {{
    font-size: 16px !important; font-weight: 600 !important; }}
header[data-testid="stHeader"] [data-testid="stTopNavLink"] {{ border-radius: 6px; padding: 6px 12px !important; }}
header[data-testid="stHeader"] [data-testid="stTopNavLinkContainer"] {{ padding: 0 !important; }}
header[data-testid="stHeader"] [data-testid*="NavLink"]:hover {{ background: rgba(255,255,255,.12) !important; }}
header[data-testid="stHeader"] [data-testid*="NavLink"][aria-current="page"],
header[data-testid="stHeader"] a[aria-current="page"] {{ background: {TEAL} !important; }}
section[data-testid="stSidebar"] {{ width: 320px !important; min-width: 320px !important; }}
[data-testid="stSidebarHeader"] {{ background: {NAVY}; height: 64px !important; margin: 0 -20px 0 -20px !important;
    width: calc(100% + 40px) !important; padding: 0 12px 0 16px !important; box-sizing: border-box;
    box-shadow: -30px 0 0 0 {NAVY}, 30px 0 0 0 {NAVY}, 0 3px 0 0 {TEAL}, -30px 3px 0 0 {TEAL}, 30px 3px 0 0 {TEAL};
    align-items: center !important; }}
[data-testid="stSidebarHeader"] img, [data-testid="stSidebarLogo"] {{ height: 50px !important; max-width: 270px !important; }}
[data-testid="stSidebarHeader"] button svg, [data-testid="stSidebarCollapseButton"] * {{ color: #fff !important; fill: #fff !important; }}
header[data-testid="stHeader"] img[data-testid="stHeaderLogo"], header[data-testid="stHeader"] [data-testid="stLogo"] {{ height: 40px !important; }}
header[data-testid="stHeader"] button svg {{ fill: #fff; color: #fff; }}
/* ---------------------------------------------------------------- typography */
h1, .wb-h1 {{ font-size: 27px !important; font-weight: 700 !important; color: {NAVY} !important; margin: 0 !important;
             padding: 0 !important; letter-spacing: -.01em; }}
h2, .wb-h2 {{ font-size: 21px !important; font-weight: 700 !important; color: {NAVY} !important; }}
h3 {{ font-size: 18px !important; font-weight: 650 !important; color: {NAVY} !important; }}
p, li, label, .stMarkdown, [data-testid="stWidgetLabel"] p {{ font-size: 16px; }}
[data-testid="stCaptionContainer"], .stCaption {{ font-size: 14px !important; color: {MUTED} !important; }}
.stButton button p, .stDownloadButton button p, [data-testid="stPopover"] button p {{ font-size: 16px !important; font-weight: 600; }}
.stButton button, .stDownloadButton button, [data-testid="stPageLink"] a {{ font-size: 16px !important; min-height: 42px;
    font-weight: 600 !important; border-radius: 7px !important; }}
.stButton button[kind="primary"], .stDownloadButton button[kind="primary"] {{ background: {TEAL} !important;
    border-color: {TEAL} !important; color: #fff !important; }}
.stButton button[kind="primary"]:disabled {{ background: #9FB3C8 !important; border-color: #9FB3C8 !important; }}
[data-testid="stExpander"] summary p {{ font-size: 16px !important; font-weight: 600; color: {NAVY}; }}
[data-testid="stExpander"] {{ background: #fff; border-radius: 8px; }}
div[data-testid="stDataFrame"] {{ font-size: 15px; }}
/* ---------------------------------------------------------------- sidebar */
section[data-testid="stSidebar"] {{ background: #FFFFFF; border-right: 1px solid {LINE}; }}
section[data-testid="stSidebar"] .block-container, section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{ padding-top: 1rem; }}
section[data-testid="stSidebar"] .wb-chip {{ white-space: normal; }}
section[data-testid="stSidebar"] h2 {{ font-size: 18px !important; margin-bottom: .2rem; }}
/* ---------------------------------------------------------------- workbench blocks */
.wb-status {{ display: flex; align-items: center; gap: 14px; flex-wrap: wrap; background: #FFF7E6; border: 1px solid #F0B429;
              border-left: 6px solid {AMBER}; border-radius: 8px; padding: 7px 14px; color: #5C3B00; font-size: 15px; }}
.wb-status b {{ color: #7A4A00; letter-spacing: .02em; }}
.wb-status .sep {{ color: #C99A3B; }}
.wb-title {{ display: flex; align-items: baseline; gap: 14px; margin: .1rem 0 .35rem 0; }}
.wb-title .sub {{ color: {MUTED}; font-size: 16px; }}
.wb-panel {{ background: #fff; border: 1px solid {LINE}; border-radius: 10px; padding: 14px 16px; margin-bottom: 10px; }}
.wb-panel h4 {{ margin: 0 0 6px 0; font-size: 18px; color: {NAVY}; font-weight: 700; }}
.wb-kv {{ display: grid; grid-template-columns: max-content 1fr; gap: 5px 14px; font-size: 15.5px; }}
.wb-kv .k {{ color: {MUTED}; }} .wb-kv .v {{ color: {INK}; font-weight: 600; word-break: break-word; }}
.wb-chip {{ display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: 14px; font-weight: 700;
            border: 1.5px solid; line-height: 1.35; white-space: nowrap; }}
.wb-metrics {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 10px; margin: 4px 0 10px 0; }}
.wb-metric {{ background: #fff; border: 1px solid {LINE}; border-radius: 10px; padding: 10px 14px; border-top: 4px solid {GREY}; }}
.wb-metric .n {{ font-size: 30px; font-weight: 750; color: {NAVY}; line-height: 1.1; }}
.wb-metric .l {{ font-size: 15px; color: {MUTED}; font-weight: 600; }}
.wb-card {{ background: #fff; border: 1px solid {LINE}; border-radius: 12px; padding: 14px; height: 100%;
            transition: box-shadow .15s, border-color .15s; }}
.wb-card:hover {{ border-color: {TEAL}; box-shadow: 0 4px 14px rgba(16,42,67,.12); }}
.wb-card .sym {{ background: #fff; border: 1px solid #EEF2F6; border-radius: 8px; height: 150px; display: flex;
                 align-items: center; justify-content: center; overflow: hidden; }}
.wb-card .sym img {{ max-height: 138px; max-width: 92%; object-fit: contain; }}
.wb-card .nm {{ font-size: 19px; font-weight: 700; color: {NAVY}; margin-top: 10px; }}
.wb-card .src {{ font-size: 14px; color: {MUTED}; margin: 2px 0 8px 0; }}
.wb-card .cnt {{ font-size: 15px; color: {INK}; margin-bottom: 8px; }}
.wb-card .cnt b {{ font-size: 22px; color: {NAVY}; }}
.wb-empty {{ background: #fff; border: 2px dashed {LINE}; border-radius: 12px; padding: 40px; text-align: center;
             color: {MUTED}; font-size: 17px; }}
.wb-empty b {{ color: {NAVY}; font-size: 21px; display: block; margin-bottom: 6px; }}
.wb-compare {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
.wb-compare .side {{ background: #fff; border: 1px solid {LINE}; border-radius: 10px; padding: 10px; text-align: center; }}
.wb-compare .side .t {{ font-size: 15px; font-weight: 700; color: {MUTED}; text-transform: uppercase; letter-spacing: .04em; }}
.wb-compare .side img {{ max-width: 100%; max-height: 170px; object-fit: contain; margin-top: 6px; }}
.wb-compare .side .n {{ font-size: 17px; font-weight: 700; color: {NAVY}; margin-top: 4px; }}
.wb-check {{ font-size: 15.5px; padding: 3px 0; }}
.wb-doc {{ font-size: 14px; color: {INK}; line-height: 1.35; padding: 6px 0; border-bottom: 1px solid #EEF2F6; }}
.wb-doc .k {{ font-size: 12px; font-weight: 700; color: {MUTED}; letter-spacing: .05em; text-transform: uppercase; }}
.wb-doc .h {{ color: {MUTED}; font-size: 12.5px; }}
.wb-refusal {{ background: #FDECEA; border: 1px solid #F5C2BD; border-left: 6px solid {RED}; border-radius: 8px;
               padding: 10px 14px; color: #611A15; font-size: 15.5px; }}
.wb-ok {{ background: #E8F5E9; border: 1px solid #B7DFB9; border-left: 6px solid {GREEN}; border-radius: 8px;
          padding: 10px 14px; color: #1B4D1F; font-size: 15.5px; }}
.wb-note {{ background: #F0F4F8; border-left: 5px solid {NAVY_2}; border-radius: 8px; padding: 9px 13px; color: {NAVY_2};
            font-size: 15px; }}
[data-testid="stTab"] p, button[data-baseweb="tab"] p {{ font-size: 16.5px !important; font-weight: 650 !important; }}
[data-testid="stTab"] {{ padding: 6px 4px !important; }}
div[data-testid="stTabs"] [data-baseweb="tab-list"] {{ gap: 14px; }}
div[data-testid="stPopover"] button {{ font-size: 15px !important; min-height: 34px; }}
div[data-baseweb="segmented-control"] button, div[data-testid="stButtonGroup"] button {{ font-size: 15.5px !important; }}
/* ---------------------------------------------------------------- correction execution */
.wb-cap {{ color: {MUTED}; font-size: 14px; margin: 2px 0 8px 0; }}
.wb-vh {{ font-weight: 700; color: {NAVY}; font-size: 16px; margin: 0 0 4px 0; }}
.wb-run {{ background: #fff; border: 1px solid {LINE}; border-left: 6px solid {TEAL}; border-radius: 10px;
          padding: 12px 16px; margin: 6px 0 10px 0; }}
.wb-run .h {{ font-size: 17px; font-weight: 700; color: {NAVY}; }}
.wb-run .now {{ font-size: 16px; font-weight: 600; color: {TEAL}; margin: 6px 0 8px 0; }}
.wb-run .st {{ display: flex; align-items: center; gap: 8px; font-size: 14.5px; padding: 3px 0; color: {MUTED}; }}
.wb-run .st .m {{ width: 20px; height: 20px; border-radius: 50%; display: inline-flex; align-items: center;
                 justify-content: center; font-size: 12px; font-weight: 700; flex: none; border: 2px solid #CBD2D9; }}
.wb-run .st.done {{ color: {INK}; }} .wb-run .st.done .m {{ background: {GREEN}; border-color: {GREEN}; color: #fff; }}
.wb-run .st.cur {{ color: {NAVY}; font-weight: 700; }}
.wb-run .st.cur .m {{ border-color: {TEAL}; border-top-color: transparent; animation: wbspin .9s linear infinite; }}
.wb-run .st .t {{ margin-left: auto; font-size: 13px; color: {MUTED}; font-weight: 500; }}
.wb-run .el {{ font-size: 13.5px; color: {MUTED}; margin-top: 8px; }}
.wb-indet {{ height: 6px; background: {TEAL_BG}; border-radius: 3px; overflow: hidden; position: relative; margin-top: 8px; }}
.wb-indet div {{ position: absolute; height: 100%; width: 35%; background: {TEAL}; border-radius: 3px;
                animation: wbindet 1.4s ease-in-out infinite; }}
@keyframes wbindet {{ 0% {{ left: -35%; }} 100% {{ left: 100%; }} }}
@keyframes wbspin {{ to {{ transform: rotate(360deg); }} }}
.wb-compare .wb-cap {{ grid-column: 1 / -1; }}
.wb-compare.sm .side {{ padding: 8px 10px; }}
.wb-compare.sm .side img {{ max-height: 118px; }}
.wb-compare.sm .side .t {{ font-size: 13px; }}
.wb-compare.sm .side .n {{ font-size: 15px; }}
/* ---------------------------------------------------------------- compact layout (1366 x 768 projectors and laptops) */
@media (max-width: 1600px) {{
  header[data-testid="stHeader"] a, header[data-testid="stHeader"] [data-testid*="NavLink"] span {{ font-size: 15px !important; }}
  header[data-testid="stHeader"] [data-testid="stTopNavLink"] {{ padding: 6px 10px !important; gap: 0 !important; }}
  header[data-testid="stHeader"] [data-testid="stTopNavLink"] > :has([data-testid="stIconMaterial"]) {{ display: none !important; }}
  section[data-testid="stSidebar"] {{ width: 272px !important; min-width: 272px !important; }}
  .wb-status {{ font-size: 13px; gap: 6px; padding: 6px 10px; }}
  .wb-status b {{ letter-spacing: 0; }}
  [data-testid="stTab"] p {{ font-size: 15px !important; }}
  [role="tablist"] {{ gap: 4px !important; }}
  .block-container {{ padding-left: 1.1rem !important; padding-right: 1.1rem !important; }}
}}
</style>"""


def setup():
    st.markdown(CSS, unsafe_allow_html=True)


def chip(text, colour):
    return (f'<span class="wb-chip" style="color:{colour};border-color:{colour};background:{colour}12">'
            f'{esc(text)}</span>')


def status_chip(status):
    label, colour, _ = STATUS.get(status, (status, GREY, 'ne'))
    return chip(label, colour)


def recog_chip(status):
    label, colour = RECOG.get(status, (status, GREY))
    return chip(label, colour)


def title(text, sub=''):
    st.markdown(f'<div class="wb-title"><span class="wb-h1">{esc(text)}</span><span class="sub">{esc(sub)}</span></div>',
                unsafe_allow_html=True)


def kv(rows):
    body = ''.join(f'<div class="k">{esc(k)}</div><div class="v">{v}</div>' for k, v in rows)
    return f'<div class="wb-kv">{body}</div>'


def panel(title_, body_html):
    st.markdown(f'<div class="wb-panel"><h4>{esc(title_)}</h4>{body_html}</div>', unsafe_allow_html=True)


def metrics(items):
    """items: (number, label, colour)"""
    cells = ''.join(f'<div class="wb-metric" style="border-top-color:{c}"><div class="n">{esc(n)}</div>'
                    f'<div class="l">{esc(lbl)}</div></div>' for n, lbl, c in items)
    st.markdown(f'<div class="wb-metrics">{cells}</div>', unsafe_allow_html=True)


def empty(head, text):
    st.markdown(f'<div class="wb-empty"><b>{esc(head)}</b>{esc(text)}</div>', unsafe_allow_html=True)


def logo_svg(compact=False):
    mark = (f'<rect x="2" y="9" width="40" height="40" rx="8" fill="{TEAL}"/>'
            f'<path d="M10 20 L22 29 L10 38 Z M34 20 L22 29 L34 38 Z" fill="#fff"/>'
            f'<line x1="5" y1="29" x2="39" y2="29" stroke="#fff" stroke-width="2.4"/>')
    if compact:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="190" height="58" viewBox="0 0 190 58">{mark}'
                f'<text x="54" y="40" font-family="Inter, Segoe UI, Source Sans Pro, Arial, sans-serif" font-size="29" '
                f'font-weight="800" fill="#fff" letter-spacing="1.5">TENOVA</text></svg>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="300" height="58" viewBox="0 0 300 58">{mark}'
            f'<text x="54" y="28" font-family="Inter, Segoe UI, Source Sans Pro, Arial, sans-serif" font-size="29" '
            f'font-weight="800" fill="#fff" letter-spacing="1.5">TENOVA</text>'
            f'<text x="55" y="49" font-family="Inter, Segoe UI, Source Sans Pro, Arial, sans-serif" font-size="15.5" '
            f'font-weight="600" fill="#9FD8DD">P&amp;ID Engineering Workbench</text></svg>')
