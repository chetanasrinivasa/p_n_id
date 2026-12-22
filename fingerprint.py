"""Content fingerprints of the active configuration and engine (P3A, finding M-02).

Version labels in configuration files are not enough: a changed tolerance without a bumped label used to
reuse cached results. These fingerprints hash the CONTENT of every configuration file, the legend, the
synthetic-fixture registry and the engine source that determines recognition, association, rule execution,
PSM checks and replacement. Caches and analysis/approval bindings use them.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent

RECOGNITION = ('recognition/symbol_library.json', 'recognition/pipeline.py', 'recognition/candidates.py',
               'recognition/classify.py', 'recognition/features.py', 'recognition/primitives.py',
               'recognition/library.py', 'recognition/ocr.py')
ASSOCIATION = ('association/config.json', 'association/associate.py', 'association/network.py',
               'association/scene.py', 'association/linenumber.py')
VALIDATION = ('validation/execute.py', 'validation/rules.py', 'validation/psm.py', 'validation/run.py',
              'specs/synthetic/REGISTRY.json')
REPLACEMENT = ('replacement/apply.py', 'replacement/vector_replace.py', 'replacement/ownership.py',
               'replacement/contentstream.py', 'replacement/errors.py', 'replacement/uniform_target.py',
               'replacement/uniform_verify.py', 'replacement/scale_policy.json',
               # the geometry cache and the modules whose results it binds to (the ownership engine and the
               # annotation reader were previously not part of the fingerprint)
               'replacement/geometry_cache.py', 'replacement/ownership_engine.py', 'replacement/annotations.py',
               'replacement/progress_stages.py')


def _hash_files(rel, extra=()):
    h = hashlib.sha256()
    for r in rel:
        p = ROOT / r
        h.update(r.encode())
        h.update(p.read_bytes() if p.exists() else b'<missing>')
    for p in extra:
        h.update(str(p).encode())
        h.update(Path(p).read_bytes() if Path(p).exists() else b'<missing>')
    return h.hexdigest()


def legend_path():
    from recognition import library
    return library.load().legend_path


def recognition():
    return _hash_files(RECOGNITION, (legend_path(),))


def association():
    return _hash_files(ASSOCIATION)


def engine():
    """Everything that determines findings and corrections, by content."""
    return _hash_files(RECOGNITION + ASSOCIATION + VALIDATION + REPLACEMENT, (legend_path(),))
