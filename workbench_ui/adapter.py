"""UI adapter: the only place the workbench UI reaches the backend.

Drawing data, pipeline extents, layer rendering and manual correction requests come from the backend workbench
v1 interface (backend_workbench.BackendSession, Codex; BACKEND_INTERFACE_CONTRACT.md). Engineering validation and
finding-driven corrections use the existing review workflow (review.py) unchanged.

Two kinds of backend session are used:
- a READ-ONLY session per drawing (simulated=False), shared by the read-only workspaces: it always describes the
  ORIGINAL drawing and never creates approvals;
- a SIMULATED session per browser session (Correction Studio, manual requests) holding its own disposable copy.

Display additions made here (never fed back to the backend): instance counts split by recognition status, actual
legend-sheet crops of unextracted legend entries, and an overlay coordinate transform from the backend's render matrix.
Recognition of identical bytes is memoised (content digest + recognition fingerprint) so the backend sessions do not
repeat the ~20 s recognition already run by the engineering analysis; the memo returns the real detection result.
"""
from __future__ import annotations

import copy
import hashlib
import threading
from collections import Counter
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]

RECOGNITION_LABEL = {'classified': 'Confirmed', 'ambiguous': 'Ambiguous', 'rejected_lookalike': 'Rejected look-alike',
                     'unknown': 'Unidentified'}
TYPE_LABEL = {'butterfly': 'Butterfly valve', 'ball': 'Ball valve', 'globe': 'Globe valve', 'gate': 'Gate valve',
              'check': 'Check valve', 'plug': 'Plug valve', 'actuated_valve_body': 'Actuated valve body',
              'unknown': 'Unidentified symbol'}


def line_name(assoc):
    """Normalized line tag text of an association record (None when no line is associated)."""
    t = (assoc or {}).get('line_tag')
    if isinstance(t, dict):
        return t.get('normalized') or t.get('raw_text')
    return t


ASSOC_LABEL = {'algorithmically_supported': 'Connected (automated)', 'provisional': 'Provisional',
               'ambiguous': 'Ambiguous', 'unresolved': 'Not connected', 'engineer_verified': 'Engineer verified'}

_LOCK = threading.RLock()
_DRAWINGS: dict = {}       # sha256 -> Drawing (read-only backend session; bounded)
_RENDERS: dict = {}        # (sha256, hidden layer ids, scale) -> render dict


class AdapterError(ValueError):
    pass


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(path) -> str:
    return digest_bytes(Path(path).read_bytes())


def type_label(t):
    return TYPE_LABEL.get(t, (t or '-').replace('_', ' ').capitalize())


# =========================================================================================== backend access

class _MemoPipeline:
    """Stands in for recognition.pipeline inside backend_workbench only: detect() on identical bytes returns a deep
    copy of the real result already computed by workbench._detect_generalized (same library, OCR on)."""

    def __init__(self, real):
        self._real = real

    def __getattr__(self, name):
        return getattr(self._real, name)

    def detect(self, path, lib=None, ocr=True, **kw):
        import workbench as wb
        if ocr and not kw:
            return wb._detect_generalized(path)
        return self._real.detect(path, lib, ocr=ocr, **kw)


def backend_module():
    import backend_workbench as bw
    if not isinstance(bw.pipeline, _MemoPipeline):
        bw.pipeline = _MemoPipeline(bw.pipeline)
    return bw


def open_session(name, data, simulated):
    """A backend session on a private temporary copy of the drawing bytes (the original file is never touched)."""
    bw = backend_module()
    return bw.BackendSession((name, data), simulated=simulated)


# =========================================================================================== drawing (read-only)

class Drawing:
    """Read-only view of one ORIGINAL drawing through a non-simulated backend session (cached by content)."""

    def __init__(self, path):
        self.path = Path(path)
        data = self.path.read_bytes()
        self.sha = digest_bytes(data)
        with _LOCK:
            self.backend = open_session(self.path.name, data, simulated=False)
            self._instances = self.backend.instances()
            self._layers = self.backend.layers()
            self._pipelines = self.backend.pipelines()
            self._page = self.backend.pages()[0]
        self.lib = self.backend.lib
        errors = {i.get('pipeline_error') for i in self._instances if i.get('pipeline_error')}
        self.network_error = next(iter(errors), None)
        self._view = None       # page -> display transform (set from the first render)
        self._extents = {}

    # ------------------------------------------------------------------ coordinates
    def _matrix(self):
        if self._view is None:
            self.render((), 3.0)
        return self._view

    def to_view(self, pt):
        """Unrotated page point -> displayed point (rendered image pixels / scale)."""
        a, b, c, d, e, f = self._matrix()
        x, y = pt
        return [a * x + c * y + e, b * x + d * y + f]

    def rect_to_view(self, bbox):
        x0, y0, x1, y1 = bbox
        pts = [self.to_view(p) for p in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))]
        return [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]

    # ------------------------------------------------------------------ contract passthrough
    def pages(self):
        return [copy.deepcopy(self._page)]

    def layers(self):
        return copy.deepcopy(self._layers)

    def instances(self, include_unidentified=False):
        return [copy.deepcopy(i) for i in self._instances
                if include_unidentified or i['recognition_status'] != 'unknown']

    def instance(self, instance_id):
        found = [i for i in self._instances if i['instance_id'] == instance_id]
        if len(found) != 1:
            raise AdapterError(f'Unknown or duplicate instance ID {instance_id}')
        return copy.deepcopy(found[0])

    def type_counts(self):
        out = {}
        for i in self._instances:
            out.setdefault(i['type_id'], Counter())[i['recognition_status']] += 1
        return out

    def pipelines(self):
        return copy.deepcopy(self._pipelines)

    def pipeline(self, pipeline_id):
        if pipeline_id not in self._extents:
            with _LOCK:
                self._extents[pipeline_id] = self.backend.pipeline(pipeline_id)
        return copy.deepcopy(self._extents[pipeline_id])

    # ------------------------------------------------------------------ legend inventory (+ display additions)
    def legend_inventory(self):
        if getattr(self, '_inventory', None) is None:
            with _LOCK:
                inv = self.backend.legend_inventory()
            counts = self.type_counts()
            for r in inv['components']:
                n = counts.get(r['type_id'], Counter())
                sym = self.lib.by_type.get(r['type_id'])
                r['legend_label'] = sym.legend_label if sym else r['display_name']
                r['preview_png'] = self.lib.reference_png(sym, scale=7) if sym else r['preview_png']
                r['ambiguous_instance_count'] = n.get('ambiguous', 0)
                r['rejected_lookalike_count'] = n.get('rejected_lookalike', 0)
            inv['unextracted'] = self._legend_crops(inv)
            self._inventory = inv
        return copy.deepcopy(self._inventory)

    def _legend_crops(self, inv):
        """Unextracted legend entries reported by the backend, shown as the actual legend-sheet crop (symbol and label
        as drawn). Display only: they are not recognised and not offered as replacements."""
        cfg = self.lib.config['legend']
        panel = fitz.Rect(cfg['panel_region'])
        out = []
        with fitz.open(self.lib.legend_path) as d:
            page = d[inv['source']['page']]
            notes = [(a.info.get('content', '').strip(), fitz.Rect(a.rect)) for a in (page.annots() or [])
                     if panel.intersects(a.rect)]
            for u in inv['coverage'].get('unextracted_valve_labels', []):
                box = fitz.Rect(u['bbox'])
                label = u['label'].lstrip('- ').strip()
                for t, rr in notes:   # continuation line directly below (e.g. "RELIEF VALVE")
                    if (t and not t.startswith(('-', '(')) and t.isupper() and abs(rr.x0 - box.x0) < 20
                            and 0 < rr.y0 - box.y0 < 16):
                        label += ' ' + t.strip()
                        box |= rr
                crop = fitz.Rect(box.x0 - 50, box.y0 - 6, box.x1 + 4, box.y1 + 6) & panel
                out.append({'display_name': ' '.join(label.split()).title(), 'bbox': list(box),
                            'crop_png': page.get_pixmap(matrix=fitz.Matrix(4, 4), clip=crop, alpha=False).tobytes('png')})
        return out

    # ------------------------------------------------------------------ rendering (display only)
    def render(self, hidden_layer_ids=(), scale=3.0):
        """Full page through the backend renderer (layer state applied in a disposable copy). The returned view_box
        is in display points (pixels / scale); overlays use to_view() derived from the backend's page_to_pixel."""
        hidden = tuple(sorted(hidden_layer_ids))
        key = (self.sha, hidden, scale)
        with _LOCK:
            if key not in _RENDERS:
                r = self.backend.render(page=0, scale=scale, hidden_layer_ids=hidden)
                if len(_RENDERS) > 24:
                    _RENDERS.pop(next(iter(_RENDERS)))
                _RENDERS[key] = {'png': r['png'], 'scale': scale, 'sha256': self.sha, 'hidden_layers': [str(h) for h in hidden],
                                 'view_box': [0, 0, r['width_px'] / scale, r['height_px'] / scale],
                                 'page_to_pixel': r['page_to_pixel']}
            r = _RENDERS[key]
            if self._view is None:
                self._view = [v / scale for v in r['page_to_pixel']]
            return r


def load_drawing(path) -> Drawing:
    sha = digest(path)
    with _LOCK:
        if sha not in _DRAWINGS:
            if len(_DRAWINGS) > 2:
                old = _DRAWINGS.pop(next(iter(_DRAWINGS)))
                old.backend.close()
            _DRAWINGS[sha] = Drawing(path)
        return _DRAWINGS[sha]


def render_bytes(data: bytes, scale=3.0):
    """Display rendering of a saved (e.g. corrected) PDF for the before/after comparison (in memory, display only).
    Cached by content; the view box is in displayed points, like Drawing.render."""
    sha = digest_bytes(data)
    key = (sha, ('doc',), scale)
    with _LOCK:
        if key not in _RENDERS:
            with fitz.open(stream=data, filetype='pdf') as d:
                pix = d[0].get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                _RENDERS[key] = {'png': pix.tobytes('png'), 'scale': scale, 'sha256': sha, 'hidden_layers': ['doc'],
                                 'view_box': [0, 0, pix.width / scale, pix.height / scale]}
        return _RENDERS[key]


# =========================================================================================== engineering findings

def suggested_action(f, decided=None):
    st_ = f['status']
    req = f.get('required_type') or ' / '.join(f.get('required_types') or [])
    if st_ == 'MISMATCH':
        return f"Replace {type_label(f['symbol_type']).lower()} with {type_label(req).lower()}"
    if st_ == 'CONFLICTING_RULES':
        return f"Resolve the rule conflict ({req}), then correct"
    if st_ == 'REVIEW_REQUIRED':
        why = []
        if f['facts']['line']['line'][1] not in ('certain', 'engineer_resolved'):
            why.append('confirm the pipeline line')
        if f['facts']['valve_id'][1] not in ('certain', 'engineer_resolved'):
            why.append('confirm the valve number')
        if f.get('incomplete_specification'):
            why.append('specification incomplete')
        return 'Engineer review: ' + (', '.join(why) or 'see explanation')
    if st_ == 'COMPLIANT':
        return 'No action'
    return 'No applicable rule: no action'


def rule_source(analysis, f):
    rules = {r['rule_id']: r for r in analysis['ruleset']['rules']}
    out = []
    for rid in f.get('governing_rules') or []:
        r = rules.get(rid)
        if not r:
            out.append(rid)
            continue
        s = r.get('source') or {}
        out.append(f"{rid} · {s.get('document', '?')} rev {s.get('revision', '?')} · §{s.get('section', '?')}"
                   f" · row {s.get('table_row', '?')}")
    return out


def finding_rows(analysis, decisions=None):
    """One plain row per component-specification finding (current value, required value, rule source, action)."""
    decisions = decisions or {}
    out = []
    for f in analysis['findings']:
        line, cert = f['facts']['line']['line']
        req = f.get('required_type') or ' / '.join(f.get('required_types') or []) or '-'
        out.append({'finding_id': f['finding_id'], 'instance_id': f['candidate_id'],
                    'Valve': f['valve_number'] or '(unread)',
                    'Current': type_label(f['symbol_type']), 'Required': type_label(req) if req != '-' else '-',
                    'Status': f['status'],
                    'Rule': ', '.join(f.get('governing_rules') or []) or '-',
                    'Pipeline': (line if isinstance(line, str) else 'ambiguous' if line else '-')
                    + ('' if cert == 'certain' or not line else f' ({cert})'),
                    'Action': suggested_action(f, decisions.get(f['finding_id']))})
    return out


def psm_rows(analysis):
    out = []
    for line, rec in (analysis.get('psm_lines') or {}).items():
        bad = [c for c in rec['checks'] if c['status'] not in ('COMPLIANT', 'NOT_EVALUATED')]
        out.append({'Line': line, 'Status': rec['status'], 'Checks': len(rec['checks']),
                    'Issue': '; '.join(f"{c['check']}: {c.get('detail', '')}" for c in bad) or '-',
                    'checks': rec['checks']})
    return out


# =========================================================================================== correction preview

def preview(ctx, pdf_path, candidate, target_type, detections):
    """Contract-shaped preview from simulated_demo.preview (exact owned geometry and mapped insertion paths)."""
    import simulated_demo as sd
    r = sd.preview(ctx, pdf_path, candidate, target_type, detections=detections)
    reason = r.get('replacement_error') or r.get('reason') or r.get('audit_detail') or r.get('route') or ''
    return {'instance_id': candidate['id'], 'target_type': target_type, 'eligible': bool(r.get('supported')),
            'reason': reason, 'route': r.get('route'),
            'source_ownership': {k: r.get(k) for k in ('decision', 'reason', 'template', 'owned_spans', 'audit_passed',
                                                       'audit_detail', 'protected')},
            'target_insertion': {'source': r.get('replacement_source'), 'path_count': r.get('replacement_paths')},
            'removal_png': r.get('removal_png'), 'replacement_png': r.get('replacement_png'), 'raw': r}
