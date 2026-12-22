"""Isolated SIMULATED-approval correction demonstration (development / demo only; NOT for engineering use).

Production correction stays disabled (demo_mode.py: TENOVA_LIVE_CORRECTION is never read or set here) and the
production template store is never opened. This module gives the end-to-end demonstration workflow
(demo_correction/app.py) the two things the production path deliberately lacks:

1. Simulated approvals. A DemoContext exists only when the process was started with TENOVA_SIMULATED_DEMO=enabled
   (a deliberate developer action, separate from the production flag). review.apply_corrections accepts it as
   `simulated=`; it then requires a reviewer label beginning with "SIMULATED" and records every step as simulated.
   Without a context the production gate (demo_mode.require_live_correction) applies unchanged.

2. A test-only reference registry, in memory. Every classified symbol of the loaded drawing contributes one pending
   reference from the legacy resolver's source selection (the same construction as the overnight shared-registry
   evaluation and tests/test_supported_transactions.py), plus the legend templates. Each gets an in-memory approval
   marked SIMULATED, bound to its content hash so template_library.is_approved still applies. Nothing is written.
   While a correction or preview runs (DemoContext.scope), every ownership verification excludes the references
   taken from the instance being verified (leave-one-out, by position), so no symbol is ever verified against its
   own geometry. The registry reaches the engine only through a *copy* of the recognition library whose
   template_store is this registry: the cached library used by production code is never changed.

Geometry, ownership, raster and continuous-support algorithms are used unchanged. No result is hard-coded: every
preview, correction, verification and revalidation is the actual backend operation.
"""
from __future__ import annotations

import contextlib
import copy
import os
import threading
from pathlib import Path

import numpy as np

ENV = 'TENOVA_SIMULATED_DEMO'
LABEL = 'SIMULATED APPROVAL - DEMONSTRATION ONLY - NOT FOR ENGINEERING USE'
APPROVER = 'SIMULATED APPROVAL (in-memory demo registry; never engineering approval)'
REVIEWER_PREFIX = 'SIMULATED'
LEAVE_ONE_OUT_PT = 1.0   # references built within this distance of the verified frame's centre are excluded
VALVE_TYPES_DEMO = ('butterfly', 'ball', 'globe', 'gate')
_LOCK = threading.RLock()   # the leave-one-out scope patches one module function: one demo operation at a time


class SimulatedDemoDisabled(RuntimeError):
    pass


def enabled():
    return os.environ.get(ENV) == 'enabled'


def require_enabled():
    if not enabled():
        raise SimulatedDemoDisabled(f'Simulated-approval demonstration is disabled (start the demo application '
                                    f'with {ENV}=enabled). Production correction remains disabled either way.')


def simulated_reviewer(name):
    name = (name or '').strip()
    if not name:
        raise SimulatedDemoDisabled('A demo operator name is required for the simulated approval record')
    return name if name.upper().startswith(REVIEWER_PREFIX) else f'{REVIEWER_PREFIX} APPROVAL by {name}'


def _approve(t):
    """In-memory SIMULATED approval of a pending template (mirrors TemplateStore.approve: validation and
    content-hash binding), never written anywhere."""
    from replacement import template_library as TL
    problems = TL.validate(t)
    if problems:
        raise TL.TemplateError('; '.join(problems))
    t = copy.deepcopy(t)
    h = TL.content_hash(t)
    t['approval'].update({'status': 'approved', 'approved_by': APPROVER, 'approved_at': 'demo session',
                          'content_sha256': h, 'note': LABEL, 'simulated_demo': True})
    t['approval']['history'].append({'action': 'approved', 'by': APPROVER, 'at': 'demo session', 'note': LABEL,
                                     'content_sha256': h})
    if not TL.is_approved(t):
        raise TL.TemplateError('simulated approval not recognised by template_library.is_approved')
    return t


class ReferenceRegistry:
    """Read-only, in-memory store with the TemplateStore interface the engine uses (approved_for)."""

    simulated = True
    root = None   # no directory: nothing is ever written

    def __init__(self, templates, centres, built, skipped):
        self.templates = list(templates)
        self.centres = dict(centres)     # template_id -> source instance centre (drawing references only)
        self.built = list(built)         # [{template_id, instance, type, paths}]
        self.skipped = list(skipped)     # [{instance or template, reason}]

    def approved_for(self, component_type):
        from replacement import template_library as TL
        return [copy.deepcopy(t) for t in self.templates
                if t['component_type'] == component_type and TL.is_approved(t)]

    def excluded_for(self, centre):
        c = np.asarray(centre, float)
        return {tid for tid, p in self.centres.items() if np.linalg.norm(np.asarray(p) - c) <= LEAVE_ONE_OUT_PT}

    @classmethod
    def build(cls, drawing, candidates, lib, geometry_cache=None):
        """Legend templates plus one reference per classified valve symbol of `drawing` (its legacy resolver
        source selection). Candidates come from the analysis already run on this drawing. With a session
        `geometry_cache`, the drawing is parsed through it (same result), so later ownership checks on the
        unmodified drawing reuse the parse."""
        import fitz
        from replacement import contentstream as cs, ownership as ow, template_library as TL, vector_replace as vr
        templates, centres, built, skipped = [], {}, [], []
        for t in TL.templates_from_legend(lib, 'simulated_demo (legend reference)'):
            try:
                templates.append(_approve(t))
                built.append({'template_id': t['template_id'], 'instance': 'legend', 'type': t['component_type'],
                              'paths': len(t['paths'])})
            except TL.TemplateError as e:
                skipped.append({'template': t['template_id'], 'reason': str(e)})
        sha = TL.sha256_file(drawing)
        ex = tuple(lib.config['drawing']['exclude_layers'])
        with fitz.open(drawing) as d:
            objs = geometry_cache.page_paths(d, d[0]) if geometry_cache is not None else cs.page_paths(d, d[0])
            layers = cs.oc_layers(d, d[0])
            for c in candidates:
                if c.get('recognition_status') != 'classified' or c.get('type') not in VALVE_TYPES_DEMO:
                    continue
                tid = f"{c['type']}-{c['id']}-demo-reference"
                try:
                    fr = vr.frame_from_candidate(c)
                    sel = ow.resolve(objs, layers, fr, c['type'], ex)['owned']
                    t = TL.template_from_paths(tid, c['type'], c['id'], sel, fr, {
                        'kind': 'drawing_instance', 'document_sha256': sha, 'instance': c['id'],
                        'created_by': 'simulated_demo.ReferenceRegistry',
                        'selection': 'legacy resolver source selection; SIMULATED demo reference; never used to '
                                     'verify its own instance'})
                    templates.append(_approve(t))
                    centres[tid] = [float(v) for v in fr.center]
                    built.append({'template_id': tid, 'instance': c['id'], 'type': c['type'], 'paths': len(sel)})
                except Exception as e:   # a symbol whose selection cannot be built simply contributes no reference
                    skipped.append({'instance': c['id'], 'reason': f'{type(e).__name__}: {e}'[:300]})
        return cls(templates, centres, built, skipped)


class DemoContext:
    """Simulated-approval context for one loaded drawing. Holds the registry and a private library copy."""

    def __init__(self, registry, lib, geometry_cache=None):
        from replacement.geometry_cache import GeometryCache
        require_enabled()
        if not isinstance(registry, ReferenceRegistry):
            raise SimulatedDemoDisabled('The simulated demonstration only runs against its in-memory registry')
        self.registry = registry
        self.lib = copy.copy(lib)            # private copy: the cached production library is never modified
        self.lib.template_store = registry
        # session-scoped input-geometry cache (replacement.geometry_cache); dies with the session
        self.lib.geometry_cache = geometry_cache if geometry_cache is not None else GeometryCache()
        self.label = LABEL

    @classmethod
    def for_drawing(cls, drawing, candidates):
        from recognition import library as reclib
        require_enabled()
        from replacement.geometry_cache import GeometryCache
        lib = reclib.load()
        gc = GeometryCache()
        return cls(ReferenceRegistry.build(Path(drawing), candidates, lib, gc), lib, gc)

    def authorise(self, reviewer):
        """Called by review.apply_corrections before any edit."""
        require_enabled()
        if getattr(self.lib, 'template_store', None) is not self.registry:
            raise SimulatedDemoDisabled('Simulated context does not use its own in-memory registry')
        if not (reviewer or '').strip().upper().startswith(REVIEWER_PREFIX):
            raise SimulatedDemoDisabled('Simulated corrections must be recorded with a SIMULATED reviewer label')

    @contextlib.contextmanager
    def scope(self):
        """Leave-one-out reference selection for every ownership verification inside the block."""
        from unittest import mock
        from replacement import ownership_engine as E
        original = E.verify
        registry = self.registry

        def independent(objs, layers, frame, vtype, templates, exclude=()):
            drop = registry.excluded_for(frame.center)
            return original(objs, layers, frame, vtype, [t for t in templates if t['template_id'] not in drop],
                            exclude)
        with _LOCK, mock.patch.object(E, 'verify', side_effect=independent):
            yield


# --------------------------------------------------------------------------------------------- read-only preview

def preview(ctx, pdf_path, candidate, target_type, detections=None):
    """Read-only correction preview for one symbol on the current working PDF: the engine's ownership decision,
    the exact paths proposed for removal, the combined continuous/raster removal gate, and the replacement
    geometry that would be inserted. Never edits a document. Returns a dict with PNG bytes for display."""
    import fitz
    from replacement import apply as A, ownership_review as orv, ownership_viz as viz, progress_stages, vector_replace as vr
    out = {'candidate_id': candidate['id'], 'source_type': candidate['type'], 'target_type': target_type}
    progress_stages.report('prepare')
    with ctx.scope(), fitz.open(pdf_path) as doc:
        page = doc[candidate.get('page', 0)]
        frame = vr.frame_from_candidate(candidate)
        progress_stages.report('source')
        pkg = orv.review_package(doc, page, frame, candidate['type'], ctx.lib, ctx.registry)
        out.update(decision=pkg['decision'], reason=pkg['reason'],
                   removal_png=viz.render(doc, page, frame, pkg, scale=7.0))
        if pkg['decision'] == 'automatic':
            m = pkg['manifest']
            ok, detail = A._raster_audit(m['owned'], frame, m)
            out.update(template=m['template']['template_id'] if isinstance(m.get('template'), dict)
                       else m.get('template'),
                       owned_spans=sorted([o.stream, o.start, o.end] for o in m['owned']),
                       removal_geometry=[{'span': [o.stream, o.start, o.end], 'bbox': list(o.bbox()),
                                          'paint': o.paint, 'items': [(op, np.asarray(points, float).tolist())
                                                                     for op, points in o.items]}
                                         for o in m['owned']],
                       protected=sum(1 for r in pkg['rows'] if r['state'] == 'Protected'),
                       audit_passed=bool(ok), audit_detail=detail)
            if ok:
                try:
                    # Phase 3: the same generalized uniform-scale planner the editor uses (no stretching)
                    progress_stages.report('align')
                    paths, source = vr.plan_uniform(ctx.lib, target_type, frame, m['owned'], m['_objs'],
                                                    m['_layers'], detections, frame.center,
                                                    vr.page_text_boxes(page, vr.ut.load_policy()))
                    out.update(replacement_source=source, replacement_png=_replacement_png(page, frame, paths),
                               replacement_paths=len(paths), replacement_geometry=paths,
                               uniform_plan=source['uniform'],
                               connection_ports=[[float(v) for v in p] for p in source['uniform']['source']['ports']])
                except Exception as e:
                    out.update(replacement_error=f'{type(e).__name__}: {e}')
        else:
            out.update(offending=pkg.get('offending'), audit_passed=False)
    out['supported'] = bool(out['decision'] == 'automatic' and out.get('audit_passed')
                            and out.get('replacement_paths'))
    out['route'] = ('supported: automatic ownership, removal gate passed, replacement geometry available'
                    if out['supported'] else 'routed to engineer review: no automatic correction offered')
    return out


def _replacement_png(page, frame, paths, scale=7.0, margin=0.9):
    """The replacement geometry drawn alone in the target frame, at the same scale as the removal view."""
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = frame.search_box(.5 + margin)
    w, h = int((x1 - x0) * scale), int((y1 - y0) * scale)
    img = Image.new('RGB', (max(w, 1), max(h, 1)), 'white')
    d = ImageDraw.Draw(img)

    def px(p):
        return ((p[0] - x0) * scale, (p[1] - y0) * scale)
    for p in paths:
        subs, pts = [], []
        for op, ps in p['items']:
            q = [px(v) for v in ps]
            if op == 'm':
                if len(pts) > 1:
                    subs.append(pts)
                pts = q[:1]
            elif op == 'l':
                pts += q
            elif op == 'c' and len(q) == 3 and pts:
                a, b, c, e = (np.asarray(v, float) for v in (pts[-1], *q))
                pts += [tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * e)
                        for t in np.linspace(0, 1, 13)[1:]]
            elif op == 'h' and pts:
                pts.append(pts[0])
        if len(pts) > 1:
            subs.append(pts)
        for sp in subs:
            _stroke(d, sp, p)
    import io
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    return buf.getvalue()


def _stroke(d, pts, p):
    col = (20, 120, 40)
    if p.get('filled') and len(pts) >= 3:
        d.polygon(pts, fill=(150, 210, 160), outline=col)
    else:
        d.line(pts, fill=col, width=3)
