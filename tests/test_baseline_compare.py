"""P4 Phase 2.0 (IV-01): the baseline comparator and typed serialization must not hide engineering changes.

Includes the three counterexamples of the independent Phase 1 verification (CODEX_P4_PHASE1_VERIFICATION.md,
IV-01): a missing key vs an explicit null, True vs 1, and 1 vs 1.0 all compared as equal. Pure functions only; no
documents are read or written.
"""
import json
import math
import sys
import unittest
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluation import baseline_compare as bc, typed_json as tj  # noqa: E402


def kinds(a, b, **kw):
    return [(d['path'], d['kind']) for d in bc.compare(a, b, **kw)['differences']]


def roundtrip(x):
    return json.loads(tj.dumps(x))


class CodexCounterexamplesTest(unittest.TestCase):
    def test_missing_key_versus_explicit_null(self):
        self.assertEqual(kinds({}, {'x': None}), [('x', 'missing_key')])
        self.assertEqual(kinds({'x': None}, {}), [('x', 'missing_key')])

    def test_bool_versus_int(self):
        self.assertEqual(kinds({'x': True}, {'x': 1}), [('x', 'type')])
        self.assertEqual(kinds({'x': 0}, {'x': False}), [('x', 'type')])

    def test_int_versus_float(self):
        self.assertEqual(kinds({'x': 1}, {'x': 1.0}), [('x', 'type')])

    def test_counterexamples_survive_serialization(self):
        for a, b in (({}, {'x': None}), ({'x': True}, {'x': 1}), ({'x': 1}, {'x': 1.0})):
            self.assertEqual(len(bc.compare(roundtrip(a), roundtrip(b))['differences']), 1, (a, b))


class ComparatorTest(unittest.TestCase):
    def test_identical_is_zero(self):
        x = {'a': [1, 2.5, None, True, 'q', {'b': [[0.1, 0.2]]}]}
        self.assertEqual(bc.compare(x, json.loads(json.dumps(x)))['count'], 0)

    def test_changed_nested_value(self):
        self.assertEqual(kinds({'a': {'b': {'c': 'x'}}}, {'a': {'b': {'c': 'y'}}}), [('a.b.c', 'value')])

    def test_list_length_and_common_prefix(self):
        d = kinds({'a': [1, 2, 3]}, {'a': [1, 5]})
        self.assertIn(('a', 'length'), d)
        self.assertIn(('a[1]', 'value'), d)

    def test_list_order_is_significant(self):
        self.assertEqual(kinds([1, 2], [2, 1]), [('[0]', 'value'), ('[1]', 'value')])

    def test_tiny_geometry_change_is_detected_and_categorised(self):
        a = {'candidates': [{'bbox': [10.0, 20.0, 30.0, 40.0]}]}
        b = {'candidates': [{'bbox': [10.0, 20.0, 30.0, 40.000000001]}]}
        rep = bc.compare(a, b)
        self.assertEqual(rep['count'], 1)
        self.assertEqual(rep['differences'][0]['category'], 'geometry')

    def test_port_and_centre_changes_are_geometry(self):
        for key in ('center', 'ports', 'angle_deg'):
            rep = bc.compare({'c': {key: [1.0]}}, {'c': {key: [2.0]}})
            self.assertEqual(rep['differences'][0]['category'], 'geometry', key)

    def test_evidence_and_provenance_changes_are_evidence(self):
        for key in ('ocr', 'layer', 'provenance', 'source_row', 'result_basis', 'trace'):
            rep = bc.compare({'f': {key: 'a'}}, {'f': {key: 'b'}})
            self.assertEqual(rep['differences'][0]['category'], 'evidence', key)

    def test_engineering_status_change_is_a_result_difference(self):
        a = {'validation': {'findings': [{'status': 'REVIEW_REQUIRED'}]}}
        b = {'validation': {'findings': [{'status': 'COMPLIANT'}]}}
        self.assertEqual(kinds(a, b), [('validation.findings[0].status', 'value')])

    def test_dict_versus_list_and_null_versus_value(self):
        self.assertEqual(kinds({'a': {}}, {'a': []}), [('a', 'type')])
        self.assertEqual(kinds({'a': None}, {'a': 0}), [('a', 'type')])
        self.assertEqual(kinds({'a': None}, {'a': 'None'}), [('a', 'type')])

    def test_float_compared_exactly(self):
        self.assertEqual(kinds({'a': 0.1 + 0.2}, {'a': 0.3}), [('a', 'value')])

    def test_only_listed_fields_are_excluded_and_exclusions_are_reported(self):
        # B2-04: exclusions are exact schema locations with a runtime value shape
        a = {'recognition': {'timings': {'total_s': 1.0}}, 'meta': {'source_root': '/a', 'runtime_s': 1.5}}
        b = {'recognition': {'timings': {'total_s': 9.0}}, 'meta': {'source_root': '/b', 'runtime_s': 2.5}}
        rep = bc.compare(a, b)
        self.assertEqual(rep['count'], 0)
        self.assertEqual(sum(e['count'] for e in rep['excluded'].values()), 3)
        # a field merely *named like* an excluded one elsewhere is not excluded
        self.assertEqual(kinds({'timing_note': 'a'}, {'timing_note': 'b'}), [('timing_note', 'value')])
        self.assertEqual(kinds({'meta': {'source_rootx': 'a'}}, {'meta': {'source_rootx': 'b'}}),
                         [('meta.source_rootx', 'value')])

    def test_time_and_timings_outside_the_schema_locations_are_compared(self):
        """B2-04 counterexamples (CODEX_P4_PHASE2B_VERIFICATION.md): configuration and evidence fields named time
        or timings, and timings at locations the dump schema does not list, are compared."""
        self.assertEqual(kinds({'assets': {'config': {'time': 1}}}, {'assets': {'config': {'time': 2}}}),
                         [('assets.config.time', 'value')])
        self.assertEqual(kinds({'evidence': {'time': '2026-01-01'}}, {'evidence': {'time': '2026-01-02'}}),
                         [('evidence.time', 'value')])
        self.assertEqual(kinds({'timings': {'x_s': 1.0}}, {'timings': {'x_s': 9.0}}), [('timings.x_s', 'value')])
        self.assertEqual(kinds({'result': {'timings': {'y_s': 2}}}, {'result': {'timings': {'y_s': 3}}}),
                         [('result.timings.y_s', 'value')])
        self.assertEqual(kinds({'validation': {'C_with_psm': {'timings': {'t_s': 1}}}},
                               {'validation': {'C_with_psm': {'timings': {'t_s': 2}}}}),
                         [('validation.C_with_psm.timings.t_s', 'value')])

    def test_literal_dotted_key_cannot_impersonate_an_excluded_path(self):
        self.assertEqual(kinds({'a.time': 1}, {'a.time': 2}), [('["a.time"]', 'value')])
        self.assertEqual(kinds({'meta.created': 'x'}, {'meta.created': 'y'}), [('["meta.created"]', 'value')])
        self.assertEqual(kinds({'recognition': {'timings[0]': 1}}, {'recognition': {'timings[0]': 2}}),
                         [('recognition["timings[0]"]', 'value')])

    def test_listed_location_without_runtime_shape_is_compared(self):
        # a schema location is excluded only if both values have the documented runtime shape
        self.assertEqual(kinds({'recognition': {'timings': {'total_s': 1.0}}},
                               {'recognition': {'timings': {'total_s': True}}}),
                         [('recognition.timings.total_s', 'type')])
        self.assertEqual(kinds({'recognition': {'timings': {'total': 1.0}}},
                               {'recognition': {'timings': {'total': 2.0}}}),
                         [('recognition.timings.total', 'value')])
        self.assertEqual(kinds({'meta': {'created': 'config A'}}, {'meta': {'created': 'config B'}}),
                         [('meta.created', 'value')])
        self.assertEqual(kinds({'meta': {'runtime_s': 'fast'}}, {'meta': {'runtime_s': 'slow'}}),
                         [('meta.runtime_s', 'value')])
        rep = bc.compare({'meta': {'created': '2026-12-18T20:14:08+0530'}},
                         {'meta': {'created': '2026-12-19T09:00:00+0530'}})
        self.assertEqual((rep['count'], sum(e['count'] for e in rep['excluded'].values())), (0, 1))

    def test_actual_dump_schema_locations_are_the_only_exclusions(self):
        paths = ['association.timings', 'legend.recognition.timings', 'recognition.timings',
                 'validation.A_with_psm.pipeline.timings', 'validation.A_with_psm.timings',
                 'validation.A_without_psm.pipeline.timings', 'validation.A_without_psm.timings',
                 'validation.B_with_psm.pipeline.timings', 'validation.B_with_psm.timings']
        for p in paths:
            self.assertIsNotNone(bc._excluded(p, bc.EXCLUSIONS, {'total_s': 1.0}, {'total_s': 2.0}), p)
        for p in ['x.recognition.timings', 'recognition.timings.total_s', 'recognition.time', 'time', 'meta.time']:
            self.assertIsNone(bc._excluded(p, bc.EXCLUSIONS, {'total_s': 1.0}, {'total_s': 2.0}), p)

    def test_root_normalisation_refuses_literal_placeholder(self):
        from evaluation import baseline_dump as bd
        self.assertEqual(bd.normalise({'/r/x': ['/r/y', 1]}, '/r'), {'<ROOT>/x': ['<ROOT>/y', 1]})
        with self.assertRaises(ValueError):
            bd.normalise({'k': 'literal <ROOT> text'}, '/r')
        with self.assertRaises(ValueError):
            bd.normalise({'<ROOT>': 1}, '/r')

    def test_every_exclusion_has_a_reason(self):
        for rx, reason, shape in bc.EXCLUSIONS:
            self.assertTrue(rx and reason.strip() and callable(shape))
            self.assertTrue(rx.startswith('^') and rx.endswith('$'), rx)

    def test_cli_exit_status(self):
        import tempfile
        d = Path(tempfile.mkdtemp())
        (d / 'a.json').write_text(json.dumps({'x': 1}))
        (d / 'b.json').write_text(json.dumps({'x': 1.0}))
        (d / 'c.json').write_text(json.dumps({'x': 1}))
        self.assertEqual(bc.main([str(d / 'a.json'), str(d / 'b.json')]), 1)
        self.assertEqual(bc.main([str(d / 'a.json'), str(d / 'c.json')]), 0)


@dataclass
class _DC:
    a: int
    b: tuple


class TypedSerializationTest(unittest.TestCase):
    def test_types_that_json_cannot_carry_are_tagged(self):
        self.assertEqual(tj.encode((1, 2)), {'$tuple': [1, 2]})
        self.assertNotEqual(roundtrip((1, 2)), roundtrip([1, 2]))
        self.assertEqual(tj.encode({2, 1}), {'$set': [1, 2]})
        self.assertEqual(tj.encode({(1, 'a'): 2})['$map'][0][0], {'$tuple': [1, 'a']})
        self.assertEqual(tj.encode(Path('/x')), {'$path': '/x'})
        self.assertEqual(tj.encode(b'ab')['$bytes'], 2)

    def test_numpy_types_are_preserved(self):
        self.assertEqual(tj.encode(np.float32(1.5)), {'$np': 'float32', 'v': 1.5})
        self.assertEqual(tj.encode(np.int64(3)), {'$np': 'int64', 'v': 3})
        self.assertEqual(tj.encode(np.bool_(True)), {'$np': 'bool', 'v': True})
        arr = tj.encode(np.array([[1.0, 2.25]]))
        self.assertEqual((arr['$ndarray'], arr['shape'], arr['v']), ('float64', [1, 2], [[1.0, 2.25]]))
        # a numpy float and a Python float with the same value are different encodings
        self.assertEqual(len(bc.compare(roundtrip(np.float64(2.0)), roundtrip(2.0))['differences']), 1)

    def test_floats_are_not_rounded(self):
        x = 123.45678901234567
        self.assertEqual(roundtrip({'v': x})['v'], x)
        self.assertIsInstance(roundtrip(1.0), float)
        self.assertIsInstance(roundtrip(1), int)

    def test_non_finite_floats_are_tagged_not_rejected_or_stringified(self):
        self.assertEqual(tj.encode(float('nan')), {'$float': 'nan'})
        self.assertEqual(tj.encode(-math.inf), {'$float': '-inf'})

    def test_dataclass_fields_are_kept(self):
        e = tj.encode(_DC(1, (2.0,)))
        self.assertEqual(e['fields'], {'a': 1, 'b': {'$tuple': [2.0]}})
        self.assertTrue(e['$dataclass'].endswith('_DC'))

    def test_dollar_keys_cannot_forge_tags(self):
        self.assertEqual(tj.encode({'$tuple': [1]}), {'$dict': [['$tuple', [1]]]})

    def test_unknown_objects_raise_instead_of_becoming_strings(self):
        with self.assertRaises(TypeError):
            tj.encode(object())
        with self.assertRaises(TypeError):
            tj.encode({'a': [1, object()]})


if __name__ == '__main__':
    unittest.main()
