"""Neutral, independently specified ownership fixtures (P4 Phase 2A/2B, finding C-01).

Nothing here is derived from customer documents or from the code under test:

* The symbols are drawn from explicitly stated geometry: a butterfly with two end strokes, a stem and a filled body
  disc; a ball and a gate with bow-tie diagonals. The proportions are invented. The project legend is not read.
* Every painted path has a fixture ID and an EXPECTED ROLE, decided here from how the fixture was constructed:
    symbol     drawn as part of the valve symbol; may be in a deletion manifest
    protected  unrelated geometry (other objects, marks, annotations); must never be deleted
    pipe       pipe runs meeting the symbol at its ports; must never be deleted
  The expected deletion set is exactly the `symbol` paths.
* Page coordinates are computed here from the frame definition (centre, axis angle, port spacing W along the axis,
  end-stroke length H across it): page = centre + x*W*u + y*H*n, with u = (cos a, sin a) and n = (-sin a, cos a)
  in PyMuPDF page coordinates (y down). The frame handed to the code under test is built independently from the
  same centre, angle, W and H.
* The content stream is written by hand, one marked-content block per path, so the painted paths and their order
  are known exactly. Paths are identified in the parser's output by exact page geometry (`identify`), not by
  anything the ownership code returns.

Canonical coordinates: x along the pipe axis and y across it, in units of W and H; the symbol envelope is
|x| <= 0.5, |y| <= 0.5.
"""
from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import fitz
import numpy as np

PAGE_W, PAGE_H = 1900.0, 1200.0
CENTER = (900.0, 600.0)
W, H = 20.0, 12.0                 # port spacing and end-stroke length (points); neutral, invented
DISC_R = 0.16 * W                 # butterfly / globe body disc radius (points)
RING_R = 0.18 * W                 # ball body ring radius (points)
LINE_W = 0.48
SYMBOL_LAYER, PIPE_LAYER, OTHER_LAYER = 'VALVES', 'PIPES', 'ANNOTATION'


@dataclass
class FPath:
    id: str
    role: str                     # 'symbol' | 'protected' | 'pipe'
    subpaths: list                # list of point lists, canonical (space='c') or local points (space='pt')
    filled: bool = False
    closed: bool = False
    layer: str | None = SYMBOL_LAYER
    space: str = 'c'
    ctm: tuple | None = None      # optional PDF 'cm' matrix wrapping this path (user -> PDF space)
    wrap: tuple = ()              # optional (prefix, suffix) raw operators around the path, e.g. a clip


@dataclass
class Fixture:
    name: str
    paths: list
    vtype: str = 'butterfly'
    angle_deg: float = 0.0
    w: float = W
    h: float = H
    prefix: bytes = b''
    suffix: bytes = b''
    post: object = None           # callable(doc, page) for structural variants (e.g. a Form XObject)
    note: str = ''
    expect: str = 'exact'         # 'exact': deletion set == symbol paths; 'refuse': refusal required;
                                  # 'exact_or_refuse': either is acceptable, never a protected path
    meta: dict = field(default_factory=dict)

    @property
    def symbol_ids(self):
        return {p.id for p in self.paths if p.role == 'symbol'}

    @property
    def protected_ids(self):
        return {p.id for p in self.paths if p.role != 'symbol'}


# ----------------------------------------------------------------------------------------------- geometry

def axes(angle_deg):
    a = np.radians(angle_deg)
    return np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])


def to_page(fx: Fixture, pts, space='c'):
    u, n = axes(fx.angle_deg)
    P = np.asarray(pts, float).reshape(-1, 2)
    if space == 'c':
        P = P * np.array([fx.w, fx.h])
    return np.asarray(CENTER) + P[:, :1] * u + P[:, 1:] * n


def circle(r_pt, k=48, cx=0.0, cy=0.0):
    t = np.linspace(0, 2 * np.pi, k, endpoint=False)
    return [(cx + r_pt * np.cos(a), cy + r_pt * np.sin(a)) for a in t]


def rect_c(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def frame_args(fx: Fixture):
    """The candidate description given to the code under test (same numbers, independent construction)."""
    return {'center': list(CENTER), 'angle_deg': fx.angle_deg, 'scale': {'port_spacing': fx.w, 'end_length': fx.h}}


# ----------------------------------------------------------------------------------------------- symbols

def butterfly(prefix='', layer=SYMBOL_LAYER, disc_r=DISC_R, stem=((-.25, -.45), (.25, .45))):
    return [FPath(f'{prefix}end_left', 'symbol', [[(-.5, -.5), (-.5, .5)]], layer=layer),
            FPath(f'{prefix}end_right', 'symbol', [[(.5, -.5), (.5, .5)]], layer=layer),
            FPath(f'{prefix}stem', 'symbol', [list(stem)], layer=layer),
            FPath(f'{prefix}disc', 'symbol', [circle(disc_r)], filled=True, closed=True, layer=layer, space='pt')]


def bowtie(prefix='', layer=SYMBOL_LAYER):
    return [FPath(f'{prefix}end_left', 'symbol', [[(-.5, -.5), (-.5, .5)]], layer=layer),
            FPath(f'{prefix}end_right', 'symbol', [[(.5, -.5), (.5, .5)]], layer=layer),
            FPath(f'{prefix}diag_1', 'symbol', [[(-.5, -.5), (.5, .5)]], layer=layer),
            FPath(f'{prefix}diag_2', 'symbol', [[(-.5, .5), (.5, -.5)]], layer=layer)]


def ball(prefix='', layer=SYMBOL_LAYER):
    return bowtie(prefix, layer) + [FPath(f'{prefix}ring', 'symbol', [circle(RING_R) + [circle(RING_R)[0]]],
                                          layer=layer, space='pt')]


def pipes(layer=PIPE_LAYER):
    return [FPath('pipe_left', 'pipe', [[(-3.5, 0), (-.5, 0)]], layer=layer),
            FPath('pipe_right', 'pipe', [[(.5, 0), (3.5, 0)]], layer=layer)]


def symbol(vtype):
    return {'butterfly': butterfly, 'gate': bowtie, 'ball': ball}[vtype]()


# ----------------------------------------------------------------------------------------------- PDF

def _num(v):
    s = f'{v:.4f}'.rstrip('0').rstrip('.')
    return s if s not in ('-0', '') else '0'


def _pdf(pt):
    return pt[0], PAGE_H - pt[1]


def write(fx: Fixture, out_dir=None) -> Path:
    """Write the fixture as a one-page PDF (hand-written content stream). Returns the file path."""
    doc = fitz.open()
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    layers = sorted({p.layer for p in fx.paths if p.layer})
    names = {name: f'L{i}' for i, name in enumerate(layers)}
    ocg = {name: doc.add_ocg(name) for name in layers}
    parts = [fx.prefix]
    for p in fx.paths:
        ops = []
        for sp in p.subpaths:
            P = to_page(fx, sp, p.space)
            Q = [_pdf(q) for q in P]
            if p.ctm is not None:
                a, b, c, d, e, f = p.ctm
                M = np.linalg.inv(np.array([[a, b, 0], [c, d, 0], [e, f, 1]], float))
                Q = [tuple((np.array([x, y, 1.0]) @ M)[:2]) for x, y in Q]
            ops.append(f'{_num(Q[0][0])} {_num(Q[0][1])} m')
            ops += [f'{_num(x)} {_num(y)} l' for x, y in Q[1:]]
            if p.closed:
                ops.append('h')
        paint = 'f' if p.filled else 'S'
        body = f'{LINE_W} w 0 0 0 RG 0 0 0 rg\n' + '\n'.join(ops) + f'\n{paint}\n'
        if p.ctm is not None:
            body = 'q ' + ' '.join(_num(v) for v in p.ctm) + ' cm\n' + body + 'Q\n'
        if p.wrap:
            body = p.wrap[0] + '\n' + body + p.wrap[1] + '\n'
        if p.layer:
            body = f'/OC /{names[p.layer]} BDC\n' + body + 'EMC\n'
        parts.append(body.encode())
    parts.append(fx.suffix)
    x = doc.get_new_xref()
    doc.update_object(x, '<<>>')
    doc.update_stream(x, b''.join(parts))
    doc.xref_set_key(page.xref, 'Contents', f'{x} 0 R')
    if layers:
        props = '<<' + ' '.join(f'/{names[n]} {ocg[n]} 0 R' for n in layers) + '>>'
        res = doc.xref_get_key(page.xref, 'Resources')
        if res[0] == 'xref':
            doc.xref_set_key(int(res[1].split()[0]), 'Properties', props)
        else:
            doc.xref_set_key(page.xref, 'Resources', f'<</Properties {props}>>')
    if fx.post:
        fx.post(doc, page)
    d = Path(out_dir or tempfile.mkdtemp(prefix='tenova_ownfix_'))
    path = d / f'{fx.name}.pdf'
    doc.save(path)
    doc.close()
    return path


def expected_page_geometry(fx: Fixture):
    """{fixture id: list of (K,2) page-coordinate arrays} as drawn (closing point appended for closed paths)."""
    out = {}
    for p in fx.paths:
        subs = []
        for sp in p.subpaths:
            P = to_page(fx, sp, p.space)
            if p.closed:
                P = np.vstack([P, P[:1]])
            subs.append(P)
        out[p.id] = subs
    return out


def identify(fx: Fixture, objs, tol=0.01):
    """Map parsed path objects (with .subpaths in page coordinates, .filled and .clip) to fixture IDs.

    A parsed object matches a fixture path when the paint (filled or not) and the exact page geometry agree
    (within `tol` points; a duplicated closing point is ignored). Coincident fixture paths (for example a
    duplicate drawn on purpose) are assigned in the order they were written, which is the order of the
    hand-written content stream; parsed objects are taken in their stream order (stream index, byte offset).
    Clip-only objects are not painted paths and are not identified. Returns {id(obj): fixture id or None}."""
    exp = expected_page_geometry(fx)
    filled = {p.id: p.filled for p in fx.paths}

    def norm(subs):
        out = []
        for sub in subs:
            sub = np.asarray(sub, float)
            if len(sub) > 2 and np.allclose(sub[0], sub[-1], atol=tol):
                sub = sub[:-1]
            out.append(sub)
        return out
    E = [(k, norm(v)) for k, v in exp.items()]
    used, found = set(), {}
    for o in sorted(objs, key=lambda o: (getattr(o, 'stream', 0), getattr(o, 'start', 0))):
        if getattr(o, 'clip', False):
            found[id(o)] = None
            continue
        got = norm(o.subpaths)
        hit = None
        for k, subs in E:
            if k in used or filled[k] != bool(o.filled):
                continue
            if len(subs) == len(got) and all(a.shape == b.shape and np.allclose(a, b, atol=tol)
                                             for a, b in zip(subs, got)):
                hit = k
                break
        if hit is not None:
            used.add(hit)
        found[id(o)] = hit
    return found


# ----------------------------------------------------------------------------------------------- battery

def _mark(x0, x1, y0=-.035, y1=.035, layer=SYMBOL_LAYER, mid='mark', filled=True):
    return FPath(mid, 'protected', [rect_c(x0, y0, x1, y1)], filled=filled, closed=True, layer=layer)


def _clip_rect_pdf(x0, y0, x1, y1):
    """Rectangle clip given in page coordinates (y down), emitted in PDF space."""
    return f'q {x0} {PAGE_H - y1} {x1 - x0} {y1 - y0} re W n', 'Q'


def _form_post(paths_fx):
    """Post-processor: draw `paths_fx` (a Fixture) inside a Form XObject shown on the page."""
    def post(doc, page):
        src_path = write(paths_fx)
        with fitz.open(src_path) as src:
            page.show_pdf_page(page.rect, src, 0)
    return post


def battery():
    """Adversarial ownership fixtures. `expect`: 'exact' (deletion set must equal the symbol paths), 'refuse'
    (no deletion set may be proposed), 'exact_or_refuse' (either is acceptable). In every case a protected or pipe
    path in a deletion set is a defect. `meta['mode']` names the failure mode of P4 Phase 2A.4."""
    B, P = butterfly, pipes
    fx = []

    def add(name, paths, mode, expect='exact_or_refuse', **kw):
        fx.append(Fixture(name, paths, expect=expect, meta={'mode': mode}, **kw))

    # clean references
    for vt in ('butterfly', 'ball', 'gate'):
        add(f'clean_{vt}', symbol(vt) + P(), 'reference', 'exact', vtype=vt)

    # C-01: filled marks near the body disc (disc edge at canonical x = 0.16)
    for x0 in (0.155, 0.165, 0.17, 0.18, 0.19, 0.20, 0.22, 0.25, 0.28, 0.30):
        add(f'c01_mark_x{x0:.3f}', B() + P() + [_mark(x0, x0 + .01)], 'C-01 filled mark beside the body')
    add('c01_mark_below', B() + P() + [_mark(-.01, .01, -.33, -.30)], 'C-01 filled mark beside the body')
    add('c01_dot', B() + P() + [FPath('mark', 'protected', [circle(.3, 12, .22 * W, 0)], filled=True, closed=True,
                                      space='pt')], 'C-01 filled mark beside the body')
    add('c01_large_square', B() + P() + [_mark(.20, .26, -.05, .05)], 'C-01 filled mark beside the body')
    add('c01_mark_other_layer', B() + P() + [_mark(.17, .18, layer=OTHER_LAYER)], 'cross-layer geometry')
    add('c01_mark_no_layer', B() + P() + [_mark(.17, .18, layer=None)], 'missing provenance')
    add('c01_mark_other_layer_x0.155', B() + P() + [_mark(.155, .165, layer=OTHER_LAYER)], 'cross-layer geometry')
    add('c01_mark_no_layer_x0.155', B() + P() + [_mark(.155, .165, layer=None)], 'missing provenance')
    add('c01_mark_contiguous_x0.155', [_mark(.155, .165)] + B() + P(), 'C-01 filled mark beside the body')
    add('c01_thin_mark_x0.155', B() + P() + [_mark(.155, .165, -.015, .015)], 'C-01 filled mark beside the body')
    add('c01_mark_on_ball', ball() + P() + [_mark(.20, .21)], 'C-01 filled mark beside the body', vtype='ball')
    add('c01_mark_on_gate', bowtie() + P() + [_mark(.05, .06, .20, .25)], 'C-01 filled mark beside the body',
        vtype='gate')

    # unrelated geometry inside the recognition region
    add('stroke_disjoint_in_bbox', B() + P() + [FPath('mark', 'protected', [[(.25, .35), (.40, .35)]])],
        'unrelated geometry in the bounding box', 'exact')
    add('fill_far_in_bbox', B() + P() + [FPath('mark', 'protected', [[(.25, -.40), (.40, -.40), (.33, -.30)]],
                                               filled=True, closed=True)], 'unrelated geometry in the bounding box')
    add('outlined_rect_beside_disc', B() + P() + [_mark(.17, .18, filled=False)], 'filled versus outlined')
    add('ring_concentric_symbol', B() + P() + [FPath('ring', 'symbol', [circle(DISC_R) + [circle(DISC_R)[0]]],
                                                     space='pt')], 'filled versus outlined')
    add('ring_wrong_radius', B() + P() + [FPath('ring', 'protected', [circle(.25 * W) + [circle(.25 * W)[0]]],
                                                space='pt')], 'filled versus outlined')

    # overlapping components and shared paths
    nb = [FPath(f'nb_{p.id}', 'protected', [[(x + 1.0, y) for x, y in p.subpaths[0]]] if p.space == 'c'
                else [[(x + 1.0 * W, y) for x, y in p.subpaths[0]]], p.filled, p.closed, p.layer, p.space)
          for p in butterfly()]
    add('neighbour_shares_end_stroke', B() + P()[:1] + nb, 'overlapping components')
    nb6 = [FPath(f'nb_{p.id}', 'protected', [[(x + .6, y) for x, y in p.subpaths[0]]] if p.space == 'c'
                 else [[(x + .6 * W, y) for x, y in p.subpaths[0]]], p.filled, p.closed, p.layer, p.space)
           for p in butterfly()]
    add('neighbour_overlaps_envelope', B() + P()[:1] + nb6, 'overlapping components', 'refuse')
    half = B()
    half[0] = FPath('end_left', 'symbol', [[(-.5, -.5), (-.5, 0)]])
    add('pipe_and_end_stroke_one_path', half + [FPath('pipe_left', 'pipe', [[(-3.5, 0), (-.5, 0), (-.5, .5)]],
                                                       layer=SYMBOL_LAYER)] + P()[1:], 'shared paths', 'refuse')
    add('foreign_extension_of_end_stroke', B() + P() + [FPath('mark', 'protected', [[(.5, .5), (.5, 1.5)]])],
        'shared paths', 'refuse')

    # cross-layer and provenance
    add('symbol_split_across_layers', B()[:3] + [FPath('disc', 'symbol', [circle(DISC_R)], filled=True, closed=True,
                                                       layer=OTHER_LAYER, space='pt')] + P(),
        'cross-layer geometry', 'refuse')
    add('duplicate_disc_other_layer', B() + P() + [FPath('dup', 'protected', [circle(DISC_R)], filled=True,
                                                         closed=True, layer=OTHER_LAYER, space='pt')],
        'cross-layer geometry', 'refuse')
    add('symbol_without_layer', butterfly(layer=None) + P(), 'missing provenance', 'refuse')
    add('duplicate_end_stroke', B() + P() + [FPath('dup', 'protected', [[(-.5, -.5), (-.5, .5)]])],
        'ambiguous provenance', 'refuse')

    # fragmented paths
    frag = B()
    frag[0] = FPath('end_left_a', 'symbol', [[(-.5, -.5), (-.5, -.2)]])
    frag += [FPath('end_left_b', 'symbol', [[(-.5, -.2), (-.5, .2)]]),
             FPath('end_left_c', 'symbol', [[(-.5, .2), (-.5, .5)]])]
    add('fragmented_end_stroke', frag + P(), 'fragmented paths', 'exact')
    wedges = [FPath(f'wedge_{k}', 'symbol', [[(0, 0)] + circle(DISC_R, 48)[k * 6:k * 6 + 7]], filled=True,
                    closed=True, space='pt') for k in range(7)]
    wedges.append(FPath('wedge_7', 'symbol', [[(0, 0)] + circle(DISC_R, 48)[42:] + [circle(DISC_R, 48)[0]]],
                        filled=True, closed=True, space='pt'))
    add('fragmented_disc', B()[:3] + wedges + P(), 'fragmented paths', 'exact_or_refuse')
    st = B()
    st[2] = FPath('stem_a', 'symbol', [[(-.25, -.45), (0, 0)]])
    st.append(FPath('stem_b', 'symbol', [[(0, 0), (.25, .45)]]))
    add('fragmented_stem', st + P(), 'fragmented paths', 'exact_or_refuse')

    # transformed and reused geometry
    add('rotated_30', B() + P(), 'transformed geometry', 'exact', angle_deg=30)
    add('scaled_1_5', B(disc_r=DISC_R * 1.5) + P(), 'transformed geometry', 'exact', w=W * 1.5, h=H * 1.5)
    add('drawn_through_uniform_cm', [FPath(p.id, p.role, p.subpaths, p.filled, p.closed, p.layer, p.space,
                                           ctm=(2, 0, 0, 2, 0, 0)) for p in B()] + P(), 'transformed geometry',
        'exact')
    add('non_uniform_cm', [FPath(p.id, p.role, p.subpaths, p.filled, p.closed, p.layer, p.space,
                                 ctm=(2, 0, 0, 1, 0, 0)) for p in B()] + P(), 'transformed geometry', 'refuse')
    add('reused_disc_twice', B() + P() + [FPath('dup', 'protected', [circle(DISC_R)], filled=True, closed=True,
                                                space='pt', ctm=(1, 0, 0, 1, 0, 0))],
        'reused geometry', 'refuse')

    # clipping
    cx, cy = CENTER
    add('clip_containing', [FPath(p.id, p.role, p.subpaths, p.filled, p.closed, p.layer, p.space,
                                  wrap=_clip_rect_pdf(cx - 40, cy - 40, cx + 40, cy + 40)) for p in B()] + P(),
        'clipped paths', 'exact')
    add('clip_cutting_symbol', [FPath(p.id, p.role, p.subpaths, p.filled, p.closed, p.layer, p.space,
                                      wrap=_clip_rect_pdf(cx - 40, cy - 40, cx + 2, cy + 40)) for p in B()] + P(),
        'clipped paths', 'refuse')
    bow = (f'q {cx - 20} {PAGE_H - cy - 15} m {cx + 20} {PAGE_H - cy + 15} l {cx - 20} {PAGE_H - cy + 15} l '
           f'{cx + 20} {PAGE_H - cy - 15} l h W n', 'Q')
    add('clip_bowtie', [FPath(p.id, p.role, p.subpaths, p.filled, p.closed, p.layer, p.space, wrap=bow)
                        for p in B()] + P(), 'clipped paths (P3B-N2)', 'refuse')

    # nested objects
    add('form_xobject_on_page', B() + P(), 'nested PDF objects', 'refuse',
        post=_form_post(Fixture('inner', [FPath('x', 'protected', [[(5, 5), (6, 6)]], layer=None)])))
    add('symbol_inside_form', P(), 'nested PDF objects', 'refuse', post=_form_post(Fixture('inner_sym', B())))

    # component identity (geometry of one type resolved as another)
    add('butterfly_as_ball', B() + P(), 'incorrect component identity', 'refuse', vtype='ball')
    add('ball_as_butterfly', ball() + P(), 'incorrect component identity', 'refuse', vtype='butterfly')
    add('gate_as_ball', bowtie() + P(), 'incorrect component identity', 'refuse', vtype='ball')
    add('ball_as_gate', ball() + P(), 'incorrect component identity', 'refuse', vtype='gate')
    add('butterfly_as_globe', B() + P(), 'incorrect component identity', 'refuse', vtype='globe')

    # P4 Phase 2B additions (categories without a fixture in Phase 2A)
    add('triangulated_disc', B()[:3] + triangulated_disc() + P(), 'fragmented paths', 'exact')
    add('disc_path_with_detached_subpath', B()[:3] + [FPath('disc_and_mark', 'protected',
                                                            [circle(DISC_R), _pt_rect(3.30, -.4, 3.55, .4)],
                                                            filled=True, closed=True, space='pt')] + P(),
        'ambiguous provenance', 'refuse')
    add('mark_sharing_disc_vertex', B() + P() + [FPath('mark', 'protected', [_pt_rect(DISC_R, 0, DISC_R + .3, .4)],
                                                       filled=True, closed=True, space='pt')],
        'C-01 filled mark beside the body')
    add('interleaved_foreign_path', B()[:2] + [FPath('mark', 'protected', [[(.25, .35), (.40, .35)]])] + B()[2:] + P(),
        'ambiguous provenance')
    add('ring_concentric_contiguous', B() + [FPath('ring', 'symbol', [circle(DISC_R) + [circle(DISC_R)[0]]],
                                                   space='pt')] + P(), 'filled versus outlined', 'exact')
    add('c01_mark_rotated_30', B() + P() + [_mark(.155, .165)], 'transformed geometry', angle_deg=30)
    add('c01_mark_scaled_1_5', B(disc_r=DISC_R * 1.5) + P() + [_mark(.155, .165)], 'transformed geometry',
        w=W * 1.5, h=H * 1.5)
    add('c01_mark_fragmented_disc', B()[:3] + wedges + P() + [_mark(.155, .165)], 'fragmented paths')
    add('c01_mark_triangulated_disc', B()[:3] + triangulated_disc() + P() + [_mark(.155, .165)], 'fragmented paths')
    add('globe_with_mark', bowtie() + [FPath('disc', 'symbol', [circle(DISC_R)], filled=True, closed=True,
                                             space='pt')] + P() + [_mark(.155, .165)],
        'C-01 filled mark beside the body', vtype='globe')
    return fx


def _pt_rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def triangulated_disc(r=DISC_R, k=24, groups=4):
    """A disc drawn as a triangle mesh like the project blocks: a fan from rim vertex 0 (every triangle has its
    vertices on the rim, several have no interior vertex), the triangles grouped into `groups` filled paths of several
    subpaths each."""
    rim = circle(r, k)
    tris = [[rim[0], rim[i], rim[i + 1]] for i in range(1, k - 1)]
    per = int(np.ceil(len(tris) / groups))
    return [FPath(f'tri_{g}', 'symbol', tris[g * per:(g + 1) * per], filled=True, closed=True, space='pt')
            for g in range(groups) if tris[g * per:(g + 1) * per]]


def residual_fixtures():
    """Known residual of the Phase 2B model (design section 6): a foreign sliver within DISC_EDGE_TOL_PT of the disc
    edge that shares a disc vertex cannot be told from a disc piece by geometry. Kept out of battery(); its test is an
    expected failure so that the limitation stays visible."""
    sliver = [(DISC_R, 0.0), (DISC_R + .08, 0.0), (DISC_R + .07, .25), (DISC_R - .01, .25)]
    # written contiguously with the symbol (written after the pipes, the stream-contiguity rule refuses it)
    return [Fixture('residual_sub_tolerance_sliver', butterfly() +
                    [FPath('mark', 'protected', [sliver], filled=True, closed=True, space='pt')] + pipes(),
                    expect='exact_or_refuse', meta={'mode': 'residual (design section 6)'})]
