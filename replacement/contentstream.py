"""Minimal PDF content-stream lexer and path interpreter for targeted editing.

The page content is tokenised with byte offsets and interpreted far enough to
know, for every painted path object, its byte span, its geometry in page
coordinates (fitz convention: origin top-left), the graphics state it was
painted with and the optional-content (layer) context it sits in.

Only the operators needed for that are interpreted (q/Q, cm, path construction
and painting, line style, colour, BDC/BMC/EMC, BT/ET, inline images are
skipped). Nothing here modifies a document.

P3A: constructs the interpreter cannot vouch for are recorded rather than
guessed at (`structure` in the end state; page_paths(structure=...)): Form XObject
invocations, inline images (their end is found heuristically), path objects or
operands left open at a content-stream boundary, active clipping paths (per
painted path, `state['clip']`) and nested optional-content blocks
(`state['oc_depth']`). Replacement refuses to edit when any of these could
affect the symbol (replacement/ownership.py).
"""
from __future__ import annotations

import re
import threading
from collections import OrderedDict
from dataclasses import dataclass, field

import numpy as np



class ContentError(ValueError):
    pass


@dataclass
class Token:
    kind: str      # num | name | str | hex | arr_open | arr_close | dict_open | dict_close | op | inline_image
    value: object
    start: int
    end: int


_TOKEN = re.compile(
    rb'(?P<ws>[ \t\r\n\x0c\x00]+)|(?P<comment>%[^\r\n]*)'
    rb'|(?P<name>/[^ \t\r\n\x0c\x00()<>\[\]{}/%]*)'
    rb'|(?P<dopen><<)|(?P<dclose>>>)|(?P<aopen>\[)|(?P<aclose>\])'
    rb'|(?P<num>[+-]?(?:\d+\.?\d*|\.\d+)(?=[ \t\r\n\x0c\x00()<>\[\]{}/%]|$))'
    rb'|(?P<op>[^ \t\r\n\x0c\x00()<>\[\]{}/%]+)'
    rb'|(?P<special>[(<{}])')
_EI = re.compile(rb'\sEI(?=\s|$)')


TOKEN_CACHE_SIZE = 12          # content streams; one TENOVA drawing page has 5 (about 60 MB of tokens)
_TOKENS: OrderedDict = OrderedDict()
_TOKENS_LOCK = threading.Lock()


def tokenize(data: bytes):
    """Tokens with byte offsets. Strings, hex strings and inline images are kept opaque.

    Tokenisation is a pure function of the stream bytes, and verification, re-detection and ownership parse the
    same unchanged streams many times per correction, so results are memoised by the exact bytes (bounded LRU).
    Each call returns a new list; the tokens themselves are never modified by any caller. A stream that fails to
    tokenise is not cached: the error is raised again on every call."""
    key = bytes(data)
    with _TOKENS_LOCK:
        hit = _TOKENS.get(key)
        if hit is not None:
            _TOKENS.move_to_end(key)
            return list(hit)
    toks = _tokenize(key)
    with _TOKENS_LOCK:
        _TOKENS[key] = toks
        _TOKENS.move_to_end(key)
        while len(_TOKENS) > TOKEN_CACHE_SIZE:
            _TOKENS.popitem(last=False)
    return list(toks)


def clear_token_cache():
    with _TOKENS_LOCK:
        _TOKENS.clear()


def _tokenize(data: bytes):
    """Uncached tokenisation (see tokenize)."""
    out = []
    i, n = 0, len(data)
    match = _TOKEN.match
    while i < n:
        m = match(data, i)
        if m is None:
            raise ContentError(f'Unexpected byte {data[i:i + 1]!r} at {i}')
        kind, j = m.lastgroup, m.end()
        if kind in ('ws', 'comment'):
            pass
        elif kind == 'num':
            out.append(Token('num', float(m.group()), i, j))
        elif kind == 'op':
            op = m.group().decode('latin-1')
            if op == 'BI':   # inline image: skip binary data up to EI
                k = data.index(b'ID', j) + 3
                e = _EI.search(data, k)
                if not e:
                    raise ContentError('Unterminated inline image')
                out.append(Token('inline_image', None, i, e.end()))
                j = e.end()
            else:
                out.append(Token('op', op, i, j))
        elif kind == 'name':
            out.append(Token('name', m.group()[1:].decode('latin-1'), i, j))
        elif kind == 'dopen':
            out.append(Token('dict_open', None, i, j))
        elif kind == 'dclose':
            out.append(Token('dict_close', None, i, j))
        elif kind == 'aopen':
            out.append(Token('arr_open', None, i, j))
        elif kind == 'aclose':
            out.append(Token('arr_close', None, i, j))
        else:
            c = m.group()
            if c == b'(':
                depth, j = 1, i + 1
                while j < n and depth:
                    ch = data[j]
                    if ch == 0x5C:   # backslash escape
                        j += 2
                        continue
                    depth += (ch == 0x28) - (ch == 0x29)
                    j += 1
                out.append(Token('str', data[i:j], i, j))
            elif c == b'<':
                j = data.index(b'>', i) + 1
                out.append(Token('hex', data[i:j], i, j))
            else:   # { } (PostScript calculator braces: not used in page content)
                out.append(Token('op', c.decode(), i, j))
        i = j
    return out


PAINT = {'S': (True, False), 's': (True, False), 'f': (False, True), 'F': (False, True), 'f*': (False, True),
         'B': (True, True), 'B*': (True, True), 'b': (True, True), 'b*': (True, True), 'n': (False, False)}
CONSTRUCT = {'m', 'l', 'c', 'v', 'y', 'h', 're'}


@dataclass
class PathObject:
    stream: int                  # index of the content stream in page.get_contents()
    start: int                   # byte span of the whole path object (first construction operand .. paint op)
    end: int
    paint: str
    clip: bool
    subpaths: list               # list of (K, 2) arrays in page coordinates (curves flattened)
    raw_items: list              # construction ops in user space: (op, [floats])
    items: list                  # exact geometry in page coords: ('m'|'l'|'c'|'h', [points]); 're' -> m/l/h
    ctm: np.ndarray              # 3x3 user -> PDF page space at paint time
    oc: str | None               # innermost /OC property name in effect
    state: dict = field(default_factory=dict)

    @property
    def stroked(self):
        return PAINT[self.paint][0]

    @property
    def filled(self):
        return PAINT[self.paint][1]

    def points(self):
        return np.vstack(self.subpaths) if self.subpaths else np.zeros((0, 2))

    def bbox(self):
        p = self.points()
        return (p[:, 0].min(), p[:, 1].min(), p[:, 0].max(), p[:, 1].max()) if len(p) else None


def _mat(a, b, c, d, e, f):
    return np.array([[a, b, 0], [c, d, 0], [e, f, 1]], float)


def _bez(p0, p1, p2, p3, n=8):
    t = np.linspace(0, 1, n + 1)[1:, None]
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3


def interpret(data: bytes, stream_index: int, page_matrix: np.ndarray, initial=None):
    """Return (path_objects, end_state). page_matrix maps PDF page space to fitz page space (3x3).
    `initial` carries graphics/marked-content state across the page's content streams (they are one
    logical stream)."""
    st = dict(initial['state']) if initial else {'ctm': np.eye(3), 'w': 1.0, 'J': 0, 'j': 0, 'd': None,
                                                 'RG': None, 'rg': None, 'CS': None, 'cs': None, 'gs': None,
                                                 'clip': ()}
    stack = list(initial['stack']) if initial else []
    mc = list(initial['mc']) if initial else []
    structure = dict(initial['structure']) if initial and 'structure' in initial else \
        {'do': [], 'inline_images': 0, 'open_at_stream_end': []}
    structure['do'] = list(structure['do'])
    structure['open_at_stream_end'] = list(structure['open_at_stream_end'])
    toks = tokenize(data)
    ops, objs = [], []
    operands, opstart = [], None
    cur, cur_start, cur_items, items, clip = [], None, [], [], False
    pt = None
    sub = None
    for t in toks:
        if t.kind == 'inline_image':
            structure['inline_images'] += 1
            operands, opstart = [], None
            continue
        if t.kind != 'op':
            if opstart is None:
                opstart = t.start
            operands.append(t)
            continue
        op, start = t.value, (opstart if opstart is not None else t.start)
        nums = [o.value for o in operands if o.kind == 'num']
        ops.append((op, start, t.end))

        def to_page(x, y):
            v = np.array([x, y, 1.0]) @ st['ctm'] @ page_matrix
            return v[:2]

        if op in CONSTRUCT:
            if cur_start is None:
                cur_start, cur, cur_items, clip, items = start, [], [], False, []
            cur_items.append((op, nums))
            if op == 'm':
                sub = [to_page(*nums)]
                cur.append(sub)
                items.append(('m', [sub[0]]))
                pt = nums[-2:]
            elif op == 'l':
                sub.append(to_page(*nums))
                items.append(('l', [sub[-1]]))
                pt = nums[-2:]
            elif op in ('c', 'v', 'y'):
                if op == 'c':
                    c1, c2, p3 = nums[0:2], nums[2:4], nums[4:6]
                elif op == 'v':
                    c1, c2, p3 = pt, nums[0:2], nums[2:4]
                else:   # 'y': second control point coincides with the end point
                    c1, c2, p3 = nums[0:2], nums[2:4], nums[2:4]
                P = [to_page(*q) for q in (pt, c1, c2, p3)]
                sub.extend(_bez(*P))
                items.append(('c', P[1:]))
                pt = p3
            elif op == 'h':
                if sub:
                    sub.append(sub[0])
                items.append(('h', []))
            elif op == 're':
                x, y, w, h = nums
                sub = [to_page(x, y), to_page(x + w, y), to_page(x + w, y + h), to_page(x, y + h), to_page(x, y)]
                cur.append(sub)
                items += [('m', [sub[0]])] + [('l', [q]) for q in sub[1:4]] + [('h', [])]
                pt = [x, y]
        elif op in ('W', 'W*'):
            clip = True
        elif op in PAINT:
            if cur_start is not None:
                state = {k: st[k] for k in ('w', 'J', 'j', 'd', 'RG', 'rg', 'CS', 'cs', 'gs', 'clip')}
                state['oc_depth'] = sum(1 for m in mc if m['oc'])
                oc = next((m['oc'] for m in reversed(mc) if m['oc']), None)
                obj = PathObject(stream_index, cur_start, t.end, op, clip,
                                 [np.array(s) for s in cur if len(s)], cur_items, items, st['ctm'].copy(),
                                 oc, state)
                objs.append(obj)
                if clip:   # the clip takes effect for later paths, until the enclosing Q
                    st['clip'] = tuple(st.get('clip', ())) + ((obj.bbox(), _is_rect(items)),)
            cur_start, cur, cur_items, sub = None, [], [], None
        elif op == 'q':
            stack.append(dict(st))
        elif op == 'Q':
            if stack:
                st = stack.pop()
        elif op == 'cm':
            st['ctm'] = _mat(*nums) @ st['ctm']
        elif op == 'w':
            st['w'] = nums[0]
        elif op == 'J':
            st['J'] = nums[0]
        elif op == 'j':
            st['j'] = nums[0]
        elif op == 'd':
            st['d'] = data[start:t.start].strip()
        elif op in ('RG', 'G', 'K', 'SC', 'SCN'):
            st['RG'] = (op, tuple(nums))
        elif op in ('rg', 'g', 'k', 'sc', 'scn'):
            st['rg'] = (op, tuple(nums))
        elif op == 'CS':
            st['CS'] = operands[-1].value if operands else None
        elif op == 'cs':
            st['cs'] = operands[-1].value if operands else None
        elif op == 'gs':
            st['gs'] = operands[-1].value if operands else None
        elif op == 'BDC':
            names = [o.value for o in operands if o.kind == 'name']
            mc.append({'tag': names[0] if names else None,
                       'oc': names[1] if len(names) > 1 and names[0] == 'OC' else None, 'start': start})
        elif op == 'BMC':
            mc.append({'tag': operands[0].value if operands else None, 'oc': None, 'start': start})
        elif op == 'EMC':
            if mc:
                mc.pop()
        elif op == 'Do':
            names = [o.value for o in operands if o.kind == 'name']
            structure['do'].append((stream_index, names[-1] if names else None, start))
        operands, opstart = [], None
    if cur_start is not None or operands:
        structure['open_at_stream_end'].append(stream_index)
    return objs, {'state': st, 'stack': stack, 'mc': mc, 'structure': structure}


def _is_rect(items):
    """Is a clip path one axis-aligned rectangle (in page coordinates)?"""
    pts = [p for op, ps in items if op in ('m', 'l') for p in ps]
    if any(op == 'c' for op, _ in items) or sum(op == 'm' for op, _ in items) != 1 or not 4 <= len(pts) <= 5:
        return False
    P = np.array(pts[:4], float)
    xs, ys = np.unique(np.round(P[:, 0], 3)), np.unique(np.round(P[:, 1], 3))
    return len(xs) == 2 and len(ys) == 2


def page_paths(doc, page, structure=None):
    """All path objects of a page across its content streams (interpreted as one logical stream).
    If `structure` is a dict it receives what the interpreter could not vouch for (see module doc)."""
    pm = np.array([[page.transformation_matrix.a, page.transformation_matrix.b, 0],
                   [page.transformation_matrix.c, page.transformation_matrix.d, 0],
                   [page.transformation_matrix.e, page.transformation_matrix.f, 1]], float)
    objs, carry = [], None
    for i, x in enumerate(page.get_contents()):
        o, carry = interpret(doc.xref_stream(x), i, pm, carry)
        objs.extend(o)
    if structure is not None:
        structure.update(carry['structure'] if carry else {'do': [], 'inline_images': 0, 'open_at_stream_end': []})
        structure['unbalanced_q'] = bool(carry and carry['stack'])
        structure['unclosed_marked_content'] = bool(carry and carry['mc'])
    return objs


def properties(doc, page):
    """/Properties entries of the page's own Resources, resolved through indirect objects:
    {name: xref of the referenced object, or None for a direct (inline) value}. Resources inherited from the page
    tree are not resolved here (replacement refuses them separately)."""
    r = doc.xref_get_key(page.xref, 'Resources/Properties')
    if r[0] not in ('dict', 'xref'):
        return {}
    text = doc.xref_object(int(r[1].split()[0])) if r[0] == 'xref' else r[1]
    out = {}
    for name in dict.fromkeys(re.findall(r'/([^\s/<>\[\]()%{}]+)', text)):
        v = doc.xref_get_key(page.xref, f'Resources/Properties/{name}')
        if v[0] == 'xref':
            out[name] = int(v[1].split()[0])
        elif v[0] == 'dict':
            out[name] = None   # direct dictionary: no object identity
    return out


def oc_layers(doc, page):
    """/Properties name -> OCG name for the page (None when the property is not an OCG, e.g. an OCMD)."""
    ocgs = {x: v['name'] for x, v in doc.get_ocgs().items()}
    return {k: ocgs.get(x) for k, x in properties(doc, page).items()}


def oc_xrefs(doc, page):
    """/Properties name -> object number for the page (identity, not just the layer name); OCMDs included, direct
    dictionaries omitted."""
    return {k: x for k, x in properties(doc, page).items() if x is not None}
