"""Component inventory of one drawing page from the layer-aware passes, beside the engine's own result.

    python -m recognition.layered.inventory DRAWING.pdf OUT.json [--annotate OUT.png] [--no-ocr]

The engine result (pipeline.detect) is only read and linked. It is never changed, and nothing returned here is an input to
replacement: every component says so in 'replacement'."""
from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

from recognition import library as libmod

from . import bodies, catalogue, families, text
from .sheet import Sheet

FAIL = {'F.C.': 'fail_closed', 'F.O.': 'fail_open', 'F.L.': 'fail_last'}
TAGGED_FITTINGS = ('strainer', 'spectacle_plate')      # fittings that carry a valve-style number


def _within(p, box, pad=0.):
    return box[0] - pad <= p[0] <= box[2] + pad and box[1] - pad <= p[1] <= box[3] + pad


def _tag(texts):
    """['YZV', '130501'] -> 'YZV-130501' (function letters over a loop number)."""
    f = next((t for t in texts if re.fullmatch(r'[A-Z]{1,5}', t)), None)
    n = next((t for t in texts if re.fullmatch(r'\d{4,6}[A-Z]?', t)), None)
    return f'{f}-{n}' if f and n else None


def _valves(sheet, lib, items, letters, bubbles):
    out = bodies.find(sheet, lib)
    S = sheet.segments(sheet.profile.search('actuator'))
    for b in out:
        read = lambda lo, hi: families.letter_in(S, lo, hi, letters)
        b['actuator'] = bodies.actuator(sheet, b, read) if b['pass'] == 'valve_body' else None
        if bodies.sensing_line(sheet, b):
            b['evidence']['body'], b['family'] = b['family'], 'pressure_regulator'
        c, w = np.asarray(b['center']), b['width']
        near = [(np.hypot(*(text._centre(t['ink'] or t['rect']) - c)), t['text']) for t in items if t['text'] in FAIL]
        d, t = min(near, default=(1e9, None))
        b['fail_position'] = FAIL[t] if b['actuator'] and d < 1.2 * w else None
        tags = {}
        for far, _ in bodies.leader_ends(sheet, b):
            for q in bubbles:
                r = (q['box'][2] - q['box'][0]) / 2
                if abs(np.hypot(*(far - q['center'])) - r) < 1.5 and _tag(q['evidence']['text']):
                    tags[_tag(q['evidence']['text'])] = q
        b['instrument_tags'] = sorted(tags)
        b['operation'] = 'actuated' if b['actuator'] else 'self_acting' if b['family'] in (
            'check_valve', bodies.RELIEF, bodies.PV_RELIEF) else 'manual_or_unmarked'
    return out


def _piping(sheet, plain):
    prof = sheet.profile
    P, S = sheet.by_role(prof.search('piping')), sheet.segments(prof.search('piping'))
    C = sheet.segments(prof.connect('piping'), filled=True)
    if not P:                                                   # expansion joints may be drawn on the equipment layer
        return families.expansion_joints(sheet.by_role(('equipment',)))
    plates = families.spectacle_plates(P)
    found = plates + families.strainers(S) + families.reducers(S, C) + families.open_boxes(P, S, C) + \
        families.weld_caps(P, C) + families.chevrons(P, S, C) + families.flanges(P, C, plates)
    for role in ('fittings', 'equipment'):
        joints = families.expansion_joints(sheet.by_role((role,)))
        found = joints + [x for x in found if not any(_within(x['center'], j['box']) for j in joints)]
    return [x for x in found if not any(x is not o and _within(x['center'], o['box']) for o in plain)]


def find_components(sheet, items, lib, legend):
    """All passes on one sheet, with one fixed precedence. -> list of components (no numbers yet)."""
    letters = legend.letters()
    hexes = [h for r in ('fittings', 'instruments') for h in families.hexagons(sheet, r, items, text.inside)]
    caps = [x for role in sheet.profile.search('equipment') for x in families.capsules(sheet, role, letters)]
    boxes = [x for x in families.instruments(sheet, items, letters, text.inside)
             if not any(_within(x['center'], m['box']) for m in caps)] + hexes
    bubbles = [i for i in boxes if i['family'] == 'discrete_instrument']
    valves = _valves(sheet, lib, items, letters, bubbles)
    for v in valves:
        q = bodies.linked_solenoids(sheet, v, [b for b in boxes if b['family'] == 'solenoid']) \
            if v['pass'] == 'multiport' and not v['actuator'] else []
        if q:
            B = np.array([x['box'] for x in q])
            v.update(operation='actuated', actuator={'type': 'solenoid', 'stem_length': None, 'detail': f'{len(q)} solenoid(s), joined by a line',
                                                     'box': [*B[:, :2].min(0), *B[:, 2:].max(0)], 'parts': [x['box'] for x in q]})
    glyphs = families.by_glyph(sheet, legend)
    # precedence: a certain valve body, then a complete legend glyph, then an uncertain body
    valves = [v for v in valves if v['status'] != 'ambiguous' or
              not any(_within(v['center'], g['box']) for g in glyphs + hexes)]
    acts = [{'box': b} for v in valves if v['actuator'] for b in v['actuator'].get('parts', [v['actuator']['box']])]
    taken = [v['box'] for v in valves + acts] + [b['box'] for b in boxes] + \
        [m['box'] for m in caps if m['family'] == 'electric_motor']
    glyphs = [g for g in glyphs if not any(_within(g['center'], b) for b in taken)]
    valves += [{**g, 'actuator': None, 'fail_position': None, 'instrument_tags': [], 'operation': None}
               for g in glyphs if g['kind'] == 'valve']
    piping = _piping(sheet, valves + glyphs + acts) + [g for g in glyphs if g['kind'] == 'piping']
    instr = boxes + [g for g in glyphs if g['kind'] == 'instrument']
    equip = [g for g in glyphs if g['kind'] == 'equipment']
    equip += [x for x in caps if not any(_within(x['center'], g['box']) for g in equip)]
    for i in instr:
        if i['family'] == 'solenoid':
            i['evidence']['role'] = 'valve actuator' if any(
                v['actuator'] and v['actuator']['type'] == 'solenoid' and any(
                    _within(i['center'], b, 1) for b in v['actuator'].get('parts', [v['actuator']['box']]))
                for v in valves) else 'separate'
        if i['family'] in ('discrete_instrument', 'shared_display', 'safety_system'):
            i['tag'] = _tag(i['evidence']['text'])
    comps = []
    for kind, group in (('valve', valves), ('piping', piping), ('instrument', instr), ('equipment', equip)):
        for n, x in enumerate(sorted(group, key=lambda x: (round(x['center'][1]), x['center'][0])), 1):
            comps.append({**x, 'kind': kind, 'id': f'p{sheet.page_no + 1}-{kind}-{n:03d}'})
    return comps


def analyse(pdf, page_no=0, detections=None, lib=None, ocr=True):
    t0 = time.perf_counter()
    lib, legend = lib or libmod.load(), catalogue.legend()
    sheet = Sheet(pdf, page_no)
    applicable = {k for k, v in sheet.coverage['passes'].items() if v['applicable']}
    items = text.read(pdf, sheet)
    comps = find_components(sheet, items, lib, legend)

    # numbers: one label, one symbol, over every component that can carry a tag
    labs = [l for l in text.labels(items) if l['number']]
    pairs, nominal = text.associate(labs, [(c['id'], c['center']) for c in comps if c['kind'] == 'valve'])
    placed = {id(v['label']) for v in pairs.values()}
    others = [(c['id'], c['box']) for c in comps if c['family'] in TAGGED_FITTINGS]
    pairs.update(text.nearest([l for l in labs if id(l) not in placed], others))
    drawn = text.ocr_check(pdf, labs, page_no) if ocr else [None] * len(labs)
    seen = {id(l): d for l, d in zip(labs, drawn)}
    repeats = Counter(v['label']['number'] for v in pairs.values())
    for c in comps:
        c['number'] = None
        if c['id'] in pairs:
            p = pairs[c['id']]
            l, d = p['label'], seen[id(p['label'])]
            c['number'] = {'value': l['number'], 'text': l['text'], 'code': l['code'], 'size_in': l['size_in'],
                           'code_type': l['code_type'], 'direction': l['direction'], 'rivals': p['rivals'],
                           'offset_error': p['offset_error'], 'label_box': [round(float(v), 1) for v in l['box']],
                           'drawn_number_ocr': d['read'] if d else None, 'repeated': repeats[l['number']] > 1}
            c['number']['status'], c['number']['checks'] = identity(c)
    placed = {id(v['label']) for v in pairs.values()}
    _link(comps, detections)
    legend_names = {f['family']: f for f in legend.catalogue['families']}
    for c in comps:
        f = legend_names[c['family']]
        c['in_legend'] = not (f.get('note') or '').startswith('NOT IN THE LEGEND')
        e = c.get('engine')
        base = c['family'].removesuffix('_valve')
        c['replacement'] = ('type supported: eligibility is decided by the existing engine and its checks'
                            if e and e['status'] == 'classified' and e['type'] == base and base in lib.supported_types and
                            not c.get('actuator') else 'recognition only: not supported for replacement')
    return {'version': 'layered-1', 'page': page_no, 'layers': sheet.coverage, 'passes_run': sorted(applicable),
            'components': [_plain(c) for c in comps],
            'labels': {'offset_measured': nominal, 'with_number': len(labs),
                       'not_placed': [{'text': l['text'], 'box': [round(float(v), 1) for v in l['box']]}
                                      for l in labs if id(l) not in placed]},
            'strings': len(items), 'seconds': round(time.perf_counter() - t0, 2)}


def identity(c):
    """Checks for an embedded-text number. 'verified' needs all of them; a missing check never counts as passed.
    This is a PROPOSAL for a later eligibility rule. It is not used by the replacement gate."""
    n = c['number']
    expected = {'ball_valve': 'ball', 'butterfly_valve': 'butterfly', 'gate_valve': 'gate', 'globe_valve': 'globe',
                'check_valve': 'check'}.get(c['family'])
    code = (n['code_type'] or '').lower()
    checks = {'one_label_one_symbol': not n['rivals'], 'number_used_once': not n['repeated'],
              'drawn_number_agrees': n['drawn_number_ocr'] == n['value'],
              'code_agrees_with_symbol': bool(expected and code and expected in code)}
    if n['drawn_number_ocr'] and n['drawn_number_ocr'] != n['value']:
        return 'conflict', checks
    return ('verified' if all(checks.values()) else 'unverified'), checks


def _link(comps, detections):
    """Attach the engine candidate at the same place (read only)."""
    if detections is None:
        return
    for c in comps:
        c['engine'] = None
        if c['kind'] != 'valve':
            continue
        near = [d for d in detections if np.hypot(d['center'][0] - c['center'][0], d['center'][1] - c['center'][1]) <= 3]
        if near:
            rank = {'classified': 0, 'ambiguous': 1, 'rejected_lookalike': 2, 'unknown': 3}
            d = min(near, key=lambda d: rank[d['recognition_status']])
            c['engine'] = {'id': d['id'], 'type': d['type'], 'status': d['recognition_status'],
                           'valve_number_ocr': d['valve_number']}


def _plain(x):
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items() if k not in ('axis', 'bars')}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    if isinstance(x, np.ndarray):
        return [round(float(v), 2) for v in x]
    if isinstance(x, (np.floating, float)):
        return round(float(x), 2)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def legend_coverage(result):
    """For every legend family: is there a pass for it, was it found here, can it be replaced."""
    found = Counter(c['family'] for c in result['components'] if c['status'] == 'recognised')
    acts = Counter(c['actuator']['type'] for c in result['components'] if c.get('actuator'))
    acts.update(Counter(c['fail_position'] for c in result['components'] if c.get('fail_position')))
    supported = {f'{t}_valve' for t in libmod.load().supported_types}
    rows = []
    for f in catalogue.load()['families']:
        n = (acts if f['kind'] == 'actuator' else found)[f['family']]
        rows.append({'family': f['family'], 'label': f['label'], 'kind': f['kind'],
                     'in_legend': not (f.get('note') or '').startswith('NOT IN THE LEGEND'), 'method': f['method'],
                     'recognition': 'no pass' if f['method'] in catalogue.NO_PASS else 'pass available',
                     'found_on_drawing': n,
                     'replacement': 'supported type' if f['family'] in supported else 'not supported',
                     'note': f.get('note')})
    return rows


def main(argv):
    pdf, out = argv[0], argv[1]
    from recognition import pipeline
    det = pipeline.detect(pdf, ocr='--no-ocr' not in argv)['candidates']
    res = analyse(pdf, detections=det, ocr='--no-ocr' not in argv)
    res['legend_coverage'] = legend_coverage(res)
    Path(out).write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(Counter(f"{c['family']}/{c['status']}" for c in res['components']), indent=1))
    if '--annotate' in argv:
        from .annotate import render
        render(pdf, res, argv[argv.index('--annotate') + 1])


if __name__ == '__main__':
    main(sys.argv[1:])
