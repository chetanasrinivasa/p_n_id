"""Engineering list and catalogue (Streamlit v2 component; no external assets, no new dependency).

Replaces the canvas-drawn data grid where readability matters: real HTML text at the design type scale, a coloured
category marker per row, single selection kept in step with the drawing, keyboard navigation (arrow keys, Enter), and
a tile mode with symbol thumbnails for the symbol catalogue. Display only: it returns the id the user clicked.
"""
from __future__ import annotations

import json

import streamlit as st

CSS = r"""
:host { display:block; }
.tl { font-family: Inter, "Segoe UI", "Source Sans Pro", Roboto, Arial, sans-serif; color:#0F1E2E; border:1px solid #DCE3EA;
      border-radius:6px; background:#fff; overflow:auto; outline:none; scrollbar-width:thin; position:relative; }
.tl:focus-visible { box-shadow:0 0 0 2px rgba(13,148,136,.35); }
.tl table { width:100%; border-collapse:separate; border-spacing:0; table-layout:fixed; }
.tl th { position:sticky; top:0; z-index:1; background:#F1F5F9; color:#475569; font-size:13px; font-weight:700; text-align:left;
         padding:7px 8px; border-bottom:1px solid #DCE3EA; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; letter-spacing:.2px; }
.tl td { font-size:15px; padding:7px 8px; border-bottom:1px solid #EEF2F6; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
         line-height:1.3; }
.tl td.num, .tl th.num { text-align:right; font-variant-numeric:tabular-nums; }
.tl td.mono { font-family:"JetBrains Mono", Consolas, "Liberation Mono", monospace; font-size:14px; }
.tl tr.r { cursor:pointer; }
.tl tr.r:hover td { background:#F4FBFA; }
.tl tr.r.sel td { background:#E6F5F3; }
.tl tr.r.sel td:first-child { box-shadow:inset 3px 0 0 #0D9488; }
.tl tr.r.dim td { color:#64748B; }
.tl .dot { display:inline-block; width:9px; height:9px; border-radius:2px; margin-right:7px; vertical-align:0; }
.tl .b { display:inline-block; font-size:12px; font-weight:650; padding:2px 6px; border-radius:4px; border:1px solid; line-height:1.25; }
.tl tr.g td { background:#F8FAFC; color:#475569; font-size:12.5px; font-weight:750; letter-spacing:.6px; text-transform:uppercase;
              padding:6px 8px; position:sticky; top:31px; z-index:0; }
.tl .empty { padding:14px; color:#64748B; font-size:14px; }
/* tiles */
.tl.tiles { padding:8px; }
.tl .grp { grid-column:1/-1; font-size:12.5px; font-weight:750; letter-spacing:.6px; text-transform:uppercase; color:#475569;
           padding:6px 2px 2px; display:flex; align-items:center; gap:8px; }
.tl .grp .sw { width:10px; height:10px; border-radius:2px; }
.tl .grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(var(--tw, 196px), 1fr)); gap:8px; }
.tl .tile { border:1px solid #DCE3EA; border-radius:6px; padding:7px 9px; display:grid; grid-template-columns:64px 1fr; gap:4px 10px;
            align-items:center; cursor:pointer; background:#fff; min-height:64px; border-left:3px solid var(--c, #CBD5E1); }
.tl .tile:hover { background:#F4FBFA; }
.tl .tile.sel { background:#E6F5F3; border-color:#0D9488; box-shadow:0 0 0 1px #0D9488; }
.tl .tile.dim { opacity:.62; }
.tl .th { width:64px; height:48px; display:flex; align-items:center; justify-content:center; background:#fff; border-radius:4px; }
.tl .th img { max-width:64px; max-height:48px; object-fit:contain; }
.tl .th .none { font-size:11px; color:#94A3B8; text-align:center; line-height:1.2; }
.tl .tt { font-size:14.5px; font-weight:650; line-height:1.25; overflow:hidden; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; }
.tl .ts { font-size:13px; color:#64748B; margin-top:2px; }
.tl .tb { grid-column:1/-1; display:flex; gap:5px; flex-wrap:wrap; }
"""

JS = r"""
export default function(component) {
  const { data, parentElement, setTriggerValue } = component;
  const D = data || {};
  let root = parentElement.querySelector('.tl');
  if (!root) {
    root = document.createElement('div'); root.className = 'tl'; root.tabIndex = 0;
    parentElement.appendChild(root);
    root.addEventListener('click', e => {
      const el = e.target.closest('[data-id]'); if (!el) return;
      root.__sel = el.dataset.id; mark(root); root.__trigger('clicked', { id: el.dataset.id, n: Date.now() });
    });
    root.addEventListener('keydown', e => {
      const ids = root.__ids || []; if (!ids.length) return;
      let i = ids.indexOf(root.__sel);
      if (e.key === 'ArrowDown' || e.key === 'ArrowRight') i = Math.min(ids.length - 1, i + 1);
      else if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') i = Math.max(0, i < 0 ? 0 : i - 1);
      else if (e.key !== 'Enter') return;
      e.preventDefault();
      root.__sel = ids[Math.max(0, i)]; mark(root, true);
      root.__trigger('clicked', { id: root.__sel, n: Date.now() });
    });
  }
  root.__trigger = setTriggerValue;
  root.style.height = D.height || 'auto';
  root.style.maxHeight = D.max_height || 'none';
  root.classList.toggle('tiles', D.mode === 'tiles');
  const key = JSON.stringify([D.mode, D.columns, D.rows, D.groups]);
  if (root.__key !== key) {
    root.__key = key;
    root.innerHTML = D.mode === 'tiles' ? tiles(D) : table(D);
    root.__ids = (D.rows || []).map(r => r.id);
  }
  root.__sel = D.selected || null;
  mark(root, D.scroll !== false);
  return () => {};
}

function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

function table(D) {
  const cols = D.columns || [], rows = D.rows || [];
  if (!rows.length) return `<div class="empty">${esc(D.empty || 'Nothing to show')}</div>`;
  const head = '<tr>' + cols.map(c => `<th class="${c.align === 'right' ? 'num' : ''}" style="${c.width ? 'width:' + c.width + 'px' : ''}">${esc(c.label)}</th>`).join('') + '</tr>';
  let body = '', last = null;
  for (const r of rows) {
    if (r.group != null && r.group !== last) { last = r.group; body += `<tr class="g"><td colspan="${cols.length}">${esc(r.group)}</td></tr>`; }
    body += `<tr class="r${r.dim ? ' dim' : ''}" data-id="${esc(r.id)}" title="${esc(r.tip || '')}">` + cols.map((c, k) => {
      const v = r.cells[c.key];
      const html = c.html ? (v == null ? '' : v) : esc(v == null ? '—' : v);
      const dot = k === 0 && r.color ? `<span class="dot" style="background:${r.color}"></span>` : '';
      return `<td class="${c.align === 'right' ? 'num' : ''} ${c.mono ? 'mono' : ''}">${dot}${html}</td>`;
    }).join('') + '</tr>';
  }
  return `<table><thead>${head}</thead><tbody>${body}</tbody></table>`;
}

function tiles(D) {
  const rows = D.rows || [];
  if (!rows.length) return `<div class="empty">${esc(D.empty || 'Nothing to show')}</div>`;
  let out = `<div class="grid" style="--tw:${D.tile_width || 196}px">`, last = null;
  for (const r of rows) {
    if (r.group != null && r.group !== last) {
      last = r.group;
      out += `<div class="grp"><span class="sw" style="background:${r.color || '#94A3B8'}"></span>${esc(r.group)}</div>`;
    }
    const img = r.img ? `<img src="${r.img}" alt=""/>` : `<div class="none">no glyph</div>`;
    out += `<div class="tile${r.dim ? ' dim' : ''}" data-id="${esc(r.id)}" style="--c:${r.color || '#CBD5E1'}" title="${esc(r.tip || '')}">
      <div class="th">${img}</div><div><div class="tt">${esc(r.title)}</div><div class="ts">${esc(r.sub || '')}</div></div>
      <div class="tb">${r.badges || ''}</div></div>`;
  }
  return out + '</div>';
}

function mark(root, scroll) {
  root.querySelectorAll('[data-id]').forEach(e => e.classList.toggle('sel', e.dataset.id === root.__sel));
  if (scroll && root.__sel) {
    const e = [...root.querySelectorAll('[data-id]')].find(x => x.dataset.id === root.__sel);
    if (e) { const a = e.getBoundingClientRect(), b = root.getBoundingClientRect();
             if (a.top < b.top + 34 || a.bottom > b.bottom) e.scrollIntoView({ block: 'nearest' }); }
  }
}
"""

_COMPONENT = None


def _component():
    global _COMPONENT
    if _COMPONENT is None:
        _COMPONENT = st.components.v2.component('tenova_list', css=CSS, js=JS, isolate_styles=True)
    return _COMPONENT


def listview(key, columns, rows, selected=None, *, height=None, max_height=None, empty='Nothing to show'):
    """Table mode. columns: [{key, label, width?, align?, mono?, html?}]; rows: [{id, cells: {key: value}, color?,
    dim?, tip?, group?}]. Returns the id clicked in this run, or None."""
    data = {'mode': 'table', 'columns': columns, 'rows': rows, 'selected': selected, 'height': height,
            'max_height': max_height, 'empty': empty}
    res = _component()(key=key, data=json.loads(json.dumps(data, default=str)), on_clicked_change=lambda: None)
    clicked = getattr(res, 'clicked', None)
    return clicked['id'] if clicked and clicked.get('id') != selected else None


def tiles(key, rows, selected=None, *, height=None, tile_width=196, empty='Nothing to show'):
    """Tile mode (symbol catalogue). rows: [{id, title, sub?, img? (data URL), badges? (html), color?, group?, dim?,
    tip?}]. Returns the id clicked in this run, or None."""
    data = {'mode': 'tiles', 'rows': rows, 'selected': selected, 'height': height, 'tile_width': tile_width,
            'empty': empty}
    res = _component()(key=key, data=json.loads(json.dumps(data, default=str)), on_clicked_change=lambda: None)
    clicked = getattr(res, 'clicked', None)
    return clicked['id'] if clicked and clicked.get('id') != selected else None
