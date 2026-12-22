"""Layer-aware work, steps 4 and 5: valve bodies, actuators, relief and multi-port valves."""
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from recognition import library  # noqa: E402
from recognition.layered import bodies  # noqa: E402
from recognition.layered.sheet import Sheet  # noqa: E402

DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
LEGEND = ROOT / 'inputs' / '214THP1-DOINA-PSO-0100-001-02-ISO.pdf'
needs_legend = unittest.skipUnless(LEGEND.exists(), 'project legend required')
needs_inputs = unittest.skipUnless(LEGEND.exists() and DRAWING.exists(), 'project drawing and legend required')

PIPES = [('process', [(-60, 0), (-10, 0)], False), ('process', [(10, 0), (60, 0)], False)]
ENDS = [[(-10, -6), (-10, 6)], [(10, -6), (10, 6)]]


def bowtie(h=6.):
    return [('fittings', [(-10, -h), (-10, h), (10, -h), (10, h), (-10, -h)], False)]


def arrow(tip, back, half=1.6, filled=False):
    """Arrowhead at tip on the line towards back."""
    t, b = np.array(tip, float), np.array(back, float)
    u = (b - t) / np.hypot(*(b - t))
    n = np.array([-u[1], u[0]])
    base = t + 5.5 * u
    q = [t, base + half * n, base - half * n, t]
    return ('fittings', q, filled)


def check(*arrows):
    return [('fittings', e, False) for e in ENDS] + [('fittings', [(-10, -6), (10, 6)], False), *arrows]


def triangle(angle, size=9., base=9.):
    a = np.radians(angle)
    d, n = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
    return ('fittings', [(0, 0), d * size + n * base / 2, d * size - n * base / 2, (0, 0)], False)


def pipe_at(angle, size=9.):
    d = np.array([np.cos(np.radians(angle)), np.sin(np.radians(angle))])
    return ('process', [d * size, d * 50], False)


SPRING = [('fittings', [(0, 0), (0, -14)], False)] + [('fittings', [(-3, y + 1), (3, y - 1)], False) for y in (-6, -9, -12)]
STEM = ('instruments', [(0, 0), (0, -24)], False)


def turned(shapes, angle=0, scale=1., mirror=False, at=(300, 300)):
    a = np.radians(angle)
    M = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]) * scale @ np.diag([1, -1 if mirror else 1])
    return Sheet.from_shapes([(r, np.asarray(p, float) @ M.T + at, f) for r, p, f in shapes])


VARIANTS = [(a, s, m) for a in (0, 37, 90, 200) for s in (.7, 1, 2) for m in (False, True)]


@needs_legend
class BodyRuleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = library.load()

    def found(self, shapes, *v):
        return bodies.find(turned(shapes, *v), self.lib)

    def test_check_valve_with_filled_or_outline_arrowhead(self):
        for filled in (True, False):
            shape = check(arrow((10, 6), (-10, -6), filled=filled)) + PIPES
            for v in VARIANTS:
                got = self.found(shape, *v)
                self.assertEqual([(b['family'], b['status']) for b in got], [('check_valve', 'recognised')], (filled, v))
                self.assertEqual(got[0]['evidence']['arrowhead'], 'filled' if filled else 'outline')

    def test_check_lookalikes_are_not_check_valves(self):
        both = check(arrow((10, 6), (-10, -6)), arrow((-10, -6), (10, 6))) + PIPES
        none = check() + PIPES
        for shape in (both, none):
            self.assertNotIn('check_valve', [b['family'] for b in self.found(shape)])

    def test_triangles_meeting_at_a_point(self):
        cases = {'angle_valve': ((0, 90), []), 'pressure_safety_valve': ((180, 90), SPRING),
                 'three_way_valve': ((0, 90, 180), []), 'pressure_vacuum_relief_valve': ((0, 90, 180), SPRING),
                 'four_way_valve': ((0, 90, 180, 270), [])}
        for family, (angles, extra) in cases.items():
            shape = [triangle(a) for a in angles] + [pipe_at(a) for a in angles] + extra
            for v in VARIANTS:
                got = self.found(shape, *v)
                self.assertEqual([(b['family'], b['status']) for b in got], [(family, 'recognised')], (family, v))

    def test_relief_valve_on_the_instrument_layer(self):
        shape = [('instruments', p, f) for _, p, f in [triangle(180), triangle(90)] + SPRING] + [pipe_at(180), pipe_at(90)]
        self.assertEqual([b['family'] for b in self.found(shape)], ['pressure_safety_valve'])

    def test_two_triangles_at_another_angle_are_nothing(self):
        self.assertEqual(self.found([triangle(0), triangle(60), pipe_at(0)]), [])

    def test_body_without_a_pipe_is_unconfirmed(self):
        self.assertEqual([(b['family'], b['status']) for b in self.found(bowtie())], [('gate_valve', 'unconfirmed')])


@needs_legend
class ActuatorTest(unittest.TestCase):
    TYPES = {
        'pneumatic_cylinder': [STEM, ('instruments', [(-7, -20), (7, -20), (7, -34), (-7, -34), (-7, -20)], False),
                               ('instruments', [(-7, -27), (7, -27)], False)],
        'pneumatic_diaphragm': [STEM, ('instruments', [(-8, -24), (8, -24)], False),
                                ('instruments', [(8 * np.cos(t), -24 - 8 * np.sin(t)) for t in np.linspace(0, np.pi, 17)], False)],
        'manual': [STEM, ('instruments', [(-6, -24), (6, -24)], False)],
    }

    @classmethod
    def setUpClass(cls):
        cls.lib = library.load()

    def test_body_and_actuator_are_reported_separately(self):
        for name, parts in self.TYPES.items():
            for v in VARIANTS:
                sheet = turned(bowtie() + PIPES + parts, *v)
                got = bodies.find(sheet, self.lib)
                self.assertEqual([b['family'] for b in got], ['gate_valve'], (name, v))
                self.assertEqual((bodies.actuator(sheet, got[0]) or {}).get('type'), name, (name, v))

    def test_unknown_shape_on_a_stem_is_reported(self):
        sheet = turned(bowtie() + PIPES + [STEM, ('instruments', [(-7, -24), (7, -24), (5, -33), (-5, -33), (-7, -24)], False)])
        self.assertEqual(bodies.actuator(sheet, bodies.find(sheet, self.lib)[0])['type'], 'unidentified')

    def test_solenoids_joined_to_a_four_way_valve(self):
        angles = (0, 90, 180, 270)
        boxes = [{'box': [330, 292, 345, 307]}, {'box': [330, 400, 345, 415]}]
        wire = ('signals', [(9, 0), (30, 0)], False)
        sheet = turned([triangle(a) for a in angles] + [pipe_at(90), pipe_at(270), wire])
        body = bodies.find(sheet, self.lib)[0]
        self.assertEqual(body['family'], 'four_way_valve')
        self.assertEqual(bodies.linked_solenoids(sheet, body, boxes), boxes[:1])
        no_wire = turned([triangle(a) for a in angles] + [pipe_at(90), pipe_at(270)])
        self.assertEqual(bodies.linked_solenoids(no_wire, body, boxes), [])

    def test_plain_valve_has_no_actuator(self):
        sheet = turned(bowtie() + PIPES)
        self.assertIsNone(bodies.actuator(sheet, bodies.find(sheet, self.lib)[0]))


@needs_inputs
class ProjectDrawingTest(unittest.TestCase):
    """Provisional benchmark (48 bodies), not an engineer-verified inventory."""

    @classmethod
    def setUpClass(cls):
        cls.lib, cls.sheet = library.load(), Sheet(DRAWING)
        cls.found = bodies.find(cls.sheet, cls.lib)

    def test_body_counts(self):
        self.assertEqual(dict(Counter(b['family'] for b in self.found)),
                         {'ball_valve': 24, 'butterfly_valve': 12, 'gate_valve': 7, 'check_valve': 3, 'four_way_valve': 1,
                          'pressure_safety_valve': 1})
        self.assertEqual({b['status'] for b in self.found}, {'recognised'})

    def test_every_control_valve_has_a_body_and_an_actuator(self):
        """The engine rejects these seven as 'actuated valve body'; here each is reported, never as a manual valve."""
        from recognition import pipeline
        rejected = [c for c in pipeline.detect(str(DRAWING), self.lib, ocr=False)['candidates']
                    if c['type'] == 'actuated_valve_body']
        self.assertEqual(len(rejected), 7)
        for c in rejected:
            b = min(self.found, key=lambda b: np.hypot(*(b['center'] - c['center'])))
            self.assertLess(np.hypot(*(b['center'] - c['center'])), 1)
            self.assertIsNotNone(bodies.actuator(self.sheet, b), c['id'])
        self.assertEqual(sum(bodies.actuator(self.sheet, b) is not None for b in self.found), 7)


if __name__ == '__main__':
    unittest.main()
