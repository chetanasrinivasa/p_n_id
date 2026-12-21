"""Valve tag OCR for recognised symbols.

Same tool and acceptance rule as engine.ocr_number (Tesseract --psm 6; only an
exact four-digit trailing line, optionally followed by ',' or '.', is accepted;
nothing is corrected). Extended with:
- tag regions for vertical symbols (tag text to the right, rotated 90 degrees),
- fallback crops tried in order; if two crops parse different numbers the
  result is 'ocr_conflict' with no parsed value (never a choice between them),
- per-word confidence from Tesseract TSV output,
- the text-region coordinates used.
Rotated (non axis-aligned) symbols are not read; they are reported as such.
"""
from __future__ import annotations

import csv
import io
import os
import re
import subprocess
import tempfile
from pathlib import Path

import fitz

ZOOM = 7
CROP_NAMES = ('primary', 'tight fallback', 'number-line fallback')
NUMBER = re.compile(r'(\d{4})[,.]?')


def tag_regions(center, orientation):
    """Candidate page rectangles for the valve tag (primary, then a tighter fallback) and the rotation that
    makes the tag text horizontal. Fallbacks exclude neighbouring labels that the primary crop can catch."""
    x, y = center
    if orientation == 'horizontal':   # tag centred below the symbol (primary = engine.ocr_number region)
        return [fitz.Rect(x - 19, y + 7, x + 19, y + 25), fitz.Rect(x - 15, y + 8, x + 15, y + 24)], 0
    if orientation == 'vertical':     # tag to the right, text reading bottom-to-top
        return [fitz.Rect(x + 4, y - 26, x + 24, y + 28), fitz.Rect(x + 3, y - 24, x + 17, y + 26),
                fitz.Rect(x + 4, y - 14, x + 24, y + 14)], 90   # 3rd: number line only, drops trailing notes
    return [], None


_ENV = {**os.environ, 'OMP_THREAD_LIMIT': '1'}   # one thread per process; parallelism comes from the pool


def _tesseract(png_path):
    run = lambda *extra: subprocess.run(['tesseract', str(png_path), 'stdout', '--psm', '6', *extra],
                                        capture_output=True, text=True, check=True, timeout=12, env=_ENV).stdout
    raw, tsv = run().strip(), run('tsv')
    words = [r for r in csv.DictReader(io.StringIO(tsv), delimiter='\t', quoting=csv.QUOTE_NONE)
             if r.get('text', '').strip()]
    return raw, words


def _parse(raw, words):
    lines = [s for s in raw.splitlines() if s.strip()]
    m = NUMBER.fullmatch(lines[-1].strip()) if lines else None
    conf = None
    if m and words:
        key = (words[-1]['block_num'], words[-1]['par_num'], words[-1]['line_num'])
        confs = [float(w['conf']) for w in words if (w['block_num'], w['par_num'], w['line_num']) == key]
        conf = round(min(confs), 1) if confs else None   # weakest word on the accepted line (Tesseract 0-100)
    return (m.group(1) if m else None), conf


def _run_png(png):
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / 'tag.png'
        f.write_bytes(png)
        return _tesseract(f)


def read_tags(page, targets, workers=None):
    """OCR tags for [(center, orientation), ...]. Crops are rendered here (PyMuPDF is not thread-safe);
    Tesseract runs in a small thread pool. Returns one result dict per target."""
    from concurrent.futures import ThreadPoolExecutor
    workers = workers or min(8, os.cpu_count() or 2)
    jobs, plans = [], []
    for center, orientation in targets:
        rects, rot = tag_regions(center, orientation)
        rects = [r & page.rect for r in rects]
        plans.append((rects, rot, len(jobs)))
        for r in rects:   # rotate the clip so vertical tag text becomes horizontal (reads left to right)
            jobs.append(page.get_pixmap(matrix=fitz.Matrix(ZOOM, ZOOM).prerotate(rot), clip=r,
                                        alpha=False).tobytes('png'))
    try:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            outs = list(ex.map(_run_png, jobs))
        unavailable = False
    except (FileNotFoundError, subprocess.SubprocessError):
        outs, unavailable = [], True
    results = []
    for rects, rot, start in plans:
        base = {'method': 'tesseract psm6', 'text_region': None, 'rotation': rot, 'raw': None, 'parsed': None,
                'confidence': None, 'status': None, 'attempts': []}
        if not rects:
            results.append({**base, 'status': 'not_attempted_rotated_symbol'})
            continue
        if unavailable:
            results.append({**base, 'status': 'ocr_unavailable'})
            continue
        done = None
        for i, rect in enumerate(rects):
            raw, words = outs[start + i]
            raw = raw.strip()
            parsed, conf = _parse(raw, words)
            region = [round(v, 2) for v in rect]
            base['attempts'].append({'crop': CROP_NAMES[i], 'text_region': region,
                                     'raw': raw, 'parsed': parsed})
            if i == 0:
                base.update(raw=raw, text_region=region)   # raw OCR of the primary crop is always kept
            if parsed and done is None:
                done = {'parsed': parsed, 'confidence': conf, 'text_region': region,
                        'status': 'read' if i == 0 else 'read_fallback_crop',
                        'method': 'tesseract psm6' + ('' if i == 0 else f' ({CROP_NAMES[i]} crop)')}
        values = {a['parsed'] for a in base['attempts'] if a['parsed']}
        if len(values) > 1:   # crops disagree: report, never choose
            results.append({**base, 'status': 'ocr_conflict', 'conflicting_values': sorted(values)})
        else:
            results.append({**base, **done} if done else {**base, 'status': 'unread'})
    return results


def read_tag(page, center, orientation):
    return read_tags(page, [(center, orientation)], workers=1)[0]
