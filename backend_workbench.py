"""UI-independent v1 backend. Customer bytes and simulated approvals stay local to a session.

Geometry comes from the existing recognizer, legend and connectivity graph. Manual
simulation requests are deliberately separate from engineering findings/approvals.
"""
from __future__ import annotations

import copy
import hashlib
import os
import tempfile
import threading
from collections import Counter
from pathlib import Path

import fitz
import numpy as np

from association import associate
from recognition import library, pipeline
import simulated_demo as sd


class BackendError(ValueError):
    pass


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _plain(value):
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (tuple, list, np.ndarray)):
        return [_plain(v) for v in value]
    if isinstance(value, np.generic):
        return value.item()
    return value


def pipeline_extent(result, tag):
    """Traverse actual graph edges; crossings never become adjacency by proximity."""
    net = result['network']
    out = {'tags': [copy.deepcopy(tag)], 'segments': [], 'components': [], 'boundaries': [],
           'uncertainty': [], 'extent_status': 'unresolved'}
    if tag['attachment_status'] != 'attached' or tag['attached_edge'] is None:
        out['uncertainty'].append('Tag attachment is not unique; no connected extent asserted')
        return out
    if not tag.get('normalized'):
        out['uncertainty'].append('Tag is not normalized; line identity is unestablished')
    adj = net.adjacency()
    ambiguous = {c['node'] for ports in net.port_evidence.values() for p in ports
                 if p['contact'] == 'ambiguous' for c in p['candidates'] if c['compatible']}
    tags = {t['id']: t for t in result['line_tags']}
    seen, todo = set(), [tag['attached_edge']]
    while todo:
        eid = todo.pop()
        if eid in seen:
            continue
        e = net.edges[eid]
        if e is None:
            continue
        identity = lambda t: t.get('normalized') or t.get('raw_text') or t['id']
        foreign = [tags[t] for t in e.tags if identity(tags[t]) != identity(tag)]
        if foreign or e.boundary():
            out['boundaries'].append({'edge_id': eid, 'reason': 'different line tag' if foreign
                                      else 'reducer or unclassified inline component'})
            continue
        seen.add(eid)
        out['segments'].append({'edge_id': eid, 'p0': list(e.p0), 'p1': list(e.p1), 'kind': e.kind,
                                'layer': e.layer, 'contents': copy.deepcopy(e.contents),
                                'is_pdf_pipe_geometry': e.kind == 'pipe'})
        for n in (e.a, e.b):
            if n in net.uncertain_junctions or n in ambiguous:
                out['boundaries'].append({'node': n, 'point': list(net.nodes[n]),
                                          'reason': 'uncertain junction or ambiguous port contact'})
                continue
            if len(adj[n]) > 2:
                out['uncertainty'].append('Connected tee branches included; line identity across tee is provisional')
            todo.extend(i for i in adj[n] if i not in seen)
    out['segments'].sort(key=lambda e: e['edge_id'])
    out['components'] = [copy.deepcopy(v) for v in result['valves']
                         if net.valve_edge.get(v['valve_id']) in seen]
    out['uncertainty'] = sorted(set(out['uncertainty']))
    out['extent_status'] = 'provisional' if out['uncertainty'] or out['boundaries'] else 'connected_geometry'
    out['qualification'] = 'Connected vector extent, not complete engineering line-attribute compliance'
    return out


class BackendSession:
    def __init__(self, drawing, *, spec=None, psm=None, simulated=False, ocr=True):
        self._temp = tempfile.TemporaryDirectory(prefix='tenova_backend_')
        self._operation_lock = threading.RLock()
        self.root = Path(self._temp.name)
        self._original = self.root / 'drawing.pdf'
        self._original.write_bytes(drawing[1])
        self._head = self._original
        self._original_sha = self._head_sha = digest(self._original)
        self._spec, self._psm = None, None
        self._input_hashes = {}
        for role, document in [('spec', spec), ('psm', psm)]:
            if document is not None:
                path = self.root / (role + ('.docx' if role == 'psm' else '.pdf'))
                path.write_bytes(document[1])
                setattr(self, '_' + role, path)
                self._input_hashes[path] = digest(path)
        self.lib = library.load()
        self._ocr = ocr
        self._ctx = None
        self._preview_bindings = {}
        self._transactions = []
        self._revalidation = None
        self._applied = []
        try:
            self._refresh()
            self._initial_candidates = copy.deepcopy(self._detections['candidates'])
            self._initial_associations = self._association_material()
            if simulated:
                self._simulation_gate()
                if len(self.pages()) != 1:
                    raise BackendError('Controlled simulation supports one-page drawings only')
                self._ctx = sd.DemoContext.for_drawing(self._original, self._detections['candidates'])
            from demo_correction.requests import binding
            self._binding = binding()
        except Exception:
            self.close()
            raise

    def close(self):
        self._temp.cleanup()

    @staticmethod
    def _simulation_gate():
        if os.environ.get('TENOVA_LIVE_CORRECTION') is not None:
            raise BackendError('Unset TENOVA_LIVE_CORRECTION; production correction must remain disabled')
        sd.require_enabled()

    def _check_current(self):
        from demo_correction.requests import binding
        if digest(self._head) != self._head_sha or digest(self._original) != self._original_sha:
            raise BackendError('Session PDF changed outside the workflow; reload it')
        if any(digest(p) != sha for p, sha in self._input_hashes.items()):
            raise BackendError('Specification or PSM changed outside the workflow; reload it')
        if binding() != self._binding:
            raise BackendError('Backend/configuration changed; reload session and previews')

    def _refresh(self):
        self._detections = pipeline.detect(str(self._head), self.lib, ocr=self._ocr)
        self._networks, self._network_errors = {}, {}
        with fitz.open(self._head) as d:
            for page in range(len(d)):
                try:
                    self._networks[page] = associate.analyze(str(self._head), self._detections['candidates'], page_no=page)
                except Exception as e:
                    self._network_errors[page] = f'{type(e).__name__}: {e}'

    def _association_material(self):
        return [dict(v, page=n) for n, r in self._networks.items() for v in r['valves']]

    def pages(self):
        with fitz.open(self._head) as d:
            return [{'page': p.number, 'width_pt': (p.rect * p.derotation_matrix).width,
                     'height_pt': (p.rect * p.derotation_matrix).height, 'rotation_deg': p.rotation,
                     'pdf_to_page': list(p.transformation_matrix), 'page_to_rotated': list(p.rotation_matrix),
                     'coordinate_space': 'unrotated PyMuPDF page points; top-left, y down'} for p in d]

    def layers(self):
        with fitz.open(self._head) as d:
            return [{'id': x, 'name': o['name'], 'visible': bool(o['on'])} for x, o in d.get_ocgs().items()]

    def instances(self):
        self._check_current()
        assoc = {(v['page'], v['valve_id']): v for v in self._association_material()}
        return [{'instance_id': c['id'], 'page': c['page'], 'type_id': c['type'], 'bbox': list(c['bbox']),
                 'center': list(c['center']), 'ports': [[p['x'], p['y']] for p in c['ports']],
                 'port_contacts': copy.deepcopy(c['ports']), 'angle_deg': c['angle_deg'],
                 'recognition_status': c['recognition_status'],
                 'recognition_ambiguous': c['recognition_status'] == 'ambiguous',
                 'recognition_requires_review': c['recognition_status'] in ('ambiguous', 'unknown'),
                 'valve_number': c['valve_number'], 'source_layers': copy.deepcopy(c['source_layers']),
                 'pipeline_association': copy.deepcopy(assoc.get((c['page'], c['id']))),
                 'pipeline_error': self._network_errors.get(c['page'])} for c in self._detections['candidates']]

    def legend_inventory(self):
        self._check_current()
        from replacement import template_library as tl
        counts = Counter(c['type'] for c in self._detections['candidates'] if c['recognition_status'] == 'classified')
        templates = {t['component_type']: t for t in tl.templates_from_legend(self.lib, 'backend inventory')}
        source = {'document': self.lib.config['legend']['drawing_number'], 'sha256': digest(self.lib.legend_path),
                  'page': self.lib.config['legend']['page'] - 1, 'panel': self.lib.config['legend']['panel']}
        rows = []
        for sym in self.lib.symbols:
            t = templates.get(sym.type)
            target = bool(sym.supported and t and not tl.validate(t))
            rows.append({'type_id': sym.type, 'display_name': sym.label, 'legend_source': source,
                         'legend_region': list(sym.legend_region), 'preview_png': self.lib.reference_png(sym),
                         'recognized_instance_count': counts[sym.type], 'recognition_supported': sym.supported,
                         'replacement_target_supported': target,
                         'support_note': 'Insertion depends on source port proportions and simulation eligibility'
                         if target else 'Negative reference only; not a supported recognition/replacement type'})
        with fitz.open(self.lib.legend_path) as d:
            p = d[source['page']]
            notes = [{'label': a.info.get('content', '').strip(), 'bbox': list(a.rect)} for a in (p.annots() or [])
                     if a.rect.width > 30 and a.rect.height > 8]
        panel = fitz.Rect(self.lib.config['legend']['panel_region'])
        labels = {n['label']: n for n in notes if panel.intersects(fitz.Rect(n['bbox']))
                  and n['label'].startswith('-')}
        known = [s.legend_label.split('(')[0].strip() for s in self.lib.symbols]
        unextracted = [n for label, n in labels.items() if not any(k in label for k in known)]
        return {'components': rows, 'source': source, 'coverage': {'complete_legend_recognition': False,
                'configured_reference_count': len(rows), 'supported_type_ids': self.lib.supported_types,
                'observed_panel_headings': list({n['label']: n for n in notes if n['label'].endswith('SYMBOLS')}.values()),
                'unextracted_valve_labels': unextracted,
                'limitations': ['Only configured manual-valve references are extracted; actuator and generic panels are not recognized',
                                'Observed SHX labels are evidence, not a complete automatically extracted legend taxonomy']}}

    def pipelines(self):
        self._check_current()
        return [{'pipeline_id': f'p{n+1}:{t["id"]}', 'page': n, **copy.deepcopy(t)}
                for n, r in self._networks.items() for t in r['line_tags']]

    def pipeline(self, pipeline_id):
        t = next((t for t in self.pipelines() if t['pipeline_id'] == pipeline_id), None)
        if t is None:
            raise BackendError('Unknown pipeline tag ID')
        return {'pipeline_id': pipeline_id, 'page': t['page'],
                **pipeline_extent(self._networks[t['page']], t)}

    def render(self, page=0, scale=1., clip=None, hidden_layer_ids=(), instance_ids=(), pipeline_id=None):
        self._check_current()
        if not 0 < scale <= 12:
            raise BackendError('Rendering scale must be in (0, 12] pixels/point')
        doc = fitz.open(stream=self._head.read_bytes(), filetype='pdf')
        try:
            unknown = set(hidden_layer_ids) - set(doc.get_ocgs())
            if unknown:
                raise BackendError('Unknown layer IDs')
            if hidden_layer_ids:
                ocgs = doc.get_ocgs()
                # MuPDF aliases duplicate OCG names. Disambiguate names only in
                # this disposable rendering copy, preserving source bytes/IDs.
                names = Counter(o['name'] for o in ocgs.values())
                for x, o in ocgs.items():
                    if names[o['name']] > 1:
                        doc.xref_set_key(x, 'Name', fitz.get_pdf_str(f"{o['name']} [display {x}]"))
                on = [x for x, o in ocgs.items() if o['on'] and x not in hidden_layer_ids]
                off = [x for x in ocgs if x not in on]
                doc.set_layer(-1, on=on, off=off, basestate='OFF')
                data = doc.tobytes()
                doc.close()
                doc = fitz.open(stream=data, filetype='pdf')
            p = doc[page]
            bounds = p.rect * p.derotation_matrix
            box = fitz.Rect(clip) & bounds if clip is not None else bounds
            if box.is_empty or box.is_infinite:
                raise BackendError('Empty or invalid render clip')
            for cid in instance_ids:
                c = self._candidate(cid)
                if c['page'] == page:
                    p.draw_rect(fitz.Rect(c['bbox']), color=(.9, .2, .05), width=1 / scale)
            if pipeline_id:
                extent = self.pipeline(pipeline_id)
                if extent['page'] != page:
                    raise BackendError('Pipeline belongs to another page')
                for e in extent['segments']:
                    if e['is_pdf_pipe_geometry']:
                        p.draw_line(e['p0'], e['p1'], color=(.9, .1, .65), width=2 / scale, stroke_opacity=.7)
            pix = p.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=box * p.rotation_matrix, alpha=False)
            matrix = p.rotation_matrix * fitz.Matrix(scale, scale) * fitz.Matrix(1, 0, 0, 1, -pix.x, -pix.y)
            return {'png': pix.tobytes('png'), 'width_px': pix.width, 'height_px': pix.height,
                    'page_to_pixel': list(matrix), 'pixel_to_page': list(~matrix), 'clip': list(box), 'page': page}
        finally:
            doc.close()

    def _candidate(self, cid):
        found = [c for c in self._detections['candidates'] if c['id'] == cid]
        if len(found) != 1:
            raise BackendError('Unknown or duplicate instance ID')
        return found[0]

    def preview(self, instance_id, target_type, stage=None):
        """Optional `stage(key)`: called as the backend reaches each preview stage (replacement.progress_stages);
        reporting only."""
        from replacement import progress_stages
        with progress_stages.reporting(stage):
            return self._preview(instance_id, target_type)

    def _preview(self, instance_id, target_type):
        self._check_current()
        self._preview_bindings.pop((instance_id, target_type), None)
        c = self._candidate(instance_id)
        out = {'instance_id': instance_id, 'source_sha256': self._head_sha, 'eligible': False,
               'source_ownership': None, 'target_insertion': None, 'removal_png': None, 'replacement_png': None}
        if self._ctx is None:
            return dict(out, reason='Simulated session not enabled; no approvals created')
        self._simulation_gate()
        if c['recognition_status'] != 'classified' or not c['valve_number'] or sum(
                x['valve_number'] == c['valve_number'] for x in self._detections['candidates']) != 1:
            return dict(out, reason='Source must be classified with a unique established valve number')
        if target_type == c['type'] or target_type not in self.lib.supported_types:
            return dict(out, reason='Target must be a different supported legend type')
        result = sd.preview(self._ctx, self._head, c, target_type, self._detections['candidates'])
        out.update(eligible=result['supported'], reason=result.get('replacement_error') or result['route'],
                   source_ownership={k: result.get(k) for k in ('decision', 'reason', 'template', 'owned_spans',
                                                                'audit_passed', 'audit_detail', 'protected')},
                   target_insertion={'source': result.get('replacement_source'), 'paths': _plain(result.get('replacement_geometry')),
                                     'ports': result.get('connection_ports'), 'path_count': result.get('replacement_paths'),
                                     'uniform_plan': _plain(result.get('uniform_plan'))},
                   removal_png=result.get('removal_png'), replacement_png=result.get('replacement_png'))
        out['source_ownership']['paths'] = _plain(result.get('removal_geometry', []))
        if out['eligible']:
            self._preview_bindings[(instance_id, target_type)] = self._head_sha
        return out

    def apply_requests(self, requests, confirm=False, reviewer='', progress=None, stage=None):
        """Optional `stage(key)`: called as the transaction reaches each stage (replacement.progress_stages);
        reporting only, it cannot affect the transaction."""
        from demo_correction.requests import apply_requests
        from backend_queries import public_transaction
        from replacement import progress_stages
        with self._operation_lock, progress_stages.reporting(stage):
            return public_transaction(apply_requests(self, requests, confirm, reviewer, progress))

    def revalidate(self):
        from demo_correction.requests import revalidate
        return revalidate(self)

    def corrected_pdf_bytes(self):
        self._check_current()
        if not self._applied:
            raise BackendError('No corrected PDF')
        return self._head.read_bytes()

    def change_report(self):
        from backend_queries import public_transaction
        self._check_current()
        return copy.deepcopy({'notice': sd.LABEL, 'request_kind': 'manual geometry simulation; not engineering requirements',
                              'original_sha256': self._original_sha, 'current_sha256': self._head_sha,
                              'backend_fingerprint': self._binding, 'legend_sha256': digest(self.lib.legend_path),
                              'optional_input_hashes': {p.name: sha for p, sha in self._input_hashes.items()},
                              'transactions': [public_transaction(t) for t in self._transactions], 'revalidation': self._revalidation,
                              'engineering_compliance': 'not asserted', 'production_correction_enabled': False})

    def engineering_analysis(self):
        from validation import run
        self._check_current()
        if self._spec is None or len(self.pages()) != 1:
            raise BackendError('Engineering analysis requires a specification and one-page drawing')
        return run.analyze(self._head, self._spec, self._psm, detections=self._detections,
                           pipeline_result=associate.public(self._networks[0]))

    def search(self, component_id=None, type_id=None, pipeline_tag=None):
        from backend_queries import search
        with self._operation_lock:
            self._check_current()
            return {'source_sha256': self._head_sha,
                    **search(self.instances(), self.pipelines(), component_id, type_id, pipeline_tag)}

    def component_inventory(self, group_by='type'):
        from backend_queries import inventory
        with self._operation_lock:
            self._check_current()
            if group_by not in ('type', 'pipeline'):
                raise BackendError('group_by must be type or pipeline')
            return {'source_sha256': self._head_sha,
                    **inventory(self.instances(), self.pipelines(), list(self.lib.by_type), group_by)}

    def component_counts(self):
        grouped = self.component_inventory('type')
        return {'source_sha256': grouped['source_sha256'], **grouped['counts'],
                'by_type': {g['group_id']: g['counts'] for g in grouped['groups']}}

    def quality_findings(self):
        from backend_queries import quality
        with self._operation_lock:
            self._check_current()
            analysis = self.engineering_analysis() if self._spec is not None else None
            return {'source_sha256': self._head_sha,
                    **quality(self._detections['candidates'], self.instances(), self.pipelines(), analysis)}

    def pipeline_relationships(self, pipeline_id):
        from backend_queries import relationships
        with self._operation_lock:
            self._check_current()
            extent = self.pipeline(pipeline_id)
            return {'source_sha256': self._head_sha, 'pipeline_id': pipeline_id, 'page': extent['page'],
                    **relationships(self._networks[extent['page']], extent)}
