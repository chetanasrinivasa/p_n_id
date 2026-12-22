"""Session-scoped cache of immutable input geometry (performance; no change to any decision).

Two things are cached, both only for the inputs of an operation, never for a saved result:

* Parsed vector paths of an unmodified page (``contentstream.page_paths``), used where ownership is established on
  the document being edited (preview, edit, and the verifier's re-derivation from the *original*). The saved
  document is always parsed afresh from the saved file by the verifier; nothing here is consulted for it.
* The qualified legend template used by the *planner* (preview and edit). The saved-file verifier re-isolates the
  legend independently and never consults this cache.

Binding (an entry is used only when every element matches):

* page paths: the SHA-256 of the complete document content (every object's source and every raw stream, plus the
  object count and page count), the page number, page xref and page transformation matrix, and the parser
  fingerprint (``contentstream.py`` source, PyMuPDF and NumPy versions). A document with unsaved in-memory
  changes (``is_dirty``) is never looked up or stored: it is parsed directly. The digest is recomputed at every
  lookup, so an edited, re-saved or different document can never hit an entry of another one.
* legend template: the SHA-256 of the legend file's bytes, the target type, the legend symbol's frame and region,
  the legend exclude layers, the scale policy (canonical JSON), the digest of the approved template set the
  ownership verifier would receive, and the engine fingerprint of the replacement modules.

Immutability: cached path objects are shared between callers (the engine never mutates a parsed path; this was
audited). To make an accidental mutation fail loudly instead of silently poisoning the cache, every NumPy array in
a cached path is made read-only, and every hit first compares a value snapshot of the rest (spans, paint, layer
property, operators, raw operands, graphics state) with the one taken at parse time; a mismatch raises
``GeometryCacheError`` and the entry is dropped.

Nothing is persisted: the cache lives on the session's private library copy and dies with the session.
"""
from __future__ import annotations

import collections
import copy
import hashlib
import json
from pathlib import Path

import fitz
import numpy as np

from . import contentstream as cs

_PARSER = Path(cs.__file__).read_bytes()
PARSER_FINGERPRINT = hashlib.sha256(_PARSER + fitz.VersionBind.encode() + np.__version__.encode()).hexdigest()


class GeometryCacheError(RuntimeError):
    """A cached entry no longer matches what was stored (a caller mutated shared geometry)."""


def document_digest(doc):
    """SHA-256 of the complete document content: every object's source and raw stream bytes, in xref order."""
    h = hashlib.sha256()
    n = doc.xref_length()
    h.update(f'{n}/{doc.page_count}'.encode())
    for x in range(1, n):
        h.update(b'\x00obj%d\x00' % x)
        h.update(doc.xref_object(x, compressed=True).encode('utf-8', 'surrogateescape'))
        if doc.xref_is_stream(x):
            h.update(b'\x00stream\x00')
            h.update(doc.xref_stream_raw(x) or b'')
    return h.hexdigest()


def _seal(objs):
    for o in objs:
        for a in o.subpaths:
            a.flags.writeable = False
        o.ctm.flags.writeable = False
        for _, pts in o.items:
            for p in pts:
                if isinstance(p, np.ndarray):
                    p.flags.writeable = False


_SCALAR = (int, float, str, bool, type(None))


def _snapshot(objs):
    """Value snapshot of everything mutable in the cached paths that the read-only flags do not protect: spans,
    paint, clip, layer property, operator sequence, raw operands (copied) and graphics state (scalars by value,
    anything else by repr, so nested containers are copied too). Compared by equality on every hit."""
    return [(o.stream, o.start, o.end, o.paint, o.clip, o.oc, len(o.subpaths), len(o.items),
             tuple(op for op, _ in o.items), tuple((op, tuple(v)) for op, v in o.raw_items),
             tuple((k, v if isinstance(v, _SCALAR) else repr(v)) for k, v in o.state.items())) for o in objs]


class GeometryCache:
    def __init__(self, max_pages=4, max_legend=8):
        self._pages = collections.OrderedDict()
        self._legend = collections.OrderedDict()
        self.max_pages, self.max_legend = max_pages, max_legend
        self.stats = collections.Counter()

    # -------------------------------------------------------------------------------------------- page paths
    def page_key(self, doc, page):
        m = page.transformation_matrix
        return (PARSER_FINGERPRINT, document_digest(doc), page.number, page.xref,
                (m.a, m.b, m.c, m.d, m.e, m.f))

    def page_paths(self, doc, page, structure=None):
        """Same result as ``contentstream.page_paths(doc, page, structure)``; the list is a new list each call,
        its path objects are shared and read-only."""
        if doc.is_dirty:
            self.stats['page_bypass_dirty'] += 1
            return cs.page_paths(doc, page, structure)
        key = self.page_key(doc, page)
        hit = self._pages.get(key)
        if hit is not None:
            objs, struct, digest = hit
            if _snapshot(objs) != digest:
                del self._pages[key]
                raise GeometryCacheError('cached page geometry was modified after parsing; refusing to use it')
            self._pages.move_to_end(key)
            self.stats['page_hit'] += 1
        else:
            struct = {}
            objs = cs.page_paths(doc, page, struct)
            _seal(objs)
            self._pages[key] = (objs, struct, _snapshot(objs))
            while len(self._pages) > self.max_pages:
                self._pages.popitem(last=False)
            self.stats['page_miss'] += 1
        if structure is not None:
            structure.update(copy.deepcopy(struct))
        return list(objs)

    # ----------------------------------------------------------------------------------------- legend template
    def legend_template(self, lib, target_type, policy, compute):
        """``compute(lib, target_type, policy)`` (vector_replace.legend_template) cached under the binding in the
        module doc. Returns (paths, measurements, provenance); measurements and provenance are fresh copies."""
        from fingerprint import _hash_files, REPLACEMENT
        from replacement import ownership_engine
        sym = lib.by_type.get(target_type)
        legend = Path(lib.legend_path)
        templates = ownership_engine.store_for(lib).approved_for(target_type)
        key = (hashlib.sha256(legend.read_bytes()).hexdigest(), target_type,
               None if sym is None else repr((tuple(np.asarray(sym.frame.center, float).tolist()),
                                              tuple(np.asarray(sym.frame.u, float).tolist()),
                                              float(sym.frame.width), sym.legend_region, sym.supported)),
               tuple(lib.config['legend']['exclude_layers']),
               hashlib.sha256(json.dumps(policy, sort_keys=True, default=str).encode()).hexdigest(),
               hashlib.sha256(json.dumps(templates, sort_keys=True, default=str).encode()).hexdigest(),
               _hash_files(REPLACEMENT))
        hit = self._legend.get(key)
        if hit is None:
            value = compute(lib, target_type, policy)
            _seal(value[0])
            self._legend[key] = (value, _snapshot(value[0]))
            while len(self._legend) > self.max_legend:
                self._legend.popitem(last=False)
            self.stats['legend_miss'] += 1
        else:
            value, digest = hit
            if _snapshot(value[0]) != digest:
                del self._legend[key]
                raise GeometryCacheError('cached legend geometry was modified; refusing to use it')
            self._legend.move_to_end(key)
            self.stats['legend_hit'] += 1
        src, meas, prov = value
        return list(src), copy.deepcopy(meas), copy.deepcopy(prov)


def for_lib(lib):
    """The session cache attached to a (session-private) library copy, or None (then nothing is cached)."""
    return getattr(lib, 'geometry_cache', None)
