"""Layer-aware work, steps 2 and 3: layer profiles, embedded text, one-to-one valve numbers."""
import json
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from recognition.layered import profiles, text  # noqa: E402

DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
needs_drawing = unittest.skipUnless(DRAWING.exists(), 'project drawing required')


class ProfileTest(unittest.TestCase):
    def test_unassigned_layers_are_reported(self):
        cov = profiles.load().coverage({'I15P FITTINGS': 5, 'SOMETHING NEW': 7})
        self.assertEqual([x['layer'] for x in cov['unassigned']], ['SOMETHING NEW'])
        self.assertTrue(cov['passes']['valve_body']['applicable'])

    def test_pass_without_its_layers_is_not_applicable(self):
        cov = profiles.load().coverage({'0': 9})
        self.assertFalse(any(p['applicable'] for p in cov['passes'].values()))

    def test_layer_with_two_roles_is_refused(self):
        with self.assertRaises(profiles.ProfileError):
            profiles.Profile('t', {'a': ['X'], 'b': ['X']}, {}, {})

    def test_profiles_are_separate_from_the_safety_configuration(self):
        """Ownership and replacement never read the layer profiles, and the layered package is not used by them."""
        for folder in ('replacement', 'association', 'validation', 'demo_correction'):
            for f in (ROOT / folder).glob('*.py'):
                src = f.read_text()
                self.assertNotIn('layer_profiles', src, f.name)
                self.assertNotIn('recognition.layered', src, f.name)
        for f in (ROOT / 'recognition' / 'layered').glob('*.py'):
            self.assertNotIn("['exclude_layers']", f.read_text(), f.name)


def lab(number, box, direction='E'):
    return {'number': number, 'code': 'AF5311', 'direction': direction, 'box': box, 'text': [number], 'parts': []}


class AssociationTest(unittest.TestCase):
    """Labels 14 pt under their symbols; the offset is learned, the assignment is one to one."""
    ROW = [('v1', (100, 100)), ('v2', (140, 100)), ('v3', (180, 100)), ('bare', (220, 100))]

    def test_each_label_goes_to_its_own_symbol_and_the_rest_stay_empty(self):
        labs = [lab(f'400{i}', (x - 10, 109, x + 10, 119)) for i, x in enumerate((100, 140, 180))]
        got, nominal = text.associate(labs, self.ROW)
        self.assertEqual({k: v['label']['number'] for k, v in got.items()}, {'v1': '4000', 'v2': '4001', 'v3': '4002'})
        self.assertNotIn('bare', got)
        self.assertEqual(nominal, [0.0, 14.0])

    def test_vertical_labels_use_their_reading_direction(self):
        labs = [lab('4000', (109, 90, 119, 110), 'N'), lab('4001', (109, 190, 119, 210), 'N')]
        got, _ = text.associate(labs, [('a', (100, 100)), ('b', (100, 200))])
        self.assertEqual({k: v['label']['number'] for k, v in got.items()}, {'a': '4000', 'b': '4001'})

    def test_competing_symbols_are_reported_as_rivals(self):
        labs = [lab('4000', (90, 109, 110, 119)), lab('4001', (290, 109, 310, 119))]
        got, _ = text.associate(labs, [('a', (99, 100)), ('a2', (102, 100)), ('b', (300, 100))])
        self.assertTrue(got.get('a', got.get('a2'))['rivals'])
        self.assertEqual(got['b']['rivals'], [])

    def test_no_labels(self):
        self.assertEqual(text.associate([], self.ROW), ({}, None))


@needs_drawing
class RealTextTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from recognition.layered.sheet import Sheet
        cls.sheet = Sheet(DRAWING)
        cls.items = text.read(DRAWING, cls.sheet)
        cls.labels = [l for l in text.labels(cls.items) if l['number']]

    def test_all_project_layers_have_a_role(self):
        self.assertEqual(self.sheet.coverage['unassigned'], [])

    def test_strings_and_directions(self):
        self.assertEqual(len(self.items), 537)
        self.assertLessEqual(sum(i['direction'] is None for i in self.items), 2)
        self.assertEqual({l['direction'] for l in self.labels}, {'E', 'N'})

    @unittest.skipUnless(shutil.which('tesseract'), 'tesseract required')
    def test_drawn_number_is_read_independently(self):
        """The number as drawn agrees with the embedded string for every label with its own number line."""
        own = [l for l in self.labels if len(l['parts']) == 2]
        got = text.ocr_check(DRAWING, own)
        self.assertGreaterEqual(len(own), 38)
        self.assertEqual([(l['number'], g['raw']) for l, g in zip(own, got) if g['read'] != l['number']], [])


if __name__ == '__main__':
    unittest.main()
