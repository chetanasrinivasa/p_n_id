"""Read-only connection between the layer-aware component inventory (recognition/layered) and the workbench pages.

What it does
- Runs recognition.layered.inventory.analyse on a PRIVATE COPY of the analysed drawing, in a separate process started in
  the background after the documents load. (PyMuPDF is not safe to use from several threads, and the pages render
  with it at the same time; a process also keeps the 10-18 s run from slowing the pages down.)
- Caches the result by content: drawing SHA-256, the engine's recognition fingerprint (engine files and legend), the
  layered package's own files, and the engine candidates it is linked to. Any change gives a new key.
- Hands out deep copies only.

What it never does
- It does not feed the correction path. The engine instances (adapter.Drawing.instances), the Correction Studio,
  donors, previews, the replacement gate and every file the preview binding hashes are untouched. The Studio uses
  only the engine's instance IDs and the backend's eligibility decision; components found only by the layered passes
  can never open it (studio_target).
- A failure, timeout or missing result never raises into a page: status() reports it and pages keep today's content.

The inventory is PROVISIONAL: no Tenova engineer has checked it and no recognition accuracy has been measured.
"""
from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYERED = ROOT / 'recognition' / 'layered'
NOTICE = 'Provisional. Not checked by a Tenova engineer.'
KINDS = ('valve', 'piping', 'instrument', 'equipment')
TIMEOUT_S = 300
EXPECTED_S = 20          # typical run on the development drawing (shown as guidance, not measured progress)
_MAX_CACHED = 8
_LINK_FIELDS = ('id', 'type', 'recognition_status', 'center', 'valve_number')   # what inventory._link reads

LOG = logging.getLogger('tenova.workbench.layered')
if not LOG.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s'))
    LOG.addHandler(_h)
    LOG.setLevel(logging.INFO)
    LOG.propagate = False

_LOCK = threading.Lock()
_RESULTS: dict = {}          # key -> result (bounded, oldest dropped first)
_JOBS: dict = {}             # key -> {'state': running|ready|failed, 'error', 'started', 'seconds'}


# ------------------------------------------------------------------------------------------- content key

def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def code_hash() -> str:
    """Content of every file of the layered package (code, layer profiles, legend catalogue)."""
    h = hashlib.sha256()
    for p in sorted(LAYERED.glob('*')):
        if p.is_file() and p.suffix in ('.py', '.json'):
            h.update(p.name.encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def link_material(candidates) -> list:
    """The engine candidate fields the inventory links to, as plain JSON values (copied, never modified)."""
    def plain(v):
        if isinstance(v, (list, tuple)) or type(v).__name__ in ('ndarray', 'Point'):
            return [plain(x) for x in v]
        if hasattr(v, 'item'):
            return v.item()
        return v
    return [{k: plain(c.get(k)) for k in _LINK_FIELDS} for c in candidates]


def cache_key(drawing_sha256: str, candidates) -> str:
    import fingerprint
    parts = [drawing_sha256, fingerprint.recognition(), code_hash(),
             _sha(json.dumps(link_material(candidates), sort_keys=True).encode())]
    return _sha('|'.join(parts).encode())


# ------------------------------------------------------------------------------------------- background run

def start(pdf_path, candidates, *, timeout=TIMEOUT_S) -> str:
    """Start (or reuse) the inventory for this drawing and engine result. Returns the cache key at once."""
    pdf_path = Path(pdf_path)
    data = pdf_path.read_bytes()
    drawing_sha = _sha(data)
    material = link_material(candidates)
    key = cache_key(drawing_sha, candidates)
    with _LOCK:
        job = _JOBS.get(key)
        if key in _RESULTS or (job and job['state'] == 'running'):
            return key
        _JOBS[key] = job = {'state': 'running', 'error': None, 'started': time.time(), 'seconds': None}
    work = Path(tempfile.mkdtemp(prefix='tenova_layered_'))
    try:                      # the worker reads a private copy; the analysed file is only read here
        (work / 'drawing.pdf').write_bytes(data)
        (work / 'input.json').write_text(json.dumps({'sha256': drawing_sha, 'candidates': material}))
    except Exception as e:
        shutil.rmtree(work, ignore_errors=True)
        _finish(key, job, None, f'{type(e).__name__}: {e}')
        return key
    threading.Thread(target=_run, args=(key, job, work, drawing_sha, timeout), name=f'layered-{key[:8]}',
                     daemon=True).start()
    return key


def _run(key, job, work, drawing_sha, timeout):
    result, error = None, None
    try:
        env = {k: v for k, v in os.environ.items() if k not in ('TENOVA_LIVE_CORRECTION', 'TENOVA_OWNERSHIP_STORE')}
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        try:
            r = subprocess.run([sys.executable, '-B', '-m', 'workbench_ui.layered_adapter', '--worker', str(work)],
                               cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f'timed out after {timeout} s')
        if r.returncode != 0:
            last = (r.stderr.strip().splitlines() or ['no message'])[-1]
            raise RuntimeError(f'inventory process failed: {last}')
        result = _checked(json.loads((work / 'result.json').read_text()), drawing_sha)
    except Exception as e:
        error = f'{type(e).__name__}: {e}' if not isinstance(e, RuntimeError) else str(e)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    _finish(key, job, result, error)


def _checked(raw, drawing_sha):
    """Accept the worker's result only for the drawing it was given, with the fields the pages rely on."""
    if raw.get('drawing_sha256') != drawing_sha:
        raise RuntimeError('inventory result belongs to another drawing')
    comps = raw['components']
    ids = [c['id'] for c in comps]
    if len(ids) != len(set(ids)) or any(c['kind'] not in KINDS for c in comps):
        raise RuntimeError('inventory result is malformed')
    counts = Counter(c['kind'] for c in comps)
    return {'status': 'provisional', 'notice': NOTICE, 'drawing_sha256': drawing_sha,
            'counts': {**{k: counts.get(k, 0) for k in KINDS}, 'total': len(comps)},
            'components': comps, 'legend_coverage': raw['legend_coverage'], 'labels': raw['labels'],
            'layers': raw['layers'], 'passes_run': raw['passes_run'], 'seconds': raw['seconds'],
            'details': {i: raw.get('details', {}).get(i) or dict(_NO_DETAIL) for i in ids},
            'thumbnails': dict(raw.get('thumbnails') or {})}


def _finish(key, job, result, error):
    with _LOCK:
        job['seconds'] = round(time.time() - job['started'], 1)
        if result is not None:
            _RESULTS[key] = result
            while len(_RESULTS) > _MAX_CACHED:
                _RESULTS.pop(next(iter(_RESULTS)))
        job['error'] = error
        job['state'] = 'ready' if result is not None else 'failed'     # published last
    if error:
        LOG.warning('layered inventory %s failed after %.1f s: %s', key[:8], job['seconds'], error)
    else:
        LOG.info('layered inventory %s ready after %.1f s: %s', key[:8], job['seconds'], result['counts'])


# ------------------------------------------------------------------------------------------- read access

def status(key) -> dict:
    """{'state': absent|running|ready|failed, 'error', 'seconds'} (+ 'elapsed' while running). Never raises."""
    with _LOCK:
        if key in _RESULTS:
            return {'state': 'ready', 'error': None, 'seconds': (_JOBS.get(key) or {}).get('seconds')}
        job = _JOBS.get(key)
        if job is None or (job['state'] == 'ready'):       # finished earlier but dropped from the bounded cache
            return {'state': 'absent', 'error': None, 'seconds': None}
        out = {k: job[k] for k in ('state', 'error', 'seconds')}
        if job['state'] == 'running':
            out['elapsed'] = round(time.time() - job['started'], 1)
        return out


def result(key):
    """Deep copy of the finished inventory, or None."""
    with _LOCK:
        r = _RESULTS.get(key)
    return copy.deepcopy(r) if r is not None else None


def wait(key, timeout=None):
    """Block until the run for this key ends (tests and scripts only)."""
    t0 = time.time()
    while status(key)['state'] == 'running':
        if timeout is not None and time.time() - t0 > timeout:
            raise TimeoutError(key)
        time.sleep(0.2)
    return status(key)


def components(res, kind=None):
    return [copy.deepcopy(c) for c in (res or {}).get('components', []) if kind is None or c['kind'] == kind]


def studio_target(component, instances):
    """(engine instance id, None) when this component may open the Correction Studio, else (None, reason).

    The inventory makes no eligibility decision of its own. It only maps a component to the engine instance at the same
    place, and only when the ENGINE classifies that instance (the same instances the Studio lists today). The Studio
    then shows the engine's type and runs the existing backend preview, whose decision alone says whether a replacement
    is permitted. The inventory's family, actuator or number never widen or narrow that decision; components found only
    by the layered passes have no engine instance and can never reach the Studio."""
    e = component.get('engine') or {}
    confirmed = {i['instance_id'] for i in instances if i.get('recognition_status') == 'classified'}
    if e.get('id') not in confirmed:
        return None, 'Recognised only: not confirmed by the recognition engine'
    return e['id'], None


# ------------------------------------------------------------------------------------------- display details
# Source layers and an evidence grade for each component, as in the Phase 3 audit package (component_inventory.csv).
# Computed in the worker from the same read-only geometry; the components themselves are not changed. The grade counts
# independent confirmations; it is NOT a measured recognition accuracy.

_NO_DETAIL = {'symbol_layers': [], 'connected_layers': [], 'confirmations': [], 'grade': 'C', 'score': None,
              'score_basis': None, 'tag': None}
_PASS_SEARCH = {'valve_body': 'valve_body', 'multiport': 'multiport', 'piping': 'piping', 'instrument': 'instrument',
                'equipment': 'equipment'}
_CONNECT_ROLES = ('process', 'tables', 'impulse', 'equipment', 'signals', 'annotation', 'instruments', 'connectors',
                  'fittings')


def details(components, sheet):
    import numpy as np
    paths = sheet.paths
    boxes = np.array([p.box for p in paths], float).reshape(-1, 4)
    roles = np.array([p.role for p in paths], object)
    out = {}
    for c in components:
        b = np.asarray(c['box'], float)
        ev = c.get('evidence') or {}
        want = (ev['searched_role'],) if ev.get('searched_role') else sheet.profile.search(
            _PASS_SEARCH.get(c.get('pass'), 'piping'))
        in_role = np.isin(roles, list(want))
        g = b + [-1, -1, 1, 1]
        inside = in_role & (boxes[:, 0] >= g[0]) & (boxes[:, 1] >= g[1]) & (boxes[:, 2] <= g[2]) & (boxes[:, 3] <= g[3])
        own = Counter(paths[i].layer for i in np.flatnonzero(inside))
        if not own:              # strokes that cross the box: at least two points inside it
            touch = in_role & (boxes[:, 0] <= g[2]) & (boxes[:, 2] >= g[0]) & (boxes[:, 1] <= g[3]) & (boxes[:, 3] >= g[1])
            own = Counter(paths[i].layer for i in np.flatnonzero(touch)
                          if any(((s >= g[:2]) & (s <= g[2:])).all(1).sum() >= 2 for s in paths[i].polys))
        near = np.isin(roles, list(_CONNECT_ROLES)) & (boxes[:, 0] <= b[2] + 1.3) & (boxes[:, 2] >= b[0] - 1.3) \
            & (boxes[:, 1] <= b[3] + 1.3) & (boxes[:, 3] >= b[1] - 1.3)
        con = set()
        for i in np.flatnonzero(near):
            for s in paths[i].polys:
                if len(s) < 2:
                    continue
                for e, o in ((s[0], s[-1]), (s[-1], s[0])):
                    dx, dy = max(b[0] - e[0], e[0] - b[2]), max(b[1] - e[1], e[1] - b[3])
                    far = max(b[0] - o[0], o[0] - b[2], b[1] - o[1], o[1] - b[3])
                    if max(dx, dy) < 1.3 and far > 2:
                        con.add(paths[i].layer)
        n = c.get('number') or {}
        conf = []
        if any(p.get('connected') for p in c.get('ports') or []) or ev.get('pipe') or ev.get('stem') or \
                (not c.get('ports') and con):
            conf.append('line or pipe connects')
        if n:
            conf.append('own number label')
        code = n.get('code') or ''
        if n and len(code) > 1 and _CODE.get(c['family']) == code[1]:
            conf.append(f'valve code letter {code[1]} matches the symbol')
        if ev.get('text'):
            conf.append('text inside the symbol')
        if c.get('actuator'):
            conf.append('actuator on the stem or joined by a line')
        if c.get('instrument_tags'):
            conf.append('instrument tag leader')
        if ev.get('letter'):
            conf.append('letter inside the box')
        if 'legend_strokes_found' in ev:
            score = round(min(ev['legend_strokes_found'], ev['strokes_explained']), 2)
            basis = 'share of legend strokes matched (worse of both directions)'
        elif 'confidence' in ev:
            score, basis = ev['confidence'], 'signature score'
        else:
            score, basis = None, 'rule: all conditions met'
        grade = 'C' if c.get('status') != 'recognised' else 'A' if len(conf) >= 2 else 'B' if conf else 'C'
        tag = n.get('value') or c.get('tag') or '; '.join(c.get('instrument_tags') or []) or None
        out[c['id']] = {'symbol_layers': sorted(own, key=lambda k: (-own[k], k)), 'connected_layers': sorted(con),
                        'confirmations': conf, 'grade': grade, 'score': score, 'score_basis': basis, 'tag': tag}
    return out


_CODE = {'ball_valve': 'B', 'gate_valve': 'G', 'butterfly_valve': 'F', 'check_valve': 'R', 'strainer': 'Y',
         'spectacle_plate': 'X'}


def thumbnails(components, drawing_pdf):
    """{family: {'png': base64 PNG, 'source': 'legend' | 'drawing'}}: the family's glyph on the project legend sheet
    (legend_catalogue.json legend_region), else its first instance on the drawing. Display only."""
    import base64
    import fitz
    from recognition.layered import catalogue
    cat = catalogue.load()
    out = {}

    def crop(page, box, margin, scale=4.0):
        x0, y0, x1, y1 = box
        m = max(margin, 0.12 * max(x1 - x0, y1 - y0))
        pix = page.get_pixmap(clip=fitz.Rect(x0 - m, y0 - m, x1 + m, y1 + m), matrix=fitz.Matrix(scale, scale))
        return base64.b64encode(pix.tobytes('png')).decode()
    legend = catalogue.ROOT / cat['legend']
    if legend.exists():
        with fitz.open(legend) as doc:
            for f in cat['families']:
                if f.get('legend_region'):
                    out[f['family']] = {'png': crop(doc[0], f['legend_region'], 2.0), 'source': 'legend'}
    with fitz.open(drawing_pdf) as doc:
        for c in components:
            if c['family'] not in out:
                out[c['family']] = {'png': crop(doc[0], c['box'], 3.0, 5.0), 'source': 'drawing'}
    return out


# ------------------------------------------------------------------------------------------- worker process

def _worker(work: Path):
    if 'TENOVA_LIVE_CORRECTION' in os.environ:
        raise SystemExit('refused: TENOVA_LIVE_CORRECTION is set')
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from recognition.layered import inventory
    from recognition.layered.sheet import Sheet
    spec = json.loads((work / 'input.json').read_text())
    pdf = work / 'drawing.pdf'
    if _sha(pdf.read_bytes()) != spec['sha256']:
        raise SystemExit('refused: drawing copy does not match its digest')
    res = inventory.analyse(str(pdf), detections=spec['candidates'])
    res['legend_coverage'] = inventory.legend_coverage(res)
    res['details'] = details(res['components'], Sheet(str(pdf)))
    res['thumbnails'] = thumbnails(res['components'], pdf)
    if _sha(pdf.read_bytes()) != spec['sha256']:
        raise SystemExit('refused: drawing copy changed during analysis')
    res['drawing_sha256'] = spec['sha256']
    (work / 'result.json').write_text(json.dumps(res, ensure_ascii=False))


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--worker':
        _worker(Path(sys.argv[2]))
    else:
        raise SystemExit('usage: python -m workbench_ui.layered_adapter --worker <job folder>')
