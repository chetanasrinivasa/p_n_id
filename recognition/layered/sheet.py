"""Geometry of one page grouped by layer role. Layers come from the content-stream interpreter (read only)."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import fitz
import numpy as np

from replacement import contentstream as cs
from recognition.primitives import Primitives

from . import profiles


@dataclass
class Path:
    index: int
    layer: str
    role: str
    polys: list          # point arrays, curves flattened
    filled: bool
    box: np.ndarray      # x0, y0, x1, y1


class Sheet:
    def __init__(self, pdf, page_no=0, profile=None):
        self.profile = profile or profiles.load()
        self.page_no = page_no
        with fitz.open(pdf) as doc:
            page = doc[page_no]
            names = cs.oc_layers(doc, page)
            self.rect = tuple(page.rect)
            self.paths = []
            for o in cs.page_paths(doc, page):
                b = o.bbox()
                if o.clip or o.paint == 'n' or b is None:
                    continue
                layer = names.get(o.oc) or ''
                self.paths.append(Path(len(self.paths), layer, self.profile.role(layer),
                                       [np.asarray(s, float) for s in o.subpaths if len(s)], bool(o.filled),
                                       np.asarray(b, float)))
        self.coverage = self.profile.coverage(Counter(p.layer or '(no layer)' for p in self.paths))
        self._cache = {}

    @classmethod
    def from_shapes(cls, shapes, profile=None):
        """A sheet made of given shapes [(role, points, filled)], for tests and synthetic drawings."""
        self = cls.__new__(cls)
        self.profile, self.page_no, self.rect, self._cache, self.paths = profile or profiles.load(), 0, None, {}, []
        for role, pts, filled in shapes:
            q = np.asarray(pts, float)
            self.paths.append(Path(len(self.paths), role, role, [q], filled, np.array([*q.min(0), *q.max(0)])))
        self.coverage = {'passes': {k: {'applicable': True} for k in self.profile.passes}, 'layers': [], 'unassigned': []}
        return self

    def by_role(self, roles):
        roles = tuple(roles)
        return [p for p in self.paths if p.role in roles]

    def segments(self, roles, filled=False):
        """(N, 4) straight pieces of the stroked paths of these roles (filled=True: outlines of fills as well)."""
        key = ('seg', tuple(roles), filled)
        if key not in self._cache:
            out = [np.hstack([s[:-1], s[1:]]) for p in self.by_role(roles) if filled or not p.filled
                   for s in p.polys if len(s) > 1]
            S = np.vstack(out) if out else np.zeros((0, 4))
            self._cache[key] = S[np.hypot(S[:, 2] - S[:, 0], S[:, 3] - S[:, 1]) > .02]
        return self._cache[key]

    def primitives(self, roles):
        """The engine's own primitive type, restricted to these roles, so its generator and classifier can be reused."""
        segs, lays, fills, flays = [], [], [], []
        for p in self.by_role(roles):
            if p.filled:
                fills.append(np.vstack(p.polys))
                flays.append(p.layer)
            else:
                for s in p.polys:
                    for a, b in zip(s[:-1], s[1:]):
                        segs.append((*a, *b))
                        lays.append(p.layer)
        return Primitives(np.array(segs, float).reshape(-1, 4), np.array(lays, dtype=object), fills, flays)


def near_segment(S, p):
    """Distance from point p to every segment of S (N, 4)."""
    if not len(S):
        return np.zeros(0)
    a, ab = S[:, :2], S[:, 2:] - S[:, :2]
    t = np.clip(((p - a) * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-12), 0, 1)
    return np.hypot(*(a + t[:, None] * ab - p).T)


def touches(S, p, tol=1.0):
    return bool(len(S)) and bool((near_segment(S, np.asarray(p, float)) <= tol).any())
