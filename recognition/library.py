"""Legend-driven symbol library.

Each symbol's reference geometry is extracted from the actual project legend
PDF at a manually configured region (symbol_library.json), normalised into the
canonical frame with the same candidate generator used on drawings, and
rasterised once as the reference template.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import fitz
import numpy as np

from . import candidates, classify
from .primitives import extract, subset

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = Path(__file__).with_name('symbol_library.json')


class LibraryError(ValueError):
    pass


@dataclass
class Symbol:
    type: str
    label: str
    priority: int
    supported: bool
    legend_label: str
    legend_region: list
    ports: list
    orientations: str
    mirror: bool
    features: list
    signature: dict = field(default_factory=dict)
    frame: candidates.Frame = None
    segments: np.ndarray = None
    fills: list = field(default_factory=list)
    mask: np.ndarray = None
    _variants: dict = None

    def variants(self):
        if self._variants is None:
            self._variants = {k: (m, classify.dilate(m)) for k, m in classify.variants(self.mask, self.mirror).items()}
        return self._variants

    def summary(self):
        f = self.frame
        return {'type': self.type, 'label': self.label, 'priority': self.priority, 'supported': self.supported,
                'legend_label': self.legend_label, 'legend_region': self.legend_region,
                'normalized': {'port_spacing': round(f.width, 2), 'end_length': round(f.height, 2),
                               'ratio': round(f.ratio, 3)},
                'ports_canonical': self.ports, 'orientations': self.orientations, 'mirror_permitted': self.mirror,
                'features': self.features, 'signature': self.signature, 'reference_segments': int(len(self.segments)),
                'reference_fills': len(self.fills)}


@dataclass
class Library:
    config: dict
    legend_path: Path
    symbols: list

    @property
    def by_type(self):
        return {s.type: s for s in self.symbols}

    @property
    def supported_types(self):
        return [s.type for s in self.symbols if s.supported]

    def reference_png(self, sym, scale=6):
        """Rendered legend crop for display."""
        with fitz.open(self.legend_path) as doc:
            page = doc[self.config['legend']['page'] - 1]
            return page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=fitz.Rect(sym.legend_region),
                                   alpha=False).tobytes('png')

    def reference_mask_png(self, sym):
        from PIL import Image
        import io
        im = Image.fromarray(np.where(sym.mask, 0, 255).astype(np.uint8))
        buf = io.BytesIO()
        im.resize((im.width * 2, im.height * 2), Image.NEAREST).save(buf, 'PNG')
        return buf.getvalue()


def _build_symbol(spec, legend_prims, gen_cfg):
    region = spec['legend_region']
    local = subset(legend_prims, region)
    frames = candidates.generate(local, **{k: v for k, v in gen_cfg.items() if k != 'note'})
    cx, cy = (region[0] + region[2]) / 2, (region[1] + region[3]) / 2
    frames = [f for f in frames if region[0] <= f.center[0] <= region[2] and region[1] <= f.center[1] <= region[3]]
    if not frames:
        raise LibraryError(f"No port-end pair found in legend region for '{spec['type']}'; check legend_region")
    frame = min(frames, key=lambda f: np.hypot(f.center[0] - cx, f.center[1] - cy))
    segs, fills = classify.canonical_primitives(local, frame)
    sym = Symbol(**{k: spec[k] for k in ('type', 'label', 'priority', 'supported', 'legend_label', 'legend_region',
                                         'ports', 'orientations', 'mirror', 'features')},
                 signature=spec.get('signature', {}))
    sym.frame, sym.segments, sym.fills = frame, segs, fills
    sym.mask = classify.rasterize(segs, fills)
    return sym


@lru_cache(maxsize=4)
def _load(config_path, mtime, legend_override):
    cfg = json.loads(Path(config_path).read_text())
    legend_path = Path(legend_override) if legend_override else ROOT / cfg['legend']['file']
    if not legend_path.exists():
        raise LibraryError(f'Legend PDF not found: {legend_path}')
    with fitz.open(legend_path) as doc:
        prims = extract(doc[cfg['legend']['page'] - 1], set(cfg['legend']['exclude_layers']))
    syms = [_build_symbol(s, prims, cfg['candidate_generator']) for s in cfg['symbols']]
    return Library(cfg, legend_path, syms)


def load(config_path=DEFAULT_CONFIG, legend_path=None) -> Library:
    p = Path(config_path)
    return _load(str(p), p.stat().st_mtime, str(legend_path) if legend_path else None)
