"""Resizable, collapsible docked panels around the drawing (Streamlit v2 component; display only).

Adds a drag handle on the inner edge of each docked panel of the current workspace, and a button on it that collapses
the panel to a narrow rail (and opens it again). Widths and collapsed state are kept per workspace in the browser
(localStorage). The drawing takes the remaining width; its viewer keeps the visible area when it is resized.
"""
from __future__ import annotations

import streamlit as st

JS = r"""
export default function(component) {
  const { data, parentElement } = component;
  const G = (window.__tnDock = window.__tnDock || { timer: null, handles: [] });
  G.cfg = data || {}; G.anchor = parentElement;
  if (!G.timer) { G.timer = setInterval(() => sync(G), 200); window.addEventListener('resize', () => sync(G)); }
  sync(G);
  return () => {};
}

function load(page) { try { return JSON.parse(localStorage.getItem('tnDock:' + page) || '{}'); } catch (e) { return {}; } }
function save(page, s) { try { localStorage.setItem('tnDock:' + page, JSON.stringify(s)); } catch (e) {} }

function clear(G) { for (const h of G.handles) h.remove(); G.handles = []; G.page = null; }

function row(cfg) {
  const host = document.querySelector('.st-key-' + cfg.body);
  if (!host) return null;
  return host.querySelector(':scope > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"]')
      || host.querySelector(':scope > [data-testid="stHorizontalBlock"]');
}

function sync(G) {
  const cfg = G.cfg;
  if (!G.anchor || !G.anchor.isConnected || !cfg || !cfg.page) { clear(G); return; }
  const body = row(cfg);
  if (!body) { clear(G); return; }
  const cols = [...body.children].filter(c => c.matches('[data-testid="stColumn"]'));
  if (cols.length !== (cfg.docks || []).length) { clear(G); return; }
  if (G.page !== cfg.page) { clear(G); G.page = cfg.page; }
  const st = load(cfg.page), bw = body.getBoundingClientRect().width;
  cfg.docks.forEach((kind, i) => {
    const col = cols[i];
    if (kind === 'canvas') { setStyle(col, '1 1 0px', 'auto', '0'); col.removeAttribute('data-tn-collapsed'); return; }
    const s = st[kind] || {};
    const w = Math.max(cfg.min || 240, Math.min(bw * (cfg.max || 0.42), s.w || (cfg.widths || {})[kind] || bw * 0.22));
    if (s.c) { setStyle(col, '0 0 36px', '36px', '36px'); col.setAttribute('data-tn-collapsed', ''); }
    else { setStyle(col, `0 0 ${w}px`, `${w}px`, `${Math.min(w, cfg.min || 240)}px`); col.removeAttribute('data-tn-collapsed'); }
  });
  const docks = cfg.docks.map((k, i) => [k, i]).filter(([k]) => k !== 'canvas');
  while (G.handles.length < docks.length) G.handles.push(makeHandle(G));
  while (G.handles.length > docks.length) G.handles.pop().remove();
  docks.forEach(([kind, i], n) => place(G, G.handles[n], kind, cols[i], body, !!(st[kind] || {}).c));
}

function setStyle(col, flex, width, min) {
  if (col.style.flex !== flex) col.style.setProperty('flex', flex, 'important');
  if (col.style.width !== width) col.style.setProperty('width', width, 'important');
  if (col.style.minWidth !== min) col.style.setProperty('min-width', min, 'important');
}

function makeHandle(G) {
  const h = document.createElement('div');
  h.style.cssText = 'position:fixed;z-index:50;width:12px;cursor:col-resize;display:flex;align-items:center;justify-content:center;';
  h.innerHTML = '<div class="g" style="width:3px;height:44px;border-radius:2px;background:#CBD5E1;transition:background .15s"></div>' +
    '<button type="button" style="position:absolute;top:8px;left:-8px;width:28px;height:28px;border-radius:6px;border:1px solid #CBD5E1;' +
    'background:#fff;color:#14283D;font:700 15px/1 Inter,Arial,sans-serif;cursor:pointer;box-shadow:0 1px 4px rgba(15,30,46,.15);padding:0"></button>';
  h.addEventListener('mouseenter', () => { h.querySelector('.g').style.background = '#0D9488'; });
  h.addEventListener('mouseleave', () => { if (!h.__drag) h.querySelector('.g').style.background = '#CBD5E1'; });
  h.querySelector('button').addEventListener('pointerdown', e => e.stopPropagation());
  h.querySelector('button').addEventListener('click', e => {
    e.stopPropagation();
    const s = load(G.cfg.page), k = h.__kind; s[k] = Object.assign({}, s[k], { c: !(s[k] || {}).c }); save(G.cfg.page, s); sync(G);
  });
  h.addEventListener('pointerdown', e => {
    if (h.__collapsed) return;
    h.__drag = true; h.setPointerCapture(e.pointerId); document.body.style.userSelect = 'none';
  });
  h.addEventListener('pointermove', e => {
    if (!h.__drag) return;
    const r = h.__col.getBoundingClientRect();
    const w = h.__kind === 'left' ? e.clientX - r.left : r.right - e.clientX;
    const s = load(G.cfg.page); s[h.__kind] = Object.assign({}, s[h.__kind], { w: Math.round(w), c: false }); save(G.cfg.page, s); sync(G);
  });
  const end = () => { h.__drag = false; document.body.style.userSelect = ''; h.querySelector('.g').style.background = '#CBD5E1'; };
  h.addEventListener('pointerup', end); h.addEventListener('pointercancel', end);
  h.addEventListener('dblclick', () => { const s = load(G.cfg.page); delete s[h.__kind]; save(G.cfg.page, s); sync(G); });
  document.body.appendChild(h);
  return h;
}

function place(G, h, kind, col, body, collapsed) {
  const r = col.getBoundingClientRect(), b = body.getBoundingClientRect();
  h.__kind = kind; h.__col = col; h.__collapsed = collapsed;
  const x = kind === 'left' ? r.right + 1 : r.left - 13;
  h.style.left = x + 'px'; h.style.top = b.top + 'px'; h.style.height = b.height + 'px';
  h.style.cursor = collapsed ? 'default' : 'col-resize';
  h.querySelector('.g').style.display = collapsed ? 'none' : '';
  const btn = h.querySelector('button');
  const open = kind === 'left' ? '‹' : '›', shut = kind === 'left' ? '›' : '‹';
  btn.textContent = collapsed ? shut : open;
  btn.title = collapsed ? 'Show the panel' : 'Hide the panel (drag the edge to resize; double-click to reset)';
  btn.style.left = collapsed ? (kind === 'left' ? '-30px' : '-4px') : '-8px';
}
"""

_COMPONENT = None


def _component():
    global _COMPONENT
    if _COMPONENT is None:
        _COMPONENT = st.components.v2.component('tenova_docking', js=JS, html='<span></span>')
    return _COMPONENT


def docking(page, body_key, docks, widths=None, min_width=240, max_share=0.42):
    """Make the docked panels of this workspace resizable and collapsible. body_key: the container key holding the
    columns; docks: column roles in order, e.g. ('left', 'canvas', 'right')."""
    _component()(key=f'dock_{page}', data={'page': page, 'body': body_key, 'docks': list(docks),
                                            'widths': widths or {}, 'min': min_width, 'max': max_share})
