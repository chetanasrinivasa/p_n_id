"""P2C tests: rule extraction, deterministic execution, PSM checks, multi-finding review workflow.
Run: python -m unittest tests.test_validation
"""
import json
import tempfile
import unittest
from pathlib import Path

from validation import execute, psm as psm_mod, rules as R

ROOT = Path(__file__).resolve().parents[1]
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
PSM = ROOT / 'inputs' / '214THP1-SPINM-PSM-1000-001-7P00.docx'
REV_A = ROOT / 'specs' / 'synthetic' / 'SYN-VSS-001_revA.pdf'
REV_B = ROOT / 'specs' / 'synthetic' / 'SYN-VSS-001_revB.pdf'
LEGACY = ROOT / 'demo_customer_spec.pdf'


def make_spec(path, rows, revision='T'):
    from evaluation.make_synthetic_specs import build
    build(path, revision, {'5.1 Test rules': rows}, [])


def facts(vid='4300', typ='butterfly', status='classified', size='24', line='QCW-24"-AD01JS-FA00.3695',
          state='algorithmically_supported', candidates=None, code='AF5316'):
    from association.linenumber import parse_line, parse_valve_label
    lab = parse_valve_label([f'{size}"{code}-' if size else '', vid or ''])
    tag = {'parsed': parse_line(line).as_dict(), 'normalized': line} if line else None
    assoc = {'state': state, 'valve_label': lab, 'line_tag': tag if state not in ('ambiguous', 'unresolved') else None,
             'evidence': {'inline_edge': 1}, 'candidates': candidates}
    tags = {c: {'parsed': parse_line(c).as_dict()} for c in (candidates or [])}
    cand = {'id': 'c1', 'center': [0, 0], 'bbox': [0, 0, 1, 1], 'type': typ, 'recognition_status': status,
            'valve_number': vid}
    return execute.valve_facts(cand, assoc, tags)


def rule(rid='R', req='ball', prio=10, **kw):
    return R.Rule(rid, req, priority=prio, **kw)


class RS:
    def __init__(self, rules, issues=None):
        self.rules = rules
        self.issues = issues or []


SCOPED = {'scope': {'established': True, 'status': 'test', 'note': 'test fixture: scope established'}}


def evaluate(facts_list, rs, scoped=True):
    return execute.evaluate(facts_list, rs, SCOPED if scoped else None)


class ExtractionTest(unittest.TestCase):
    def test_synthetic_revisions_extracted_with_sources(self):
        a, b = R.extract(REV_A), R.extract(REV_B)
        self.assertTrue(a.synthetic and b.synthetic)
        self.assertEqual((a.document, a.revision, len(a.rules), a.issues), ('SYN-VSS-001', 'A', 8, []))
        r1 = next(r for r in a.rules if r.rule_id == 'SYN-R01')
        self.assertEqual((r1.valve_ids, r1.required_type, r1.priority), (['4300'], 'ball', 100))
        self.assertEqual(r1.source['page'], 1)
        self.assertTrue(r1.source['section'].startswith('4.1'))
        r3 = next(r for r in a.rules if r.rule_id == 'SYN-R03')
        self.assertEqual((r3.fluid, r3.piping_class, r3.size_min, r3.size_max, r3.exceptions),
                         ('QCR', 'AD01JR', 18, 24, ['4089']))
        d = R.diff(a, b)
        self.assertEqual(d['removed'], ['SYN-R06'])
        self.assertEqual(d['changed']['SYN-R01']['required_type'], ('ball', 'butterfly'))

    def test_legacy_single_rule_spec(self):
        rs = R.extract(LEGACY)
        self.assertEqual(rs.format, 'single-rule demo')
        self.assertEqual(len(rs.rules), 1)
        self.assertEqual((rs.rules[0].valve_ids, rs.rules[0].required_type), (['4300'], 'ball'))

    def test_bad_rows_are_reported_not_executed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'bad.pdf'
            make_spec(p, [['T-1', '4300', '-', '-', '-', '-', '-', 'Ball valve', '10', '-'],
                          ['T-2', '-', '-', '-', '-', '-', '-', 'Teleporter valve', '10', '-'],
                          ['T-1', '4302', '-', '-', '-', '-', '-', 'Gate valve', '10', '-'],
                          ['T-4', '-', 'NOT-A-LINE', '-', '-', '-', '-', 'Gate valve', 'high', '-']])
            rs = R.extract(p)
        self.assertEqual([r.rule_id for r in rs.rules], ['T-1'])
        problems = ' '.join(' '.join(i['problems']) for i in rs.issues)
        self.assertIn('unrecognised required valve type', problems)
        self.assertIn('duplicate rule ID T-1', problems)
        self.assertIn('priority not an integer', problems)
        self.assertIn('not in PSM format', problems)

    def test_unrecognised_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            import fitz
            p = Path(tmp) / 'x.pdf'
            d = fitz.open()
            d.new_page().insert_text((72, 72), 'Some unrelated document')
            d.save(p)
            rs = R.extract(p)
        self.assertEqual((rs.format, rs.rules), ('unrecognised', []))
        self.assertTrue(rs.issues)


class ExecutionTest(unittest.TestCase):
    def ev(self, f, rules, scoped=True):
        return evaluate([f], RS(rules), scoped)[0]

    def test_compliant_and_mismatch(self):
        self.assertEqual(self.ev(facts(), [rule(req='butterfly', valve_ids=['4300'])])['status'], 'COMPLIANT')
        out = self.ev(facts(), [rule(req='ball', valve_ids=['4300'])])
        self.assertEqual((out['status'], out['required_type']), ('MISMATCH', 'ball'))

    def test_no_rule_is_not_evaluated(self):
        self.assertEqual(self.ev(facts(), [rule(valve_ids=['9999'])])['status'], 'NOT_EVALUATED')

    def test_priority_governs_and_equal_priority_conflicts(self):
        out = self.ev(facts(), [rule('A', 'ball', 100, valve_ids=['4300']), rule('B', 'butterfly', 50, fluid='QCW')])
        self.assertEqual((out['status'], out['governing_rules'], out['overridden_rules']), ('MISMATCH', ['A'], ['B']))
        out = self.ev(facts(), [rule('A', 'ball', 90, valve_ids=['4300']), rule('B', 'gate', 90, fluid='QCW')])
        self.assertEqual(out['status'], 'CONFLICTING_RULES')
        self.assertEqual(out['required_types'], ['ball', 'gate'])

    def test_uncertain_symbol_never_mismatch(self):
        out = self.ev(facts(status='ambiguous'), [rule(req='ball', valve_ids=['4300'])])
        self.assertEqual(out['status'], 'REVIEW_REQUIRED')

    def test_provisional_pipeline_gives_review_with_provisional_result(self):
        out = self.ev(facts(state='provisional'), [rule(req='ball', fluid='QCW')])
        self.assertEqual((out['status'], out['provisional_result']), ('REVIEW_REQUIRED', 'would not comply'))
        out = self.ev(facts(state='provisional'), [rule(req='ball', fluid='QCR')])
        # P3A (H-03): P2C expected NOT_EVALUATED ("provisional value differs: not applicable"). A provisional
        # non-match does not establish that the rule does not apply; its applicability is unknown.
        self.assertEqual(out['status'], 'REVIEW_REQUIRED')
        self.assertIn('does not match but is provisional', out['explanation'])

    def test_unknown_context_is_not_invented(self):
        out = self.ev(facts(state='unresolved', line=None), [rule(req='ball', fluid='QCW')])
        self.assertEqual(out['status'], 'REVIEW_REQUIRED')
        self.assertIn('fluid not known', out['explanation'])
        out = self.ev(facts(), [rule(req='gate', fluid='QCW', duty='Double block')])
        self.assertEqual(out['status'], 'REVIEW_REQUIRED')
        self.assertIn('duty', out['explanation'])

    def test_ambiguous_association_uses_only_shared_attributes(self):
        c = ['QCR-20"-AD01JR-FA00.3513', 'QCR-20"-AD01JR-FA00.3518']
        f = facts(size='20', state='ambiguous', candidates=c, line=None)
        self.assertEqual(self.ev(f, [rule(req='butterfly', fluid='QCR', piping_class='AD01JR')])['status'], 'COMPLIANT')
        self.assertEqual(self.ev(f, [rule(req='ball', line=c[0])])['status'], 'REVIEW_REQUIRED')
        # P3A (H-03): P2C expected NOT_EVALUATED. No candidate line matches, but the association is ambiguous,
        # so exclusion is not established.
        self.assertEqual(self.ev(f, [rule(req='ball', line='QCW-24"-AD01JS-FA00.3695')])['status'], 'REVIEW_REQUIRED')

    def test_exception_and_size_range(self):
        out = self.ev(facts(), [rule(req='ball', fluid='QCW', exceptions=['4300'])])
        self.assertEqual(out['status'], 'NOT_EVALUATED')
        self.assertIn('exception', out['explanation'])
        self.assertEqual(self.ev(facts(size='1-1/2'), [rule(req='ball', size_max=2)])['status'], 'MISMATCH')
        self.assertEqual(self.ev(facts(size='3'), [rule(req='ball', size_max=2)])['status'], 'NOT_EVALUATED')

    def test_valve_id_found_elsewhere_excludes_unlabelled_symbols(self):
        f1, f2 = facts(), facts(vid=None, size=None)
        out = evaluate([f1, f2], RS([rule(req='ball', valve_ids=['4300'])]))
        self.assertEqual([o['status'] for o in out], ['MISMATCH', 'NOT_EVALUATED'])

    def test_code_consistency_uses_psm_key(self):
        self.assertEqual(execute._code_consistency(facts())['status'], 'consistent')
        self.assertEqual(execute._code_consistency(facts(typ='ball'))['status'], 'inconsistent')


def ocr_facts(label_numbers=(), ocr=None, vid=None, **kw):
    """Facts with explicit label and OCR readings (H-06)."""
    from association.linenumber import parse_line, parse_valve_label
    lab = parse_valve_label(['24"AF5316-', *label_numbers])
    tag = {'parsed': parse_line('QCW-24"-AD01JS-FA00.3695').as_dict(), 'normalized': 'QCW-24"-AD01JS-FA00.3695'}
    assoc = {'state': 'algorithmically_supported', 'valve_label': lab, 'line_tag': tag, 'evidence': {'inline_edge': 1}}
    cand = {'id': kw.get('cid', 'c1'), 'center': [0, 0], 'bbox': [0, 0, 1, 1], 'type': 'butterfly',
            'recognition_status': 'classified', 'valve_number': vid, 'ocr': ocr}
    return execute.valve_facts(cand, assoc, {})


class FreshnessFingerprintTest(unittest.TestCase):
    """P3A M-02: caches and analysis ids depend on configuration/engine CONTENT, not on version labels."""

    def test_fingerprint_follows_content(self):
        import tempfile
        import fingerprint
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / 'config.json'
            cfg.write_text('{"version": "1", "tol": 0.5}')
            h1 = fingerprint._hash_files((), (cfg,))
            cfg.write_text('{"version": "1", "tol": 0.6}')                    # same label, changed tolerance
            self.assertNotEqual(h1, fingerprint._hash_files((), (cfg,)))

    def test_detection_cache_keyed_by_fingerprint(self):
        from unittest import mock
        import fingerprint
        import workbench as wb
        calls = []
        with mock.patch.object(wb.pipeline, 'detect', lambda d, lib: calls.append(1) or {'candidates': []}), \
                mock.patch.object(wb.engine, 'digest', return_value='same-drawing'):
            wb._GEN_CACHE.clear()
            with mock.patch.object(fingerprint, 'recognition', return_value='a'):
                wb._detect_generalized('x.pdf')
                wb._detect_generalized('x.pdf')
            with mock.patch.object(fingerprint, 'recognition', return_value='b'):   # e.g. edited legend/tolerance
                wb._detect_generalized('x.pdf')
            wb._GEN_CACHE.clear()
        self.assertEqual(len(calls), 2)


class IndependentReviewValidationTest(unittest.TestCase):
    """P3A regression for H-03..H-07 and M-04: the independent review's counterexamples (Appendix C and probes)."""

    # ---- H-03
    def test_provisional_non_match_does_not_exclude_higher_rule_compliant_case(self):
        out = evaluate([facts(state='provisional')], RS([rule('LOW', 'butterfly', 1, valve_ids=['4300']),
                                                         rule('HIGH', 'gate', 100, fluid='QCR')]))[0]
        self.assertEqual(out['status'], 'REVIEW_REQUIRED')          # P2C: COMPLIANT under LOW
        self.assertEqual(out['governing_rules'], ['HIGH'])

    def test_provisional_non_match_does_not_exclude_higher_rule_mismatch_case(self):
        out = evaluate([facts(state='provisional')], RS([rule('LOW', 'ball', 1, valve_ids=['4300']),
                                                         rule('HIGH', 'gate', 100, fluid='QCR')]))[0]
        self.assertNotEqual(out['status'], 'MISMATCH')               # P2C: authoritative MISMATCH under LOW
        self.assertEqual(out['status'], 'REVIEW_REQUIRED')

    def test_unknown_identity_does_not_bypass_exception(self):
        out = evaluate([facts(vid=None)], RS([rule(req='gate', fluid='QCW', exceptions=['4300'])]))[0]
        self.assertEqual(out['status'], 'REVIEW_REQUIRED')           # P2C: MISMATCH
        self.assertIn('exception', out['explanation'])

    def test_unknown_identity_with_excepted_valve_identified_elsewhere(self):
        out = evaluate([facts(vid=None), facts(vid='4300')],
                       RS([rule(req='gate', fluid='QCW', exceptions=['4300'])]))
        self.assertEqual([o['status'] for o in out], ['MISMATCH', 'NOT_EVALUATED'])

    def test_drawing_scope_needed_for_positive_valve_number_match(self):
        r = [rule(req='ball', valve_ids=['4300'])]
        self.assertEqual(evaluate([facts()], RS(r), scoped=False)[0]['status'], 'REVIEW_REQUIRED')
        self.assertIn('drawing scope', evaluate([facts()], RS(r), scoped=False)[0]['explanation'])
        self.assertEqual(evaluate([facts(vid='4301')], RS(r), scoped=False)[0]['status'], 'NOT_EVALUATED')
        out = evaluate([facts()], RS([rule(req='gate', fluid='QCW', exceptions=['4300'])]), scoped=False)[0]
        self.assertEqual(out['status'], 'REVIEW_REQUIRED')

    def test_drawing_scope_resolution(self):
        """H-05: the stated scope is established from the drawing's own text or an engineer, never from a file name
        or from a reference to another sheet."""
        import fitz
        from types import SimpleNamespace
        from validation import run as V
        rs = SimpleNamespace(drawing_scope='214X-PSO-3005')
        with tempfile.TemporaryDirectory() as tmp:
            def pdf(name, text):
                path = Path(tmp) / name
                with fitz.open() as d:
                    d.new_page().insert_text((50, 80), text)
                    d.save(path)
                return path
            own = pdf('a.pdf', 'Drawing 214X-PSO-3005 title block')
            ref = pdf('b.pdf', 'continued on 214X-PSO-3005 (F1)')
            name_only = pdf('214X-PSO-3005.pdf', 'no identity here')
            self.assertEqual(V.drawing_scope(rs, own)['status'], 'drawing_text')
            self.assertEqual(V.drawing_scope(rs, ref)['status'], 'drawing_refers_to_it')
            out = V.drawing_scope(rs, name_only)
            self.assertEqual((out['status'], out['established']), ('not_confirmed', False))
            self.assertIn('file name', out['note'])
            conf = {'scope': '214X-PSO-3005', 'reviewer': 'QA', 'note': 'checked', 'at': 't'}
            self.assertEqual(V.drawing_scope(rs, name_only, conf)['status'], 'engineer_confirmed')
            self.assertEqual(V.drawing_scope(rs, name_only, {**conf, 'scope': 'OTHER'})['status'], 'not_confirmed')
            self.assertEqual(V.drawing_scope(SimpleNamespace(drawing_scope=None), own)['status'], 'not_stated')

    # ---- H-04
    def test_size_parsing(self):
        self.assertEqual(R._size('1-1/2'), (1.5, 1.5))              # P2C: (1.0, 0.5)
        self.assertEqual(R.parse_size('2-1/2'), (2.5, 2.5))
        self.assertEqual(R.parse_size('2 1/2'), (2.5, 2.5))
        self.assertEqual(R.parse_size('1-1/2-2-1/2'), (1.5, 2.5))
        self.assertEqual(R.parse_size('1-1/2 to 4'), (1.5, 4.0))
        self.assertEqual(R.parse_size('18-24'), (18.0, 24.0))
        self.assertEqual(R.parse_size('3/4'), (0.75, 0.75))
        self.assertEqual(R.parse_size('<=2'), (None, 2.0))
        for bad, why in (('24-18', 'inverted'), ('1/0', 'zero denominator'), ('0', 'non-positive'),
                         ('abc', 'not understood'), ('1-1/0', 'zero denominator')):
            with self.assertRaises(R.SizeError) as cm:
                R.parse_size(bad)
            self.assertIn(why, str(cm.exception))

    def test_mixed_fraction_rule_applies_and_bad_sizes_are_retained_issues(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'sizes.pdf'
            make_spec(p, [['S-1', '4300', '-', '-', '-', '1-1/2', '-', 'Gate valve', '100', '-'],
                          ['S-2', '4301', '-', '-', '-', '24-18', '-', 'Gate valve', '10', '-'],
                          ['S-3', '4302', '-', '-', '-', '1/0', '-', 'Gate valve', '10', '-']])
            rs = R.extract(p)
        self.assertEqual([(r.rule_id, r.size_min, r.size_max) for r in rs.rules], [('S-1', 1.5, 1.5)])
        self.assertEqual(rs.completeness, 'incomplete')
        problems = ' '.join(' '.join(i['problems']) for i in rs.issues)
        self.assertIn('inverted size range', problems)
        self.assertIn('zero denominator', problems)
        out = evaluate([facts(size='1-1/2')], rs)[0]
        self.assertEqual((out['status'], out['governing_rules']), ('MISMATCH', ['S-1']))   # P2C: NOT_EVALUATED

    # ---- H-05
    def test_failed_higher_priority_row_prevents_compliance(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'partial.pdf'
            make_spec(p, [['LOW', '4300', '-', '-', '-', '-', '-', 'Butterfly valve', '1', '-'],
                          ['HIGH', '4300', '-', '-', '-', '-', '-', 'Gate valve', 'high', '-']])
            rs = R.extract(p)
        self.assertEqual([r.rule_id for r in rs.rules], ['LOW'])
        out = evaluate([facts()], rs)[0]
        self.assertEqual(out['status'], 'REVIEW_REQUIRED')            # P2C: COMPLIANT under LOW
        self.assertEqual(out['provisional_result'], 'would comply')
        self.assertTrue(out['incomplete_specification'])

    def test_failed_row_excluded_by_established_fact_does_not_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'partial.pdf'
            make_spec(p, [['LOW', '4300', '-', '-', '-', '-', '-', 'Butterfly valve', '1', '-'],
                          ['OTHER', '9999', '-', '-', '-', '-', '-', 'Teleporter valve', '100', '-']])
            rs = R.extract(p)
        self.assertEqual(evaluate([facts()], rs)[0]['status'], 'COMPLIANT')

    def test_duplicate_rule_id_row_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'dup.pdf'
            make_spec(p, [['D-1', '4300', '-', '-', '-', '-', '-', 'Butterfly valve', '10', '-'],
                          ['D-1', '4300', '-', '-', '-', '-', '-', 'Ball valve', '10', '-']])
            rs = R.extract(p)
        self.assertEqual(evaluate([facts()], rs)[0]['status'], 'REVIEW_REQUIRED')

    def test_unrecognised_requirement_table_layout_is_reported_and_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'layout.pdf'
            make_spec(p, [['T-1', '4300', '-', '-', '-', '-', '-', 'Butterfly valve', '10', '-']])
            import fitz
            from reportlab.lib.pagesizes import A4
            from reportlab.platypus import SimpleDocTemplate, Table
            extra = Path(tmp) / 'extra.pdf'
            from reportlab.lib import colors
            SimpleDocTemplate(str(extra), pagesize=A4).build([Table([['Valve', 'Required type', 'Priority'],
                                                                      ['4300', 'Gate valve', '100']],
                                                                     style=[('GRID', (0, 0), (-1, -1), .5,
                                                                             colors.black)])])
            with fitz.open(p) as a, fitz.open(extra) as b:
                a.insert_pdf(b)
                a.save(Path(tmp) / 'both.pdf')
            rs = R.extract(Path(tmp) / 'both.pdf')
        self.assertEqual(rs.tables['unrecognised_requirement_layout'], 1)
        self.assertEqual(rs.completeness, 'incomplete')
        self.assertEqual(evaluate([facts()], rs)[0]['status'], 'REVIEW_REQUIRED')

    def test_supplied_specs_extract_completely(self):
        for p in (REV_A, REV_B):
            rs = R.extract(p)
            self.assertEqual((rs.completeness, rs.issues), ('complete', []))
            self.assertEqual(rs.drawing_scope, '214THP1-DOINA-PSO-3005')

    # ---- H-06
    def test_ocr_conflict_preserved_despite_matching_label(self):
        f = ocr_facts(['4300'], {'status': 'ocr_conflict', 'conflicting_values': ['4300', '4309']})
        self.assertEqual(f['valve_id'][:2], ('4300', 'uncertain'))   # P2C: certain
        out = evaluate([f], RS([rule(req='ball', valve_ids=['4300'])]))[0]
        self.assertEqual(out['status'], 'REVIEW_REQUIRED')            # P2C: MISMATCH
        self.assertEqual(f['valve_id_evidence']['ocr_values'], ['4300', '4309'])

    def test_zero_confidence_ocr_is_not_an_established_identity(self):
        from recognition import ocr
        parsed, conf = ocr._parse('4300', [{'block_num': '1', 'par_num': '1', 'line_num': '1', 'conf': '0',
                                            'text': '4300'}])
        self.assertEqual((parsed, conf), ('4300', 0.0))
        f = ocr_facts([], {'status': 'read', 'parsed': '4300', 'confidence': conf}, vid='4300')
        self.assertEqual(f['valve_id'][1], 'uncertain')
        strong = ocr_facts([], {'status': 'read', 'parsed': '4300', 'confidence': 96.0}, vid='4300')
        self.assertEqual(strong['valve_id'][1], 'certain')

    def test_competing_label_numbers_are_conflicting(self):
        f = ocr_facts(['4083', '4084'])
        self.assertEqual(f['valve_id'][:2], (None, 'conflicting'))
        self.assertEqual(f['valve_id_evidence']['label_numbers'], ['4083', '4084'])

    def test_duplicate_identities_are_flagged(self):
        a, b = ocr_facts(['4300'], cid='a'), ocr_facts(['4300'], cid='b')
        out = evaluate([a, b], RS([rule(req='ball', valve_ids=['4300'])]))
        self.assertEqual([o['valve_number_certainty'] for o in out], ['conflicting', 'conflicting'])
        self.assertTrue(all(o['status'] == 'REVIEW_REQUIRED' for o in out))

    def test_engineer_resolution_is_explicit_and_attributed(self):
        from validation import run
        f = ocr_facts(['4083', '4084'])
        self.assertEqual(f['valve_id'][1], 'conflicting')
        assoc = {'state': 'algorithmically_supported', 'valve_label': __import__('association.linenumber',
                 fromlist=['x']).parse_valve_label(['24"AF5316-', '4083', '4084']),
                 'line_tag': {'parsed': {}, 'normalized': None}, 'evidence': {'inline_edge': 1}}
        cand = {'id': 'c1', 'center': [0, 0], 'bbox': [0, 0, 1, 1], 'type': 'butterfly',
                'recognition_status': 'classified', 'valve_number': None}
        res = {'c1': {'valve_number': {'valve_number': '4083', 'reviewer': 'QA', 'note': 'label nearest the symbol',
                                       'at': 't'}}}
        f2 = run.build_facts([cand], {'c1': assoc}, {}, res)[0]
        self.assertEqual(f2['valve_id'][:2], ('4083', 'engineer_resolved'))
        self.assertIn('QA', f2['valve_id'][2])

    # ---- H-07
    def test_unrecognised_psm_is_not_a_prohibition(self):
        from association.linenumber import parse_line
        empty = psm_mod.PSM('empty.docx')
        empty.index_issues.append('no PIPING CLASS AND FLUID INDEX table recognised')
        r = psm_mod.check_line(empty, parse_line('QCW-24"-AD01JS-FA00.3695').as_dict())
        self.assertEqual(r['status'], 'NOT_EVALUATED')                # P2C: MISMATCH for every line
        self.assertEqual(r['completeness'], 'unrecognised')

    def test_unrecognised_psm_document_loads_as_unrecognised(self):
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'other.docx'
            W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
            xml = (f'<w:document xmlns:w="{W}"><w:body><w:tbl><w:tr><w:tc><w:p><w:r><w:t>Some</w:t></w:r></w:p>'
                   '</w:tc><w:tc><w:p><w:r><w:t>table</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>')
            with zipfile.ZipFile(p, 'w') as z:
                z.writestr('word/document.xml', xml)
            m = psm_mod.load(p)
        self.assertEqual(m.completeness, 'unrecognised')
        from association.linenumber import parse_line
        self.assertEqual(psm_mod.check_line(m, parse_line('QCR-4"-AD01JR-FA00.1').as_dict())['status'],
                         'NOT_EVALUATED')

    def test_complete_index_allows_negative_and_incomplete_does_not(self):
        from association.linenumber import parse_line
        m = psm_mod.PSM('synthetic.docx', classes={'AD01JS': {'fluids': {'QCW': {}}, 'source': 'test'}})
        line = parse_line('QCR-4"-AD01JS-FA00.1').as_dict()
        self.assertEqual(psm_mod.check_line(m, line)['status'], 'MISMATCH')
        m.index_issues.append('block without a unique class')
        self.assertEqual(psm_mod.check_line(m, line)['status'], 'REVIEW_REQUIRED')
        ok = psm_mod.check_line(m, parse_line('QCW-4"-AD01JS-FA00.1').as_dict())
        self.assertEqual(next(c for c in ok['checks'] if c['check'] == 'fluid permitted in piping class')['status'],
                         'COMPLIANT')                                  # positive claim from the extracted row

    # ---- M-04
    def test_provenance_defaults_to_unverified(self):
        import fitz
        self.assertEqual(R.extract(REV_A).provenance, 'synthetic fixture')
        with tempfile.TemporaryDirectory() as tmp:
            with fitz.open(REV_A) as d:
                for page in d:
                    for word in ('SYNTHETIC', 'DEMONSTRATION ONLY'):
                        for r in page.search_for(word):
                            page.add_redact_annot(r)
                    page.apply_redactions()
                d.save(Path(tmp) / 'no_banner.pdf')
            rs = R.extract(Path(tmp) / 'no_banner.pdf')
        self.assertEqual(len(rs.rules), 8)
        self.assertEqual((rs.provenance, rs.synthetic), ('unverified', False))   # P2C: labelled customer document
        with tempfile.TemporaryDirectory() as tmp:   # unregistered copy that still declares itself synthetic
            with fitz.open(REV_A) as d:
                for page in d:
                    for r in page.search_for('SYNTHETIC'):
                        page.add_redact_annot(r)
                    page.apply_redactions()
                d.save(Path(tmp) / 'one_banner.pdf')
            rs = R.extract(Path(tmp) / 'one_banner.pdf')
        self.assertEqual((rs.provenance, rs.synthetic), ('self-declared synthetic', True))


@unittest.skipUnless(PSM.exists(), 'PSM not available')
class PSMTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.psm = psm_mod.load(PSM)

    def check(self, line):
        from association.linenumber import parse_line
        return psm_mod.check_line(self.psm, parse_line(line).as_dict())

    def test_classes_and_multiple_permissible_classes(self):
        self.assertGreater(len(self.psm.classes), 40)
        self.assertIn('QCR', self.psm.classes['AD01JR']['fluids'])
        self.assertGreaterEqual(len(self.psm.classes_for('QCW')), 2)   # QCW listed under AD01JR and AD01JS

    def test_size_provenance(self):
        self.assertEqual(self.psm.ranges[('AD01JR', 'DR')]['source'], 'explicit')
        self.assertEqual(self.psm.ranges[('AD01JR', 'DR')]['range'], (0.5, 2.0))
        self.assertEqual(self.psm.ranges[('AD01JR', 'QCR')]['source'], 'class_level')
        self.assertEqual(self.psm.ranges[('AD01PG', 'VT')]['source'], 'ambiguous')

    def test_line_checks(self):
        self.assertEqual(self.check('QCW-24"-AD01JS-FA00.3695')['status'], 'COMPLIANT')
        self.assertEqual(self.check('DR-3"-AD01JR-FA00.3542')['status'], 'MISMATCH')      # explicit 1/2"-2"
        self.assertEqual(self.check('VT-4"-AD01PG-FA00.1031')['status'], 'REVIEW_REQUIRED')  # ambiguous range
        # P3A (H-07): P2C expected MISMATCH for these three negative claims. The actual PSM fluid index is
        # extracted incompletely (4 blocks without a unique class), so absence is not proof: REVIEW_REQUIRED.
        self.assertEqual(self.psm.completeness, 'incomplete')
        self.assertEqual(self.check('ZZZ-4"-AD01PG-FA00.1')['status'], 'REVIEW_REQUIRED')   # unknown fluid
        self.assertEqual(self.check('QCR-4"-AX99QQ-FA00.1')['status'], 'REVIEW_REQUIRED')   # unknown class
        self.assertEqual(self.check('QCR-4"-AD01PG-FA00.1')['status'], 'REVIEW_REQUIRED')   # fluid not in class
        r = self.check('RV-XX-AD01PG-FA00.874')
        self.assertTrue(any(c['status'] == 'NOT_EVALUATED' and 'size' in c['check'] for c in r['checks']))

    def test_class_level_range_never_authoritative_mismatch(self):
        r = self.check('QCR-36"-AD01JR-FA00.1')   # beyond class-level 32"
        size = next(c for c in r['checks'] if 'size' in c['check'])
        self.assertEqual(size['status'], 'REVIEW_REQUIRED')

    def test_extraction_issues_reported(self):
        self.assertTrue(any('without a unique class' in i for i in self.psm.issues))


@unittest.skipUnless(DRAWING.exists() and PSM.exists(), 'inputs not available')
def resolve_line(rv, state, f, reviewer='QA'):
    """Engineer confirms the automatically proposed (provisional) line of finding f (P3A M-05)."""
    line = f['facts']['line']['line'][0]
    assert isinstance(line, str), line
    rv.resolve_line(state, f['finding_id'], reviewer, line, 'line followed on the drawing by the engineer')


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        import review as rv
        self.rv = rv
        self.state = {}

    def tearDown(self):
        if self.state.get('ev_workdir'):
            self.state['ev_workdir'].cleanup()

    def load(self, spec=REV_A, psm=True):
        return self.rv.set_inputs(self.state, (DRAWING.name, DRAWING.read_bytes()), (spec.name, spec.read_bytes()),
                                  (PSM.name, PSM.read_bytes()) if psm else None)

    def by_valve(self):
        return {f['valve_number']: f for f in self.state['ev_analysis']['findings'] if f['valve_number']}

    def test_multiple_findings_and_revision_change_without_code_change(self):
        self.load()
        self.assertTrue(self.rv.analyze(self.state))
        a = self.by_valve()
        # P3A H-02 (expectation corrected): the 4300/4302 line context is only corroborated beyond a reducer, so it is
        # provisional; the finding is REVIEW_REQUIRED (would not / would comply) until an engineer confirms the line.
        self.assertEqual((a['4300']['status'], a['4300']['provisional_result']), ('REVIEW_REQUIRED', 'would not comply'))
        self.assertEqual(a['4307']['status'], 'MISMATCH')
        self.assertEqual(a['4305']['status'], 'CONFLICTING_RULES')
        self.assertEqual((a['4302']['status'], a['4302']['provisional_result']), ('REVIEW_REQUIRED', 'would comply'))
        self.assertEqual(a['4089']['status'], 'NOT_EVALUATED')
        self.assertEqual(a['1179']['status'], 'REVIEW_REQUIRED')
        self.assertEqual(a['1179']['psm']['status'], 'MISMATCH')
        self.load(REV_B)          # only the uploaded document changes
        self.assertNotIn('ev_analysis', self.state)
        self.assertTrue(self.rv.analyze(self.state))
        b = self.by_valve()
        # P3A H-02 (expectation corrected): same provisional line as in rev A; rev B would make it compliant
        self.assertEqual((b['4300']['status'], b['4300']['provisional_result']), ('REVIEW_REQUIRED', 'would comply'))
        self.assertEqual(b['4305']['status'], 'MISMATCH')
        self.assertEqual(b['4089']['status'], 'COMPLIANT')

    def test_independent_decisions_and_stale_protection(self):
        self.load()
        self.rv.analyze(self.state)
        a = self.by_valve()
        with self.assertRaises(self.rv.ReviewError):
            self.rv.decide(self.state, a['4300']['finding_id'], 'approve', '')
        with self.assertRaises(self.rv.ReviewError):
            self.rv.decide(self.state, a['1179']['finding_id'], 'approve', 'QA')   # review required: no correction
        with self.assertRaises(self.rv.ReviewError):
            self.rv.decide(self.state, a['4305']['finding_id'], 'approve', 'QA')   # conflict needs a resolved type
        with self.assertRaises(self.rv.ReviewError):                               # ... and a written rationale (M-05)
            self.rv.decide(self.state, a['4305']['finding_id'], 'approve', 'QA', resolved_type='gate')
        # P3A M-05 (expectation corrected): 4300 is REVIEW_REQUIRED on a provisional line; it cannot authorise a
        # correction until the engineer resolves the line, which re-evaluates it to an authoritative MISMATCH.
        with self.assertRaises(self.rv.ReviewError):
            self.rv.decide(self.state, a['4300']['finding_id'], 'approve', 'QA')
        resolve_line(self.rv, self.state, a['4300'])
        a = self.by_valve()
        self.assertEqual(a['4300']['status'], 'MISMATCH')
        self.assertEqual(a['4302']['status'], 'REVIEW_REQUIRED')                   # resolution is per valve
        with self.assertRaises(self.rv.ReviewError):
            self.rv.decide(self.state, next(x for x in a.values() if x['status'] == 'COMPLIANT')['finding_id'],
                           'approve', 'QA')                                       # compliant: nothing to decide
        d1 = self.rv.decide(self.state, a['4300']['finding_id'], 'approve', 'QA')
        d2 = self.rv.decide(self.state, a['4307']['finding_id'], 'reject', 'QA', 'bypass keeps butterfly')
        d3 = self.rv.decide(self.state, a['4305']['finding_id'], 'approve', 'QA', 'per process engineer',
                            resolved_type='gate')
        d4 = self.rv.decide(self.state, a['1179']['finding_id'], 'acknowledge', 'QA', 'duty unknown')
        self.assertEqual((d1['required_type'], d1['correction']), ('ball', 'vector replacement authorised'))
        self.assertEqual((d4['action'], d4['correction']), ('acknowledge', 'none'))
        self.assertEqual((d2['action'], d3['required_type']), ('reject', 'gate'))
        with self.assertRaises(self.rv.ReviewError):
            self.rv.decide(self.state, a['4300']['finding_id'], 'reject', 'QA')   # no silent overwrite
        self.rv.check_current(self.state)
        rep = json.loads(self.rv.report_json(self.state))
        self.assertEqual(len(rep['decisions']), 4)
        self.assertIn(a['4300']['candidate_id'], rep['resolutions']['per_valve'])
        self.load(LEGACY)         # changed specification discards decisions
        self.assertNotIn('ev_decisions', self.state)

    def test_legacy_spec_and_no_psm(self):
        self.load(LEGACY, psm=False)
        self.assertTrue(self.rv.analyze(self.state))
        a = self.by_valve()
        # P3A H-02 (expectation corrected): provisional line context; the legacy rule is line-based
        self.assertEqual((a['4300']['status'], a['4300']['provisional_result']), ('REVIEW_REQUIRED', 'would not comply'))
        self.assertIsNone(self.state['ev_analysis']['psm_document'])

    def test_resolutions_freshness_and_scope(self):
        """M-02 / M-05: resolutions are attributed and re-evaluate; decisions bind to content hashes of every input,
        the configuration/engine and the resolutions in force."""
        from unittest import mock
        import fingerprint
        rv, s = self.rv, self.state
        self.load()
        rv.analyze(s)
        a = self.by_valve()
        f = a['4300']
        with self.assertRaises(rv.ReviewError):                                     # basis required
            rv.resolve_line(s, f['finding_id'], 'QA', f['facts']['line']['line'][0], ' ')
        with self.assertRaises(rv.ReviewError):                                     # only lines read from the drawing
            rv.resolve_line(s, f['finding_id'], 'QA', 'XYZ-1"-AA00-0000', 'guess')
        id0 = s['ev_analysis']['analysis_id']
        rv.decide(s, a['4307']['finding_id'], 'approve', 'QA')
        resolve_line(rv, s, f)
        self.assertNotEqual(s['ev_analysis']['analysis_id'], id0)                  # resolutions are part of the id
        self.assertEqual(s['ev_decisions'], {})                                    # decisions on other evidence dropped
        self.assertIn('line_resolved', [e['event'] for e in s['ev_audit']])
        rv.check_current(s)
        # identity resolution: 4083's label region holds two numbers (conflicting) until an engineer resolves it
        g = next(x for x in s['ev_analysis']['findings'] if x['facts']['valve_id'][1] == 'conflicting')
        rv.resolve_identity(s, g['finding_id'], 'QA', '4083', 'read on the drawing')
        g2 = next(x for x in s['ev_analysis']['findings'] if x['candidate_id'] == g['candidate_id'])
        self.assertEqual(g2['facts']['valve_id'][:2], ('4083', 'engineer_resolved'))
        # scope: the synthetic specification's scope is established from the drawing's own text
        self.assertEqual(s['ev_analysis']['drawing_scope']['status'], 'drawing_text')
        with self.assertRaises(rv.ReviewError):
            rv.confirm_scope(s, 'QA', '')
        rv.decide(s, self.by_valve()['4300']['finding_id'], 'approve', 'QA')
        # configuration / engine change by content (no version label change) makes the analysis stale
        with mock.patch.object(fingerprint, 'engine', return_value='0' * 64):
            with self.assertRaises(rv.ReviewError):
                rv.check_current(s)
            with self.assertRaises(rv.ReviewError):
                rv.decide(s, self.by_valve()['4307']['finding_id'], 'approve', 'QA')
        # an input changed on disk (the PSM, not only drawing/spec) is detected at decision time
        _, _, psm = rv.paths(s)
        orig = psm.read_bytes()
        psm.write_bytes(orig + b'x')
        with self.assertRaises(rv.ReviewError):
            rv.check_current(s)
        psm.write_bytes(orig)
        rv.check_current(s)

    def test_multipage_drawing_refused(self):
        """M-06: a multi-page drawing is refused, not evaluated on page 1 only."""
        import fitz
        with fitz.open(DRAWING) as src, fitz.open() as out:
            out.insert_pdf(src)
            out.new_page()
            two = out.tobytes()
        self.rv.set_inputs(self.state, ('two_pages.pdf', two), (REV_A.name, REV_A.read_bytes()))
        self.assertFalse(self.rv.analyze(self.state))
        self.assertIn('UnsupportedDrawing', self.state['ev_error'])
        self.assertNotIn('ev_analysis', self.state)

    def test_page_runs(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / 'pages' / '1_Engineering_validation.py'), default_timeout=240)
        at.run()
        at.file_uploader(key='ev_up_drawing').set_value((DRAWING.name, DRAWING.read_bytes(), 'application/pdf'))
        at.file_uploader(key='ev_up_spec').set_value((REV_A.name, REV_A.read_bytes(), 'application/pdf'))
        at.run()
        next(b for b in at.button if b.label == 'Run validation').click()
        at.run()
        try:
            self.assertFalse(at.exception)
            self.assertTrue(any('SYNTHETIC' in m.value for m in at.markdown))
            # P3A H-02 (expectation corrected): 4300 is REVIEW_REQUIRED until its line is confirmed; 4307 remains
            self.assertEqual(next(m for m in at.metric if m.label == 'Mismatch').value, '1')
        finally:
            at.session_state['ev_workdir'].cleanup()


if __name__ == '__main__':
    unittest.main()
