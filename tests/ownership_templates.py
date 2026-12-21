"""Synthetic approved templates for ownership-engine tests (P4 Phase 2B-R2).

Templates are extracted from the neutral developer constructions in tests/fixtures_ownership.py and approved in a
TEMPORARY store by a clearly labelled simulated approver. This is test scaffolding: production approval is an explicit
human step (template_library.TemplateStore.approve with a named engineer), and no production store is touched.
"""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]

import fixtures_ownership as F  # noqa: E402
from replacement import contentstream as cs  # noqa: E402
from replacement import template_library as TL  # noqa: E402
from replacement.vector_replace import frame_from_candidate  # noqa: E402

SIMULATED_APPROVER = 'fixture approver (simulated engineer approval, tests only)'


def symbol_constructions():
    disc = F.FPath('disc', 'symbol', [F.circle(F.DISC_R)], filled=True, closed=True, space='pt')
    return {'butterfly': F.butterfly(), 'ball': F.ball(), 'gate': F.bowtie(), 'globe': F.bowtie() + [disc]}


def template_from_fixture(vtype, syms, template_id=None, variant='synthetic', mirror_allowed=True):
    fx = F.Fixture(f'template_{vtype}', syms + F.pipes(), vtype=vtype)
    with fitz.open(F.write(fx)) as doc:
        objs = [o for o in cs.page_paths(doc, doc[0]) if not o.clip and o.subpaths]
        ids = F.identify(fx, objs)
        sel = [o for o in objs if ids.get(id(o)) in fx.symbol_ids]
    prov = {'kind': 'synthetic', 'document': 'tests/fixtures_ownership.py', 'construction': vtype,
            'created_by': 'tests/ownership_templates.py'}
    return TL.template_from_paths(template_id or f'{vtype}-dev', vtype, variant, sel,
                                  frame_from_candidate(F.frame_args(fx)), prov, mirror_allowed)


def dev_store(extra=(), root=None):
    """Temporary store with one approved synthetic template per type (plus `extra` templates, also approved)."""
    st = TL.TemplateStore(root or Path(tempfile.mkdtemp(prefix='tenova_tpl_')))
    for vt, syms in symbol_constructions().items():
        st.save(template_from_fixture(vt, syms))
        st.approve(f'{vt}-dev', 1, SIMULATED_APPROVER, 'synthetic developer construction')
    for t in extra:
        st.save(t)
        st.approve(t['template_id'], t['version'], SIMULATED_APPROVER, 'test template')
    return st


def lib_with(store, exclude=()):
    return SimpleNamespace(config={'drawing': {'exclude_layers': list(exclude)}}, template_store=store)
