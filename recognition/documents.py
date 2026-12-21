"""Document capability detection and adapters.

Every recognizer reads documents through an adapter that exposes the same
primitive representation. Only vector adapters exist in P2A; raster input is
detected and refused with a diagnostic instead of returning an empty result.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import fitz

from .primitives import Primitives, extract

LAYERED, FLATTENED, RASTER, EMPTY, DEMO_OUTPUT = 'layered_vector', 'flattened_vector', 'raster', 'empty', 'demo_output'


class UnsupportedDocument(ValueError):
    """The document cannot be recognised by any available adapter. Carries a diagnostic."""

    def __init__(self, capability, message):
        super().__init__(message)
        self.capability = capability


@dataclass
class Capability:
    kind: str
    pages: int
    layers: list = field(default_factory=list)
    vector_paths: int = 0
    images: int = 0
    text_chars: int = 0
    notes: list = field(default_factory=list)

    @property
    def supported(self):
        return self.kind in (LAYERED, FLATTENED)

    def as_dict(self):
        return {**self.__dict__, 'supported': self.supported}


def detect_capability(path) -> Capability:
    with fitz.open(path) as doc:
        pages = len(doc)
        title = doc.metadata.get('title') or ''
        keywords = doc.metadata.get('keywords') or ''
        layers = sorted({o['name'] for o in doc.get_ocgs().values()})
        paths = images = chars = 0
        image_area = 0.0
        for page in doc:
            paths += len(page.get_cdrawings())
            for info in page.get_image_info():
                images += 1
                r = fitz.Rect(info['bbox']) & page.rect
                image_area += r.width * r.height / max(page.rect.width * page.rect.height, 1)
            chars += len(page.get_text().strip())
    cap = Capability(kind=FLATTENED, pages=pages, layers=layers, vector_paths=paths, images=images, text_chars=chars)
    if 'DEMO ONLY' in title and 'vector-replacement' in keywords:
        cap.notes.append('DEMO ONLY copy produced by vector replacement (P2D): the replaced symbol exists only as '
                         'its new vectors, so vector recognition of this copy is meaningful.')
    if 'DEMO ONLY' in title and 'vector-replacement' not in keywords:
        cap.kind = DEMO_OUTPUT
        cap.notes.append('Generated DEMO ONLY correction: original vectors remain beneath graphical overlays, '
                         'so vector recognition would report the replaced symbol. Use rendered verification instead.')
    if cap.kind == DEMO_OUTPUT:
        pass
    elif paths == 0 and images:
        cap.kind = RASTER
        cap.notes.append('Scanned or raster-only drawing: no vector geometry. Raster adapter is not implemented in P2A.')
    elif paths == 0:
        cap.kind = EMPTY
        cap.notes.append('No vector geometry or images found.')
    elif layers:
        cap.kind = LAYERED
    else:
        cap.notes.append('Vector drawing without layers: text strokes and title block cannot be excluded by layer; '
                         'expect more clutter candidates.')
    if image_area > .5 and paths:
        cap.notes.append('Large embedded image(s) present: content inside images is not recognised.')
    if pages > 1:
        cap.notes.append(f'{pages} pages: each page is processed independently.')
    return cap


class VectorAdapter:
    """Layered or flattened vector PDF -> per-page primitives."""

    def __init__(self, capability: Capability, exclude_layers=()):
        self.capability = capability
        self.exclude_layers = set(exclude_layers) if capability.kind == LAYERED else set()

    def pages(self, path):
        with fitz.open(path) as doc:
            for n, page in enumerate(doc):
                yield n, page.rect, extract(page, self.exclude_layers)


def adapter_for(path, exclude_layers=()):
    cap = detect_capability(path)
    if cap.supported:
        return VectorAdapter(cap, exclude_layers)
    raise UnsupportedDocument(cap, f"Unsupported document type '{cap.kind}': " + ' '.join(cap.notes))


__all__ = ['Capability', 'UnsupportedDocument', 'VectorAdapter', 'adapter_for', 'detect_capability', 'Primitives']
