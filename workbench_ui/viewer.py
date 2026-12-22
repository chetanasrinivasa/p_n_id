"""Interactive drawing viewer (Streamlit v2 component; no external assets, no new dependency).

Fit page, zoom buttons, mouse-wheel zoom at the cursor, drag to pan, region zoom (toolbar button or Shift+drag),
full screen, synchronized zoom between viewers of the same `sync` group, and clickable overlays drawn as SVG in
page coordinates over a high-resolution rendering of the page. Overlays are display-only: the PDF is never touched.
"""
from __future__ import annotations

import base64
import json

import streamlit as st

CSS = r"""
:host { display:block; }
.wbv { position:relative; width:100%; border:1px solid #CBD2D9; border-radius:8px; background:#F5F7FA;
       overflow:hidden; font-family: Inter, "Segoe UI", "Source Sans", "Source Sans Pro", Roboto, Arial, sans-serif;
       user-select:none; -webkit-user-select:none; box-sizing:border-box; }
.wbv:fullscreen { height:100vh !important; border-radius:0; border:0; }
.wbv .stage { position:absolute; inset:0; overflow:hidden; cursor:grab; touch-action:none; background:#E9EDF2; }
.wbv .stage.dragging { cursor:grabbing; }
.wbv.region .stage { cursor:crosshair; }
.wbv .world { position:absolute; left:0; top:0; transform-origin:0 0; background:#fff;
              box-shadow:0 1px 6px rgba(16,42,67,.25); }
.wbv .world.anim { transition: transform .28s ease-out; }
.wbv .world img { position:absolute; left:0; top:0; width:100%; height:100%; image-rendering:auto; pointer-events:none; }
.wbv .world svg { position:absolute; left:0; top:0; width:100%; height:100%; overflow:visible; }
.wbv .tb { position:absolute; top:10px; right:10px; z-index:5; display:flex; gap:6px; background:rgba(255,255,255,.96);
           border:1px solid #CBD2D9; border-radius:8px; padding:5px; box-shadow:0 2px 8px rgba(16,42,67,.15); }
.wbv .tb button { font:600 15px/1 Inter, "Segoe UI", "Source Sans", Arial, sans-serif; color:#102A43; background:#fff;
                  border:1px solid #D9E2EC; border-radius:6px; min-width:40px; height:36px; padding:0 10px; cursor:pointer; }
.wbv .tb button:hover { background:#E6F4F5; border-color:#087F8C; }
.wbv .tb button.on { background:#087F8C; color:#fff; border-color:#087F8C; }
.wbv .zl { position:absolute; left:10px; bottom:10px; z-index:5; background:rgba(16,42,67,.82); color:#fff;
           font:600 13px/1 Inter, "Segoe UI", Arial, sans-serif; padding:6px 9px; border-radius:6px; }
.wbv .lg { position:absolute; left:10px; top:10px; z-index:5; display:flex; flex-wrap:wrap; gap:6px 12px; max-width:calc(100% - 340px);
           background:rgba(255,255,255,.95); border:1px solid #CBD2D9; border-radius:8px; padding:7px 11px;
           font:500 14px/1.2 Inter, "Segoe UI", Arial, sans-serif; color:#243B53; }
.wbv .lg span.k { display:inline-block; width:18px; height:0; border-top:3px solid; vertical-align:middle; margin-right:6px; }
.wbv .lg span.k.dash { border-top-style:dashed; } .wbv .lg span.k.dot { border-top-style:dotted; }
.wbv .hint { position:absolute; right:12px; bottom:10px; z-index:5; color:#52606D; font:500 12px/1.2 Inter, Arial, sans-serif;
             background:rgba(255,255,255,.85); padding:4px 8px; border-radius:6px; }
.wbv .rb { position:absolute; border:2px dashed #087F8C; background:rgba(8,127,140,.10); display:none; z-index:4; pointer-events:none; }
.wbv .busy { position:absolute; inset:0; display:none; align-items:center; justify-content:center; z-index:6;
             color:#102A43; font:600 16px Inter, Arial, sans-serif; background:rgba(245,247,250,.6); }
svg .s { fill:none; vector-effect:non-scaling-stroke; }
svg .hit { fill:transparent; stroke:none; cursor:pointer; pointer-events:all; }
svg .inst { stroke:#087F8C; stroke-width:2; fill:rgba(8,127,140,.07); }
svg .amb { stroke:#B7791F; stroke-width:2.2; stroke-dasharray:5 3; fill:rgba(183,121,31,.08); }
svg .rej { stroke:#7B8794; stroke-width:1.6; stroke-dasharray:2 3; }
svg .dim { stroke:#9AA5B1; stroke-width:1.2; opacity:.7; }
svg .sel { stroke:#087F8C; stroke-width:4; fill:rgba(8,127,140,.20); filter:drop-shadow(0 0 3px rgba(8,127,140,.9)); }
svg .halo { stroke:#087F8C; stroke-width:2; opacity:.55; stroke-dasharray:6 4; }
svg .mis { stroke:#C62828; stroke-width:2.4; fill:rgba(198,40,40,.08); }
svg .ok { stroke:#2E7D32; stroke-width:2; fill:rgba(46,125,50,.06); }
svg .rev { stroke:#B7791F; stroke-width:2.2; stroke-dasharray:5 3; fill:rgba(183,121,31,.08); }
svg .con { stroke:#6B3FA0; stroke-width:2.4; fill:rgba(107,63,160,.08); }
svg .ne { stroke:#7B8794; stroke-width:1.4; stroke-dasharray:2 3; }
svg .rem { stroke:#C62828; stroke-width:3.5; stroke-dasharray:7 4; fill:rgba(198,40,40,.10); }
svg .ins { stroke:#2E7D32; stroke-width:3.5; fill:rgba(46,125,50,.10); }
svg .remo { stroke:#C62828; stroke-width:2; stroke-dasharray:6 4; }
svg .inso { stroke:#2E7D32; stroke-width:2.2; }
svg .pipe { stroke:#087F8C; stroke-width:6; stroke-linecap:round; opacity:.72; }
svg .pipeu { stroke:#B7791F; stroke-width:5; stroke-linecap:round; stroke-dasharray:8 6; opacity:.85; }
svg .tag { stroke:#102A43; stroke-width:2; stroke-dasharray:4 3; fill:rgba(16,42,67,.06); }
svg .bnd { stroke:#B7791F; stroke-width:2.5; fill:rgba(255,255,255,.9); }
svg .port { stroke:#102A43; stroke-width:1.5; fill:#fff; }
svg text { fill:#102A43; font-family: Inter, "Segoe UI", "Source Sans", Arial, sans-serif; font-weight:700;
           paint-order:stroke; stroke:#fff; stroke-linejoin:round; pointer-events:none; }
svg text.sel { fill:#087F8C; }
svg text.pickt { fill:#087F8C; }
svg rect.pick { stroke:#087F8C; stroke-width:4.5; fill:rgba(8,127,140,.10); }
svg rect.pickring { stroke:#F0B429; stroke-width:3; fill:none; }
svg rect.rem2 { stroke:#C62828; stroke-width:4; stroke-dasharray:7 4; fill:rgba(198,40,40,.08); }
svg rect.ins2 { stroke:#2E7D32; stroke-width:4; fill:rgba(46,125,50,.08); }
svg text.mis { fill:#C62828; }
.wbv.studio {border:0;border-radius:0;background:#E9EEF2;}
.wbv.studio .stage {inset:54px 0 0;}
.wbv.studio .tb {top:0;right:0;left:0;min-height:54px;box-sizing:border-box;justify-content:flex-end;align-items:center;
 padding:7px 12px;border:0;border-bottom:1px solid #DFE7EE;border-radius:0;box-shadow:none;gap:6px;}
.wbv.studio .tb button {font-size:17px;height:38px;border-radius:6px;font-weight:550;}
.wbv.studio .lg {top:17px;left:16px;border:0;padding:0;box-shadow:none;font-size:14px;max-width:calc(100% - 490px);}
.wbv.studio .zl,.wbv.studio .hint {font-size:14px;}
svg .cat-v { stroke:#0D9488; stroke-width:1.8; fill:rgba(13,148,136,.10); }
svg .cat-p { stroke:#2563EB; stroke-width:1.6; fill:rgba(37,99,235,.09); }
svg .cat-i { stroke:#7C3AED; stroke-width:1.6; fill:rgba(124,58,237,.08); }
svg .cat-e { stroke:#D97706; stroke-width:1.8; fill:rgba(217,119,6,.10); }
svg .cat-dim { stroke:#94A3B8; stroke-width:1; opacity:.55; }
svg .cat-sel { stroke:#0D9488; stroke-width:3; fill:rgba(13,148,136,.16); }
svg text.lv { fill:#0B7268; } svg text.lp { fill:#1D4ED8; } svg text.li { fill:#6D28D9; } svg text.le { fill:#B45309; }
.wbv.cad {border:0;border-radius:0;background:#E3E9EF;}
.wbv.cad .stage {inset:0;background:#E3E9EF;background-image:radial-gradient(#CBD5E1 1px, transparent 1px);background-size:18px 18px;}
.wbv.cad .tb {top:10px;right:10px;flex-direction:column;gap:4px;padding:4px;border:1px solid #CBD5E1;border-radius:8px;
 background:rgba(255,255,255,.97);box-shadow:0 2px 8px rgba(15,30,46,.14);}
.wbv.cad .tb button {min-width:34px;width:34px;height:34px;padding:0;font-size:16px;display:flex;align-items:center;justify-content:center;border-color:transparent;}
.wbv.cad .tb button:hover {background:#E6F5F3;border-color:#0D9488;}
.wbv.cad .tb button.on {background:#0D9488;color:#fff;}
.wbv.cad .tb button svg {width:18px;height:18px;}
.wbv.cad .lg {top:10px;left:10px;font-size:13px;padding:6px 10px;border-color:#CBD5E1;max-width:calc(100% - 300px);}
.wbv.cad .zl {left:auto;right:10px;bottom:10px;background:#14283D;font-size:12.5px;}
.wbv.cad .hint {left:10px;right:auto;bottom:10px;font-size:12px;}
.wbv .mm {position:absolute;right:56px;top:10px;z-index:5;width:190px;border:1px solid #CBD5E1;border-radius:6px;background:#fff;
 box-shadow:0 2px 8px rgba(15,30,46,.14);overflow:hidden;display:none;cursor:pointer;}
.wbv .mm img {display:block;width:100%;height:auto;pointer-events:none;}
.wbv .mm .vp {position:absolute;border:2px solid #0D9488;background:rgba(13,148,136,.12);pointer-events:none;box-sizing:border-box;}
.wbv .mm .mt {position:absolute;left:5px;top:3px;font:700 10px/1 Inter, Arial, sans-serif;color:#64748B;letter-spacing:.5px;}
svg .studio-removal {stroke:#C54845;stroke-width:2.5;fill:rgba(197,72,69,.08);}
svg .studio-insertion {stroke:#20805C;stroke-width:2.5;fill:rgba(32,128,92,.06);}
"""

JS = r"""
export default function(component) {
  const { data, parentElement, setTriggerValue } = component;
  const D = data || {};
  let root = parentElement.querySelector('.wbv');
  if (!root) {
    root = document.createElement('div');
    root.className = 'wbv';
    root.innerHTML = `
      <div class="stage"><div class="world"><img alt="Drawing"/><svg xmlns="http://www.w3.org/2000/svg"></svg></div>
      <div class="rb"></div></div>
      <div class="tb">
        <button data-a="fit" title="Fit page">Fit</button>
        <button data-a="out" title="Zoom out">−</button>
        <button data-a="in" title="Zoom in">+</button>
        <button data-a="region" title="Region zoom: drag a rectangle (or Shift+drag)">▭ Region</button>
        <button data-a="full" title="Full screen">⛶</button>
      </div>
      <div class="lg" style="display:none"></div>
      <div class="mm"><img alt="Overview"/><div class="vp"></div><span class="mt">OVERVIEW</span></div>
      <div class="zl">100%</div>
      <div class="hint">Wheel: zoom · Drag: pan · Shift+drag: region</div>
      <div class="busy">Loading drawing…</div>`;
    parentElement.appendChild(root);
    root.__st = { tx:0, ty:0, z:1, fitted:false, focusN:null, imgKey:null, boxKey:null, region:false };
    setup(root);
    if (window.ResizeObserver) {   // keep the visible area when the stage is resized (window, layout, full screen)
      const stage = root.querySelector('.stage');
      new ResizeObserver(() => {
        const st = root.__st, [w, h] = stageSize(root);
        if (!w || !h || !st.sw || !st.boxKey || (w === st.sw && h === st.sh)) return;
        rescale(root, st.sw, st.sh);
      }).observe(stage);
    }
  }
  const st = root.__st;
  st.D = D; st.trigger = setTriggerValue;
  root.classList.toggle('studio', !!D.studio && !D.cad);
  root.classList.toggle('cad', !!D.cad);
  if (D.cad && !root.__cadIcons) {
    root.__cadIcons = true;
    const ic = {fit:'<svg viewBox="0 0 24 24"><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" fill="none" stroke="currentColor" stroke-width="2"/></svg>',
      in:'<svg viewBox="0 0 24 24"><circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M15.5 15.5L21 21M7.5 10.5h6M10.5 7.5v6" stroke="currentColor" stroke-width="2"/></svg>',
      out:'<svg viewBox="0 0 24 24"><circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M15.5 15.5L21 21M7.5 10.5h6" stroke="currentColor" stroke-width="2"/></svg>',
      region:'<svg viewBox="0 0 24 24"><rect x="4" y="6" width="16" height="12" rx="1" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="3 2"/></svg>',
      full:'<svg viewBox="0 0 24 24"><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5M9 9h6v6H9z" fill="none" stroke="currentColor" stroke-width="2"/></svg>'};
    const tb = root.querySelector('.tb');
    for (const a of ['in','out','fit','region','full']) tb.appendChild(tb.querySelector(`[data-a="${a}"]`));
    tb.querySelectorAll('button').forEach(b => { b.innerHTML = ic[b.dataset.a]; });
  }
  if (!D.cad) {
    root.querySelector('[data-a="fit"]').textContent = D.studio ? 'Fit page' : 'Fit';
    root.querySelector('[data-a="region"]').textContent = D.studio ? 'Region zoom' : '▭ Region';
    root.querySelector('[data-a="full"]').textContent = D.studio ? 'Full screen' : '⛶';
  }
  root.style.height = D.height || '640px';
  root.style.minHeight = (D.min_height || 420) + 'px';
  const world = root.querySelector('.world'), img = world.querySelector('img'), svg = world.querySelector('svg');
  const box = D.box || [0,0,1000,700];
  const W = box[2]-box[0], H = box[3]-box[1];
  const boxKey = box.join(',');
  world.style.width = W + 'px'; world.style.height = H + 'px';
  svg.setAttribute('viewBox', `${box[0]} ${box[1]} ${W} ${H}`);
  if (st.imgKey !== D.img_key) {
    st.imgKey = D.img_key;
    const busy = root.querySelector('.busy');
    busy.style.display = 'flex';
    img.onload = () => { busy.style.display = 'none'; };
    img.onerror = () => { busy.textContent = 'Drawing image could not be loaded'; };
    img.src = D.img;
    root.querySelector('.mm img').src = D.img;
  }
  root.querySelector('.mm').style.display = D.minimap ? 'block' : 'none';
  drawShapes(st, svg, D.shapes || []);
  const lg = root.querySelector('.lg');
  if (D.legend && D.legend.length) {
    lg.style.display = 'flex';
    lg.innerHTML = D.legend.map(l => `<span><span class="k ${l.style||''}" style="border-color:${l.color}"></span>${esc(l.label)}</span>`).join('');
  } else { lg.style.display = 'none'; }
  root.querySelector('.hint').style.display = D.hint === false ? 'none' : '';
  const saved = (window.__wbViews || {})[D.key];
  requestAnimationFrame(() => {
    if (st.boxKey !== boxKey) {
      st.boxKey = boxKey;
      if (saved && saved.boxKey === boxKey) {
        Object.assign(st, {tx:saved.tx, ty:saved.ty, z:saved.z, fitZ:saved.fitZ});
        const [w, h] = stageSize(root);
        if (saved.sw && w && h && (w !== saved.sw || h !== saved.sh)) rescale(root, saved.sw, saved.sh);
        else apply(root, false);
      }
      else fit(root, false);
    }
    if (D.focus && D.focus.n != null && D.focus.n !== st.focusN) {
      st.focusN = D.focus.n;
      if (saved && saved.focusN === D.focus.n) { /* already focused before a rerun */ }
      else focusBox(root, D.focus.b, D.focus.zoom || 0, true);
    }
    labels(root);
  });
  return () => {};
}

function esc(s) { return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

function drawShapes(st, svg, shapes) {
  const NS = 'http://www.w3.org/2000/svg';
  while (svg.firstChild) svg.removeChild(svg.firstChild);
  const hits = [];
  for (const s of shapes) {
    let el;
    if (s.t === 'rect') {
      const [x0,y0,x1,y1] = s.b, pad = s.pad || 0;
      el = document.createElementNS(NS, 'rect');
      el.setAttribute('x', x0-pad); el.setAttribute('y', y0-pad);
      el.setAttribute('width', x1-x0+2*pad); el.setAttribute('height', y1-y0+2*pad);
      el.setAttribute('rx', 1.5);
      if (s.padpx) { el.dataset.b = s.b.join(','); el.dataset.padpx = s.padpx; }   // padding in screen pixels
    } else if (s.t === 'line') {
      el = document.createElementNS(NS, 'line');
      el.setAttribute('x1', s.p[0]); el.setAttribute('y1', s.p[1]); el.setAttribute('x2', s.p[2]); el.setAttribute('y2', s.p[3]);
    } else if (s.t === 'circle') {
      el = document.createElementNS(NS, 'circle');
      el.setAttribute('cx', s.x); el.setAttribute('cy', s.y); el.setAttribute('r', s.r || 3);
      el.dataset.r = s.r || 3; el.dataset.px = s.px || 0;
    } else if (s.t === 'path') {
      el = document.createElementNS(NS, 'path');
      el.setAttribute('d', s.d || '');
    } else continue;
    el.setAttribute('class', 's ' + (s.c || 'inst'));
    if (s.sw) el.dataset.sw = s.sw;     // constant on-screen stroke width (px) at any zoom
    if (s.tip) { const t = document.createElementNS(NS, 'title'); t.textContent = s.tip; el.appendChild(t); }
    svg.appendChild(el);
    if (s.label) {
      const tx = document.createElementNS(NS, 'text');
      const x = s.t === 'rect' ? s.b[0] : s.t === 'line' ? s.p[0] : s.x;
      const y = s.t === 'rect' ? s.b[1] : s.t === 'line' ? s.p[1] : s.y;
      tx.setAttribute('x', x); tx.setAttribute('y', y); tx.dataset.x = x; tx.dataset.y = y;
      tx.setAttribute('class', s.lc || (s.c && s.c.indexOf('sel') >= 0 ? 'sel' : (s.c === 'mis' ? 'mis' : '')));
      tx.dataset.fs = s.fs || 13;
      tx.dataset.pr = s.pr != null ? s.pr : (s.c && s.c.indexOf('sel') >= 0 ? 100 : 0);   // label priority on overlap
      if (s.minz) tx.dataset.minz = s.minz;       // shown from this zoom (relative to fit) on
      tx.textContent = s.label;
      svg.appendChild(tx);
    }
    if (s.id != null && s.t === 'rect') hits.push(s);
  }
  for (const s of hits) {     // padded transparent hit targets on top, so small symbols are easy to click
    const [x0,y0,x1,y1] = s.b, p = 7;
    const h = document.createElementNS(NS, 'rect');
    h.setAttribute('x', x0-p); h.setAttribute('y', y0-p); h.setAttribute('width', x1-x0+2*p); h.setAttribute('height', y1-y0+2*p);
    h.setAttribute('class', 'hit'); h.dataset.id = s.id;
    if (s.tip) { const t = document.createElementNS(NS, 'title'); t.textContent = s.tip; h.appendChild(t); }
    svg.appendChild(h);
  }
}

function stageSize(root) { const s = root.querySelector('.stage'); return [s.clientWidth, s.clientHeight]; }

function apply(root, anim) {
  const st = root.__st, world = root.querySelector('.world');
  world.classList.toggle('anim', !!anim);
  const box = st.D.box || [0,0,1,1];
  world.style.transform = `translate(${st.tx}px, ${st.ty}px) scale(${st.z})`;
  root.querySelector('.zl').textContent = Math.round(st.z / (st.fitZ || st.z) * 100) + '%';
  window.__wbViews = window.__wbViews || {};
  [st.sw, st.sh] = stageSize(root);
  window.__wbViews[st.D.key] = { tx:st.tx, ty:st.ty, z:st.z, fitZ:st.fitZ, sw:st.sw, sh:st.sh, boxKey:st.boxKey, focusN:st.focusN };
  minimap(root);
  if (!st.silent) broadcast(root);
  clearTimeout(st.lt); st.lt = setTimeout(() => labels(root), anim ? 300 : 60);
}

function minimap(root) {   // overview with the visible part of the drawing; click or drag on it to move there
  const st = root.__st, mm = root.querySelector('.mm');
  if (!st.D || !st.D.minimap || !mm) return;
  const box = st.D.box, W = box[2]-box[0], H = box[3]-box[1], mw = mm.clientWidth, k = mw / W;
  const [sw, sh] = stageSize(root);
  const x0 = Math.max(0, -st.tx / st.z), y0 = Math.max(0, -st.ty / st.z);
  const x1 = Math.min(W, (sw - st.tx) / st.z), y1 = Math.min(H, (sh - st.ty) / st.z);
  const vp = mm.querySelector('.vp');
  vp.style.display = (x1 - x0 >= W * 0.995 && y1 - y0 >= H * 0.995) ? 'none' : 'block';
  vp.style.left = x0 * k + 'px'; vp.style.top = y0 * k + 'px';
  vp.style.width = Math.max(4, (x1 - x0) * k) + 'px'; vp.style.height = Math.max(4, (y1 - y0) * k) + 'px';
}

function minimapMove(root, e) {
  const st = root.__st, mm = root.querySelector('.mm'), r = mm.getBoundingClientRect();
  const box = st.D.box, W = box[2]-box[0], k = r.width / W;
  const cx = (e.clientX - r.left) / k, cy = (e.clientY - r.top) / k, [sw, sh] = stageSize(root);
  st.tx = sw / 2 - cx * st.z; st.ty = sh / 2 - cy * st.z; apply(root, false);
}

function labels(root) {   // constant on-screen strokes, labels and markers at any zoom; overlapping labels hidden
  const st = root.__st, svg = root.querySelector('svg'), z = st.z, rel = z / (st.fitZ || z);
  svg.querySelectorAll('.s').forEach(e => {
    if (e.dataset.bsw === undefined) {        // the style's width and dashes, read once, kept in screen pixels
      const cs = getComputedStyle(e), da = cs.strokeDasharray;
      e.dataset.bsw = e.dataset.sw || parseFloat(cs.strokeWidth) || 1;
      e.dataset.bda = (da && da !== 'none') ? da : '';
    }
    e.style.strokeWidth = (+e.dataset.bsw / z) + 'px';
    if (e.dataset.bda) e.style.strokeDasharray = e.dataset.bda.split(/[ ,]+/).filter(Boolean).map(v => parseFloat(v) / z).join(' ');
    if (e.dataset.padpx) {
      const [x0, y0, x1, y1] = e.dataset.b.split(',').map(Number), p = +e.dataset.padpx / z;
      e.setAttribute('x', x0 - p); e.setAttribute('y', y0 - p); e.setAttribute('width', x1 - x0 + 2 * p); e.setAttribute('height', y1 - y0 + 2 * p);
    }
  });
  svg.querySelectorAll('circle').forEach(c => { if (+c.dataset.px) c.setAttribute('r', +c.dataset.px / z); });
  const texts = [...svg.querySelectorAll('text')];
  texts.forEach(t => {
    const px = +t.dataset.fs || 13, fs = px / z, sw = (px / 13 * 3) / z;
    t.setAttribute('font-size', fs); t.setAttribute('stroke-width', sw);
    t.style.strokeWidth = sw + 'px'; t.style.stroke = '#fff'; t.style.filter = 'none';   // not the shape style of its class
    t.setAttribute('x', t.dataset.x); t.setAttribute('y', +t.dataset.y - 4 / z);
    t.style.display = (st.D.show_labels === false || rel + 1e-6 < (+t.dataset.minz || 0)) ? 'none' : '';
  });
  // collision avoidance: higher priority first (selection, then valves, then the rest), a label overlapping one
  // already placed is hidden until zooming in makes room
  const shown = texts.filter(t => t.style.display !== 'none')
    .map((t, i) => ({ t, i, pr: +t.dataset.pr || 0 })).sort((a, b) => (b.pr - a.pr) || (a.i - b.i));
  const placed = [], gap = 2 / z;
  for (const o of shown) {
    let b; try { b = o.t.getBBox(); } catch (e) { continue; }
    if (!b.width) continue;
    const r = [b.x - gap, b.y - gap, b.x + b.width + gap, b.y + b.height + gap];
    if (placed.some(q => r[0] < q[2] && q[0] < r[2] && r[1] < q[3] && q[1] < r[3])) { o.t.style.display = 'none'; continue; }
    placed.push(r);
  }
}

function fitZoom(root) {
  const box = root.__st.D.box, [sw, sh] = stageSize(root);
  return Math.min(sw / (box[2]-box[0]), sh / (box[3]-box[1])) * 0.98;
}

function rescale(root, sw0, sh0) {   // same centre and relative zoom in a stage of a different size
  const st = root.__st, [sw, sh] = stageSize(root);
  if (!sw || !sh) return;
  const f = fitZoom(root), rel = st.z / (st.fitZ || st.z);
  const cx = (sw0 / 2 - st.tx) / st.z, cy = (sh0 / 2 - st.ty) / st.z;
  st.fitZ = f; st.z = f * rel; st.tx = sw / 2 - cx * st.z; st.ty = sh / 2 - cy * st.z;
  st.silent = true; apply(root, false); st.silent = false;
}

function fit(root, anim) {
  const st = root.__st, box = st.D.box, [sw, sh] = stageSize(root);
  if (!sw || !sh) { setTimeout(() => fit(root, anim), 80); return; }
  const W = box[2]-box[0], H = box[3]-box[1];
  st.z = Math.min(sw / W, sh / H) * 0.98; st.fitZ = st.z;
  st.tx = (sw - W * st.z) / 2; st.ty = (sh - H * st.z) / 2;
  apply(root, anim);
}

function zoomAt(root, k, mx, my, anim) {
  const st = root.__st;
  const nz = Math.max(st.fitZ * 0.5, Math.min(st.fitZ * 60, st.z * k));
  k = nz / st.z;
  st.tx = mx - (mx - st.tx) * k; st.ty = my - (my - st.ty) * k; st.z = nz;
  apply(root, anim);
}

function focusBox(root, b, zoom, anim) {
  const st = root.__st, box = st.D.box, [sw, sh] = stageSize(root);
  if (!sw || !sh) { setTimeout(() => focusBox(root, b, zoom, anim), 80); return; }
  if (!st.fitZ) { const W = box[2]-box[0], H = box[3]-box[1]; st.fitZ = Math.min(sw / W, sh / H) * 0.98; }
  const bw = Math.max(b[2]-b[0], 1), bh = Math.max(b[3]-b[1], 1);
  let z = zoom ? st.fitZ * zoom : Math.min(sw / (bw * 1.6), sh / (bh * 1.6));
  z = Math.max(st.fitZ, Math.min(st.fitZ * (zoom ? 60 : 12), z));   // focusing keeps the surroundings readable
  const cx = (b[0]+b[2])/2 - box[0], cy = (b[1]+b[3])/2 - box[1];
  st.z = z; st.tx = sw/2 - cx*z; st.ty = sh/2 - cy*z;
  apply(root, anim);
}

function broadcast(root) {
  const st = root.__st; const g = st.D.sync; if (!g) return;
  const [sw, sh] = stageSize(root), box = st.D.box;
  const cx = (sw/2 - st.tx) / st.z + box[0], cy = (sh/2 - st.ty) / st.z + box[1];
  window.__wbSync = window.__wbSync || {};
  for (const other of (window.__wbSync[g] || [])) {
    if (other === root || !other.isConnected) continue;
    const o = other.__st, [ow, oh] = stageSize(other), ob = o.D.box;
    o.z = st.z / st.fitZ * (o.fitZ || st.fitZ);
    o.tx = ow/2 - (cx - ob[0]) * o.z; o.ty = oh/2 - (cy - ob[1]) * o.z;
    o.silent = true; apply(other, false); o.silent = false;
  }
}

function setup(root) {
  const st = root.__st, stage = root.querySelector('.stage'), rb = root.querySelector('.rb');
  window.__wbSync = window.__wbSync || {};
  const register = () => {
    const g = st.D && st.D.sync; if (!g) return;
    const list = (window.__wbSync[g] = (window.__wbSync[g] || []).filter(r => r.isConnected));
    if (!list.includes(root)) list.push(root);
  };
  setTimeout(register, 0);
  root.querySelector('.tb').addEventListener('click', e => {
    const a = e.target.closest('button'); if (!a) return;
    const [sw, sh] = stageSize(root);
    if (a.dataset.a === 'fit') fit(root, true);
    if (a.dataset.a === 'in') zoomAt(root, 1.5, sw/2, sh/2, true);
    if (a.dataset.a === 'out') zoomAt(root, 1/1.5, sw/2, sh/2, true);
    if (a.dataset.a === 'region') { st.region = !st.region; root.classList.toggle('region', st.region); a.classList.toggle('on', st.region); }
    if (a.dataset.a === 'full') {
      if (document.fullscreenElement) document.exitFullscreen();
      else if (root.requestFullscreen) root.requestFullscreen();
    }
  });
  const mm = root.querySelector('.mm'); let mmDown = false;
  mm.addEventListener('pointerdown', e => { mmDown = true; mm.setPointerCapture(e.pointerId); minimapMove(root, e); e.stopPropagation(); });
  mm.addEventListener('pointermove', e => { if (mmDown) minimapMove(root, e); });
  mm.addEventListener('pointerup', () => { mmDown = false; });
  document.addEventListener('fullscreenchange', () => { if (root.isConnected) setTimeout(() => fit(root, false), 120); });
  stage.addEventListener('wheel', e => {
    e.preventDefault();
    const r = stage.getBoundingClientRect();
    zoomAt(root, Math.exp(-e.deltaY * 0.0016), e.clientX - r.left, e.clientY - r.top, false);
  }, { passive:false });
  let down = null;
  stage.addEventListener('pointerdown', e => {
    if (e.button !== 0) return;
    register();
    const r = stage.getBoundingClientRect();
    down = { x:e.clientX, y:e.clientY, tx:st.tx, ty:st.ty, moved:false, region: st.region || e.shiftKey,
             rx:e.clientX - r.left, ry:e.clientY - r.top, target:e.target };
    stage.setPointerCapture(e.pointerId);
  });
  stage.addEventListener('pointermove', e => {
    if (!down) return;
    const dx = e.clientX - down.x, dy = e.clientY - down.y;
    if (Math.abs(dx) + Math.abs(dy) > 4) down.moved = true;
    if (!down.moved) return;
    if (down.region) {
      rb.style.display = 'block';
      rb.style.left = Math.min(down.rx, down.rx + dx) + 'px'; rb.style.top = Math.min(down.ry, down.ry + dy) + 'px';
      rb.style.width = Math.abs(dx) + 'px'; rb.style.height = Math.abs(dy) + 'px';
    } else {
      stage.classList.add('dragging');
      st.tx = down.tx + dx; st.ty = down.ty + dy; apply(root, false);
    }
  });
  const end = e => {
    if (!down) return;
    stage.classList.remove('dragging');
    const d = down; down = null;
    if (d.region && d.moved) {
      rb.style.display = 'none';
      const x0 = Math.min(d.rx, d.rx + e.clientX - d.x), y0 = Math.min(d.ry, d.ry + e.clientY - d.y);
      const w = Math.abs(e.clientX - d.x), h = Math.abs(e.clientY - d.y);
      if (w > 8 && h > 8) {
        const box = st.D.box;
        const b = [(x0 - st.tx)/st.z + box[0], (y0 - st.ty)/st.z + box[1], (x0 + w - st.tx)/st.z + box[0], (y0 + h - st.ty)/st.z + box[1]];
        const [sw, sh] = stageSize(root);
        const z = Math.min(sw / (b[2]-b[0]), sh / (b[3]-b[1]));
        st.z = Math.max(st.fitZ * 0.5, Math.min(st.fitZ * 60, z));
        st.tx = sw/2 - ((b[0]+b[2])/2 - box[0]) * st.z; st.ty = sh/2 - ((b[1]+b[3])/2 - box[1]) * st.z;
        apply(root, true);
      }
      if (st.region) { st.region = false; root.classList.remove('region'); root.querySelector('[data-a=region]').classList.remove('on'); }
      return;
    }
    if (!d.moved) {
      const t = d.target && d.target.closest ? d.target.closest('[data-id]') : null;
      const el = t || (e.target && e.target.closest ? e.target.closest('[data-id]') : null);
      if (el && st.trigger) st.trigger('clicked', { id: el.dataset.id, n: Date.now() });
    }
  };
  stage.addEventListener('pointerup', end);
  stage.addEventListener('pointercancel', () => { down = null; rb.style.display = 'none'; stage.classList.remove('dragging'); });
  stage.addEventListener('dblclick', e => {
    const r = stage.getBoundingClientRect();
    zoomAt(root, 2, e.clientX - r.left, e.clientY - r.top, true);
  });
}
"""

_COMPONENT = None


def _component():
    global _COMPONENT
    if _COMPONENT is None:
        _COMPONENT = st.components.v2.component('tenova_drawing_viewer', css=CSS, js=JS, isolate_styles=True)
    return _COMPONENT


def image_url(png: bytes, coordinate: str) -> str:
    """Serve the rendering through Streamlit's media manager (browser-cacheable URL); data URL as a fallback."""
    try:
        from streamlit.runtime import get_instance
        return get_instance().media_file_mgr.add(png, 'image/png', coordinate)
    except Exception:
        return 'data:image/png;base64,' + base64.b64encode(png).decode()


def viewer(key, render, shapes=(), *, focus=None, height='calc(100vh - 250px)', min_height=460, legend=(),
           show_labels=True, sync=None, hint=True, studio=False, cad=False, minimap=False):
    """Mount a viewer. `render`: adapter render dict (png, view_box, sha256, hidden_layers, scale).
    shapes: dicts {id?, t: rect|line|circle, b|p|x,y,r, c: style class, label?, tip?} in displayed page points.
    focus: {'b': bbox, 'n': nonce, 'zoom'?: factor of fit}. Returns the clicked shape id (or None)."""
    img_key = f"{render['sha256'][:16]}|{','.join(render['hidden_layers'])}|{render['scale']}"
    data = {'key': key, 'img': image_url(render['png'], f'wbviewer-{key}'), 'img_key': img_key,
            'box': render['view_box'], 'shapes': list(shapes), 'focus': focus, 'height': height,
            'min_height': min_height, 'legend': list(legend), 'show_labels': show_labels, 'sync': sync, 'hint': hint,
            'studio': studio, 'cad': cad, 'minimap': minimap}
    res = _component()(key=key, data=json.loads(json.dumps(data, default=float)), on_clicked_change=lambda: None)
    clicked = getattr(res, 'clicked', None)
    return clicked
