"""Correction Studio visual-review theme. Injected only on this workspace."""
import streamlit as st

CSS = """<style>
[data-testid="stMainBlockContainer"] {padding:80px 24px 14px!important; max-width:none!important;}
[data-testid="stMain"] {overflow:hidden;}
section[data-testid="stSidebar"][data-collapsed="true"] {width:0!important;min-width:0!important;max-width:0!important;flex-basis:0!important;}
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {gap:0!important;}
header[data-testid="stHeader"] [data-testid*="NavLink"] span,
header[data-testid="stHeader"] a {font-size:17px!important;}
.st-key-studio_header {margin:0 0 16px;}
.studio-heading {font-size:30px!important;line-height:1.2!important;font-weight:730!important;letter-spacing:-.8px;
 color:#102A43;margin:0!important;padding:0!important;}
.studio-subtitle {font-size:14px;color:#62748B;line-height:1.5;margin-top:5px;}
.studio-subtitle .dot {color:#087F8C;margin:0 8px;}
.st-key-studio_header [data-testid="stHorizontalBlock"] {align-items:center;}
.st-key-studio_header button {min-height:44px!important;}
.st-key-studio_header button p {font-size:17px!important;font-weight:650!important;}
.st-key-studio_demo button {border:1px solid #B7CDD4!important;background:#EEF7F7!important;color:#075965!important;border-radius:24px!important;}
.st-key-studio_save button {background:#087F8C!important;color:white!important;border-color:#087F8C!important;}
.st-key-studio_save button:disabled {background:#E0E8ED!important;border-color:#E0E8ED!important;color:#6C8194!important;}
.st-key-studio_workspace {height:calc(100dvh - 174px)!important;min-height:0!important;flex:none!important;gap:0!important;}
.st-key-studio_workspace > [data-testid="stLayoutWrapper"] {height:100%;}
.st-key-studio_workspace > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {height:100%;align-items:stretch;gap:20px!important;}
.st-key-studio_workspace > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {min-width:0;}
.st-key-studio_canvas,.st-key-studio_side {border:1px solid #D9E3EA;border-radius:12px;background:white;
 height:calc(100dvh - 174px)!important;min-height:0!important;flex:none!important;overflow:hidden;box-shadow:0 2px 5px rgba(16,42,67,.035);}
.st-key-studio_canvas > [data-testid="stVerticalBlock"],.st-key-studio_side > [data-testid="stVerticalBlock"] {height:100%;}
.st-key-studio_canvas {padding:0;gap:0!important;}
.st-key-studio_canvas > div {flex:0 0 auto!important;}
.st-key-studio_side {padding:20px 22px;overflow:hidden;gap:12px!important;}
.st-key-studio_side > div {flex:0 0 auto!important;}
.st-key-studio_side > div:has(> .st-key-studio_editor_scroll) {flex:1 1 auto!important;min-height:0!important;overflow:hidden;}
.st-key-studio_editor_scroll {height:100%!important;overflow-y:auto;min-height:0!important;scrollbar-width:thin;gap:12px!important;}
.st-key-studio_action_footer {flex:0 0 auto!important;border-top:1px solid #E4EBF0;padding-top:12px;gap:10px!important;background:#fff;}
.st-key-studio_action_footer [data-testid="stVerticalBlock"] {gap:8px!important;}
.st-key-studio_side [data-testid="stVerticalBlock"] {gap:12px;}
.st-key-studio_canvas [data-testid="stVerticalBlock"] {gap:0;}
.studio-panel-title {font-size:22px!important;line-height:1.25;font-weight:700;color:#102A43;margin:0!important;padding:0!important;letter-spacing:-.35px;}
.studio-panel-desc {font-size:14px;color:#62748B;line-height:1.45;margin-top:5px;}
.studio-panel-heading {margin:0 0 2px;}
.studio-step {display:flex;align-items:center;gap:7px;color:#62748B;font-size:14px;margin:12px 0 6px;}
.studio-step .on {color:#087F8C;font-weight:700;}
.studio-step .sep {height:1px;background:#CFDCE5;width:26px;}
.studio-step .num {display:inline-flex;align-items:center;justify-content:center;width:21px;height:21px;border:1px solid #B6D4D7;
 border-radius:50%;font-size:14px;font-weight:600;background:#F1F8F8;}
.st-key-studio_side [data-testid="stWidgetLabel"] p {font-size:16px!important;font-weight:600;color:#334E68;line-height:1.4;}
.st-key-studio_side [data-baseweb="select"] {min-height:43px;font-size:17px!important;}
.st-key-studio_side [data-baseweb="select"] * {font-size:17px!important;}
.st-key-studio_side [data-testid="stSelectbox"] input[role="combobox"] {font-size:17px!important;height:43px!important;line-height:24px;}
.st-key-studio_side .react-aria-ComboBox [role="group"] {min-height:43px;}
.st-key-studio_side .stButton button,.st-key-studio_side .stDownloadButton button {min-height:44px!important;border-radius:7px!important;}
.st-key-studio_side button p {font-size:17px!important;}
.st-key-studio_side [data-testid="stCheckbox"] label p {font-size:16px!important;line-height:1.4;color:#526A80;}
.st-key-studio_side [data-testid="stCheckbox"] {min-height:24px;}
.st-key-studio_side [data-testid="stCaptionContainer"] p {font-size:14px!important;}
.studio-symbols {display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:2px 0 0;}
.studio-symbol {border:1px solid #E1E9EF;border-radius:8px;text-align:center;overflow:hidden;background:#FAFCFD;}
.studio-symbol .label {font-size:14px;color:#60768B;font-weight:600;text-align:left;padding:9px 12px 0;}
.studio-symbol .symbol {height:104px;display:flex;align-items:center;justify-content:center;padding:5px 12px;overflow:hidden;}
.studio-symbol img {max-width:100%;max-height:100%;object-fit:contain;mix-blend-mode:multiply;}
.studio-symbol .name {font-size:16px;color:#183B56;font-weight:650;padding:0 8px 9px;}
.studio-symbol.after {border-color:#BCDCD1;background:#F5FBF8;}
.studio-mini-note {font-size:14px;color:#647C91;line-height:1.45;}
.studio-safe {display:flex;gap:8px;align-items:flex-start;padding:10px 12px;border-radius:7px;background:#F2F8F8;
 color:#365B63;font-size:14px;line-height:1.4;border:1px solid #DDEBEC;}
.studio-safe .check {font-size:17px;color:#087F8C;line-height:1.1;}
.studio-result {background:#F1FAF5;border:1px solid #C6E4D4;border-radius:9px;padding:12px 14px;}
.studio-result .result-title {display:flex;align-items:center;gap:8px;font-size:18px;font-weight:700;color:#1D6C4B;line-height:1.35;}
.studio-result .result-line {font-size:16px;line-height:1.45;color:#244C40;margin-top:5px;}
.studio-result .result-time {font-size:14px;line-height:1.4;color:#58766B;margin-top:3px;}
.studio-result .status-icon {width:22px;height:22px;border-radius:50%;background:#20805C;color:white;display:inline-flex;
 align-items:center;justify-content:center;font-size:14px;}
.studio-verify-head {display:flex;justify-content:space-between;align-items:center;font-size:16px;font-weight:700;color:#243B53;margin-top:4px;}
.studio-verify-head span {font-size:14px;font-weight:500;color:#527264;}
.studio-verifications {display:grid;grid-template-columns:1fr 1fr;gap:7px;margin-top:8px;}
.studio-checkgroup {border:1px solid #E0E9E5;border-radius:7px;padding:8px 10px;background:#FCFEFD;}
.studio-checkgroup .group-label {font-size:14px;color:#61798B;line-height:1.4;}
.studio-checkgroup .group-value {font-size:16px;font-weight:650;color:#1E7251;line-height:1.5;}
.studio-checkgroup.partial .group-value {color:#8A5A00;}
.studio-report .wb-kv, .studio-report table {font-size:16px;}
[data-testid="stPopoverBody"] {font-size:16px;min-width:560px;max-width:640px;}
[data-testid="stPopoverBody"] p, [data-testid="stPopoverBody"] li {font-size:16px!important;line-height:1.45;}
.ws-demo-status ul {margin:0 0 6px;padding-left:20px;}
.ws-demo-status .off {color:#B42318;font-weight:700;} .ws-demo-status .open {color:#B54708;font-weight:700;}
.st-key-studio_side [data-testid="stExpander"] {border:1px solid #E1E8EF!important;border-radius:7px!important;}
.st-key-studio_side [data-testid="stExpander"] summary {padding:8px 10px!important;min-height:35px;}
.st-key-studio_side [data-testid="stExpander"] summary p {font-size:14px!important;}
.st-key-studio_side [data-testid="stDataFrame"] {font-size:16px!important;}
.st-key-studio_preview button {background:#F4F9FA!important;border-color:#A7CFD3!important;color:#086C78!important;}
.st-key-studio_preview button:disabled {background:#F3F6F8!important;border-color:#DDE5EB!important;color:#8A9BAB!important;}
.st-key-studio_apply button {box-shadow:0 2px 4px rgba(8,127,140,.12);}
.st-key-studio_apply button:disabled {box-shadow:none;}
.studio-view-heading {padding:0;display:block;}
.studio-view-heading .studio-document-state {margin-top:3px;}
.st-key-studio_view {padding:12px 16px 10px;border-bottom:1px solid #E4EBF0;}
.st-key-studio_view [data-testid="stHorizontalBlock"] {gap:8px!important;}
.st-key-studio_view [data-testid="stMarkdownContainer"] {margin:0!important;}
.studio-view-heading .studio-panel-title {font-size:22px!important;}
.studio-document-state {font-size:14px;color:#5C7488;display:flex;align-items:center;gap:7px;}
.studio-document-state .state-dot {width:6px;height:6px;background:#087F8C;border-radius:50%;}
.st-key-studio_view [data-testid="stButtonGroup"] {margin:9px 16px 10px;}
.st-key-studio_view button {min-height:38px;font-size:17px!important;}
.st-key-studio_view button p {font-size:17px!important;}
.studio-canvas-foot {font-size:14px;color:#667E92;padding:9px 14px;border-top:1px solid #E1E9EF;background:white;}
.st-key-studio_canvas [data-testid="stCaptionContainer"] {display:none;}
.st-key-studio_side .wb-run {margin:0;padding:12px;border-left-width:3px;box-shadow:none;}
.st-key-studio_side .wb-run .h {font-size:16px!important;}
.st-key-studio_side .wb-run .now {font-size:16px!important;}
.st-key-studio_side .wb-run .st {font-size:14px!important;line-height:1.4;padding:4px 0;}
.st-key-studio_side .wb-run .el,.st-key-studio_side .wb-run .st .t {font-size:14px!important;}
.studio-progress-title {font-size:18px;font-weight:650;color:#102A43;margin:5px 0;}
[data-testid="stSidebar"] [data-testid="stExpander"] summary p {font-size:14px!important;}
.st-key-studio_side [data-testid="stExpander"] {margin-top:6px;}
.st-key-studio_editor_scroll .studio-safe {margin-top:4px;}
@media(min-height:980px){ .studio-symbol .symbol{height:150px;} }
@media(max-width:1450px){
 [data-testid="stMainBlockContainer"]{padding:77px 18px 10px!important;}
 .st-key-studio_header{margin-bottom:12px;}
 .st-key-studio_workspace{height:calc(100dvh - 166px)!important;}
 .st-key-studio_canvas,.st-key-studio_side{height:calc(100dvh - 166px)!important;}
 .st-key-studio_side{padding:15px 16px;gap:9px!important;}
 .st-key-studio_editor_scroll{gap:9px!important;}
 .st-key-studio_action_footer{padding-top:9px;gap:7px!important;}
 .st-key-studio_side [data-testid="stVerticalBlock"]{gap:9px;}
 .studio-symbol .symbol{height:82px;}
 .studio-symbol .label{padding:7px 9px 0;}
 .studio-symbol .name{padding-bottom:7px;}
 .studio-step{margin-top:8px;}
 .studio-checkgroup{padding:6px 8px;}
 .studio-result{padding:10px 12px;}
 .st-key-studio_view{padding:10px 14px 8px;}
}
.studio-next {font-size:15px;color:#0B6E78;font-weight:600;line-height:1.4;margin-top:2px;}
.st-key-studio_ack:has(input:not(:checked):not(:disabled)) {background:#FFF7E6;border:1px solid #F0B429;border-radius:7px;padding:6px 10px;}
.st-key-studio_ack:has(input:not(:checked):not(:disabled)) [data-testid="stCheckbox"] label p {color:#7A4D00!important;font-weight:650;}
@media(max-height:820px){
 .studio-symbol .symbol{height:62px;} .studio-symbol .label{display:none;}
 .studio-step,.studio-panel-desc{display:none;}
 .studio-result .result-time{display:inline;margin-left:6px;}
}
/* Side by side: two equal bordered panels, a neutral divider between them (outside both canvases) */
.st-key-studio_sbs {padding:10px 12px 0;}
.st-key-studio_sbs [data-testid="stHorizontalBlock"] {position:relative;gap:26px!important;align-items:stretch;}
.st-key-studio_sbs [data-testid="stHorizontalBlock"]::after {content:"";position:absolute;top:0;bottom:0;
  left:calc(50% - 1.5px);width:3px;border-radius:2px;background:#9AA5B1;pointer-events:none;z-index:2;}
.st-key-studio_before_panel,.st-key-studio_after_panel {border:1px solid #CBD5E0;border-radius:10px;background:#fff;
  padding:8px 8px 8px!important;gap:6px!important;box-shadow:0 1px 2px rgba(16,42,67,.05);}
.st-key-studio_before_panel [data-testid="stMarkdownContainer"],.st-key-studio_after_panel [data-testid="stMarkdownContainer"]
  {margin:0!important;}  /* full heading height: no negative markdown margin, the canvas starts below the heading */
.studio-sbs-title {font-size:20px;font-weight:700;color:#102A43;line-height:1.3;padding:0 4px;display:flex;
  align-items:center;gap:9px;letter-spacing:-.2px;}
.studio-sbs-title .dot {width:11px;height:11px;border-radius:50%;display:inline-block;flex:0 0 auto;}
</style>"""


def setup():
    st.markdown(CSS, unsafe_allow_html=True)
