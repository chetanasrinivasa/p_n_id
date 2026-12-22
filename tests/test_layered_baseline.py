"""Layer-aware work, step 1: the existing engine's result on the project drawing is frozen.

Only a digest and counts are stored here, not customer data. If this test fails, an existing recognition result (id,
order, type, status, position or OCR number) has changed; that is never an acceptable side effect of the layer passes.
"""
import hashlib
import json
import shutil
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from recognition import pipeline  # noqa: E402

DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
LEGEND = ROOT / 'inputs' / '214THP1-DOINA-PSO-0100-001-02-ISO.pdf'
needs_inputs = unittest.skipUnless(DRAWING.exists() and LEGEND.exists() and shutil.which('tesseract'),
                                   'project drawing, legend and tesseract required')
DIGEST = '4087deebaa3bcb102cb39b9ca9c037be931526e84b50a69aac6c94a80672eeaf'
COUNTS = {'actuated_valve_body/rejected_lookalike': 7,
 'ball/classified': 23,
 'butterfly/classified': 12,
 'check/rejected_lookalike': 6,
 'gate/ambiguous': 1,
 'gate/classified': 1,
 'unknown/unknown': 65}


def signature(candidates):
    rows = [[c['id'], c['type'], c['recognition_status'], c['orientation'], c['valve_number'],
             [round(v, 1) for v in c['center']], c['scale'], c['features']] for c in candidates]
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


@needs_inputs
class FrozenEngineResultTest(unittest.TestCase):
    def test_engine_output_is_unchanged(self):
        got = pipeline.detect(str(DRAWING))['candidates']
        counts = Counter(f"{c['type']}/{c['recognition_status']}" for c in got)
        self.assertEqual(dict(counts), COUNTS)
        self.assertEqual(signature(got), DIGEST)

    def test_shared_layer_exclusions_are_unchanged(self):
        # read by ownership and replacement as well as recognition: must not follow the layer profiles
        cfg = json.loads((ROOT / 'recognition' / 'symbol_library.json').read_text())
        self.assertEqual(cfg['drawing']['exclude_layers'], ['ITTEXT', 'Text', '99FORMATO', 'IHHATCH'])


if __name__ == '__main__':
    unittest.main()
