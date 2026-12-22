"""Legend families (legend_catalogue.json) and their reference glyphs, read from the project legend itself."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import shapes as sh
from .sheet import Sheet

DEFAULT = Path(__file__).with_name('legend_catalogue.json')
ROOT = Path(__file__).resolve().parents[2]
NO_PASS = ('too_simple', 'not_a_component')


@lru_cache(maxsize=2)
def _load(path, mtime):
    d = json.loads(Path(path).read_text())
    names = [f['family'] for f in d['families']]
    if len(set(names)) != len(names):
        raise ValueError('duplicate family in the legend catalogue')
    return d


def load(path=DEFAULT):
    return _load(str(path), Path(path).stat().st_mtime)


class Legend:
    """Reference strokes of the catalogue families, taken from the legend sheet."""

    def __init__(self, catalogue=None, pdf=None):
        self.catalogue = catalogue or load()
        self.sheet = Sheet(pdf or ROOT / self.catalogue['legend'])
        self.paths = [p for p in self.sheet.paths if p.role not in ('text', 'frame', 'process', 'annotation', 'hatch')]
        self._glyph = {}

    def families(self, **want):
        return [f for f in self.catalogue['families'] if all(f.get(k) == v for k, v in want.items())]

    def strokes(self, region, inner=0.):
        """Segments of the paths that lie completely inside the region (shrunk by inner)."""
        x0, y0, x1, y1 = np.asarray(region, float) + np.array([-.6, -.6, .6, .6]) + inner * np.array([1, 1, -1, -1])
        if inner:                                       # letters may share one path with their box: cut by stroke
            S = np.vstack([np.hstack([s[:-1], s[1:]]) for p in self.paths for s in p.polys if len(s) > 1])
            return S[((S[:, [0, 2]] >= x0) & (S[:, [0, 2]] <= x1) & (S[:, [1, 3]] >= y0) & (S[:, [1, 3]] <= y1)).all(1)]
        out = [np.hstack([s[:-1], s[1:]]) for p in self.paths
               if p.box[0] >= x0 and p.box[1] >= y0 and p.box[2] <= x1 and p.box[3] <= y1
               for s in p.polys if len(s) > 1]
        return np.vstack(out) if out else np.zeros((0, 4))

    def glyph(self, family, height=1.0):
        """Legend glyph as a pattern; height < 1 is the same symbol drawn lower (compact block)."""
        if (family, height) not in self._glyph:
            f = next(x for x in self.catalogue['families'] if x['family'] == family)
            S = self.strokes(f['legend_region'])
            if len(S) < 4:
                raise ValueError(f'{family}: fewer than four strokes in its legend region')
            self._glyph[family, height] = sh.Glyph(S * np.array([1, height, 1, height]))
        return self._glyph[family, height]

    def letters(self):
        """{letter: [strokes, ...]} from the lettered legend symbols (the legend itself uses two forms of M)."""
        out = {}
        for fam, name, inner in (('solenoid', 'S', 2.2), ('magnetic_flow_meter', 'M', 2.2), ('electric_motor', 'M', 2.2),
                                 ('coriolis_flow_meter', 'C', 2.2)):
            f = next(x for x in self.catalogue['families'] if x['family'] == fam)
            x0, y0, x1, y1 = f['legend_region']
            side = max(0, ((x1 - x0) - (y1 - y0)) / 2)      # a long symbol: only its middle holds the letter
            out.setdefault(name, []).append(self.strokes((x0 + side, y0, x1 - side, y1), inner=inner))
        return out


@lru_cache(maxsize=1)
def legend():
    return Legend()
