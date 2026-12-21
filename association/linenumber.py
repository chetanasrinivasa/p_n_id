"""Line-number and valve-label parsing.

The parser is an interface so the other team's Milestone 1 line-number parser can be plugged in later
(`set_parser`). The built-in parser implements the format given in the PSM (214THP1-SPINM-PSM-1000,
Annex 1 "Line numbering identification in P&ID"):

    FLUID-SIZE"-CLASS-UNIT.SEQUENCE[-SUFFIX...]      e.g. QCR-24"-AD01JR-FA00.3511-HC

Rules:
- the raw text is kept unchanged; normalisation is recorded step by step and only covers notation
  (two single quotes written for the inch mark), never values;
- nothing is corrected against the PSM: an unknown fluid or class is reported by validation (P2C), not here;
- 'XX' (size not yet defined in the drawing) parses with size None and an explicit issue.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from typing import Protocol

SIZE = r'(?:\d+(?:-\d+/\d+)?|\d+/\d+|XX)'
_LINE = re.compile(r'^(?P<fluid>[A-Z]{2,4})-(?P<size>' + SIZE + r')(?P<inch>"|)-(?P<cls>[A-Z]{2}\d{2}[A-Z0-9]{2})-'
                   r'(?P<unit>[A-Z0-9]{4})\.(?P<seq>\d{1,5})(?P<suffix>(?:-[A-Z]{2})*)$')
SUFFIXES = {'HC': 'heat conservation insulation', 'PP': 'personal protection', 'ST': 'steam tracing and insulation',
            'ET': 'electrical tracing and insulation', 'SR': 'stress relieved'}
LOOKS_LIKE_LINE = re.compile(r'^[A-Z]{2,4}-(?:' + SIZE + r')(?:"|\'\'|”)?-')
_VALVE_CODE = re.compile(r'^(?P<size>' + SIZE + r')(?:"|\'\'|”)(?P<code>[A-Z]{2}[0-9X]{4})-(?P<num>\d{4})?$')
_NUMBER = re.compile(r'^\d{4}$')
REDUCER = re.compile(r'^(?P<a>' + SIZE + r')(?:"|\'\'|”)?/(?P<b>' + SIZE + r')(?:"|\'\'|”)?$')
# PSM "VALVE ID READING KEY": second letter of the valve ID is the valve type
VALVE_ID_TYPE = {'B': 'ball', 'C': 'flanged ball', 'E': 'flanged check', 'D': 'diaphragm', 'G': 'gate',
                 'F': 'butterfly', 'H': 'pinch', 'K': 'knife gate', 'I': 'sight glass', 'Y': 'y strainer',
                 'N': 'needle', 'P': 'plug', 'R': 'check', 'T': 'trap', 'V': 'globe',
                 'X': 'special valve or blind flange'}


@dataclass
class ParsedLine:
    raw: str
    normalized: str | None
    valid_format: bool
    fluid: str | None = None
    size_in: str | None = None
    piping_class: str | None = None
    plant_unit: str | None = None
    sequence: str | None = None
    suffixes: list = field(default_factory=list)
    normalization: list = field(default_factory=list)
    issues: list = field(default_factory=list)
    parser: str = 'builtin-psm-annex1'

    def as_dict(self):
        return asdict(self)


class LineNumberParser(Protocol):
    def parse(self, raw: str) -> ParsedLine: ...


def _normalize(raw):
    steps, s = [], raw.strip()
    if s != raw:
        steps.append('surrounding whitespace removed')
    for a, b, why in (("''", '"', "two single quotes read as inch mark"), ('”', '"', 'typographic inch mark')):
        if a in s:
            s = s.replace(a, b)
            steps.append(why)
    return s, steps


class BuiltinParser:
    name = 'builtin-psm-annex1'

    def parse(self, raw: str) -> ParsedLine:
        s, steps = _normalize(raw)
        m = _LINE.match(s)
        if not m:
            return ParsedLine(raw, None, False, normalization=steps, issues=['does not match PSM Annex 1 format'],
                              parser=self.name)
        issues = []
        size = m['size']
        if size == 'XX':
            size = None
            issues.append("nominal size not defined in drawing ('XX')")
        elif not m['inch']:
            issues.append('inch mark missing')
        suffixes = [x for x in m['suffix'].split('-') if x]
        unknown = [x for x in suffixes if x not in SUFFIXES]
        if unknown:
            issues.append(f'suffix not in PSM Annex 1 list: {unknown}')
        return ParsedLine(raw, s, True, m['fluid'], size, m['cls'], m['unit'], m['seq'], suffixes, steps, issues,
                          self.name)


_parser: LineNumberParser = BuiltinParser()


def set_parser(parser: LineNumberParser):
    """Plug in another implementation (e.g. Milestone 1) with the same parse(raw) -> ParsedLine contract."""
    global _parser
    _parser = parser


def parse_line(raw: str) -> ParsedLine:
    return _parser.parse(raw)


def is_line_candidate(text: str) -> bool:
    return bool(LOOKS_LIKE_LINE.match(text.strip()))


def parse_valve_label(parts):
    """Valve label from its text pieces, e.g. ['24"AF5316-', '4300'] -> size, valve ID code, number, type key.
    The type letter is decoded with the PSM valve ID reading key; it is reported, not trusted over the symbol."""
    texts = [p.strip() for p in parts if p and p.strip()]
    out = {'raw': texts, 'size_in': None, 'valve_code': None, 'valve_number': None, 'code_type': None,
           'number_candidates': []}
    nums = []
    for t in texts:
        s, _ = _normalize(t)
        m = _VALVE_CODE.match(s)
        if m:
            out['size_in'] = None if m['size'] == 'XX' else m['size']
            out['valve_code'] = m['code']
            out['code_type'] = VALVE_ID_TYPE.get(m['code'][1])
            if m['num']:
                nums.append(m['num'])
        elif _NUMBER.match(s):
            nums.append(s)
    # every number in the label region is kept (P3A, H-06): competing numbers are not resolved by order
    out['number_candidates'] = sorted(set(nums))
    out['valve_number'] = nums[0] if len(set(nums)) == 1 else None
    if len(set(nums)) > 1:
        out['number_conflict'] = sorted(set(nums))
    return out


def size_value(size):
    """'1-1/2' -> 1.5, '24' -> 24.0, None/'XX' -> None."""
    if not size or size == 'XX':
        return None
    total = 0.0
    try:
        for part in size.split('-'):
            if '/' in part:
                a, b = part.split('/')
                total += float(a) / float(b)
            else:
                total += float(part)
    except (ValueError, ZeroDivisionError):
        return None   # not a size (never a guess, never an exception that stops the analysis)
    return total if total > 0 else None
