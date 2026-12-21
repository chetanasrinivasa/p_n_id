"""Typed JSON encoding of engine outputs for baseline comparison (P4 Phase 2.0, IV-01).

Lossless except for two deliberate, supported equivalences (B2-04): set and frozenset share the "$set" tag, and
bytes and bytearray share the "$bytes" tag and are represented by length and SHA-256.  A change between these
paired types is therefore not reported; no engine output compared here depends on that distinction.

Plain `json.dumps(..., default=str)` hides type changes and turns unknown objects into strings. This encoder:

* keeps JSON-native values as they are: None, bool, int, str, list, dict with str keys;
* writes finite floats with Python's shortest round-trip representation (1.0 stays a float, never 1);
* tags every value whose type JSON cannot carry, so that a type change is a visible difference:

  ===================  =======================================================
  value                encoding
  ===================  =======================================================
  non-finite float     {"$float": "nan" | "inf" | "-inf"}
  tuple                {"$tuple": [...]}
  set / frozenset      {"$set": [...]}  (elements sorted by their encoding)
  dict, non-str keys   {"$map": [[key, value], ...]}  (sorted by key encoding)
  dict, a "$" key      {"$dict": [[key, value], ...]}  (escapes tag collisions)
  numpy scalar         {"$np": dtype, "v": value}
  numpy array          {"$ndarray": dtype, "shape": [...], "v": nested list}
  dataclass            {"$dataclass": qualified name, "fields": {...}}
  pathlib.Path         {"$path": str}
  bytes / bytearray    {"$bytes": length, "sha256": hex}  (content by hash)
  ===================  =======================================================

* raises TypeError for anything else. There is no string fallback.

Nothing is rounded and nothing is dropped beyond those equivalences. Path normalisation (the source-tree root) is a
separate, explicit step in baseline_dump.py, and it is listed there.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
from pathlib import PurePath

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None


def _key(v):
    return json.dumps(v, sort_keys=True, allow_nan=False)


def encode(x):
    if x is None or isinstance(x, (bool, str)):
        return x
    if np is not None and isinstance(x, np.generic):
        v = x.item()
        return {'$np': str(x.dtype), 'v': encode(v)}
    if isinstance(x, int):
        return int(x) if type(x) is not int else x
    if isinstance(x, float):
        if math.isfinite(x):
            return float(x)
        return {'$float': 'nan' if math.isnan(x) else ('inf' if x > 0 else '-inf')}
    if np is not None and isinstance(x, np.ndarray):
        return {'$ndarray': str(x.dtype), 'shape': list(x.shape), 'v': encode(x.tolist())}
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return {'$dataclass': f'{type(x).__module__}.{type(x).__qualname__}',
                'fields': {f.name: encode(getattr(x, f.name)) for f in dataclasses.fields(x)}}
    if isinstance(x, dict):
        if all(isinstance(k, str) for k in x):
            if any(k.startswith('$') for k in x):
                return {'$dict': [[k, encode(v)] for k, v in x.items()]}
            return {k: encode(v) for k, v in x.items()}
        items = [[encode(k), encode(v)] for k, v in x.items()]
        return {'$map': sorted(items, key=lambda kv: _key(kv[0]))}
    if isinstance(x, tuple):
        return {'$tuple': [encode(v) for v in x]}
    if isinstance(x, list):
        return [encode(v) for v in x]
    if isinstance(x, (set, frozenset)):
        return {'$set': sorted((encode(v) for v in x), key=_key)}
    if isinstance(x, PurePath):
        return {'$path': str(x)}
    if isinstance(x, (bytes, bytearray)):
        return {'$bytes': len(x), 'sha256': hashlib.sha256(bytes(x)).hexdigest()}
    raise TypeError(f'typed_json: no lossless encoding for {type(x).__module__}.{type(x).__qualname__}')


def dumps(x, **kw):
    return json.dumps(encode(x), allow_nan=False, **kw)
