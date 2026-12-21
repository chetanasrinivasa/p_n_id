"""Generalised, legend-driven valve recognition pipeline.

1. Capability detection and adapter selection (documents.py)
2. Vector primitive extraction, excluding text/frame/hatch layers (primitives.py)
3. Candidate generation: port-end pairs -> canonical frames (candidates.py)
   (spatial grouping, position/scale/orientation normalisation)
4. Classification against the legend library with ambiguity handling (classify.py)
5. Duplicate removal
6. OCR of the valve tag (ocr.py)
7. Results mapped back to PDF coordinates in the engine's candidate contract

Output candidates carry the same keys as engine.recognize() so validation and
the review UI work unchanged, plus recognition evidence fields.
"""
from __future__ import annotations

import time

import fitz
import numpy as np

from . import candidates, classify, features, library as libmod
from .documents import adapter_for
from .ocr import read_tags
from .primitives import subset

METHOD = 'legend feature signature (canonical frame) v1'
STATUS_RANK = {'classified': 3, 'ambiguous': 2, 'rejected_lookalike': 1, 'unknown': 0}


def _unique_frames(frames):
    """Collapse frames generated twice from duplicated strokes (same centre, spacing and axis)."""
    seen, out = set(), []
    for f in frames:
        key = (round(f.center[0] * 2), round(f.center[1] * 2), round(f.width), round(f.angle) % 180)
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out


def classify_frame(prims, frame, lib, with_template=None):
    """Feature-signature decision (primary) plus template scores (secondary evidence)."""
    cfg = lib.config['classifier']
    local = subset(prims, frame.search_box(1.25))
    segs, fills = classify.canonical_primitives(local, frame)
    mask = classify.rasterize(segs, fills)
    feats = features.measure(mask, frame, segs)
    dec = features.decide(feats, lib)
    scores, tdec = None, None
    if with_template or (with_template is None and dec['status'] != 'unknown'):
        scores = classify.score_all(mask, lib)
        tdec = classify.decide(scores, lib, cfg['template_accept'], cfg['template_margin'])
    layers = sorted({str(x) for x in local.seg_layer} | {str(x) for x in local.fill_layer})
    return {'decision': dec, 'features': feats, 'template_scores': scores, 'template_decision': tdec,
            'layers': layers}


def _suppress(items):
    """Keep the strongest candidate where frames describe the same symbol (centres closer than 0.35 spacing)."""
    items = sorted(items, key=lambda it: (STATUS_RANK[it['decision']['status']], it['decision']['confidence']),
                   reverse=True)
    kept = []
    for it in items:
        f = it['frame']
        if any(np.hypot(*(f.center - k['frame'].center)) < 0.35 * max(f.width, k['frame'].width) for k in kept):
            continue
        kept.append(it)
    return kept


def detect(path, lib=None, ocr=True, include_unknown=True, with_template=None):
    """Run the generalised detector. Raises documents.UnsupportedDocument with a diagnostic for unusable input.

    with_template=True also scores every candidate with the template matcher (used for method comparison).
    """
    lib = lib or libmod.load()
    cfg = lib.config
    gen = {k: v for k, v in cfg['candidate_generator'].items() if k != 'note'}
    t0 = time.perf_counter()
    adapter = adapter_for(path, cfg['drawing']['exclude_layers'])
    timings, out, stats = {}, [], {'pairs': 0, 'after_dedup': 0}
    with fitz.open(path) as doc:
        for n, _, prims in adapter.pages(path):
            t1 = time.perf_counter()
            frames = _unique_frames(candidates.generate(prims, **gen))
            stats['pairs'] += len(frames)
            if prims.layer_attribution:
                stats.setdefault('layer_attribution', {})[f'page{n + 1}'] = prims.layer_attribution
            pg = cfg.get('pipe_gap_generator', {})
            if pg.get('enabled'):
                gaps = candidates.generate_pipe_gaps(
                    prims, tuple(pg.get('pipe_layers', ())), tuple(pg['gap']), pg['perp_tol'], pg['min_pipe'],
                    pg['default_ratio'])
                stats['pipe_gaps'] = stats.get('pipe_gaps', 0) + len(gaps)
                frames = candidates.merge(frames, gaps)
            stats['unique_frames'] = stats.get('unique_frames', 0) + len(frames)
            items = [{'frame': fr, **classify_frame(prims, fr, lib, with_template)} for fr in frames]
            items = _suppress(items)
            stats['after_dedup'] += len(items)
            timings[f'page{n + 1}_recognition_s'] = round(time.perf_counter() - t1, 3)
            t2 = time.perf_counter()
            page = doc[n]
            ordered = sorted(items, key=lambda it: (round(it['frame'].center[1]), it['frame'].center[0]))
            if not include_unknown:
                ordered = [it for it in ordered if it['decision']['status'] != 'unknown']
            valves = [it for it in ordered if it['decision']['status'] in ('classified', 'ambiguous')]
            tags = dict(zip(map(id, valves), read_tags(page, [(it['frame'].center, it['frame'].orientation)
                                                              for it in valves]))) if ocr else {}
            for it in ordered:
                fr, dec = it['frame'], it['decision']
                tag = tags.get(id(it))   # OCR only for valve classes; classification never uses the ID
                out.append({
                    'id': f'p{n + 1}-g{len(out) + 1:03d}', 'page': n, 'bbox': fr.bbox(),
                    'center': [float(fr.center[0]), float(fr.center[1])],
                    'type': dec['best'],
                    'orientation': fr.orientation, 'angle_deg': round(fr.angle, 2),
                    'method': METHOD,
                    'valve_number': tag['parsed'] if tag else None,
                    'raw_ocr': tag['raw'] if tag else None,
                    'ocr': tag,
                    'recognition_status': dec['status'],
                    'association_status': 'requires_engineer_confirmation',
                    'match_score': dec['confidence'], 'signature_matches': dec['matches'],
                    'features': it['features'],
                    'template_best': it['template_decision']['best'] if it['template_decision'] else None,
                    'template_score': it['template_decision']['score'] if it['template_decision'] else None,
                    'template_status': it['template_decision']['status'] if it['template_decision'] else None,
                    'scale': {'port_spacing': round(fr.width, 2), 'end_length': round(fr.height, 2),
                              'ratio': round(fr.ratio, 3)},
                    'source_layers': it['layers'],
                    'candidate_generators': list(fr.generators), 'height_estimated': fr.height_estimated,
                    'ports': [{'x': round(float(p[0]), 2), 'y': round(float(p[1]), 2),
                               'connected': bool(fl)} for p, fl in zip(fr.ports(), it['features']['port_flags'])],
                })
            timings[f'page{n + 1}_ocr_s'] = round(time.perf_counter() - t2, 3)
    timings['total_s'] = round(time.perf_counter() - t0, 3)
    return {'capability': adapter.capability.as_dict(), 'library_version': cfg['version'], 'candidates': out,
            'stats': stats, 'timings': timings}


def counts_by_type(cands):
    c = {}
    for x in cands:
        key = x['type'] if x['recognition_status'] in ('classified', 'ambiguous') else x['recognition_status']
        c[key] = c.get(key, 0) + 1
    return c
