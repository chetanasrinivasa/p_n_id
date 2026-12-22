"""Layer-aware work, step 6: the other legend families and the component inventory."""
import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from recognition import library, pipeline  # noqa: E402
from recognition.layered import annotate, catalogue, families, inventory  # noqa: E402
from recognition.layered.sheet import Sheet  # noqa: E402

DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
LEGEND = ROOT / 'inputs' / '214THP1-DOINA-PSO-0100-001-02-ISO.pdf'
needs_inputs = unittest.skipUnless(LEGEND.exists() and DRAWING.exists(), 'project drawing and legend required')

SUPPORTED = ['ball', 'butterfly', 'gate', 'globe']
LEFT, RIGHT = ('process', [(-60, 0), (-10, 0)], False), ('process', [(10, 0), (60, 0)], False)


def line(*pts, role='fittings', filled=False):
    return role, list(pts), filled


def turned(shapes, angle=0, scale=1., mirror=False):
    a = np.radians(angle)
    M = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]) * scale @ np.diag([1, -1 if mirror else 1])
    return Sheet.from_shapes([(r, np.asarray(p, float) @ M.T + [300, 300], f) for r, p, f in shapes])


VARIANTS = [(a, s, m) for a in (0, 37, 90, 200) for s in (.7, 1, 2) for m in (False, True)]


class FittingRuleTest(unittest.TestCase):
    SHAPES = {
        'concentric_reducer': [line((-10, -8), (10, -4), (10, 4), (-10, 8), (-10, -8)), LEFT, RIGHT],
        'eccentric_reducer': [line((-10, -8), (10, -8), (10, 0), (-10, 8), (-10, -8)), LEFT, ('process', [(10, -4), (60, -4)], False)],
        'female_cap': [line((-10, -5), (-4, -5), (-4, 5), (-10, 5)), ('process', [(-60, 0), (-4, 0)], False)],
        'weld_cap': [line((10, -6), (10, 6)), line(*[(10 + 6 * np.cos(t), 6 * np.sin(t)) for t in np.linspace(-np.pi / 2, np.pi / 2, 19)]),
                     ('process', [(-60, 0), (10, 0)], False)],
        'flange_pair': [line((-1.5, -6), (-1.5, 6)), line((1.5, -6), (1.5, 6)), ('process', [(-60, 0), (-1.5, 0)], False),
                        ('process', [(1.5, 0), (60, 0)], False)],
        'blind_flange': [line((-1.5, -6), (-1.5, 6)), line((1.5, -6), (1.5, 6)), ('process', [(-60, 0), (-1.5, 0)], False)],
        'atmospheric_vent': [line((-9, -9), (0, 0), (9, -9)), ('process', [(0, -60), (0, 0)], False)],
        'open_discharge': [line((-9, 9), (0, 0), (9, 9)), ('process', [(0, -60), (0, 0)], False)],
    }

    def found(self, shapes, *v):
        return inventory._piping(turned(shapes, *v), [])

    def test_each_rule_under_rotation_scale_and_mirroring(self):
        for family, shapes in self.SHAPES.items():
            for v in VARIANTS:
                self.assertEqual([x['family'] for x in self.found(shapes, *v)], [family], (family, v))

    def test_lookalikes_are_not_reported(self):
        bars = self.SHAPES['flange_pair'][:2]
        parallelogram = [line((-10, -6), (10, -6), (14, 6), (-6, 6), (-10, -6)), LEFT, RIGHT]
        rectangle = [line((-10, -6), (10, -6), (10, 6), (-10, 6), (-10, -6)), LEFT, RIGHT]
        chevron = [line((-9, -9), (0, 0), (9, -9))]
        for shapes in (bars, parallelogram, rectangle, chevron):
            self.assertEqual(self.found(shapes), [])

    def test_reducer_without_a_pipe_is_unconfirmed(self):
        self.assertEqual([x['status'] for x in self.found(self.SHAPES['concentric_reducer'][:1])], ['unconfirmed'])

    def test_expansion_joint_needs_equal_spacing(self):
        def bars(xs):
            return [line((x, -6), (x, 6), role='equipment') for x in xs]
        self.assertEqual([x['family'] for x in self.found(bars([0, 3, 6, 9, 12, 15]))], ['expansion_joint'])
        self.assertEqual(self.found(bars([0, 3, 10, 12, 21, 30])), [])

    def test_layer_that_holds_only_filled_shapes(self):
        self.assertEqual(self.found([line((0, 0), (4, 0), (4, 4), (0, 0), filled=True)]), [])


class CatalogueTest(unittest.TestCase):
    def test_every_family_without_a_pass_says_why(self):
        for f in catalogue.load()['families']:
            if f['method'] in catalogue.NO_PASS:
                self.assertTrue(f.get('note'), f['family'])

    def test_no_family_became_replaceable(self):
        """Replacement types still come from the engine's library only."""
        self.assertEqual(sorted(library.load().supported_types), SUPPORTED)


@needs_inputs
class LegendSelfCheckTest(unittest.TestCase):
    def test_every_family_with_a_pass_is_found_as_itself_on_the_legend(self):
        comps = inventory.analyse(LEGEND, ocr=False)['components']
        checked = 0
        for f in catalogue.load()['families']:
            q = f.get('legend_region')
            if not q or f['method'] in catalogue.NO_PASS or f['kind'] == 'actuator':
                continue
            here = [c['family'] for c in comps if q[0] - 2 <= c['center'][0] <= q[2] + 2 and q[1] - 2 <= c['center'][1] <= q[3] + 2]
            self.assertEqual(here, [f['family']])
            checked += 1
        self.assertEqual(checked, 65)

    def test_legend_glyphs_are_found_turned_scaled_and_mirrored(self):
        legend, lib = catalogue.legend(), library.load()
        for name in ('plug_valve', 'pump', 'orifice_plate', 'fan', 'diaphragm_seal', 'rupture_disk'):
            f = next(x for x in legend.catalogue['families'] if x['family'] == name)
            q = np.array(f['legend_region'], float)
            c = np.array([q[0] + q[2], q[1] + q[3]]) / 2
            own = [(p.role, s - c, p.filled) for p in legend.paths for s in p.polys
                   if p.box[0] >= q[0] - .8 and p.box[1] >= q[1] - .8 and p.box[2] <= q[2] + .8 and p.box[3] <= q[3] + .8]
            for v in ((0, 1, False), (90, 1, False), (37, 1, False), (200, 1, True), (63, 1.6, True), (0, .7, False)):
                got = inventory.find_components(turned(own, *v), [], lib, legend)
                self.assertIn(name, [x['family'] for x in got], (name, v))


@needs_inputs
class ProjectDrawingTest(unittest.TestCase):
    """Counts on the project drawing. Provisional: no engineer-verified inventory exists yet."""

    @classmethod
    def setUpClass(cls):
        cls.engine = pipeline.detect(str(DRAWING), ocr=False)['candidates']
        cls.before = json.dumps(cls.engine, sort_keys=True, default=str)
        cls.result = inventory.analyse(DRAWING, detections=cls.engine, ocr=True)
        cls.comps = cls.result['components']

    def count(self, kind):
        return dict(Counter(c['family'] for c in self.comps if c['kind'] == kind and c['status'] == 'recognised'))

    def test_engine_result_is_only_read(self):
        self.assertEqual(json.dumps(self.engine, sort_keys=True, default=str), self.before)

    def test_every_engine_classification_is_preserved(self):
        for d in self.engine:
            if d['recognition_status'] == 'classified':
                c = [c for c in self.comps if (c.get('engine') or {}).get('id') == d['id']]
                self.assertEqual([x['family'] for x in c], [d['type'] + '_valve'], d['id'])

    def test_counts(self):
        self.assertEqual(self.count('valve'), {'ball_valve': 24, 'butterfly_valve': 12, 'gate_valve': 7, 'check_valve': 3,
                                               'four_way_valve': 1, 'pressure_safety_valve': 1})
        self.assertEqual(self.count('piping'), {
            'concentric_reducer': 14, 'female_cap': 11, 'flange_pair': 4, 'spectacle_plate': 3, 'strainer': 2, 'blind_flange': 1,
            'weld_cap': 1, 'atmospheric_vent': 1, 'open_discharge': 1, 'rupture_disk': 1})
        self.assertEqual(self.count('instrument'), {
            'discrete_instrument': 42, 'shared_display': 10, 'safety_system': 8, 'interlock': 10, 'solenoid': 4,
            'magnetic_flow_meter': 1, 'diaphragm_seal': 4})
        self.assertEqual(self.count('equipment'), {'pump': 2, 'electric_motor': 2, 'vessel_outline': 1})

    def test_actuated_valves_are_in_the_inventory_and_not_replaceable(self):
        act = [c for c in self.comps if c.get('actuator')]
        self.assertEqual(Counter((c['family'], c['actuator']['type']) for c in act), {
            ('gate_valve', 'pneumatic_cylinder'): 3, ('gate_valve', 'solenoid'): 2, ('gate_valve', 'pneumatic_diaphragm'): 1,
            ('ball_valve', 'pneumatic_diaphragm'): 1, ('four_way_valve', 'solenoid'): 1})
        for c in act:
            self.assertEqual(c['operation'], 'actuated')
            self.assertTrue(c['replacement'].startswith('recognition only'), c['id'])

    def test_only_engine_classified_valves_mention_replacement(self):
        for c in self.comps:
            if not c['replacement'].startswith('recognition only'):
                self.assertEqual(c['engine']['status'], 'classified')
                self.assertIn(c['family'].removesuffix('_valve'), library.load().supported_types)

    def test_valve_numbers(self):
        n = [c for c in self.comps if c['kind'] == 'valve' and c['number']]
        self.assertEqual(len({c['number']['value'] for c in n}), 33)
        self.assertEqual(Counter(c['number']['status'] for c in n), {'verified': 33})

    def test_annotated_copy_never_overwrites_the_drawing(self):
        with self.assertRaises(ValueError):
            annotate.render(DRAWING, self.result, DRAWING)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / 'copy.pdf'
            annotate.render(DRAWING, self.result, out)
            self.assertGreater(out.stat().st_size, 0)


class IdentityRuleTest(unittest.TestCase):
    """The proposed embedded-text rule: every check must pass, and it is not used by the replacement gate."""

    def comp(self, **over):
        n = {'value': '1234', 'rivals': [], 'repeated': False, 'drawn_number_ocr': '1234', 'code_type': 'ball', **over}
        return {'family': 'ball_valve', 'number': n}

    def test_all_checks_are_needed(self):
        self.assertEqual(inventory.identity(self.comp())[0], 'verified')
        for over in ({'rivals': ['x']}, {'repeated': True}, {'drawn_number_ocr': None}, {'code_type': 'gate'}, {'code_type': None}):
            self.assertEqual(inventory.identity(self.comp(**over))[0], 'unverified', over)
        self.assertEqual(inventory.identity(self.comp(drawn_number_ocr='1284'))[0], 'conflict')

    # Revised 2026-12-22 (integration plan step 1, approved by the project owner). The first version banned the text
    # 'recognition.layered' from every file in workbench_ui. Its purpose was to show that the replacement gate does not
    # use the layer-aware inventory, but it also banned the approved read-only connection of the inventory to the
    # workbench pages (workbench_ui/layered_adapter.py). The purpose is unchanged and now checked more strictly:
    # - the text ban stays everywhere it was, now also over demo_correction, with that ONE file permitted;
    # - across all production code, only that file imports the package, and only workbench_ui/state.py imports it;
    # - no production module outside the pages reaches the package through any chain of imports, and inside
    #   workbench_ui every chain passes through state.py (which only starts the run and hands out copies).
    # What the inventory may and may not do at run time is tested in tests/test_workbench_layered.py.
    PERMITTED = 'workbench_ui/layered_adapter.py'
    PACKAGE, ADAPTER, STATE = 'recognition.layered', 'workbench_ui.layered_adapter', 'workbench_ui.state'
    NOT_PRODUCTION = ('tests', 'local_evidence', 'local_ownership', '.venv', '.git', 'recognition/layered')

    def test_the_gate_does_not_use_it(self):
        for f in ROOT.glob('*.py'):
            self.assertNotIn('recognition.layered', f.read_text(), f.name)
        for folder in ('workbench_ui', 'replacement', 'association', 'validation', 'demo_correction'):
            for f in (ROOT / folder).rglob('*.py'):
                if f.relative_to(ROOT).as_posix() != self.PERMITTED:
                    self.assertNotIn('recognition.layered', f.read_text(), str(f))

    @classmethod
    def import_graph(cls):
        """{production module: set of modules it imports}, direct imports only, including `from a import b` as a.b,
        parent packages, and importlib.import_module / __import__ calls with a literal name."""
        import ast
        files = {}
        for f in ROOT.rglob('*.py'):
            rel = f.relative_to(ROOT).as_posix()
            if not any(rel == d or rel.startswith(d + '/') for d in cls.NOT_PRODUCTION):
                files['.'.join(rel[:-3].split('/')).removesuffix('.__init__')] = f
        graph = {}
        for mod, f in files.items():
            pkg = mod.split('.') if f.name == '__init__.py' else mod.split('.')[:-1]
            names = set()
            for n in ast.walk(ast.parse(f.read_text(), str(f))):
                if isinstance(n, ast.Import):
                    names |= {a.name for a in n.names}
                elif isinstance(n, ast.ImportFrom):
                    base = '.'.join((pkg[:len(pkg) - n.level + 1] if n.level else []) + ([n.module] if n.module else []))
                    names |= {base} | {f'{base}.{a.name}' for a in n.names}
                elif isinstance(n, ast.Call) and getattr(n.func, 'attr', getattr(n.func, 'id', None)) in (
                        'import_module', '__import__') and n.args and isinstance(n.args[0], ast.Constant):
                    names.add(str(n.args[0].value))
            parents = {'.'.join(x.split('.')[:i]) for x in names for i in range(1, x.count('.') + 1)}
            graph[mod] = {x for x in names | parents if x in files or x.startswith(cls.PACKAGE)}
        return graph

    def reaching(self, graph, target):
        """Every module with a chain of imports to target (or one of its submodules); safe with import cycles."""
        back = {}
        for m, xs in graph.items():
            for x in xs:
                back.setdefault(x, set()).add(m)
        todo = [x for xs in graph.values() for x in xs if x == target or x.startswith(target + '.')]
        out = set()
        while todo:
            for m in back.get(todo.pop(), ()):
                if m not in out:
                    out.add(m)
                    todo.append(m)
        return out

    def test_only_the_permitted_adapter_imports_it(self):
        g = self.import_graph()
        self.assertIn('backend_workbench', g)
        self.assertIn('replacement.vector_replace', g)
        self.assertEqual({m for m, xs in g.items() if any(x.startswith(self.PACKAGE) for x in xs)}, {self.ADAPTER})
        self.assertEqual({m for m, xs in g.items() if self.ADAPTER in xs}, {self.STATE})

    def test_no_production_module_reaches_it_except_through_the_pages_state(self):
        g = self.import_graph()
        reach = self.reaching(g, self.PACKAGE) | self.reaching(g, self.ADAPTER)
        self.assertIn(self.STATE, reach)                      # the check sees the real chain
        outside = sorted(m for m in reach if not m.startswith('workbench_ui'))
        self.assertEqual(outside, [], 'production modules outside the pages reach the inventory')
        for m in ('workbench_ui.adapter', 'workbench_ui.jobs', 'backend_workbench', 'simulated_demo', 'review',
                  'replacement.vector_replace', 'replacement.ownership_review', 'replacement.template_library',
                  'demo_correction.requests', 'fingerprint', 'recognition.pipeline'):
            self.assertIn(m, g, m)
            self.assertNotIn(m, reach, m)
        # inside workbench_ui every chain passes through state.py: without it, only the adapter itself remains
        cut = {m: xs - {self.STATE} for m, xs in g.items() if m != self.STATE}
        self.assertEqual(self.reaching(cut, self.PACKAGE) | self.reaching(cut, self.ADAPTER), {self.ADAPTER})


if __name__ == '__main__':
    unittest.main()
