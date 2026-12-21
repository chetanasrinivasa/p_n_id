"""P2B tests: line-number parsing, connectivity graph and valve association.

Synthetic fixtures are small hand-built scenes (no PDF); one test runs the real drawing (PSO-3005) and
checks valve 4300 without using its position or its expected line number.
Run: python -m unittest tests.test_association
"""
import json
import unittest
from pathlib import Path

import numpy as np

from association import associate as A
from association.linenumber import parse_line, parse_valve_label, is_line_candidate, size_value
from association.network import Network, Scene

ROOT = Path(__file__).resolve().parents[1]
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
CFG = json.loads((ROOT / 'association' / 'config.json').read_text())


def pipe(x0, y0, x1, y1, layer='I09PRIMARY LINE', conditional=False):
    return {'p0': (x0, y0), 'p1': (x1, y1), 'layer': layer, 'conditional': conditional}


def htext(text, x, y_baseline, width=120, height=12):
    """Horizontal text sitting just above y_baseline (its box bottom 1 pt above the pipe)."""
    return {'text': text, 'rect': (x, y_baseline - 1 - height, x + width, y_baseline - 1), 'vertical': False,
            'source': 'synthetic'}


def valve(vid, x, y, size='24', vertical=False, number=None, spacing=17.0):
    h = spacing / 2
    ports = [(x, y - h), (x, y + h)] if vertical else [(x - h, y), (x + h, y)]
    label = parse_valve_label([f'{size}"AF5316-', number or ''])
    return {'id': vid, 'type': 'butterfly', 'status': 'classified', 'center': (x, y), 'ports': ports,
            'orientation': 'vertical' if vertical else 'horizontal', 'label': label}


def run(scene):
    res = A.analyze_scene(scene, CFG)
    return res, {v['valve_id']: v for v in res['valves']}


class ParserTest(unittest.TestCase):
    def test_full_line_number(self):
        p = parse_line('QCR-24"-AD01JR-FA00.3511-HC')
        self.assertTrue(p.valid_format)
        self.assertEqual((p.fluid, p.size_in, p.piping_class, p.plant_unit, p.sequence, p.suffixes),
                         ('QCR', '24', 'AD01JR', 'FA00', '3511', ['HC']))
        self.assertEqual(p.raw, 'QCR-24"-AD01JR-FA00.3511-HC')

    def test_notation_normalised_but_raw_kept(self):
        p = parse_line("DR-3''-AD01JR-FA00.3542")
        self.assertEqual(p.raw, "DR-3''-AD01JR-FA00.3542")
        self.assertEqual(p.normalized, 'DR-3"-AD01JR-FA00.3542')
        self.assertIn('two single quotes read as inch mark', p.normalization)

    def test_undefined_size_is_not_invented(self):
        p = parse_line('RV-XX-AD01PG-FA00.874')
        self.assertTrue(p.valid_format)
        self.assertIsNone(p.size_in)
        self.assertTrue(any('XX' in i for i in p.issues))

    def test_invalid_and_non_line_text(self):
        self.assertFalse(parse_line('QCR-24"-AD01-FA00').valid_format)
        self.assertFalse(is_line_candidate('24"/XX'))
        self.assertFalse(is_line_candidate('(11)'))
        self.assertTrue(is_line_candidate('PG-48"-AD01PG-FA00.117-PP'))

    def test_unknown_suffix_reported_not_dropped(self):
        p = parse_line('QCR-24"-AD01JR-FA00.3511-ZZ')
        self.assertEqual(p.suffixes, ['ZZ'])
        self.assertTrue(any('suffix' in i for i in p.issues))

    def test_valve_label_and_psm_type_letter(self):
        v = parse_valve_label(['24"AF5316-', '4300'])
        self.assertEqual((v['size_in'], v['valve_code'], v['valve_number'], v['code_type']),
                         ('24', 'AF5316', '4300', 'butterfly'))
        self.assertEqual(parse_valve_label(['1-1/2"AB1881-', '4301'])['code_type'], 'ball')
        self.assertEqual(size_value('1-1/2'), 1.5)

    def test_parser_is_pluggable(self):
        from association import linenumber as ln

        class Fake:
            def parse(self, raw):
                return ln.ParsedLine(raw, raw, True, parser='fake')
        try:
            ln.set_parser(Fake())
            self.assertEqual(ln.parse_line('anything').parser, 'fake')
        finally:
            ln.set_parser(ln.BuiltinParser())


class NetworkTest(unittest.TestCase):
    def test_straight_line_tag_on_same_run(self):
        sc = Scene([pipe(0, 100, 91.5, 100), pipe(108.5, 100, 300, 100)],
                   [htext('QCW-24"-AD01JS-FA00.3695', 150, 100)], valves=[valve('v1', 100, 100)])
        res, v = run(sc)
        self.assertEqual(v['v1']['state'], 'algorithmically_supported')
        self.assertEqual(v['v1']['line_tag']['normalized'], 'QCW-24"-AD01JS-FA00.3695')
        self.assertTrue(v['v1']['evidence']['size']['consistent'])

    def test_branch_does_not_inherit_header_tag(self):
        sc = Scene([pipe(0, 100, 300, 100), pipe(150, 100, 150, 191.5), pipe(150, 208.5, 150, 300)],
                   [htext('QCW-24"-AD01JS-FA00.3695', 20, 100)], valves=[valve('b', 150, 200, vertical=True)])
        res, v = run(sc)
        self.assertEqual(v['b']['state'], 'unresolved')
        self.assertIn('branch point', v['b']['reasons'][0])

    def test_crossing_is_not_a_junction(self):
        sc = Scene([pipe(0, 100, 300, 100), pipe(150, 0, 150, 91.5), pipe(150, 108.5, 150, 300)],
                   [htext('QCW-24"-AD01JS-FA00.3695', 20, 100)], valves=[valve('x', 150, 250, vertical=True)])
        net = Network(sc, CFG)
        self.assertEqual(net.summary()['junctions'], 0)
        sc2 = Scene([pipe(0, 100, 300, 100), pipe(150, 0, 150, 241.5), pipe(150, 258.5, 150, 300)],
                    [htext('QCW-24"-AD01JS-FA00.3695', 20, 100)], valves=[valve('x', 150, 250, vertical=True)])
        res, v = run(sc2)
        self.assertEqual(len(res['network'].crossings), 1)
        self.assertEqual(v['x']['state'], 'unresolved')

    def test_bypass_and_header(self):
        pipes = [pipe(0, 100, 100, 100), pipe(100, 100, 191.5, 100), pipe(208.5, 100, 300, 100),
                 pipe(300, 100, 400, 100),
                 pipe(100, 100, 100, 150), pipe(100, 150, 191.5, 150), pipe(208.5, 150, 300, 150),
                 pipe(300, 150, 300, 100)]
        texts = [htext('QCW-24"-AD01JS-FA00.3695', 0, 100, width=90), htext('QCW-24"-AD01JS-FA00.3695', 305, 100,
                                                                             width=90),
                 htext('QCW-20"-AD01JS-FA00.3690', 210, 150, width=85)]
        sc = Scene(pipes, texts, valves=[valve('h', 200, 100), valve('bp', 200, 150, size='20')])
        res, v = run(sc)
        self.assertEqual(v['bp']['line_tag']['normalized'], 'QCW-20"-AD01JS-FA00.3690')
        self.assertEqual(v['bp']['state'], 'algorithmically_supported')
        self.assertEqual(v['h']['line_tag']['normalized'], 'QCW-24"-AD01JS-FA00.3695')
        self.assertEqual(v['h']['state'], 'algorithmically_supported')
        self.assertIn('both directions', ' '.join(v['h']['reasons']))

    def test_parallel_lines_make_the_tag_ambiguous(self):
        sc = Scene([pipe(0, 100, 300, 100), pipe(0, 116, 300, 116)],
                   [{'text': 'QCW-24"-AD01JS-FA00.3695', 'rect': (50, 102, 170, 114), 'vertical': False,
                     'source': 'synthetic'}])
        res, _ = run(sc)
        self.assertEqual(res['line_tags'][0]['attachment_status'], 'ambiguous')
        self.assertEqual(len(res['line_tags'][0]['rival_edges']), 1)

    def test_reducer_makes_association_provisional(self):
        sc = Scene([pipe(0, 100, 100, 100), pipe(112, 100, 191.5, 100), pipe(208.5, 100, 300, 100)],
                   [htext('QCW-24"-AD01JS-FA00.3695', 0, 100, width=95),
                    {'text': '24"/20"', 'rect': (100, 85, 114, 92), 'vertical': False, 'source': 'synthetic'}],
                   valves=[valve('r', 200, 100, size='20')])
        res, v = run(sc)
        self.assertEqual(v['r']['state'], 'provisional')
        self.assertTrue(v['r']['evidence']['size']['reducer_on_path'])
        self.assertIn('reducer', ' '.join(v['r']['reasons']))

    def test_different_tags_each_side_without_boundary_is_ambiguous(self):
        sc = Scene([pipe(0, 100, 191.5, 100), pipe(208.5, 100, 400, 100)],
                   [htext('QCR-20"-AD01JR-FA00.3518', 10, 100), htext('QCR-20"-AD01JR-FA00.3513', 260, 100)],
                   valves=[valve('s', 200, 100, size='20')])
        res, v = run(sc)
        self.assertEqual(v['s']['state'], 'ambiguous')
        self.assertIsNone(v['s']['line_tag'])

    def test_line_break_beyond_tee_keeps_own_run_tag(self):
        sc = Scene([pipe(0, 100, 191.5, 100), pipe(208.5, 100, 260, 100), pipe(260, 100, 400, 100),
                    pipe(260, 100, 260, 200)],
                   [htext('QCR-20"-AD01JR-FA00.3518', 10, 100), htext('QCR-20"-AD01JR-FA00.3513', 270, 100)],
                   valves=[valve('s', 200, 100, size='20')])
        res, v = run(sc)
        self.assertEqual(v['s']['state'], 'algorithmically_supported')
        self.assertEqual(v['s']['line_tag']['normalized'], 'QCR-20"-AD01JR-FA00.3518')
        self.assertIn('line_break', v['s']['evidence'])

    def test_missing_tag_is_unresolved(self):
        sc = Scene([pipe(0, 100, 191.5, 100), pipe(208.5, 100, 400, 100)], [], valves=[valve('m', 200, 100)])
        res, v = run(sc)
        self.assertEqual(v['m']['state'], 'unresolved')

    def test_size_mismatch_without_reducer_is_provisional(self):
        sc = Scene([pipe(0, 100, 191.5, 100), pipe(208.5, 100, 400, 100)],
                   [htext('QCW-24"-AD01JS-FA00.3695', 250, 100)], valves=[valve('z', 200, 100, size='20')])
        res, v = run(sc)
        self.assertEqual(v['z']['state'], 'provisional')
        self.assertFalse(v['z']['evidence']['size']['consistent'])

    def test_leader_attaches_remote_tag(self):
        sc = Scene([pipe(0, 100, 191.5, 100), pipe(208.5, 100, 400, 100)],
                   [{'text': 'QCW-24"-AD01JS-FA00.3695', 'rect': (240, 40, 360, 52), 'vertical': False,
                     'source': 'synthetic'}],
                   leaders=[[(362, 46), (380, 46), (300, 99)]], valves=[valve('l', 200, 100)])
        res, v = run(sc)
        self.assertEqual(res['line_tags'][0]['attachment']['kind'], 'leader')
        self.assertEqual(v['l']['state'], 'algorithmically_supported')

    def test_flow_arrow_bridges_a_corner(self):
        sc = Scene([pipe(0, 100, 290, 100), pipe(300, 100, 300, 191.5), pipe(300, 208.5, 300, 300)],
                   [htext('DR-3"-AD01JR-FA00.3542', 20, 100)],
                   valves=[valve('c', 300, 200, size='3', vertical=True)],
                   arrows=[[(290, 97), (300, 100), (290, 103)]])
        res, v = run(sc)
        self.assertEqual(res['summary']['flow_arrow_links'], 1)
        self.assertEqual(v['c']['line_tag']['normalized'], 'DR-3"-AD01JR-FA00.3542')

    def test_conditional_layer_kept_only_when_connected(self):
        table = [pipe(500, 500, 600, 500, 'I17TABLAS', True), pipe(600, 500, 600, 550, 'I17TABLAS', True)]
        stub = [pipe(150, 100, 150, 191.5, 'I17TABLAS', True)]
        sc = Scene([pipe(0, 100, 300, 100)] + table + stub, [], valves=[valve('d', 150, 200, size='3', vertical=True)])
        net = Network(sc, CFG)
        self.assertEqual(net.dropped_conditional, 2)
        self.assertIn('d', net.valve_ports)

    def test_signal_layers_are_not_process_connectivity(self):
        """Signal geometry is not passed to the Scene at all (scene.build_scene filters by config);
        a valve reachable only through a signal line is therefore unconnected."""
        self.assertIn('I13PNEUMATIC SIGNAL', CFG['layers']['excluded_signals'])
        self.assertNotIn('I13PNEUMATIC SIGNAL', CFG['layers']['process'] + CFG['layers']['process_conditional'])
        sc = Scene([], [htext('QCW-24"-AD01JS-FA00.3695', 0, 100)], valves=[valve('s', 200, 100)])
        res, v = run(sc)
        self.assertEqual(v['s']['state'], 'unresolved')
        self.assertIn('not connected', v['s']['reasons'][0])

    def test_engineer_verified_needs_engineer(self):
        rec = {'valve_id': 'v', 'state': 'provisional'}
        with self.assertRaises(ValueError):
            A.engineer_verify(rec, '', 'QCW-24"-AD01JS-FA00.3695')
        out = A.engineer_verify(rec, 'R. Engineer', 'QCW-24"-AD01JS-FA00.3695')
        self.assertEqual(out['state'], 'engineer_verified')
        self.assertEqual(out['automatic_state'], 'provisional')
        self.assertEqual(rec['state'], 'provisional')


class IndependentReviewAssociationTest(unittest.TestCase):
    """P3A H-01 / H-02 regressions (CODEX_INDEPENDENT_REVIEW.md appendix B and more_probes.py fixtures)."""
    Q = 'QCW-24"-AD01JS-FA00.3695'
    R = 'QCR-24"-AD01JR-FA00.3511'

    def one(self, sc):
        res, vs = run(sc)
        v = next(iter(vs.values()))
        return res, v, [e['contact'] for e in res['network'].port_evidence[v['valve_id']]]

    def test_wrong_pipeline_fixture(self):
        """Exact degree-2 tee contacts win over free pipe ends 2 pt away on a different fluid/class, same size."""
        sc = Scene([pipe(0, 100, 91.5, 100), pipe(91.5, 100, 91.5, 140), pipe(108.5, 100, 300, 100),
                    pipe(108.5, 100, 108.5, 140), pipe(91.5, 98, 80, 98), pipe(80, 98, 80, 60), pipe(80, 60, 0, 60),
                    pipe(108.5, 98, 120, 98), pipe(120, 98, 120, 60), pipe(120, 60, 300, 60)],
                   [htext(self.Q, 145, 100), htext(self.R, 145, 60)], valves=[valve('v', 100, 100, number='4300')])
        res, v, contacts = self.one(sc)
        net = res['network']
        self.assertEqual([net.nodes[n] for n in v['port_nodes']], [(91.5, 100.0), (108.5, 100.0)])
        self.assertEqual(contacts, ['exact', 'exact'])
        self.assertEqual(v['line_tag']['normalized'], self.Q)
        self.assertNotEqual(v['state'], 'algorithmically_supported')     # tees crossed: provisional at most

    def test_exact_contact_preferred_over_nearby_free_end(self):
        sc = Scene([pipe(0, 100, 91.5, 100), pipe(91.5, 100, 91.5, 140), pipe(108.5, 100, 300, 100),
                    pipe(0, 102, 91.5, 102)], [htext(self.Q, 150, 100)], valves=[valve('v', 100, 100)])
        res, v, contacts = self.one(sc)
        self.assertEqual(res['network'].nodes[v['port_nodes'][0]], (91.5, 100.0))
        self.assertEqual(contacts[0], 'exact')
        self.assertEqual(v['line_tag']['normalized'], self.Q)

    def test_competing_contacts_are_ambiguous(self):
        sc = Scene([pipe(0, 98.6, 89.5, 98.6), pipe(0, 101.4, 89.5, 101.4), pipe(108.5, 100, 300, 100)],
                   [htext(self.Q, 240, 100, width=50)], valves=[valve('v', 100, 100)])
        _, v, contacts = self.one(sc)
        self.assertEqual(contacts, ['ambiguous', 'exact'])
        self.assertEqual(v['state'], 'ambiguous')
        self.assertIsNone(v['line_tag'])

    def test_two_exact_contacts_compete_even_with_a_gap_pairing(self):
        """Two distinct, compatible pipe ends both within the exact tolerance of one port (0.8 pt apart, not snapped
        together): competing, not resolved by distance, and not overridden by pipe-gap pairing."""
        sc = Scene([pipe(0, 99.6, 91.5, 99.6), pipe(0, 100.4, 91.5, 100.4), pipe(108.5, 100, 300, 100)],
                   [htext(self.Q, 240, 100, width=50)], valves=[valve('v', 100, 100)])
        _, v, contacts = self.one(sc)
        self.assertEqual(contacts[0], 'ambiguous')
        self.assertEqual(v['state'], 'ambiguous')

    def test_direction_incompatible_contact_is_not_a_connection(self):
        sc = Scene([pipe(91.5, 100, 91.5, 40), pipe(108.5, 100, 300, 100)],
                   [htext(self.Q, 240, 100, width=50), htext(self.Q, 60, 60, width=30)], valves=[valve('v', 100, 100)])
        _, v, contacts = self.one(sc)
        self.assertEqual(contacts[0], 'none')
        self.assertEqual(v['state'], 'unresolved')

    def test_shared_tag_around_loop_is_one_observation(self):
        sc = Scene([pipe(0, 0, 300, 0), pipe(0, 0, 0, 80), pipe(0, 92, 0, 200), pipe(0, 200, 91.5, 200),
                    pipe(108.5, 200, 300, 200), pipe(300, 200, 300, 92), pipe(300, 80, 300, 0)],
                   [htext(self.Q, 100, 0), {'text': '24"/20"', 'rect': (-8, 80, 8, 90), 'vertical': False,
                                            'source': 'synthetic'},
                    {'text': '24"/20"', 'rect': (292, 80, 308, 90), 'vertical': False, 'source': 'synthetic'}],
                   valves=[valve('loop', 100, 200)])
        _, v, _ = self.one(sc)
        self.assertEqual(v['state'], 'provisional')
        self.assertIn('both directions reach the same tag annotation: one observation, not two', v['reasons'])

    def test_distinct_tags_beyond_reducer_corroborate_but_are_not_independent(self):
        """The 4300 pattern: tee on one side, reducer on the other, distinct tags with the same line number."""
        red = {'text': '24"/20"', 'rect': (160, 86, 172, 96), 'vertical': False, 'source': 'synthetic'}
        sc = Scene([pipe(0, 100, 91.5, 100), pipe(40, 100, 40, 140), pipe(108.5, 100, 160, 100),
                    pipe(172, 100, 300, 100)],
                   [htext(self.Q, 0, 100, width=30), red, htext(self.Q, 240, 100, width=50)],
                   valves=[valve('v', 100, 100)])
        _, v, _ = self.one(sc)
        self.assertEqual(v['state'], 'provisional')
        self.assertTrue(any('corroboration, not independent evidence' in r for r in v['reasons']))
        # control: tees on both sides (no reducer) are independent observations
        sc = Scene([pipe(0, 100, 91.5, 100), pipe(40, 100, 40, 140), pipe(108.5, 100, 300, 100),
                    pipe(200, 100, 200, 140)],
                   [htext(self.Q, 0, 100, width=30), htext(self.Q, 240, 100, width=50)], valves=[valve('v', 100, 100)])
        _, v, _ = self.one(sc)
        self.assertEqual(v['state'], 'algorithmically_supported')

    def test_crossing_segmentation_does_not_upgrade_context(self):
        """Same rendered geometry, crossing line split or not at the crossing: the split form is an uncertain
        junction and cannot make the result more certain than the unsplit form."""
        states = {}
        for split in (False, True):
            run_ = [pipe(108.5, 100, 150, 100), pipe(150, 100, 300, 100)] if split else [pipe(108.5, 100, 300, 100)]
            sc = Scene([pipe(40, 100, 91.5, 100)] + run_ + [pipe(150, 40, 150, 160)],
                       [htext(self.Q, 240, 100, width=50)], valves=[valve('v', 100, 100)])
            res, v, _ = self.one(sc)
            states[split] = (v['state'], res['summary']['uncertain_junctions'])
        self.assertEqual(states[False], ('algorithmically_supported', 0))
        self.assertEqual(states[True], ('provisional', 1))




@unittest.skipUnless(DRAWING.exists(), 'customer drawing not available')
class RealDrawingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import hashlib
        from recognition import pipeline
        cls.sha = hashlib.sha256(DRAWING.read_bytes()).hexdigest()
        det = pipeline.detect(str(DRAWING), ocr=False)
        cls.res = A.public(A.analyze(str(DRAWING), det['candidates']))

    def test_valve_4300_context_is_drawing_derived(self):
        # find 4300 by the label text the drawing prints next to it; no coordinates, no expected line
        hits = [v for v in self.res['valves'] if (v['valve_label'] or {}).get('valve_number') == '4300']
        self.assertEqual(len(hits), 1)
        v = hits[0]
        # P3A (H-02): P2B called this algorithmically_supported because the line number is reached in both
        # directions. The right-hand tag is only reached beyond a reducer, so it is corroboration, not an
        # independent observation; the left walk crosses a tee. The line is unchanged; the state is provisional
        # until an engineer confirms it.
        self.assertEqual(v['state'], 'provisional')
        self.assertTrue(any('corroboration, not independent evidence' in r for r in v['reasons']), v['reasons'])
        tag = v['line_tag']
        self.assertTrue(tag['parsed']['valid_format'])
        self.assertEqual(tag['parsed']['size_in'], v['valve_label']['size_in'])   # 24" both, independently read
        self.assertTrue(all(s['tag'] for s in v['evidence']['sides']))          # reached from both directions
        tags = {t['id']: t for t in self.res['line_tags']}
        self.assertEqual(tags[tag['id']]['text_source'], 'pdf_shx_text_annotation')

    def test_tags_extracted_parsed_and_attached(self):
        tags = self.res['line_tags']
        self.assertGreaterEqual(len(tags), 20)
        self.assertTrue(all(t['parsed']['valid_format'] for t in tags))
        self.assertTrue(all(t['raw_text'] for t in tags))
        self.assertGreaterEqual(sum(t['attachment_status'] == 'attached' for t in tags), 20)

    def test_uncertainty_is_explicit(self):
        states = self.res['state_counts']
        self.assertGreater(states['unresolved'], 0)   # untagged drain branches exist on this drawing
        self.assertGreater(states['ambiguous'] + states['provisional'], 0)
        self.assertEqual(states['engineer_verified'], 0)
        for v in self.res['valves']:
            if v['state'] in ('ambiguous', 'unresolved'):
                self.assertIsNone(v['line_tag'])
            self.assertTrue(v['reasons'])

    def test_no_wrong_line_against_annotation(self):
        from evaluation.association_eval import GT, score
        rows, agg = score(self.res['valves'], json.loads(GT.read_text()))
        self.assertEqual(agg['wrong_line_assigned'], 0, [r for r in rows if r['outcome'] == 'wrong'])

    def test_input_unchanged(self):
        import hashlib
        self.assertEqual(hashlib.sha256(DRAWING.read_bytes()).hexdigest(), self.sha)


if __name__ == '__main__':
    unittest.main()


SPEC = ROOT / 'demo_customer_spec.pdf'


@unittest.skipUnless(DRAWING.exists() and SPEC.exists(), 'inputs not available')
class WorkbenchPipelineTest(unittest.TestCase):
    def setUp(self):
        import workbench as wb
        self.wb = wb
        self.state = {}
        wb.set_inputs(self.state, (DRAWING.name, DRAWING.read_bytes()), (SPEC.name, SPEC.read_bytes()))
        wb.set_detector(self.state, 'generalized')
        self.assertTrue(wb.run_validation(self.state))

    def tearDown(self):
        self.state['workdir'].cleanup()

    def test_pipeline_context_in_report_and_inventory(self):
        wb = self.wb
        p = self.state['report']['pipeline']
        self.assertNotIn('error', p)
        tgt = wb.target(self.state)
        a = wb.association_for(self.state, tgt['id'])
        self.assertEqual(a['state'], 'provisional')   # P3A H-02: was algorithmically_supported (see RealDrawingTest)
        row = next(r for r in wb.classify(self.state) if r['id'] == tgt['id'])
        self.assertIn('Requires engineer confirmation', row['Pipeline association'])   # finding still manual
        self.assertIn('automated: Provisional', row['Pipeline association'])
        png = wb.render_pipeline(wb.paths(self.state)[0], p, clip=wb.region(tgt, 120, 60), scale=2,
                                 highlight=tgt['id'], hide_layers=('ITTEXT',))
        self.assertTrue(png.startswith(b'\x89PNG'))

    def test_engineer_verification_is_explicit_and_cleared_on_rerun(self):
        wb = self.wb
        tgt = wb.target(self.state)
        line = wb.association_for(self.state, tgt['id'])['line_tag']['normalized']
        with self.assertRaises(wb.WorkflowError):
            wb.confirm_association(self.state, tgt['id'], '  ', line)
        wb.confirm_association(self.state, tgt['id'], 'Test Engineer', line)
        a = wb.association_for(self.state, tgt['id'])
        self.assertEqual((a['state'], a['automatic_state']), ('engineer_verified', 'provisional'))   # P3A H-02
        self.assertEqual(self.state['report']['pipeline']['valves'][0].get('engineer'), None)  # automated kept
        wb.run_validation(self.state)
        self.assertNotEqual(wb.association_for(self.state, tgt['id'])['state'], 'engineer_verified')

    def test_app_pipeline_view(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=180)
        at.run()
        at.file_uploader(key='up_drawing').set_value((DRAWING.name, DRAWING.read_bytes(), 'application/pdf'))
        at.file_uploader(key='up_spec').set_value(('spec.pdf', SPEC.read_bytes(), 'application/pdf'))
        at.radio(key='detector_choice').set_value('generalized')
        at.run()
        next(b for b in at.button if b.label.startswith('Run recognition')).click()
        at.run()
        try:
            self.assertFalse(at.exception)
            self.assertTrue(any(e.label.startswith('Line-tag inventory') for e in at.expander))
            at.session_state[f"view_{at.session_state['run_id']}"] = 'Pipeline context'
            at.run()
            self.assertFalse(at.exception)
            self.assertTrue(any(m.key == 'hide_layers' for m in at.multiselect))
        finally:
            at.session_state['workdir'].cleanup()
