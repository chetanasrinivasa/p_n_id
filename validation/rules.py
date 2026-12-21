"""Engineering rule model and rule extraction from specification PDFs.

Extraction (this module) is separate from deterministic execution (execute.py). Two formats are read:
- the multi-rule valve selection table: one row per rule, columns
  Rule ID | Valve ID | Line number | Fluid | Piping class | Size (in) | Duty | Required valve type | Priority | Exceptions;
- the original single-rule demonstration specification (engine.read_spec), converted to one rule.
'-' or an empty cell means "any". Every rule keeps its source (document, revision, page, section, table row).
Rows that cannot be parsed are reported as extraction issues and are never executed.

P3A:
- Sizes are parsed strictly (H-04): integers, decimals, fractions and mixed fractions such as 1-1/2 are
  single sizes; ranges ('18-24', '1-1/2 - 2-1/2', '1 to 2', '<=2') are split only where both sides are
  valid sizes. Zero denominators, non-positive and inverted ranges are extraction issues, never a guess.
- A failed row is retained with its provenance AND the selectors that could be read (`partial_rule`), so
  execution can tell whether it may apply (H-05). A table whose header looks like a requirement table but
  does not match the supported columns is reported as an unrecognised layout (`partial_rule` None: may
  apply anywhere). `completeness` distinguishes complete from incomplete extraction.
- The stated drawing scope is extracted; whether it covers a given drawing is decided outside (run.py).
- Provenance defaults to 'unverified' (M-04). 'synthetic fixture' only for the supplied synthetic files
  (registered by SHA-256), 'self-declared synthetic' when the document says so. Nothing is labelled a
  customer requirement without an affirmative source assertion, which this PoC does not have.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import fitz

from association.linenumber import parse_line, size_value

VALVE_TYPES = ('butterfly', 'ball', 'globe', 'gate', 'check', 'plug', 'needle', 'diaphragm', 'knife gate')
COLUMNS = ('Rule ID', 'Valve ID', 'Line number', 'Fluid', 'Piping class', 'Size (in)', 'Duty',
           'Required valve type', 'Priority', 'Exceptions')
_SIZE_TOKEN = re.compile(r'^(?:(?P<w>\d+)-(?P<n>\d+)/(?P<d>\d+)|(?P<fn>\d+)/(?P<fd>\d+)|(?P<num>\d+(?:\.\d+)?|\.\d+))$')
_SEP = re.compile(r'\s*(?:to|–|—|-)\s*')
REGISTRY = Path(__file__).resolve().parents[1] / 'specs' / 'synthetic' / 'REGISTRY.json'


@dataclass
class Rule:
    rule_id: str
    required_type: str
    valve_ids: list | None = None
    line: str | None = None
    fluid: str | None = None
    piping_class: str | None = None
    size_min: float | None = None
    size_max: float | None = None
    duty: str | None = None
    exceptions: list = field(default_factory=list)
    priority: int | None = 0
    source: dict = field(default_factory=dict)
    synthetic: bool = True

    def as_dict(self):
        return asdict(self)

    def scope_text(self):
        parts = []
        if self.valve_ids:
            parts.append('valve ' + ', '.join(self.valve_ids))
        if self.line:
            parts.append(f'line {self.line}')
        if self.fluid:
            parts.append(f'fluid {self.fluid}')
        if self.piping_class:
            parts.append(f'class {self.piping_class}')
        lo, hi = self.size_min, self.size_max
        if lo is not None and hi is not None:
            parts.append(f'size {lo:g}"' if lo == hi else f'size {lo:g}"–{hi:g}"')
        elif hi is not None:
            parts.append(f'size ≤ {hi:g}"')
        elif lo is not None:
            parts.append(f'size ≥ {lo:g}"')
        if self.duty:
            parts.append(f'duty {self.duty}')
        s = ' · '.join(parts) or 'all valves'
        return s + (f" (except {', '.join(self.exceptions)})" if self.exceptions else '')


@dataclass
class RuleSet:
    document: str
    revision: str | None
    title: str
    synthetic: bool
    sha256: str
    rules: list
    issues: list = field(default_factory=list)
    format: str = 'multi-rule table'
    drawing_scope: str | None = None
    provenance: str = 'unverified'
    tables: dict = field(default_factory=dict)

    @property
    def completeness(self):
        if self.format == 'unrecognised':
            return 'unrecognised'
        return 'complete' if not self.issues else 'incomplete'

    def as_dict(self):
        d = {k: v for k, v in asdict(self).items() if k not in ('rules', 'issues')}
        d['issues'] = [{k: (v.as_dict() if isinstance(v, Rule) else v) for k, v in i.items()} for i in self.issues]
        return {**d, 'rules': [r.as_dict() for r in self.rules], 'completeness': self.completeness}


def _any(v):
    v = (v or '').strip()
    return None if v in ('', '-', '–', 'any', 'Any', 'ANY') else v


class SizeError(ValueError):
    pass


def _size_token(t):
    """One nominal size: 24, 0.75, 3/4, 1-1/2. Raises SizeError."""
    m = _SIZE_TOKEN.match(t)
    if not m:
        raise SizeError(f"'{t}' is not a nominal size")
    if m['w'] is not None:
        if int(m['d']) == 0:
            raise SizeError(f"zero denominator in '{t}'")
        v = int(m['w']) + int(m['n']) / int(m['d'])
    elif m['fn'] is not None:
        if int(m['fd']) == 0:
            raise SizeError(f"zero denominator in '{t}'")
        v = int(m['fn']) / int(m['fd'])
    else:
        v = float(m['num'])
    if v <= 0:
        raise SizeError(f"non-positive size '{t}'")
    return v


def parse_size(text):
    """(min, max) in inches; (None, None) for 'any'. Raises SizeError for anything not understood."""
    t = _any(text)
    if t is None:
        return None, None
    t = t.replace('"', '').replace('”', '').replace('″', '').replace('in', '').strip()
    for u, f in (('½', '1/2'), ('¼', '1/4'), ('¾', '3/4')):
        t = t.replace(u, f)
    for op, side in (('<=', 'max'), ('≤', 'max'), ('>=', 'min'), ('≥', 'min')):
        if t.startswith(op):
            v = _size_token(t[len(op):].strip())
            return (None, v) if side == 'max' else (v, None)
    t = re.sub(r'\s+', ' ', t)

    def token(x):   # '2 1/2' is the mixed fraction 2-1/2; any other internal space is not a size
        x = x.strip()
        return _size_token(re.sub(r'^(\d+) (\d+/\d+)$', r'\1-\2', x))
    try:
        v = token(t)
        return v, v
    except SizeError as e:
        if 'not a nominal size' not in str(e):   # zero denominator / non-positive: say so
            raise
    splits = []
    for m in _SEP.finditer(t):
        try:
            splits.append((token(t[:m.start()]), token(t[m.end():])))
        except SizeError as e:
            if 'not a nominal size' not in str(e):
                raise
            continue
    if not splits:
        raise SizeError(f"size not understood: '{text}'")
    if len(set(splits)) > 1:
        raise SizeError(f"size range is ambiguous: '{text}' ({' or '.join(f'{a:g}-{b:g}' for a, b in splits)})")
    lo, hi = splits[0]
    if lo > hi:
        raise SizeError(f"inverted size range '{text}'")
    return lo, hi


def _size(text):
    """Backwards-compatible wrapper: (min, max), or (None, None) when not understood."""
    try:
        return parse_size(text)
    except SizeError:
        return None, None


def _required(text):
    t = (text or '').strip().lower().removesuffix(' valve').removesuffix(' valves').strip()
    return t if t in VALVE_TYPES else None


def _headings(page):
    """(y, text) of numbered section headings such as '4.2 Service-based requirements'."""
    out = []
    for b in page.get_text('blocks'):
        line = b[4].strip().split('\n')[0]
        if re.match(r'^\d+(\.\d+)*\s+\S', line):
            out.append((b[1], line))
    return sorted(out)


REQUIREMENT_WORDS = re.compile(r'(?i)\b(rule|valve|required|requirement|priority|exception|type)\b')


def provenance(sha, text):
    try:
        reg = json.loads(REGISTRY.read_text())
    except (OSError, ValueError):
        reg = {}
    if sha in reg:
        return 'synthetic fixture', True
    if 'SYNTHETIC' in text or 'DEMONSTRATION ONLY' in text:
        return 'self-declared synthetic', True
    return 'unverified', False


def extract(path):
    path = Path(path)
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    with fitz.open(path) as doc:
        text = '\n'.join(p.get_text() for p in doc)
        doc_no = re.search(r'Document:\s*(\S+)', text)
        rev = re.search(r'Revision:\s*(\S+)', text)
        scope = re.search(r'Drawing scope:\s*(\S+)', text)
        title = next((l.strip() for l in text.splitlines() if 'Specification' in l), path.name)
        prov, synthetic = provenance(sha, text)
        rules, issues, seen = [], [], set()
        tables = {'recognised': 0, 'unrecognised_requirement_layout': 0, 'other': 0}
        for pno, page in enumerate(doc):
            heads = _headings(page)
            for tab in page.find_tables().tables:
                rows = tab.extract()
                header = [(c or '').replace('\n', ' ').strip() for c in rows[0]] if rows else []
                if header != list(COLUMNS):
                    if REQUIREMENT_WORDS.search(' '.join(header)):
                        tables['unrecognised_requirement_layout'] += 1
                        issues.append({'row': {'document': doc_no.group(1) if doc_no else path.name,
                                               'revision': rev.group(1) if rev else None, 'page': pno + 1,
                                               'section': next((h for y, h in reversed(heads) if y < tab.bbox[1]),
                                                               None),
                                               'table_row': None, 'row_text': ' | '.join(header)},
                                       'problems': [f'unrecognised requirement table layout ({len(rows) - 1} rows, '
                                                    f'columns: {" | ".join(header)}); its rules were not read'],
                                       'partial_rule': None})
                    else:
                        tables['other'] += 1
                    continue
                tables['recognised'] += 1
                section = next((h for y, h in reversed(heads) if y < tab.bbox[1]), None)
                for ri, row in enumerate(rows[1:], 1):
                    cells = dict(zip(COLUMNS, [(c or '').replace('\n', ' ').strip() for c in row]))
                    src = {'document': doc_no.group(1) if doc_no else path.name, 'revision': rev.group(1) if rev else None,
                           'page': pno + 1, 'section': section, 'table_row': ri, 'row_text': ' | '.join(cells.values()),
                           'row_bbox': [round(v, 1) for v in tab.rows[ri].bbox] if ri < len(tab.rows) else None}
                    req = _required(cells['Required valve type'])
                    rid = cells['Rule ID']
                    problems = []
                    if not rid:
                        problems.append('missing rule ID')
                    elif rid in seen:
                        problems.append(f'duplicate rule ID {rid}')
                    if req is None:
                        problems.append(f"unrecognised required valve type '{cells['Required valve type']}'")
                    line = _any(cells['Line number'])
                    if line and not parse_line(line).valid_format:
                        problems.append(f'line number not in PSM format: {line}')
                        line_ok = None
                    else:
                        line_ok = parse_line(line).normalized if line else None
                    try:
                        prio = int(cells['Priority'] or 0)
                    except ValueError:
                        problems.append(f"priority not an integer: {cells['Priority']}")
                        prio = None
                    try:
                        lo, hi = parse_size(cells['Size (in)'])
                        size_ok = True
                    except SizeError as e:
                        problems.append(str(e))
                        lo = hi = None
                        size_ok = False
                    vids = _any(cells['Valve ID'])
                    exc = _any(cells['Exceptions'])
                    rule = Rule(
                        rid or f'(row {ri})', req, [v.strip() for v in re.split(r'[,;]', vids)] if vids else None,
                        line_ok, _any(cells['Fluid']), _any(cells['Piping class']), lo, hi, _any(cells['Duty']),
                        [v.strip() for v in re.split(r'[,;]', re.sub(r'(?i)valves?', '', exc)) if v.strip()] if exc else [],
                        prio, src, synthetic)
                    if problems:
                        # retained with what could be read; an unreadable selector is treated as UNKNOWN, i.e.
                        # the row may apply wherever its readable selectors do not exclude it
                        partial = Rule(**{**rule.__dict__, 'line': line_ok if line is None or line_ok else None})
                        if line and line_ok is None or not size_ok:
                            partial.duty = partial.duty or 'unreadable selector'
                        issues.append({'row': src, 'problems': problems, 'partial_rule': partial})
                        continue
                    seen.add(rid)
                    rules.append(rule)
    if rules or issues:
        return RuleSet(doc_no.group(1) if doc_no else path.name, rev.group(1) if rev else None, title, synthetic, sha,
                       rules, issues, drawing_scope=scope.group(1) if scope else None, provenance=prov, tables=tables)
    return _legacy(path, sha)


def _legacy(path, sha):
    import engine
    try:
        r = engine.read_spec(path)
    except ValueError as e:
        return RuleSet(path.name, None, path.name, False, sha, [], [{'row': None, 'problems': [
            f'no valve selection table and not the single-rule demo format: {e}'], 'partial_rule': None}],
            format='unrecognised')
    rule = Rule(r['rule_id'], r['required_type'], [r['valve_number']], parse_line(r['line_tag']).normalized,
                None, None, None, None, None, [], 100,
                {'document': path.name, 'revision': '01', 'page': r['source_page'], 'section': r['source_section'],
                 'table_row': None, 'row_text': f"{r['valve_number']} -> {r['required_type']} ({r['service']})"},
                r['synthetic'])
    with fitz.open(path) as doc:
        prov, _ = provenance(sha, '\n'.join(p.get_text() for p in doc))
    return RuleSet(path.name, '01', 'Manual Valve Selection Specification (single-rule demo)', True, sha, [rule],
                   [], format='single-rule demo', drawing_scope=r.get('drawing_id'), provenance=prov)


def diff(old: RuleSet, new: RuleSet):
    """Rule-level differences between two revisions (added, removed, changed fields)."""
    a = {r.rule_id: r.as_dict() for r in old.rules}
    b = {r.rule_id: r.as_dict() for r in new.rules}
    changed = {}
    for k in sorted(a.keys() & b.keys()):
        d = {f: (a[k][f], b[k][f]) for f in a[k] if f != 'source' and a[k][f] != b[k][f]}
        if d:
            changed[k] = d
    return {'from': old.revision, 'to': new.revision, 'added': sorted(b.keys() - a.keys()),
            'removed': sorted(a.keys() - b.keys()), 'changed': changed}
