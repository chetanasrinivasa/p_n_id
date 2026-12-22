"""Design system of the workbench refresh (CAD-style desktop look): colour, spacing, type and component tokens.

Presentation only. One place for the palette (navy, teal, blue, purple, amber), the component-category colours, the
status colours (green success, amber review, red error or safety restriction), spacing and type scale, and small
engineering icons. `setup()` injects the CSS of the refreshed design, used by all six workspaces: docked panels that can
be resized and collapsed (workbench_ui/docking.py), one bottom status bar with the concise safety notices, and the
engineering list (workbench_ui/listview.py) at the design type scale.
"""
from __future__ import annotations

import streamlit as st

# ------------------------------------------------------------------------------------------------ colour tokens
NAVY = '#14283D'          # toolbar, headings
NAVY_2 = '#1E3A56'        # toolbar hover, secondary dark
TEAL = '#0D9488'          # primary action, selection, valves
BLUE = '#2563EB'          # piping and fittings, links
PURPLE = '#7C3AED'        # instruments
AMBER = '#D97706'         # equipment; review states
GREEN = '#16A34A'         # success
RED = '#DC2626'           # genuine errors and safety restrictions only
INK = '#0F1E2E'
TEXT = '#334155'
MUTED = '#64748B'
LINE = '#DCE3EA'
PANEL = '#FFFFFF'
CANVAS = '#EEF2F6'
APP_BG = '#E7ECF1'

TINT = {TEAL: '#E6F5F3', BLUE: '#E8EFFD', PURPLE: '#F1EBFE', AMBER: '#FDF3E6', GREEN: '#E8F6EC', RED: '#FDECEC',
        MUTED: '#EEF2F6'}

# ------------------------------------------------------------------------------------------------ spacing, type, radius
SPACE = {'xs': 4, 'sm': 8, 'md': 12, 'lg': 16, 'xl': 24}
RADIUS = {'sm': 4, 'md': 6, 'lg': 8}
FONT = 'Inter, "Segoe UI", "Source Sans Pro", Roboto, Arial, sans-serif'
MONO = '"JetBrains Mono", "SFMono-Regular", Consolas, "Liberation Mono", monospace'
TYPE = {'counter': 30, 'title': 22, 'panel': 17, 'body': 15, 'small': 13, 'micro': 12}

# ------------------------------------------------------------------------------------------------ component categories
# kind -> (label, colour, viewer style class, icon)
CATEGORY = {
    'valve': ('Valves', TEAL, 'cat-v', 'valve'),
    'piping': ('Piping & fittings', BLUE, 'cat-p', 'piping'),
    'instrument': ('Instruments', PURPLE, 'cat-i', 'instrument'),
    'equipment': ('Equipment', AMBER, 'cat-e', 'equipment'),
}
STATE = {   # meaning -> colour (one meaning per colour across the application)
    'success': GREEN, 'review': AMBER, 'error': RED, 'info': BLUE, 'neutral': MUTED, 'selection': TEAL}

# ------------------------------------------------------------------------------------------------ icons (inline SVG)
_ICON = {
    'valve': '<path d="M3 6 L12 12 L3 18 Z M21 6 L12 12 L21 18 Z" fill="none" stroke="currentColor" stroke-width="2" '
             'stroke-linejoin="round"/><line x1="12" y1="12" x2="12" y2="4" stroke="currentColor" stroke-width="2"/>',
    'piping': '<path d="M2 9 H9 L12 6 V18 L9 15 H2 Z M22 9 H15 L12 6 V18 L15 15 H22" fill="none" stroke="currentColor" '
              'stroke-width="2" stroke-linejoin="round"/>',
    'instrument': '<circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" stroke-width="2"/>'
                  '<line x1="4" y1="12" x2="20" y2="12" stroke="currentColor" stroke-width="2"/>',
    'equipment': '<rect x="5" y="3" width="14" height="18" rx="6" fill="none" stroke="currentColor" stroke-width="2"/>'
                 '<line x1="5" y1="9" x2="19" y2="9" stroke="currentColor" stroke-width="1.6"/>',
    'layers': '<path d="M12 3 L22 8 L12 13 L2 8 Z M2 12 L12 17 L22 12 M2 16 L12 21 L22 16" fill="none" '
              'stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>',
    'search': '<circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="currentColor" stroke-width="2"/>'
              '<line x1="15.5" y1="15.5" x2="21" y2="21" stroke="currentColor" stroke-width="2.2"/>',
    'check': '<path d="M4 12.5 L9.5 18 L20 6.5" fill="none" stroke="currentColor" stroke-width="2.4"/>',
    'clock': '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="2"/>'
             '<path d="M12 7 V12 L15.5 14" fill="none" stroke="currentColor" stroke-width="2"/>',
    'alert': '<path d="M12 3 L22 20 H2 Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'
             '<line x1="12" y1="10" x2="12" y2="14" stroke="currentColor" stroke-width="2"/>'
             '<circle cx="12" cy="17" r="1.2" fill="currentColor"/>',
    'lock': '<rect x="5" y="11" width="14" height="10" rx="2" fill="none" stroke="currentColor" stroke-width="2"/>'
            '<path d="M8 11 V8 a4 4 0 0 1 8 0 V11" fill="none" stroke="currentColor" stroke-width="2"/>',
}


def icon(name, size=16, colour='currentColor'):
    return (f'<svg class="tn-ic" width="{size}" height="{size}" viewBox="0 0 24 24" '
            f'style="color:{colour};vertical-align:-3px;flex:none" '
            f'aria-hidden="true">{_ICON[name]}</svg>')


def badge(text, colour, solid=False, icon_name=None):
    """Small status badge: tinted (default) or solid. Self-styled, so it also works outside the refreshed pages."""
    look = (f'background:{colour};color:#fff;border:1px solid {colour}' if solid else
            f'background:{TINT.get(colour, "#F1F5F9")};color:{colour};border:1px solid {colour}33')
    return (f'<span class="tn-badge" style="{look};display:inline-flex;align-items:center;gap:4px;font-size:12px;'
            f'font-weight:650;line-height:1;padding:4px 7px;border-radius:4px;white-space:nowrap">'
            + (icon(icon_name, 13) if icon_name else '') + f'{_esc(text)}</span>')


def _esc(s):
    import html
    return html.escape(str(s if s is not None else ''))


# ------------------------------------------------------------------------------------------------ CSS
def css():
    v = {'navy': NAVY, 'navy2': NAVY_2, 'teal': TEAL, 'blue': BLUE, 'purple': PURPLE, 'amber': AMBER, 'green': GREEN,
         'red': RED, 'ink': INK, 'text': TEXT, 'muted': MUTED, 'line': LINE, 'panel': PANEL, 'canvas': CANVAS,
         'bg': APP_BG}
    root = ';'.join(f'--tn-{k}:{c}' for k, c in v.items())
    return f"""<style>
:root {{{root};--tn-font:{FONT};--tn-mono:{MONO};}}
/* ---------------------------------------------------------------- application frame: navy engineering toolbar */
.stApp {{background:var(--tn-bg)!important;}}
header[data-testid="stHeader"] {{background:var(--tn-navy)!important;height:56px!important;border-bottom:1px solid #0B1A2A!important;
 box-shadow:0 1px 0 rgba(255,255,255,.04) inset;}}
header[data-testid="stHeader"] [data-testid="stTopNavLink"] {{border-radius:6px;padding:5px 12px!important;}}
header[data-testid="stHeader"] [data-testid*="NavLink"] span,header[data-testid="stHeader"] a {{font-size:15px!important;font-weight:600!important;color:#C9D6E3!important;}}
header[data-testid="stHeader"] [data-testid*="NavLink"]:hover {{background:var(--tn-navy2)!important;}}
header[data-testid="stHeader"] [data-testid*="NavLink"][aria-current="page"],header[data-testid="stHeader"] a[aria-current="page"] {{background:var(--tn-teal)!important;}}
header[data-testid="stHeader"] a[aria-current="page"] span {{color:#fff!important;}}
header[data-testid="stHeader"] [data-testid="stIconMaterial"] {{color:#8FB3C9!important;font-size:19px!important;}}
header[data-testid="stHeader"] a[aria-current="page"] [data-testid="stIconMaterial"] {{color:#fff!important;}}
[data-testid="stMainBlockContainer"] {{padding:66px 12px 8px!important;max-width:none!important;}}
/* ---------------------------------------------------------------- compact workspace header */
.st-key-ws_header {{margin:0 0 8px!important;}}
.st-key-ws_header [data-testid="stMarkdownContainer"]:has(.ws-heading) {{display:flex;align-items:baseline;gap:14px;flex-wrap:nowrap;}}
.ws-heading {{font-size:{TYPE['title']}px!important;letter-spacing:-.3px!important;color:var(--tn-ink)!important;white-space:nowrap;}}
.ws-subtitle {{margin-top:0!important;font-size:{TYPE['small']+1}px!important;color:var(--tn-muted)!important;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}}
.st-key-ws_header button {{min-height:34px!important;}}
.st-key-ws_header button p {{font-size:14px!important;}}
.st-key-ws_demo button {{background:#FFF7E8!important;border-color:#F3C98B!important;color:#8A4B06!important;}}
/* ---------------------------------------------------------------- status strip and counters */
.tn-strip {{display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-size:{TYPE['small']+1}px;color:var(--tn-text);
 background:var(--tn-panel);border:1px solid var(--tn-line);border-radius:{RADIUS['lg']}px;padding:7px 12px;}}
.tn-strip .grow {{flex:1;}}
.tn-strip b {{color:var(--tn-ink);}}
.tn-progress {{flex:0 0 180px;height:6px;background:#E2E8F0;border-radius:3px;overflow:hidden;}}
.tn-progress > div {{height:100%;background:var(--tn-teal);border-radius:3px;transition:width .6s linear;}}
.tn-counters {{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;}}
.tn-counter {{background:var(--tn-panel);border:1px solid var(--tn-line);border-radius:{RADIUS['lg']}px;padding:8px 14px 8px 12px;
 display:flex;align-items:center;gap:12px;border-left:4px solid var(--c);}}
.tn-counter .n {{font-size:{TYPE['counter']}px;font-weight:750;line-height:1;color:var(--c);font-variant-numeric:tabular-nums;}}
.tn-counter .l {{font-size:{TYPE['small']+1}px;color:var(--tn-text);font-weight:600;line-height:1.25;}}
.tn-counter .s {{font-size:{TYPE['micro']}px;color:var(--tn-muted);font-weight:500;}}
.tn-counter .ic {{width:34px;height:34px;border-radius:7px;display:flex;align-items:center;justify-content:center;background:var(--t);}}
.tn-ic {{vertical-align:-3px;flex:none;}}
.tn-badge {{display:inline-flex;align-items:center;gap:4px;font-size:{TYPE['micro']}px;font-weight:650;line-height:1;
 padding:4px 7px;border-radius:{RADIUS['sm']}px;border:1px solid;white-space:nowrap;}}
/* ---------------------------------------------------------------- docked panels around the drawing */
.st-key-tn_body {{height:var(--tn-body-h)!important;min-height:0!important;flex:none!important;}}
.st-key-tn_body > [data-testid="stLayoutWrapper"] {{height:100%;}}
.st-key-tn_body > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {{height:100%;align-items:stretch;gap:8px!important;}}
.st-key-tn_body [data-testid="stColumn"] {{min-width:0;}}
.st-key-tn_left,.st-key-tn_right,.st-key-tn_canvas {{height:var(--tn-body-h)!important;min-height:0!important;flex:none!important;
 background:var(--tn-panel);border:1px solid var(--tn-line);border-radius:{RADIUS['lg']}px;overflow:hidden;gap:0!important;}}
.st-key-tn_left > div,.st-key-tn_right > div,.st-key-tn_canvas > div {{flex:0 0 auto!important;}}
.st-key-tn_left > div:has(> .st-key-tn_lscroll),.st-key-tn_right > div:has(> .st-key-tn_rscroll) {{flex:1 1 auto!important;min-height:0!important;overflow:hidden;}}
.st-key-tn_lscroll,.st-key-tn_rscroll {{height:100%!important;overflow-y:auto;overflow-x:hidden;min-height:0!important;scrollbar-width:thin;
 padding:10px 12px!important;gap:8px!important;}}
.st-key-tn_lfoot,.st-key-tn_rfoot {{border-top:1px solid var(--tn-line);padding:8px 12px!important;gap:6px!important;background:#FAFBFC;}}
.st-key-tn_canvas [data-testid="stVerticalBlock"] {{gap:0;}}
.st-key-tn_canvas [data-testid="stCaptionContainer"] {{display:none;}}
.tn-dock-title {{display:flex;align-items:center;gap:8px;font-size:{TYPE['panel']}px;font-weight:700;color:var(--tn-ink);
 padding:9px 12px;border-bottom:1px solid var(--tn-line);background:#F8FAFC;}}
.tn-dock-title .sub {{margin-left:auto;font-size:{TYPE['micro']}px;font-weight:600;color:var(--tn-muted);}}
.tn-section {{font-size:{TYPE['micro']}px;font-weight:700;letter-spacing:.6px;text-transform:uppercase;color:var(--tn-muted);margin:4px 0 0;}}
div:has(> .tn-section),div:has(> .tn-dock-title),div:has(> .tn-strip),div:has(> .tn-counters),div:has(> .tn-list-note),div:has(> .tn-box),div:has(> .tn-insp) {{margin-bottom:0!important;}}
.st-key-tn_left [data-testid="stWidgetLabel"] p,.st-key-tn_right [data-testid="stWidgetLabel"] p {{font-size:{TYPE['small']+1}px!important;font-weight:650;color:var(--tn-text);}}
.st-key-tn_left [data-baseweb="select"] *,.st-key-tn_left input,.st-key-tn_right [data-baseweb="select"] *,.st-key-tn_right input {{font-size:15px!important;}}
.st-key-tn_left [data-baseweb="select"],.st-key-tn_right [data-baseweb="select"] {{min-height:38px;}}
.st-key-tn_left [data-testid="stCheckbox"] label p,.st-key-tn_right [data-testid="stCheckbox"] label p {{font-size:15px!important;}}
.st-key-tn_left .stButton button,.st-key-tn_right .stButton button {{min-height:36px!important;border-radius:{RADIUS['md']}px!important;}}
.st-key-tn_left button p,.st-key-tn_right button p {{font-size:15px!important;font-weight:600;}}
.st-key-tn_left [data-testid="stButtonGroup"] button p,.st-key-tn_right [data-testid="stButtonGroup"] button p {{font-size:14px!important;}}
.st-key-tn_left [data-testid="stButtonGroup"] button,.st-key-tn_right [data-testid="stButtonGroup"] button {{min-height:32px!important;padding:2px 10px!important;}}
.st-key-tn_top {{margin-bottom:8px!important;}}
.st-key-tn_bottom {{margin-top:8px!important;}}
/* inspector */
.tn-insp h4 {{margin:0 0 6px;font-size:19px;color:var(--tn-ink);display:flex;align-items:center;gap:8px;}}
.tn-kv {{display:grid;grid-template-columns:128px 1fr;gap:6px 10px;font-size:15px;line-height:1.4;}}
.tn-kv dt {{color:var(--tn-muted);font-weight:600;}} .tn-kv dd {{margin:0;color:var(--tn-ink);overflow-wrap:anywhere;}}
.tn-kv code {{font-family:var(--tn-mono);font-size:13.5px;background:#F1F5F9;padding:1px 4px;border-radius:3px;color:#1E293B;}}
.tn-box {{border:1px solid var(--tn-line);border-radius:{RADIUS['md']}px;padding:9px 11px;background:#FBFCFD;}}
.tn-box.prov {{border-left:4px solid var(--tn-amber);background:#FFFBF4;}}
.tn-box.elig {{border-left:4px solid var(--tn-teal);background:#F4FBFA;}}
.tn-box.none {{border-left:4px solid #94A3B8;background:#F8FAFC;}}
.tn-box .hd {{font-size:{TYPE['micro']}px;font-weight:750;letter-spacing:.5px;text-transform:uppercase;margin-bottom:5px;}}
.tn-box.prov .hd {{color:#9A5B07;}} .tn-box.elig .hd {{color:#0B7268;}} .tn-box.none .hd {{color:#475569;}}
.tn-box p {{margin:0;font-size:14.5px;line-height:1.45;color:var(--tn-text);}}
.tn-conf {{display:inline-flex;gap:2px;vertical-align:-1px;margin-right:6px;}}
.tn-conf i {{width:7px;height:12px;border-radius:2px;background:#CBD5E1;display:inline-block;}}
.tn-conf.A i {{background:var(--tn-green);}} .tn-conf.B i:nth-child(-n+2) {{background:var(--tn-amber);}}
.tn-conf.C i:first-child {{background:var(--tn-red);}}
.tn-list-note {{font-size:{TYPE['small']}px;color:var(--tn-muted);line-height:1.4;}}
/* canvas heading (compact toolbar row) */
.st-key-tn_canvas .st-key-ws_view {{padding:6px 12px!important;border-bottom:1px solid var(--tn-line);background:#F8FAFC;}}
.st-key-tn_canvas .ws-view-heading .ws-panel-title {{font-size:16px!important;}}
.st-key-tn_canvas .ws-document-state {{font-size:13px;margin-top:1px;}}
.st-key-tn_canvas [data-testid="stCheckbox"] label p {{font-size:14px!important;}}
.st-key-tn_canvas .ws-canvas-foot {{font-size:12.5px;padding:6px 12px;background:#F8FAFC;}}
/* layer tree */
.tn-layer {{display:flex;align-items:center;gap:6px;font-size:14px;color:var(--tn-muted);}}
.tn-role {{display:flex;align-items:center;gap:8px;font-size:14px;font-weight:700;color:var(--tn-ink);}}
.tn-role .sw {{width:10px;height:10px;border-radius:2px;background:var(--c);}}
.tn-role .ct {{margin-left:auto;font-size:12px;font-weight:600;color:var(--tn-muted);}}
.st-key-tn_left [data-testid="stExpander"] {{border:1px solid var(--tn-line)!important;border-radius:{RADIUS['md']}px!important;}}
.st-key-tn_left [data-testid="stExpander"] summary {{padding:6px 10px!important;min-height:32px;}}
.st-key-tn_left [data-testid="stExpander"] summary p {{font-size:15px!important;font-weight:650;}}
.st-key-tn_left [data-testid="stExpanderDetails"] {{padding:4px 10px 8px!important;}}
.st-key-tn_left [data-testid="stExpanderDetails"] [data-testid="stVerticalBlock"] {{gap:0!important;}}
.st-key-tn_left [data-testid="stExpanderDetails"] [data-testid="stCheckbox"] {{min-height:26px;}}
/* collapsed dock: a narrow rail (docking.py) */
[data-tn-collapsed] .st-key-tn_left > *,[data-tn-collapsed] .st-key-tn_right > *,[data-tn-collapsed] .st-key-studio_side > * {{display:none!important;}}
[data-tn-collapsed] .st-key-tn_left,[data-tn-collapsed] .st-key-tn_right,[data-tn-collapsed] .st-key-studio_side {{background:#F1F5F9!important;padding:0!important;}}
/* status bar with the concise notices, the same on every workspace */
.tn-bar {{display:flex;align-items:center;gap:10px;flex-wrap:nowrap;font-size:{TYPE['small']+1}px;color:var(--tn-text);background:var(--tn-panel);
 border:1px solid var(--tn-line);border-left:4px solid var(--c, var(--tn-teal));border-radius:{RADIUS['lg']}px;padding:6px 12px;min-height:36px;box-sizing:border-box;}}
.tn-bar b {{color:var(--tn-ink);white-space:nowrap;}} .tn-bar .msg {{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0;}}
.tn-bar .grow {{flex:1;}} .tn-bar .nt {{display:flex;gap:6px;flex:none;}}
/* inventory count reconciliation */
.tn-recon {{font-size:{TYPE['small']}px;line-height:1.45;color:var(--tn-text);background:#F8FAFC;border:1px solid var(--tn-line);
 border-radius:{RADIUS['md']}px;padding:7px 9px;}}
.tn-recon b {{color:var(--tn-ink);}}
/* replacement status tiers */
.tn-tiers {{display:grid;gap:0;border:1px solid var(--tn-line);border-radius:{RADIUS['md']}px;overflow:hidden;}}
.tn-tier {{display:grid;grid-template-columns:22px 1fr;gap:2px 8px;padding:8px 10px;border-top:1px solid var(--tn-line);background:#fff;}}
.tn-tier:first-child {{border-top:0;}}
.tn-tier .k {{font-size:{TYPE['micro']}px;font-weight:750;letter-spacing:.4px;text-transform:uppercase;color:var(--tn-muted);}}
.tn-tier .v {{font-size:14.5px;line-height:1.4;color:var(--tn-ink);grid-column:2;}}
.tn-tier .i {{grid-row:span 2;width:20px;height:20px;border-radius:50%;display:flex;align-items:center;justify-content:center;
 font-size:12px;font-weight:800;color:#fff;margin-top:2px;}}
.tn-tier.ok .i {{background:var(--tn-green);}} .tn-tier.no .i {{background:#94A3B8;}} .tn-tier.warn .i {{background:var(--tn-amber);}}
.tn-tier.bad .i {{background:var(--tn-red);}} .tn-tier.todo .i {{background:#fff;border:2px dashed #94A3B8;color:#94A3B8;}}
/* symbol inspector */
.tn-sym {{display:flex;align-items:center;justify-content:center;height:150px;background:#fff;border:1px solid var(--tn-line);
 border-radius:{RADIUS['md']}px;margin-bottom:8px;}}
.tn-sym img {{max-width:92%;max-height:136px;object-fit:contain;}}
.tn-catrow {{display:flex;align-items:center;gap:8px;font-size:15px;}}
/* engineering list inside docks */
.st-key-tn_lscroll iframe,.st-key-tn_rscroll iframe {{border:0;}}
/* ---------------------------------------------------------------- Correction Studio in the refreshed frame */
.st-key-studio_header {{margin:0 0 8px!important;}}
.st-key-studio_header [data-testid="stMarkdownContainer"]:has(.studio-heading) {{display:flex;align-items:baseline;gap:14px;flex-wrap:nowrap;}}
.studio-heading {{font-size:{TYPE['title']}px!important;letter-spacing:-.3px!important;white-space:nowrap;}}
.studio-subtitle {{font-size:{TYPE['small']+1}px;margin-top:0!important;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}}
.st-key-studio_header button {{min-height:34px!important;}}
.st-key-studio_header button p {{font-size:14px!important;}}
.st-key-studio_demo button {{background:#FFF7E8!important;border-color:#F3C98B!important;color:#8A4B06!important;border-radius:6px!important;}}
.st-key-studio_workspace {{height:var(--tn-body-h)!important;}}
.st-key-studio_workspace > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {{gap:8px!important;}}
.st-key-studio_canvas,.st-key-studio_side {{height:var(--tn-body-h)!important;border-color:var(--tn-line)!important;border-radius:{RADIUS['lg']}px!important;box-shadow:none!important;}}
.st-key-studio_side {{padding:12px 14px!important;}}
.st-key-studio_view {{padding:6px 12px!important;background:#F8FAFC;}}
.studio-view-heading .studio-panel-title,.studio-panel-title {{font-size:17px!important;letter-spacing:0!important;}}
.st-key-studio_view button,.st-key-studio_view button p {{font-size:14px!important;}} .st-key-studio_view button {{min-height:32px!important;}}
.st-key-studio_side [data-testid="stWidgetLabel"] p {{font-size:14px!important;}}
.st-key-studio_side [data-baseweb="select"] *,.st-key-studio_side [data-testid="stSelectbox"] input[role="combobox"] {{font-size:15px!important;}}
.st-key-studio_side [data-baseweb="select"],.st-key-studio_side .react-aria-ComboBox [role="group"] {{min-height:38px!important;}}
.st-key-studio_side [data-testid="stSelectbox"] input[role="combobox"] {{height:38px!important;}}
.st-key-studio_side .stButton button,.st-key-studio_side .stDownloadButton button {{min-height:38px!important;border-radius:{RADIUS['md']}px!important;}}
.st-key-studio_side button p {{font-size:15px!important;}}
.st-key-studio_side [data-testid="stCheckbox"] label p {{font-size:15px!important;}}
.studio-canvas-foot {{font-size:12.5px;padding:6px 12px;background:#F8FAFC;}}
</style>"""


def setup(body_height='calc(100dvh - 222px)'):
    """Inject the refreshed design for this page (call after workspace.header)."""
    st.markdown(css().replace('</style>', f':root{{--tn-body-h:{body_height};}}</style>'), unsafe_allow_html=True)


def body_height(h):
    """Height of the docked body on this page (pages without the counters row use more of the screen)."""
    st.markdown(f'<style>:root{{--tn-body-h:{h};}}</style>', unsafe_allow_html=True)


def counters(items):
    """Category counters: [(kind, number, sub-label)]."""
    cells = []
    for kind, n, sub in items:
        label, colour, _, ic = CATEGORY[kind]
        cells.append(f'<div class="tn-counter" style="--c:{colour};--t:{TINT[colour]}"><div class="ic">{icon(ic, 20, colour)}'
                     f'</div><div><div class="n">{_esc(n)}</div></div><div><div class="l">{_esc(label)}</div>'
                     f'<div class="s">{_esc(sub)}</div></div></div>')
    st.markdown('<div class="tn-counters">' + ''.join(cells) + '</div>', unsafe_allow_html=True)


def dock_title(title, icon_name=None, sub=''):
    st.markdown(f'<div class="tn-dock-title">' + (icon(icon_name, 17, TEAL) if icon_name else '') + f'{_esc(title)}'
                + (f'<span class="sub">{_esc(sub)}</span>' if sub else '') + '</div>', unsafe_allow_html=True)


def section(title):
    st.markdown(f'<div class="tn-section">{_esc(title)}</div>', unsafe_allow_html=True)


def docked(page, widths=(1, 2.45, 1.05), roles=('left', 'canvas', 'right'), dock_px=None):
    """Containers for the docked layout, in the order of `roles` (left dock, drawing, right dock; a page may leave a
    dock out). The docks can be resized by dragging their inner edge and collapsed to a rail; the layout is kept per
    workspace in the browser. dock_px: default widths in pixels per dock role."""
    from workbench_ui.docking import docking
    with st.container(key='tn_body'):
        cols = st.columns(list(widths), gap='small')
        out = [c.container(key=f'tn_{r}') for c, r in zip(cols, roles)]
    docking(page, 'tn_body', roles, widths=dock_px or {'left': 440, 'right': 400})
    return out


def notices(provisional=False):
    """The concise safety notices of the status bar: the demonstration state on every workspace, and the provisional
    recognition notice where the layer-aware inventory is shown."""
    out = []
    if provisional:
        out.append(badge('Provisional recognition', AMBER))
    return out + [badge('Simulated demo', MUTED), badge('Production correction off', RED), badge('C-01 open', AMBER)]


def status_bar(message, colour=TEAL, icon_name='check', provisional=False, extra=''):
    """One status bar at the bottom of the workspace: what the page shows on the left, the notices on the right."""
    st.markdown(f'<div class="tn-bar" style="--c:{colour}">{icon(icon_name, 15, colour)}<span class="msg">{message}</span>'
                f'{extra}<span class="grow"></span><span class="nt">{"".join(notices(provisional))}</span></div>',
                unsafe_allow_html=True)


def confidence_html(grade):
    """Evidence bars: A three green, B two amber, C one red. Evidence-based, not a measured accuracy."""
    word = {'A': 'High', 'B': 'Medium', 'C': 'Low'}.get(grade, '—')
    return f'<span class="tn-conf {grade}"><i></i><i></i><i></i></span>{word} ({grade})'
