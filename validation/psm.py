"""Piping System Material (PSM) reader and line-number check.

Reads the actual PSM Word document (214THP1-SPINM-PSM-1000) locally with the standard library:
- "PIPING CLASS AND FLUID INDEX" tables: which fluid codes each piping class serves;
- "PIPING CLASS AND FLUIDS INDEX - APPLICATION RANGE" tables: size ranges.

Size ranges are recorded with their provenance, because the tables state them unevenly:
- 'explicit': the size cell is on the fluid's own row (or vertically merged into it);
- 'class_level': the fluid's row is empty and only the class's first-row range precedes it;
- 'ambiguous': the fluid's row is empty but an explicit sub-range (e.g. drains 1/2"-2") precedes it in the same
  class block, so it is unclear which range applies.
A class serving a fluid is never assumed to apply at every diameter: only an explicit range can give a mismatch.
Operating conditions are not checked (the drawing gives none).

Extraction completeness (P3A, finding H-07): a missing or unrecognised fluid index, or blocks that could not
be read, are not evidence that a fluid or class is absent. Negative conclusions ('fluid code not in the PSM',
'class not in the PSM', 'fluid not permitted in class') are authoritative MISMATCH only when the fluid index
was extracted completely; otherwise REVIEW_REQUIRED (incomplete) or NOT_EVALUATED (nothing recognised).
Positive conclusions need the actual extracted row.
"""
from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from association.linenumber import size_value

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
CLASS = re.compile(r'^A[A-Z]\d{2}[A-Z]{2}$')
FLUID = re.compile(r'^[A-Z]{1,4}$')
_SIZE = re.compile(r'(\d+(?:[-\s]\d+/\d+)?|\d+/\d+)\s*["”″]?\s*[-–]\s*(\d+(?:[-\s]\d+/\d+)?|\d+/\d+)\s*["”″]?')


def _cell_text(tc):
    return ' '.join(''.join(t.text or '' for t in p.iter(W + 't')) for p in tc.iter(W + 'p')).strip()


def _tables(path):
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read('word/document.xml'))
    out = []
    for tbl in root.iter(W + 'tbl'):
        rows = []
        for tr in tbl.findall(W + 'tr'):
            cells, col = {}, 0
            for tc in tr.findall(W + 'tc'):
                pr = tc.find(W + 'tcPr')
                span, vm = 1, None
                if pr is not None:
                    gs = pr.find(W + 'gridSpan')
                    span = int(gs.get(W + 'val')) if gs is not None else 1
                    v = pr.find(W + 'vMerge')
                    vm = (v.get(W + 'val') or 'continue') if v is not None else None
                cells[col] = (_cell_text(tc), vm)   # keyed by logical cell position: rows of merged
                col += 1                            # sub-tables use different grid spans for the same columns
            rows.append(cells)
        out.append(rows)
    return out


def parse_size_range(text):
    for u, f in (('½', '1/2'), ('¼', '1/4'), ('¾', '3/4'), ('\u00a0', ' ')):
        text = text.replace(u, f)
    m = _SIZE.search(text)
    if not m:
        return None
    a, b = (size_value(x.replace(' ', '-')) for x in m.groups())
    return (a, b) if a is not None and b is not None else None


@dataclass
class PSM:
    document: str
    classes: dict = field(default_factory=dict)   # class -> {'fluids': {code: {...}}, 'rev', 'pages'}
    ranges: dict = field(default_factory=dict)    # (class, fluid) -> {'range', 'source', 'row'}
    issues: list = field(default_factory=list)
    index_issues: list = field(default_factory=list)   # problems affecting the fluid index (negative claims)
    index_tables: int = 0

    @property
    def completeness(self):
        if not self.classes:
            return 'unrecognised'
        return 'incomplete' if self.index_issues else 'complete'

    def fluids(self):
        return sorted({f for c in self.classes.values() for f in c['fluids']})

    def classes_for(self, fluid):
        return sorted(c for c, v in self.classes.items() if fluid in v['fluids'])


def load(path):
    path = Path(path)
    psm = PSM(path.name)
    for ti, rows in enumerate(_tables(path)):
        head = ' '.join(t for r in rows[:4] for t, _ in r.values())
        if 'FLUID CODE' in head and 'CLASS' in head:
            psm.index_tables += 1
            _fluid_index(psm, ti, rows)
        elif 'L I N E' in head and 'Piping Class' in head:
            _application_range(psm, ti, rows)
    if not psm.classes:
        psm.issues.append('no PIPING CLASS AND FLUID INDEX table recognised')
        psm.index_issues.append('no PIPING CLASS AND FLUID INDEX table recognised')
    return psm


def _fluid_index(psm, ti, rows):
    block = []

    def flush():
        cls = [r[0][0] for r in block if CLASS.match(r.get(0, ('', None))[0])]
        if len(cls) != 1:
            if block:
                msg = (f'fluid index table {ti}: block without a unique class '
                       f'({[r.get(1, ("",))[0] for r in block]})')
                psm.issues.append(msg)
                psm.index_issues.append(msg)
            return
        c = psm.classes.setdefault(cls[0], {'fluids': {}, 'source': f'PSM fluid index (table {ti})'})
        for r in block:
            code = r.get(1, ('', None))[0]
            if FLUID.match(code):
                c['fluids'][code] = {'category': r.get(2, ('',))[0], 'description': r.get(3, ('',))[0],
                                     'service': r.get(4, ('',))[0]}
            if CLASS.match(r.get(0, ('', None))[0]):
                c['rev'], c['pages'] = r.get(5, ('',))[0], r.get(6, ('',))[0]
    for r in rows[1:]:
        if not any(t for t, _ in r.values()):
            flush()
            block = []
        else:
            block.append(r)
    flush()


def _application_range(psm, ti, rows):
    # column positions from the third header row ('SIZE', ..., 'Code', 'Description')
    hdr = next((r for r in rows[:8] if any(t.startswith('SIZE') for t, _ in r.values())
                and any(re.search(r'\bCode\b', t) for t, _ in r.values())), None)
    if hdr is None:
        hdr = next((r for r in rows[:8] if any(t == 'Code' for t, _ in r.values())), None)
    if hdr is None:
        psm.issues.append(f'application range table {ti}: header not recognised')
        return
    code_col = next(k for k, (t, _) in hdr.items() if re.search(r'\bCode\b', t))
    size_col = next((k for k, (t, _) in hdr.items() if t.startswith('SIZE')), 1)
    cls, class_range, sub, prev_size = None, None, None, None
    for r in rows:
        c0, vm0 = r.get(0, ('', None))
        if CLASS.match(c0):
            cls, class_range, sub, prev_size = c0, None, None, None
        if cls is None:
            continue
        code = re.split(r'[\s(]', r.get(code_col, ('', None))[0].strip() or ' ')[0]   # 'LS (3) (4)' -> 'LS'
        stext, svm = r.get(size_col, ('', None))
        rng = parse_size_range(stext) if stext else None
        if rng and CLASS.match(c0):
            class_range = rng
        if not FLUID.match(code):
            if rng and svm != 'continue':
                prev_size = rng
            continue
        if rng:
            source = 'explicit'
            if not CLASS.match(c0):
                sub = rng
        elif svm == 'continue' and prev_size:
            rng, source = prev_size, 'explicit'
        elif sub is not None:
            rng, source = None, 'ambiguous'
        elif class_range:
            rng, source = class_range, 'class_level'
        else:
            source = 'missing'
        prev_size = rng or prev_size
        key = (cls, code)
        entry = {'range': rng, 'source': source, 'table': ti,
                 'row': ' | '.join(t for _, (t, _) in sorted(r.items()) if t)[:200],
                 'class_range': class_range}
        if key in psm.ranges and psm.ranges[key]['range'] != rng:
            psm.ranges[key]['conflict'] = entry
        else:
            psm.ranges.setdefault(key, entry)


def check_line(psm: PSM, parsed: dict):
    """PSM evidence for one parsed line number. Outcome per check: COMPLIANT, MISMATCH, REVIEW_REQUIRED,
    NOT_EVALUATED; overall is the most severe authoritative result."""
    checks = []
    fluid, cls, size = parsed.get('fluid'), parsed.get('piping_class'), size_value(parsed.get('size_in'))
    if not parsed.get('valid_format'):
        return {'status': 'NOT_EVALUATED', 'checks': [{'check': 'line number format', 'status': 'NOT_EVALUATED',
                                                        'detail': 'line number not parsed'}]}
    known_fluids = psm.fluids()
    comp = psm.completeness
    if comp == 'unrecognised':
        return {'status': 'NOT_EVALUATED', 'completeness': comp, 'checks': [
            {'check': 'PSM fluid index', 'status': 'NOT_EVALUATED',
             'detail': 'no fluid index could be extracted from the PSM: fluid and class cannot be assessed '
                       '(an extraction failure is not a prohibition)'}]}

    def negative(detail):   # absence is only evidence when the index was read completely
        if comp == 'complete':
            return 'MISMATCH', detail
        return 'REVIEW_REQUIRED', (detail + f'; the PSM fluid index was extracted incompletely '
                                            f'({len(psm.index_issues)} block(s) not read), so absence is not proof')
    st, det = ('COMPLIANT', f"{fluid}: served by {', '.join(psm.classes_for(fluid))}") if fluid in known_fluids \
        else negative(f'{fluid}: not in any extracted PSM fluid index')
    checks.append({'check': 'fluid code known in PSM', 'status': st, 'detail': det})
    st, det = ('COMPLIANT', cls) if cls in psm.classes else negative(f'{cls}: not in the extracted PSM fluid index')
    checks.append({'check': 'piping class known in PSM', 'status': st, 'detail': det})
    if fluid in known_fluids and cls in psm.classes:
        ok = fluid in psm.classes[cls]['fluids']
        st = 'COMPLIANT' if ok else negative('')[0]
        checks.append({'check': 'fluid permitted in piping class', 'status': st,
                       'detail': f"{fluid} in {cls}: " + ('listed' if ok else
                                                          f"not listed; PSM classes for {fluid}: "
                                                          f"{', '.join(psm.classes_for(fluid))}"
                                                          + ('' if comp == 'complete' else
                                                             '; index extracted incompletely, absence is not proof')),
                       'source': psm.classes[cls].get('source')})
        r = psm.ranges.get((cls, fluid))
        if size is None:
            checks.append({'check': 'size within application range', 'status': 'NOT_EVALUATED',
                           'detail': 'line size not defined in drawing'})
        elif r is None:
            checks.append({'check': 'size within application range', 'status': 'REVIEW_REQUIRED',
                           'detail': f'no application-range row for {fluid} in {cls}'})
        elif r['source'] in ('ambiguous', 'missing') or 'conflict' in r:
            checks.append({'check': 'size within application range', 'status': 'REVIEW_REQUIRED',
                           'detail': f"range for {fluid} in {cls} is {r['source']} in the PSM table"
                                     + (' (conflicting rows)' if 'conflict' in r else ''), 'source_row': r['row']})
        else:
            lo, hi = r['range']
            inside = lo - 1e-9 <= size <= hi + 1e-9
            if r['source'] == 'explicit':
                status = 'COMPLIANT' if inside else 'MISMATCH'
            else:   # class-level range only: never an authoritative mismatch
                status = 'COMPLIANT' if inside else 'REVIEW_REQUIRED'
            checks.append({'check': 'size within application range', 'status': status,
                           'detail': f"{parsed.get('size_in')}\" vs {lo:g}\"-{hi:g}\" ({r['source'].replace('_', ' ')} "
                                     f"range for {fluid} in {cls})", 'source_row': r['row'],
                           'source': f"PSM application range (table {r['table']})"})
    checks.append({'check': 'operating conditions', 'status': 'NOT_EVALUATED',
                   'detail': 'no operating conditions on the drawing'})
    order = ['MISMATCH', 'REVIEW_REQUIRED', 'COMPLIANT', 'NOT_EVALUATED']
    status = next((s for s in order if any(c['status'] == s for c in checks)), 'NOT_EVALUATED')
    return {'status': status, 'completeness': comp, 'checks': checks}
