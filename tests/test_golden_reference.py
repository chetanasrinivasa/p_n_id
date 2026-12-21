"""Integrity and path-topology checks for the read-only reference renderer."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import render_golden_reference as V


class GoldenReferenceTest(unittest.TestCase):
    def test_role_assignment_requires_unique_existing_source_spans(self):
        obj = SimpleNamespace(stream=1, start=10, end=20, clip=False, subpaths=[[(0, 0), (1, 1)]], paint='S')
        entry = {'span': [1, 10, 20], 'paint': 'S'}
        ref = {'paths': {'remove': [entry]}}
        self.assertEqual(V.resolve_roles([obj], ref)[(1, 10, 20)][0], 'remove')
        with self.assertRaisesRegex(ValueError, 'more than one role'):
            V.resolve_roles([obj], {'paths': {'remove': [entry], 'retain': [entry]}})
        with self.assertRaisesRegex(ValueError, 'absent from source'):
            V.resolve_roles([], ref)

    def test_svg_preserves_subpath_breaks_and_closure(self):
        obj = SimpleNamespace(items=[('m', [(0, 0)]), ('l', [(1, 0)]),
                                     ('m', [(9, 0)]), ('l', [(10, 0)])], paint='S')
        data = V.svg_path(obj)
        self.assertEqual(data.count('M '), 2)
        self.assertEqual(data.count('L '), 2)
        self.assertNotIn('Z', data)
        obj.paint = 's'
        self.assertTrue(V.svg_path(obj).endswith('Z'))

    def test_source_hash_mismatch_creates_no_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, ref, out = root / 'drawing.pdf', root / 'reference.json', root / 'out'
            src.write_bytes(b'neutral fixture bytes')
            ref.write_text(json.dumps({'document_sha256': '0' * 64}))
            with self.assertRaisesRegex(ValueError, 'hash differs'):
                V.render(src, ref, out)
            self.assertFalse(out.exists())
            self.assertEqual(src.read_bytes(), b'neutral fixture bytes')

    def test_output_cannot_replace_a_source_with_an_unusual_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, ref = root / 'golden_reference.png', root / 'reference.json'
            src.write_bytes(b'neutral PDF fixture with unusual filename')
            ref.write_text(json.dumps({'document_sha256': V.digest(src)}))
            with self.assertRaisesRegex(ValueError, 'must not overwrite'):
                V.render(src, ref, root)
            self.assertEqual(src.read_bytes(), b'neutral PDF fixture with unusual filename')


if __name__ == '__main__':
    unittest.main()
