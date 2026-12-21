"""Common recognizer interface and exchange format (P2F).

Any recognizer (this vector recognizer, a raster/YOLO recognizer from another team, a future hybrid) is compared
on the same benchmark through one format:

Prediction file  (format "tenova-valve-predictions/1")
    {"format": "tenova-valve-predictions/1",
     "recognizer": {"name": "...", "version": "...", "kind": "vector|raster|hybrid"},
     "document_sha256": "<sha256 of the PDF the predictions are for>",
     "detections": [
        {"page": 0,                         # 0-based page index
         "center": [x, y],                  # PDF points, PyMuPDF page space (origin top-left, y down)
         "bbox": [x0, y0, x1, y1],          # PDF points, axis-aligned
         "type": "ball" | "butterfly" | "globe" | "gate" | ... | null,
         "status": "classified" | "ambiguous" | "rejected" | "unknown",
         "score": 0.0-1.0 | null,           # recognizer confidence, informative only
         "angle_deg": float | null}         # pipe-axis angle folded into [0, 180), optional
     ]}

Raster recognizers working on rendered pages convert pixels to points with  pt = px * 72 / dpi  (the benchmark
can write the page renderings it scores against, see evaluation/benchmark.py --render-dpi).

Status semantics (used by the metrics):
    classified  the recognizer commits to `type`;
    ambiguous   a symbol is present but the type is not decided (never counted as correct or wrong);
    rejected    a symbol is present and is judged not to be an in-scope manual valve (lookalike);
    unknown     a candidate was found but not recognised.
Detection (a symbol is found at the location) and classification (its type) are scored separately.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Protocol

FORMAT = 'tenova-valve-predictions/1'
STATUSES = ('classified', 'ambiguous', 'rejected', 'unknown')


class Recognizer(Protocol):
    name: str
    kind: str

    def recognize(self, pdf_path) -> dict:
        """Return a prediction document in FORMAT for the PDF."""


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _status(s):
    return 'rejected' if s == 'rejected_lookalike' else s


class VectorRecognizer:
    """Adapter for the P2A legend-driven vector recognizer (recognition.pipeline)."""
    kind = 'vector'

    def __init__(self, lib=None):
        from . import library
        self.lib = lib or library.load()
        self.name = 'tenova-vector-signature'
        self.version = self.lib.config['version']

    def recognize(self, pdf_path):
        from . import pipeline
        res = pipeline.detect(str(pdf_path), self.lib, ocr=False)
        return {'format': FORMAT, 'recognizer': {'name': self.name, 'version': self.version, 'kind': self.kind},
                'document_sha256': sha256(pdf_path), 'timings': res['timings'],
                'detections': [{'page': c['page'], 'center': c['center'], 'bbox': list(c['bbox']),
                                'type': c['type'] if c['recognition_status'] != 'unknown' else None,
                                'status': _status(c['recognition_status']), 'score': c['match_score'],
                                'angle_deg': c['angle_deg']} for c in res['candidates']]}


class PredictionFile:
    """Predictions produced elsewhere (e.g. by the YOLO team) in FORMAT, checked against the document."""
    kind = 'external'

    def __init__(self, path):
        self.path = Path(path)
        self.doc = json.loads(self.path.read_text())
        validate(self.doc)
        self.name = self.doc['recognizer']['name']

    def recognize(self, pdf_path):
        if self.doc['document_sha256'] != sha256(pdf_path):
            raise ValueError('Predictions are for a different document (SHA-256 mismatch)')
        return self.doc


def validate(doc):
    """Raise ValueError if a prediction document does not follow FORMAT."""
    if doc.get('format') != FORMAT:
        raise ValueError(f'format must be {FORMAT}')
    for k in ('recognizer', 'document_sha256', 'detections'):
        if k not in doc:
            raise ValueError(f'missing {k}')
    for i, d in enumerate(doc['detections']):
        if d.get('status') not in STATUSES:
            raise ValueError(f'detection {i}: status must be one of {STATUSES}')
        if not (isinstance(d.get('page'), int) and len(d.get('center', [])) == 2 and len(d.get('bbox', [])) == 4):
            raise ValueError(f'detection {i}: page, center and bbox are required')
        if d['status'] == 'classified' and not d.get('type'):
            raise ValueError(f'detection {i}: a classified detection needs a type')
    return True
