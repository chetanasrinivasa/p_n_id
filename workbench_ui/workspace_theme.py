"""Workspace frame theme: the Correction Studio design applied to the other five workspaces.

Same header, fixed-height drawing card and side panel, and the same type scale (heading 30 px, panel headings 22,
navigation 17, labels 16, values and buttons 17, secondary text at least 14). Injected by views/workspace.header().
"""
import streamlit as st

CSS = """<style>
[data-testid="stMainBlockContainer"] {padding:80px 24px 14px!important; max-width:none!important;}
[data-testid="stMain"] {overflow:hidden;}
section[data-testid="stSidebar"][data-collapsed="true"] {width:0!important;min-width:0!important;max-width:0!important;flex-basis:0!important;}
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {gap:0!important;}
header[data-testid="stHeader"] [data-testid*="NavLink"] span,
header[data-testid="stHeader"] a {font-size:17px!important;}
/* ------------------------------------------------------------------ header */
.st-key-ws_header {margin:0 0 16px;}
.ws-heading {font-size:30px!important;line-height:1.2!important;font-weight:730!important;letter-spacing:-.8px;
 color:#102A43;margin:0!important;padding:0!important;}
.ws-subtitle {font-size:14px;color:#62748B;line-height:1.5;margin-top:5px;}
.ws-subtitle .dot {color:#087F8C;margin:0 8px;}
.st-key-ws_header [data-testid="stHorizontalBlock"] {align-items:center;}
.st-key-ws_header button {min-height:44px!important;}
.st-key-ws_header button p {font-size:17px!important;font-weight:650!important;}
.st-key-ws_demo button {border:1px solid #B7CDD4!important;background:#EEF7F7!important;color:#075965!important;border-radius:24px!important;}
.ws-demo-status ul {margin:0 0 6px;padding-left:20px;}
.ws-demo-status li {font-size:16px;line-height:1.5;}
.ws-demo-status .off {color:#B42318;font-weight:700;} .ws-demo-status .open {color:#B54708;font-weight:700;}
[data-testid="stPopoverBody"] {font-size:16px;min-width:560px;max-width:640px;}
[data-testid="stPopoverBody"] p, [data-testid="stPopoverBody"] li {font-size:16px!important;line-height:1.45;}
/* ------------------------------------------------------------------ fixed-height body: drawing card + side panel */
.st-key-ws_body {height:calc(100dvh - 174px)!important;min-height:0!important;flex:none!important;gap:0!important;}
.st-key-ws_body > [data-testid="stLayoutWrapper"] {height:100%;}
.st-key-ws_body > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {height:100%;align-items:stretch;gap:20px!important;}
.st-key-ws_body [data-testid="stColumn"] {min-width:0;}
.st-key-ws_canvas,.st-key-ws_side,.st-key-ws_page {border:1px solid #D9E3EA;border-radius:12px;background:white;
 height:calc(100dvh - 174px)!important;min-height:0!important;flex:none!important;overflow:hidden;box-shadow:0 2px 5px rgba(16,42,67,.035);}
.st-key-ws_canvas {padding:0;gap:0!important;}
.st-key-ws_canvas > div {flex:0 0 auto!important;}
.st-key-ws_canvas [data-testid="stVerticalBlock"] {gap:0;}
.st-key-ws_canvas [data-testid="stCaptionContainer"] {display:none;}
.st-key-ws_side {padding:20px 22px;gap:12px!important;}
.st-key-ws_side > div {flex:0 0 auto!important;}
.st-key-ws_side > div:has(> .st-key-ws_scroll) {flex:1 1 auto!important;min-height:0!important;overflow:hidden;}
.st-key-ws_scroll {height:100%!important;overflow-y:auto;overflow-x:hidden;min-height:0!important;scrollbar-width:thin;gap:12px!important;padding-right:2px;}
.st-key-ws_footer {flex:0 0 auto!important;border-top:1px solid #E4EBF0;padding-top:12px;gap:8px!important;background:#fff;}
.st-key-ws_side [data-testid="stVerticalBlock"] {gap:12px;}
.st-key-ws_page {padding:20px 22px;overflow-y:auto;scrollbar-width:thin;gap:14px!important;}
.st-key-ws_page > div {flex:0 0 auto!important;}
/* ------------------------------------------------------------------ panel typography */
.ws-panel-heading {margin:0 0 2px;}
/* Streamlit gives a markdown block a -16px bottom margin: keep headings and sections clear of what follows */
div:has(> .ws-panel-heading),div:has(> .ws-section),div:has(> .ws-tiles) {margin-bottom:0!important;}
.ws-panel-title {font-size:22px!important;line-height:1.25;font-weight:700;color:#102A43;margin:0!important;padding:0!important;letter-spacing:-.35px;}
.ws-panel-desc {font-size:14px;color:#62748B;line-height:1.45;margin-top:5px;}
.ws-section {font-size:16px;font-weight:700;color:#243B53;margin:4px 0 0;}
.ws-section span {font-size:14px;font-weight:500;color:#62748B;}
.st-key-ws_side [data-testid="stWidgetLabel"] p,.st-key-ws_view [data-testid="stWidgetLabel"] p {font-size:16px!important;font-weight:600;color:#334E68;line-height:1.4;}
.st-key-ws_side [data-baseweb="select"] {min-height:43px;font-size:17px!important;}
.st-key-ws_side [data-baseweb="select"] * {font-size:17px!important;}
.st-key-ws_side [data-testid="stSelectbox"] input[role="combobox"] {font-size:17px!important;height:43px!important;line-height:24px;}
.st-key-ws_side .stButton button,.st-key-ws_side .stDownloadButton button {min-height:44px!important;border-radius:7px!important;}
.st-key-ws_side button p,.st-key-ws_page button p {font-size:17px!important;}
.st-key-ws_page .stButton button {min-height:44px!important;}
.st-key-ws_side [data-testid="stCheckbox"] label p {font-size:16px!important;line-height:1.4;color:#334E68;}
.st-key-ws_side [data-testid="stCaptionContainer"] p,.st-key-ws_page [data-testid="stCaptionContainer"] p {font-size:14px!important;}
.st-key-ws_side [data-testid="stExpander"] {border:1px solid #E1E8EF!important;border-radius:7px!important;}
.st-key-ws_side [data-testid="stExpander"] summary {padding:8px 10px!important;min-height:35px;}
.st-key-ws_side [data-testid="stExpander"] summary p {font-size:15px!important;}
.st-key-ws_side [data-testid="stButtonGroup"] button p,.st-key-ws_side [data-testid="stButtonGroup"] button {font-size:17px!important;}
.st-key-ws_side .wb-panel {padding:12px 14px;margin:0;border-radius:8px;border-color:#E1E9EF;background:#FAFCFD;}
.st-key-ws_side .wb-panel h4 {font-size:18px;}
.st-key-ws_side .wb-kv {font-size:16px;gap:5px 14px;}
.st-key-ws_side .wb-note {font-size:15px;border-left-width:4px;}
.st-key-ws_side .wb-check {font-size:15px;}
.ws-layer-count {font-size:14px;color:#62748B;}
/* summary tiles (Engineering Validation) */
.ws-tiles {display:grid;grid-template-columns:repeat(4,1fr);gap:7px;}
.ws-tile {border:1px solid #E1E9EF;border-radius:7px;padding:7px 9px;background:#FCFDFE;border-top:3px solid #7B8794;}
.ws-tile .n {font-size:21px;font-weight:750;color:#102A43;line-height:1.15;}
.ws-tile .l {font-size:14px;color:#61798B;line-height:1.3;}
/* ------------------------------------------------------------------ drawing card heading and foot */
.st-key-ws_view {padding:12px 16px 10px;border-bottom:1px solid #E4EBF0;}
.st-key-ws_view [data-testid="stHorizontalBlock"] {gap:8px!important;align-items:center;}
.st-key-ws_view [data-testid="stMarkdownContainer"] {margin:0!important;}
.st-key-ws_view [data-testid="stCheckbox"] label p {font-size:16px!important;}
.ws-view-heading .ws-panel-title {font-size:22px!important;}
.ws-document-state {font-size:14px;color:#5C7488;display:flex;align-items:center;gap:7px;margin-top:3px;}
.ws-document-state .state-dot {width:6px;height:6px;background:#087F8C;border-radius:50%;}
.ws-canvas-foot {font-size:14px;color:#667E92;padding:9px 14px;border-top:1px solid #E1E9EF;background:white;}
/* ------------------------------------------------------------------ symbol library cards */
.st-key-ws_page [data-testid="stVerticalBlockBorderWrapper"],.st-key-ws_page [data-testid="stVerticalBlock"]:has(> div .ws-sym) {border-radius:10px;}
.ws-sym {background:#fff;border:1px solid #EEF2F6;border-radius:8px;height:150px;display:flex;align-items:center;justify-content:center;}
.ws-sym img {max-height:136px;max-width:92%;object-fit:contain;}
.ws-sym.sm {height:74px;} .ws-sym.sm img {max-height:70px;max-width:100%;}
.ws-sym-name {font-size:19px;font-weight:700;color:#102A43;margin-top:10px;}
.ws-sym-name.sm {font-size:16px;margin-top:6px;}
.ws-sym-src {font-size:14px;color:#62748B;margin:2px 0 6px;}
.ws-sym-count {font-size:16px;margin-bottom:8px;color:#1F2933;}
.st-key-ws_page .wb-note {font-size:15px;}
@media(max-width:1450px){
 [data-testid="stMainBlockContainer"]{padding:77px 18px 10px!important;}
 .st-key-ws_header{margin-bottom:12px;}
 .st-key-ws_body,.st-key-ws_canvas,.st-key-ws_side,.st-key-ws_page{height:calc(100dvh - 166px)!important;}
 .st-key-ws_side,.st-key-ws_page{padding:15px 16px;gap:9px!important;}
 .st-key-ws_scroll{gap:9px!important;}
 .st-key-ws_footer{padding-top:9px;gap:7px!important;}
 .st-key-ws_side [data-testid="stVerticalBlock"]{gap:9px;}
 .st-key-ws_view{padding:10px 14px 8px;}
 .ws-tiles{grid-template-columns:repeat(4,1fr);gap:5px;}
 .ws-tile{padding:4px 7px;} .ws-tile .n{font-size:18px;} .ws-tile .l{line-height:1.2;}
 .ws-sym{height:118px;} .ws-sym img{max-height:106px;}
}
@media(max-height:820px){
 .ws-panel-desc{display:none;}
}
</style>"""


def setup():
    st.markdown(CSS, unsafe_allow_html=True)
