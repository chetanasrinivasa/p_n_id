"""Test-only, in-memory approved-template store (resolves R2-T1 for the legacy editor, apply and workflow tests).

Since Phase 2B-R2 every ownership decision needs an approved template. The legacy tests in test_ownership,
test_replacement and test_workflow predate R2 and had no store, so they stopped at "no approved ownership template"
before reaching the checks they were written for (dash pattern, clipping path, transparency, optional-content identity,
envelope preservation, saved-document verification, ...). This module gives those modules approved templates during
their run, and nothing else.

Isolation from production approval
- Templates are built in memory when a test module starts, from the local inputs: the legend PSO-0100 regions (the
  synthetic test_ownership fixtures draw the legend symbols) and, when the drawing is available, the simulated
  drawing-instance enrolments of R2 (evaluation/ownership_r2/stores.ENROL: the legacy resolver's owned set stands in
  for an engineer's selection), with one change: the butterfly enrolment p1-g016 is valve 4300, the target of the
  real-drawing tests, so it is replaced by its sibling instance p1-g025 (valve 4305, same drawn block, mirrored).
  A template taken from the instance under test would make those tests circular. No file is written. ``$TENOVA_OWNERSHIP_STORE`` is neither read nor set, and the
  production approval step ``TemplateStore.approve`` is never called.
- The simulated approval is an in-memory record by FIXTURE_APPROVER, marked ``test_fixture``. It is bound to the
  template's content hash like a production approval, so the engine's own ``is_approved`` check still applies. Each
  template must first pass the production validation (``template_library.validate``); a template that does not
  validate is left out and logged, as an engineer would reject it.
- The store reaches the engine only through a ``mock.patch`` of ``replacement.ownership_engine.store_for``, the single
  entry point used by the engine (``establish``) and the editor (donor and replacement geometry). The patch is active
  only between ``EnginePatch.start()`` and ``stop()``, inside the test process. An explicit ``lib.template_store``
  still takes precedence. The application, tools/templates.py and the review page create their own
  ``TemplateStore()`` and can never see this store.

This is not engineering approval of any template.
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]

from replacement import ownership_engine  # noqa: E402
from replacement import template_library as TL  # noqa: E402

FIXTURE_APPROVER = 'TEST FIXTURE: simulated approval in an in-memory test store (never engineering approval)'
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
CREATED_BY = 'tests/approved_fixture_store.py'
_CACHE = {}


def approve_in_memory(t, note):
    """A copy of pending template `t` with an in-memory fixture approval, or TemplateError if it does not validate.
    Mirrors TemplateStore.approve (validation, content-hash binding) without touching any store."""
    if t.get('approval', {}).get('status') != 'pending':
        raise TL.TemplateError('only pending templates can be approved')
    problems = TL.validate(t)
    if problems:
        raise TL.TemplateError('template does not validate: ' + '; '.join(problems))
    t = copy.deepcopy(t)
    h = TL.content_hash(t)
    t['approval'].update({'status': 'approved', 'approved_by': FIXTURE_APPROVER, 'approved_at': 'test run',
                          'content_sha256': h, 'note': note, 'test_fixture': True})
    t['approval']['history'].append({'action': 'approved', 'by': FIXTURE_APPROVER, 'at': 'test run', 'note': note,
                                     'content_sha256': h})
    if not TL.is_approved(t):
        raise TL.TemplateError('fixture approval not recognised by template_library.is_approved')
    return t


class FixtureStore:
    """Read-only, in-memory store with the TemplateStore interface the engine uses (approved_for)."""

    def __init__(self, templates, log=()):
        self.templates = list(templates)
        self.log = list(log)
        self.root = None   # no directory: nothing is ever written

    def approved_for(self, component_type):
        best = {}
        for t in self.templates:
            if t['component_type'] == component_type and TL.is_approved(t):
                if t['template_id'] not in best or t['version'] > best[t['template_id']]['version']:
                    best[t['template_id']] = t
        return [copy.deepcopy(best[k]) for k in sorted(best)]

    def ids(self):
        return sorted(t['template_id'] for t in self.templates)


def _approve_all(pending, note):
    out, log = [], []
    for t in pending:
        try:
            out.append(approve_in_memory(t, note))
            log.append((t['template_id'], 'approved (fixture)', ''))
        except TL.TemplateError as e:
            log.append((t['template_id'], 'rejected', str(e)))
    return out, log


def legend_templates(lib):
    return _approve_all(TL.templates_from_legend(lib, CREATED_BY), 'legend PSO-0100 region (test fixture)')


def fixture_enrolments():
    """R2's enrolled instances, except that valve 4300 (p1-g016), the instance under test, is replaced by p1-g025."""
    from evaluation.ownership_r2.stores import ENROL
    return tuple(('p1-g025', vt) if label == 'p1-g016' else (label, vt) for label, vt in ENROL)


def drawing_templates(lib):
    """R2's simulated drawing-instance enrolments (legacy-resolver selection; see fixture_enrolments), in memory."""
    import fitz
    from recognition import pipeline
    from replacement import contentstream as cs
    from replacement import ownership as ow
    from replacement.vector_replace import frame_from_candidate
    cands = {c['id']: c for c in pipeline.detect(str(DRAWING), lib, ocr=False)['candidates']}
    digest = TL.sha256_file(DRAWING)
    with fitz.open(DRAWING) as doc:
        objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
    pending = []
    for label, vt in fixture_enrolments():
        fr = frame_from_candidate(cands[label])
        sel = ow.resolve(objs, layers, fr, vt, tuple(lib.config['drawing']['exclude_layers']))['owned']
        prov = {'kind': 'drawing_instance', 'document': DRAWING.name, 'document_sha256': digest, 'instance': label,
                'selection': 'legacy resolver owned set standing in for an engineer selection (test fixture)',
                'created_by': CREATED_BY}
        pending.append(TL.template_from_paths(f'{vt}-{label}', vt, f'drawing {label}', sel, fr, prov))
    return _approve_all(pending, 'drawing-instance enrolment (test fixture)')


def fixture_store(kind='legend+drawing'):
    """Cached per test process. 'legend': legend templates; 'legend+drawing': plus drawing instances if available."""
    if kind not in _CACHE:
        from recognition import library
        try:
            lib = library.load()
        except library.LibraryError as e:   # no local inputs: an empty store; input-dependent tests skip as before
            _CACHE[kind] = FixtureStore([], [('*', 'unavailable', str(e))])
            return _CACHE[kind]
        templates, log = legend_templates(lib)
        if kind == 'legend+drawing' and DRAWING.exists():
            more, more_log = drawing_templates(lib)
            templates, log = templates + more, log + more_log
        _CACHE[kind] = FixtureStore(templates, log)
    return _CACHE[kind]


def _store_for(store):
    def store_for(lib):
        explicit = getattr(lib, 'template_store', None)
        return explicit if explicit is not None else store
    return store_for


class EnginePatch:
    """setUpModule: PATCH.start(); tearDownModule: PATCH.stop(). Builds the fixture store lazily on start()."""

    def __init__(self, kind='legend+drawing', store=None):
        self.kind, self.store, self._patch = kind, store, None

    def start(self):
        if self._patch is not None:
            raise RuntimeError('fixture store patch already active')
        if self.store is None:
            self.store = fixture_store(self.kind)
        self._patch = mock.patch.object(ownership_engine, 'store_for', _store_for(self.store))
        self._patch.start()
        return self.store

    def stop(self):
        if self._patch is not None:
            self._patch.stop()
            self._patch = None
