"""Primitive ownership resolution for one recognised valve symbol (P3A, finding C-01).

Recognition says *that* a symbol of a type is present at a frame. It does not
say which vector paths belong to it: P2D removed every path lying inside the
symbol envelope, so an unrelated stroke in the valve body was deleted, and the
verification, fed the same selection, approved the deletion.

This module establishes ownership from the original document, independently of
the editor:

1. Every path touching the symbol envelope is considered, not only those wholly
   inside it.
2. Each one is explained, or not, against a *structural template* of the
   recognised type, in the symbol's local frame (points, x along the pipe axis,
   origin at the centre). The template is the type's semantics as drawn in the
   legend PSO-0100 and its project block variants:

   ===========  =========================================  ===================
   type         linework                                   centre body
   ===========  =========================================  ===================
   ball         end strokes + both bowtie diagonals        stroked ring
   globe        end strokes + both bowtie diagonals        filled disc
   gate         end strokes + both bowtie diagonals        none
   butterfly    end strokes + one straight stem through    filled disc
                the centre (any angle; variants differ)    (+ optional ring)
   ===========  =========================================  ===================

   The body radius is *fitted* (within BODY_RANGE of the port spacing), because
   the project blocks draw the same type with different body sizes, and paths
   may be split, merged or drawn as fill slivers (alternative primitive
   representations). Nothing here counts paths.

3. A path is OWNED only if all of its geometry lies on template ink. A path
   with no geometry on or touching template ink is UNRELATED and preserved, even
   inside the envelope. Anything else (an extra stroke touching or running
   along symbol linework, a fill overlapping the body, two paths drawing the
   same ink, a path partly outside the envelope that shares symbol ink, a
   foreign path crossing the body) makes ownership AMBIGUOUS: OwnershipError,
   and no replacement.
4. The owned set must cover the template: each end stroke and diagonal, the
   stem, the ring and the disc area.
5. Document structure the interpreter cannot vouch for refuses replacement:
   Form XObjects, inline images, paths or operands open at a stream boundary,
   unbalanced q/Q or marked content, nested or unresolved optional content,
   dash patterns, pattern colour spaces, transparency/soft masks, non-uniform
   transformations, and clipping that does not contain the symbol.

The manifest returned here is what the editor removes and what the
verification re-derives from the original file and checks against
(replacement/apply.py). Unrelated paths in the envelope are listed so that
verification can prove each one survived.

P4 Phase 2B (C-01, see P4_PHASE2A_C01_ROOT_CAUSE.md and P4_PHASE2B_OWNERSHIP_DESIGN.md):

- Every examined path ends in one ownership state: ESTABLISHED (owned, with a
  justification record), PROTECTED (preserved), or AMBIGUOUS / SHARED /
  UNSUPPORTED, which refuse. Containment in the recognition region only selects
  what is examined; it never authorises deletion.
- A filled path is a body-disc piece only if it is in the symbol's layer, the
  body fills form ONE partition connected through shared vertices, every vertex
  lies within DISC_EDGE_TOL_PT of a circle fitted robustly to the pieces' rim
  (not the most extreme candidate's radius), the circle is concentric with the
  symbol, and the pieces cover DISC_COVERAGE of it. A fill that fails is
  examined as 'other': preserved if disjoint from the symbol ink, refused if it
  touches it.
- Paths in another optional-content property than the symbol linework are
  never owned. A ring must span the full angle.
- The owned paths must be one contiguous run of painted paths in the content
  stream.
- Residual: geometry within DISC_EDGE_TOL_PT of the disc edge that also shares
  a vertex with the disc partition cannot be told apart by geometry (design
  section 6).
"""
from __future__ import annotations

import re

import numpy as np

from .errors import ReplacementError

TOL_PT = 0.45            # geometric tolerance in points (linework and body fit)
STEP_PT = 0.25           # sampling step along paths and template linework
INTERIOR = 0.45          # canonical: foreign geometry entering |x|,|y| < INTERIOR crosses the body
BODY_RANGE = (0.10, 0.32)  # body radius as a fraction of port spacing
LINE_COVERAGE = 0.95
RING_COVERAGE = 0.95
DISC_COVERAGE = 0.95     # P4 Phase 2B: of the robustly fitted disc (was 0.85 of a disc sized by the largest candidate)
DUPLICATE_FRACTION = 0.5
FILL_OVERLAP = 0.5       # a body fill whose interior is this much covered by other fills is overlaid
# P4 Phase 2B (C-01): disc correspondence. Measured on the real drawing (P4_PHASE2B_OWNERSHIP_DESIGN.md section 3.1):
DISC_EDGE_TOL_PT = 0.10  # no body-fill vertex further than this outside the fitted disc (real maximum 0.076 pt)
MESH_TOL_PT = 0.01       # body-fill subpaths must form one partition connected through shared vertices
RIM_FRACTION = 0.6       # per subpath, vertices at >= this fraction of its largest radius are rim candidates
RING_ANGLE_BINS, RING_MIN_BINS = 36, 35   # a ring must go all the way round

TEMPLATES = {
    'ball': {'lines': 'bowtie', 'body': 'ring'},
    'globe': {'lines': 'bowtie', 'body': 'disc'},
    'gate': {'lines': 'bowtie', 'body': None},
    'butterfly': {'lines': 'stem', 'body': 'disc'},
}

# Ownership states (P4 Phase 2B). Only ESTABLISHED paths may be deleted; AMBIGUOUS, SHARED and UNSUPPORTED refuse.
ESTABLISHED, PROTECTED, AMBIGUOUS, SHARED, UNSUPPORTED = 'Established', 'Protected', 'Ambiguous', 'Shared', 'Unsupported'
STATES = (ESTABLISHED, PROTECTED, AMBIGUOUS, SHARED, UNSUPPORTED)


class OwnershipError(ReplacementError):
    """Ownership of the symbol's primitives cannot be established safely. No replacement.
    `state` is the refusing ownership state, `paths` the path objects responsible and `ledger` the per-path record
    collected up to the refusal. Raised without a state (structure and graphics-state checks), it is UNSUPPORTED."""

    def __init__(self, message, state=UNSUPPORTED, paths=(), ledger=()):
        super().__init__(message)
        self.state = state
        self.paths = list(paths)
        self.ledger = list(ledger)


# --------------------------------------------------------------------------- geometry

def _local(frame, pts):
    c = frame.to_canonical(np.asarray(pts, float).reshape(-1, 2))
    return c * np.array([frame.width, frame.height])


def _densify(poly, step=STEP_PT):
    poly = np.asarray(poly, float)
    if len(poly) < 2:
        return poly
    out = [poly[:1]]
    for a, b in zip(poly[:-1], poly[1:]):
        n = max(1, int(np.ceil(np.hypot(*(b - a)) / step)))
        t = np.linspace(0, 1, n + 1)[1:, None]
        out.append(a + t * (b - a))
    return np.vstack(out)


def samples(obj, frame):
    """Dense samples of a path's geometry in the symbol's local frame (points)."""
    parts = [_densify(_local(frame, sp)) for sp in obj.subpaths if len(sp)]
    return np.vstack(parts) if parts else np.zeros((0, 2))


def _seg_dist(P, A, B):
    """Distance of points P (N,2) to segment AB."""
    d = B - A
    L = float(d @ d)
    t = np.zeros(len(P)) if L == 0 else np.clip((P - A) @ d / L, 0, 1)
    return np.hypot(*(P - (A + t[:, None] * d)).T)


def _poly_dist(P, poly):
    if len(poly) == 1:
        return np.hypot(*(P - poly[0]).T)
    return np.min([_seg_dist(P, a, b) for a, b in zip(poly[:-1], poly[1:])], axis=0)


def template_lines(frame, kind):
    hx, hy = frame.width / 2, frame.height / 2
    lines = {'end_left': (np.array([-hx, -hy]), np.array([-hx, hy])),
             'end_right': (np.array([hx, -hy]), np.array([hx, hy]))}
    if kind == 'bowtie':
        lines['diagonal_1'] = (np.array([-hx, -hy]), np.array([hx, hy]))
        lines['diagonal_2'] = (np.array([-hx, hy]), np.array([hx, -hy]))
    return lines


def _line_dist(P, lines):
    if not len(P):
        return np.zeros(0)
    return np.min([_seg_dist(P, a, b) for a, b in lines.values()], axis=0)


def _straight(S, tol):
    """Is a sample set one straight segment? Returns (A, B) endpoints or None."""
    if len(S) < 2:
        return None
    i, j = np.unravel_index(np.argmax(((S[:, None] - S[None]) ** 2).sum(-1)), (len(S), len(S)))
    A, B = S[i], S[j]
    if np.hypot(*(B - A)) < tol or _seg_dist(S, A, B).max() > tol / 2:
        return None
    return A, B


# --------------------------------------------------------------------------- structure (fail closed)

def _resource(doc, page, category, name):
    """Text of resource `name` in the page's /Resources/<category>, resolved through indirect objects (or None)."""
    v = doc.xref_get_key(page.xref, f'Resources/{category}/{name}')
    if v[0] == 'xref':
        return doc.xref_object(int(v[1].split()[0]))
    return v[1] if v[0] == 'dict' else None


def _extgstate_safe(doc, page, name):
    obj = _resource(doc, page, 'ExtGState', name)
    if obj is None:
        return False, f'ExtGState /{name} not resolved'
    if re.search(r'/SMask\s*(?!/None)\S', obj):
        return False, f'ExtGState /{name} has a soft mask'
    for key in ('CA', 'ca'):
        v = re.search(rf'/{key}\s+([\d.]+)', obj)
        if v and float(v.group(1)) < 1:
            return False, f'ExtGState /{name} is transparent ({key} {v.group(1)})'
    bm = re.search(r'/BM\s*/(\w+)', obj)
    if bm and bm.group(1) not in ('Normal', 'Compatible'):
        return False, f'ExtGState /{name} uses blend mode {bm.group(1)}'
    return True, ''


def _xobject_subtype(doc, page, name):
    v = doc.xref_get_key(page.xref, f'Resources/XObject/{name}/Subtype')
    return v[1].lstrip('/') if v[0] == 'name' else None


def check_page_structure(doc, page, structure):
    """Page-level constructs that make any targeted edit unverifiable. Returns list of problems."""
    problems = []
    if doc.xref_get_key(page.xref, 'Resources')[0] in ('null', 'undefined'):
        problems.append('page resources are inherited, not on the page')
    forms = [n for _, n, _ in structure.get('do', ()) if _xobject_subtype(doc, page, n) != 'Image']
    if forms:
        problems.append(f'{len(forms)} Form XObject invocation(s) (content not interpreted)')
    if structure.get('inline_images'):
        problems.append(f"{structure['inline_images']} inline image(s) (end found heuristically)")
    if structure.get('open_at_stream_end'):
        problems.append('a path or operands continue across a content-stream boundary')
    if structure.get('unbalanced_q'):
        problems.append('unbalanced q/Q save/restore')
    if structure.get('unclosed_marked_content'):
        problems.append('unclosed marked-content block')
    return problems


def check_owned_state(doc, page, owned, frame, oc_xrefs, ocg_xrefs):
    """Graphics state of the owned paths that the replacement cannot reproduce faithfully."""
    problems = []
    if len({o.stream for o in owned}) != 1:
        problems.append('symbol paths are spread over several content streams')
    ocs = {o.oc for o in owned}
    if len(ocs) != 1 or None in ocs:
        problems.append(f'symbol paths are not in exactly one optional-content layer ({sorted(map(str, ocs))})')
    else:
        x = oc_xrefs.get(next(iter(ocs)))
        if x is None or x not in ocg_xrefs:
            problems.append('optional-content property does not resolve to an optional-content group (OCMD or '
                            'direct dictionary)')
    if any(o.state.get('oc_depth', 1) != 1 for o in owned):
        problems.append('nested optional-content blocks')
    for o in owned:
        d = o.state.get('d')
        if d not in (None, b'[] 0', b'[ ] 0', b'[]0'):
            problems.append(f'dash pattern {d!r}')
            break
    for o in owned:
        if any(str(o.state.get(k)) in ('Pattern',) for k in ('CS', 'cs')) or \
                any(isinstance(o.state.get(k), tuple) and o.state[k][0] in ('SCN', 'scn') and
                    o.state.get('CS' if k == 'RG' else 'cs') not in (None, 'DeviceGray', 'DeviceRGB', 'DeviceCMYK')
                    for k in ('RG', 'rg')):
            problems.append('pattern or special colour space')
            break
    for g in sorted({o.state.get('gs') for o in owned if o.state.get('gs')}):
        ok, why = _extgstate_safe(doc, page, g)
        if not ok:
            problems.append(why)
    for o in owned:
        M = o.ctm[:2, :2]
        a, b = M[0], M[1]
        na, nb = np.hypot(*a), np.hypot(*b)
        if na == 0 or nb == 0 or abs(na / nb - 1) > 0.01 or abs(a @ b) > 0.01 * na * nb:
            problems.append('non-uniform or skewed transformation (stroke width would not be preserved)')
            break
    env = frame.search_box(.5 + .25)
    for o in owned:
        for bbox, is_rect in o.state.get('clip', ()):
            if not is_rect or bbox is None or not (bbox[0] <= env[0] and bbox[1] <= env[1]
                                                   and bbox[2] >= env[2] and bbox[3] >= env[3]):
                problems.append('a clipping path that is not a rectangle containing the symbol')
                break
        else:
            continue
        break
    strokes = [o for o in owned if o.stroked and not o.filled]
    if strokes and len({(o.state['w'], o.state['J'], o.state['j'], str(o.state['RG'])) for o in strokes}) != 1:
        problems.append('stroked symbol paths use different stroke properties')
    return problems


# --------------------------------------------------------------------------- resolution

def _raster_fills(objs, frame, R, px=12):
    """Union coverage mask of filled paths (nonzero winding approximated by even-odd per subpath) in a
    (2R x 2R) window at px pixels per point."""
    from PIL import Image, ImageDraw
    n = int(np.ceil(2 * R * px))
    img = Image.new('1', (n, n), 0)
    dr = ImageDraw.Draw(img)
    for o in objs:
        for sp in o.subpaths:
            P = (_local(frame, sp) + R) * px
            if len(P) >= 3:
                dr.polygon([tuple(p) for p in P], fill=1)
    return np.asarray(img, bool), px


def _hidden_fills(objs, frame, R, px=24):
    """Fills whose interior (eroded by one pixel, so shared triangle edges do not count) is mostly covered by
    the other fills: overlaid or duplicated geometry, whose ownership cannot be told from the body's."""
    from PIL import Image, ImageDraw, ImageFilter
    n = int(np.ceil(2 * R * px))
    masks = []
    for o in objs:
        img = Image.new('L', (n, n), 0)
        dr = ImageDraw.Draw(img)
        for sp in o.subpaths:
            P = (_local(frame, sp) + R) * px
            if len(P) >= 3:
                dr.polygon([tuple(p) for p in P], fill=255)
        masks.append((np.asarray(img) > 0, np.asarray(img.filter(ImageFilter.MinFilter(3))) > 0))
    full = np.sum([m for m, _ in masks], axis=0) if masks else None
    out = []
    for i, (m, core) in enumerate(masks):
        if core.sum() < 4:
            continue
        others = (full - m.astype(int)) > 0
        if (core & others).sum() / core.sum() > FILL_OVERLAP:
            out.append(objs[i])
    return out


def _circle_lsq(P):
    A = np.column_stack([2 * P[:, 0], 2 * P[:, 1], np.ones(len(P))])
    (cx, cy, c), *_ = np.linalg.lstsq(A, (P ** 2).sum(1), rcond=None)
    return np.array([cx, cy]), float(np.sqrt(max(0.0, c + cx * cx + cy * cy)))


def fit_disc(parts, rounds=6):
    """Circle through the rim of a set of filled polygons (local frame), robust to a minority of foreign vertices.

    Rim candidates are, per polygon, its vertices at >= RIM_FRACTION of that polygon's largest radius (so a foreign
    shape far out cannot hide the disc's rim). The circle is fitted by algebraic least squares and refitted after
    discarding vertices whose residual exceeds max(3 x median residual, 0.02 pt). Unlike the radius used before
    P4 Phase 2B, the result is not the most extreme candidate. Returns (centre, radius, rim vertices used) or None."""
    rim = []
    for P in parts:
        r = np.hypot(*P.T)
        if len(P) and r.max() > 0:
            rim.append(P[r >= RIM_FRACTION * r.max()])
    if not rim:
        return None
    rim = np.vstack(rim)
    if len(rim) < 3:
        return None
    keep = np.ones(len(rim), bool)
    for _ in range(rounds):
        if keep.sum() < 3:
            return None
        c, R = _circle_lsq(rim[keep])
        res = np.abs(np.hypot(*(rim - c).T) - R)
        new = res <= max(3 * float(np.median(res[keep])), 0.02)
        if (new == keep).all():
            break
        keep = new
    if keep.sum() < 3:
        return None
    c, R = _circle_lsq(rim[keep])
    return c, R, int(keep.sum())


def mesh_components(parts, tol=MESH_TOL_PT):
    """Component label of each polygon in `parts` when polygons sharing a vertex (within tol) are connected."""
    n = len(parts)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    lo = [p.min(0) - tol for p in parts]
    hi = [p.max(0) + tol for p in parts]
    for i in range(n):
        for j in range(i + 1, n):
            if (lo[i] > hi[j]).any() or (lo[j] > hi[i]).any():
                continue
            d = np.hypot(*(parts[i][:, None, :] - parts[j][None, :, :]).transpose(2, 0, 1)).min()
            if d <= tol:
                parent[find(i)] = find(j)
    return [find(i) for i in range(n)]


def _area(P):
    x, y = P[:, 0], P[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def _angle_bins(S, bins=RING_ANGLE_BINS):
    a = np.arctan2(S[:, 1], S[:, 0])
    return int(len(np.unique(((a + np.pi) / (2 * np.pi) * bins).astype(int) % bins)))


def resolve(objs, layers, frame, vtype, exclude_layers=(), tol=TOL_PT):
    """Ownership manifest of the symbol of type `vtype` at `frame`.

    Every path examined ends in one state (P4_PHASE2B_OWNERSHIP_DESIGN.md section 4): ESTABLISHED (owned, with its
    justification), PROTECTED (preserved), or AMBIGUOUS / SHARED / UNSUPPORTED, which raise OwnershipError. Only
    ESTABLISHED paths are returned in 'owned'. Recognition confidence is not an input: the claimed type only names
    the template the paths must correspond to."""
    tpl = TEMPLATES.get(vtype)
    if tpl is None:
        raise OwnershipError(f'No ownership template for symbol type {vtype!r}', UNSUPPORTED)
    W, H = frame.width, frame.height
    hx, hy = W / 2 + tol, H / 2 + tol
    lines = template_lines(frame, tpl['lines'])
    ports = np.array([[-W / 2, 0.0], [W / 2, 0.0]])
    box = frame.search_box(.5 + 2 * tol / min(W, H))
    ledger = []

    def record(o, state, reason, role=None, justification=None):
        ledger.append({'path': o, 'state': state, 'role': role, 'reason': reason, 'justification': justification})

    def refuse(state, msg, paths=()):
        for o in paths:
            record(o, state, msg)
        raise OwnershipError(msg, state, paths, ledger)

    def ambiguous(msg, paths=(), state=AMBIGUOUS):
        refuse(state, f'Ownership ambiguous: {msg}; replacement refused', paths)

    # -- grouping: the recognition region only selects which paths are examined
    inside, partial, excluded = [], [], []
    for o in objs:
        if o.clip or not o.subpaths:
            continue
        bb = o.bbox()
        if bb is None or bb[2] < box[0] or bb[0] > box[2] or bb[3] < box[1] or bb[1] > box[3]:
            continue
        S = samples(o, frame)
        inn = (np.abs(S[:, 0]) <= hx) & (np.abs(S[:, 1]) <= hy)
        if not inn.any():
            continue
        if layers.get(o.oc) in exclude_layers:
            excluded.append(o)
            record(o, PROTECTED, 'in an excluded (text/hatching) layer: never removed')
        elif inn.all():
            inside.append((o, S))
        else:
            partial.append((o, S, inn))

    # -- paths extending beyond the envelope are never removed; they may only meet the symbol at its ports
    crossing, touching = [], []
    for o, S, inn in partial:
        Si = S[inn]
        cn = Si / np.array([W, H])
        if ((np.abs(cn[:, 0]) < INTERIOR) & (np.abs(cn[:, 1]) < INTERIOR)).any():
            crossing.append(o)
            continue
        at_port = np.min([np.hypot(*(Si - p).T) for p in ports], axis=0) <= 2 * tol
        if (_line_dist(Si[~at_port], lines) <= tol).any():
            touching.append(o)
        else:
            record(o, PROTECTED, 'extends beyond the envelope and meets the symbol only at a connection port')
    if crossing:
        refuse(AMBIGUOUS, f'{len(crossing)} path(s) of other objects cross the symbol body '
                          f"({', '.join(sorted({str(layers.get(o.oc)) for o in crossing}))}); "
                          'they cannot be separated safely', crossing)
    if touching:
        refuse(SHARED, f'{len(touching)} path(s) extending beyond the symbol run along or touch its '
                       'linework away from the connection ports: ownership is ambiguous', touching)

    # -- classify wholly-inside paths against the template
    linework, stems, rings, cand_fills, other = [], [], [], [], []
    for o, S in inside:
        r = np.hypot(*S.T)
        if o.filled:
            if tpl['body'] == 'disc' and r.max() <= BODY_RANGE[1] * W + tol:
                cand_fills.append((o, S))
            else:
                other.append((o, S))
            continue
        d_line = _line_dist(S, lines)
        if (d_line <= tol).all():
            linework.append((o, S, float(d_line.max())))
            continue
        seg = _straight(S, tol) if tpl['lines'] == 'stem' else None
        if seg is not None and _seg_dist(np.zeros((1, 2)), *seg)[0] <= tol and \
                np.hypot(*(seg[1] - seg[0])) >= 0.6 * H and abs((seg[1] - seg[0])[1]) > tol:
            stems.append((o, S, seg))
            continue
        closed = len(o.subpaths) == 1 and np.hypot(*(S[0] - S[-1])) <= tol
        if closed and r.max() - r.min() <= 2 * tol and BODY_RANGE[0] * W - tol <= r.mean() <= BODY_RANGE[1] * W + tol \
                and _angle_bins(S) >= RING_MIN_BINS:
            rings.append((o, S, float(r.mean())))
            continue
        other.append((o, S))

    # -- layer membership: the symbol layer is the optional-content property of its stroked template paths; a path in
    #    another property, or in none, is never ESTABLISHED (it is 'other': preserved if disjoint, refused if touching)
    strokes = [g[0] for g in linework + stems + rings]
    if not strokes and not cand_fills:
        raise OwnershipError('No vector paths of the symbol found', AMBIGUOUS, ledger=ledger)
    counts = {}
    for o in strokes or [g[0] for g in cand_fills]:
        counts[o.oc] = counts.get(o.oc, 0) + 1
    symbol_oc = max(counts, key=lambda k: counts[k])
    if symbol_oc is None:
        refuse(UNSUPPORTED, 'symbol paths are not in exactly one optional-content layer ([None]): the symbol has no '
                            'optional-content provenance; replacement refused', strokes)

    def in_layer(group):
        other.extend((g[0], g[1]) for g in group if g[0].oc != symbol_oc)
        return [g for g in group if g[0].oc == symbol_oc]
    n_fills = len(cand_fills)
    linework, stems, rings, cand_fills = in_layer(linework), in_layer(stems), in_layer(rings), in_layer(cand_fills)
    if n_fills and not cand_fills:
        ambiguous('the body fill is not in the optional-content layer of the symbol linework (cross-layer geometry)',
                  [o for o, _ in other if o.filled])

    if tpl['lines'] == 'stem' and len(stems) != 1:
        ambiguous(f'{len(stems)} straight strokes through the centre where the {vtype} has one stem',
                  [g[0] for g in stems])
    if len(rings) > 1:
        ambiguous(f'{len(rings)} concentric rings', [g[0] for g in rings])
    rho_ring = rings[0][2] if rings else None

    # -- body
    fills, disc = [], None
    if tpl['body'] == 'ring':
        if rho_ring is None:
            raise OwnershipError(f'No body ring found for the {vtype}', AMBIGUOUS, ledger=ledger)
    elif tpl['body'] == 'disc':
        r_max = max((float(np.hypot(*S.T).max()) for _, S in cand_fills), default=None)
        if r_max is None or r_max < BODY_RANGE[0] * W:
            raise OwnershipError(f'No filled body disc found for the {vtype}', AMBIGUOUS, ledger=ledger)
        hidden = _hidden_fills([o for o, _ in cand_fills], frame, r_max + 1)
        if hidden:
            ambiguous(f'{len(hidden)} filled path(s) lie on top of other body fills (an extra filled shape on the '
                      'body, or a duplicated fill)', hidden, SHARED)
        fills, disc, detached = _disc_partition(cand_fills, frame, W, tol)
        if detached['shared']:
            ambiguous(f'{len(detached["shared"])} filled path(s) draw both body-disc pieces and detached geometry',
                      detached['shared'], SHARED)
        other.extend(detached['other'])
        if disc is None:
            raise OwnershipError(f'No filled body disc concentric with the {vtype} found (the body fills do not '
                                 'form one disc)', AMBIGUOUS, ledger=ledger)
        if rho_ring is not None and abs(rho_ring - disc['radius']) > 2 * tol:
            ambiguous('a ring that does not outline the body disc', [rings[0][0]])
    elif rings:
        other.extend((o, S) for o, S, _ in rings)
        rings, rho_ring = [], None

    stem = stems[0][2] if stems else None
    disc_c = None if disc is None else np.asarray(disc['centre'])

    def ink_dist(S):
        d = [_line_dist(S, lines)]
        if stem is not None:
            d.append(_seg_dist(S, *stem))
        if rho_ring is not None:
            d.append(np.abs(np.hypot(*S.T) - rho_ring))
        if disc is not None:
            d.append(np.maximum(0, np.hypot(*(S - disc_c).T) - disc['radius']))
        return np.min(d, axis=0)

    preserved = []
    for o, S in other:
        if (ink_dist(S) <= tol).any():
            ambiguous(f'a {"filled" if o.filled else "stroked"} path in layer {layers.get(o.oc)} touches the '
                      f'{vtype} symbol but is not part of it', [o])
        preserved.append(o)
        record(o, PROTECTED, 'no geometry within tolerance of the symbol ink: unrelated, preserved')

    owned_strokes = [(o, S) for o, S, _ in linework] + [(o, S) for o, S, _ in stems] + [(o, S) for o, S, _ in rings]
    owned = [o for o, _ in owned_strokes] + [g[0] for g in fills]
    if not owned:
        raise OwnershipError('No vector paths of the symbol found', AMBIGUOUS, ledger=ledger)

    # -- shared ink: two owned strokes drawing the same ink
    for i, (o, S) in enumerate(owned_strokes):
        for j, (o2, S2) in enumerate(owned_strokes):
            if i == j:
                continue
            ends = np.vstack([s[[0, -1]] for s in (_local(frame, sp) for sp in o2.subpaths)])
            near_end = np.min([np.hypot(*(S - e).T) for e in ends], axis=0) <= 2 * tol
            on = (_poly_dist(S, S2) <= tol / 2) & ~near_end
            if on.mean() >= DUPLICATE_FRACTION:
                ambiguous('two paths draw the same symbol linework (duplicate or overlaid stroke)', [o, o2], SHARED)

    # -- content-stream provenance: the symbol is one contiguous run of painted path objects
    painted = sorted((o for o in objs if not o.clip and o.subpaths), key=lambda o: (o.stream, o.start))
    owned_ids = {id(o) for o in owned}
    idx = [k for k, o in enumerate(painted) if id(o) in owned_ids]
    interleaved = [painted[k] for k in range(idx[0], idx[-1] + 1) if id(painted[k]) not in owned_ids]
    if interleaved:
        ambiguous(f'{len(interleaved)} other painted path(s) are interleaved with the {vtype} symbol paths in the '
                  'content stream (the symbol is not drawn as one unit)', interleaved)

    # -- coverage of the template
    stroke_pts = np.vstack([S for _, S in owned_strokes]) if owned_strokes else np.zeros((0, 2))
    coverage = {}
    for name, (a, b) in lines.items():
        T = _densify(np.array([a, b]))
        coverage[name] = float((_poly_dist(T, stroke_pts) <= tol).mean()) if len(stroke_pts) else 0.0
    if rho_ring is not None:
        th = np.linspace(0, 2 * np.pi, 180, endpoint=False)
        T = rho_ring * np.column_stack([np.cos(th), np.sin(th)])
        coverage['ring'] = float((_poly_dist(T, rings[0][1]) <= tol).mean())
    if disc is not None:
        coverage['disc'] = disc['coverage']
    short = {k: v for k, v in coverage.items()
             if v < {'ring': RING_COVERAGE, 'disc': DISC_COVERAGE}.get(k, LINE_COVERAGE)}
    if short:
        raise OwnershipError('The owned paths do not account for the whole symbol: '
                             + ', '.join(f'{k} {v:.0%}' for k, v in sorted(short.items())), AMBIGUOUS,
                             ledger=ledger)

    # -- ESTABLISHED: every owned path with its justification
    run = [idx[0], idx[-1]]
    common = {'symbol_layer': layers.get(symbol_oc), 'optional_content_property': symbol_oc,
              'contiguous_stream_run': run, 'not_shared': True}

    def justify(o, role, **tests):
        j = {'role': role, 'stream': o.stream, 'span': [o.start, o.end], 'paint': o.paint,
             'layer': layers.get(o.oc), 'evidence': {**common, **{k: _plain(v) for k, v in tests.items()}}}
        record(o, ESTABLISHED, f'{role}: corresponds to the {vtype} template', role, j)
        return j
    established = []
    for o, S, dmax in linework:
        established.append(justify(o, 'linework', template_line_distance_max_pt=round(dmax, 4), tolerance_pt=tol))
    for o, S, seg in stems:
        established.append(justify(o, 'stem', straight=True, length_pt=round(float(np.hypot(*(seg[1] - seg[0]))), 3),
                                   centre_distance_pt=round(float(_seg_dist(np.zeros((1, 2)), *seg)[0]), 4)))
    for o, S, rho in rings:
        r = np.hypot(*S.T)
        established.append(justify(o, 'ring', radius_pt=round(rho, 3), radial_spread_pt=round(float(np.ptp(r)), 4),
                                   angle_bins=f'{_angle_bins(S)}/{RING_ANGLE_BINS}'))
    for o, S, excess, comp in fills:
        established.append(justify(o, 'body_fill', disc_edge_excess_pt=round(excess, 4),
                                   disc_edge_tolerance_pt=DISC_EDGE_TOL_PT, mesh_component=comp,
                                   disc_radius_pt=round(disc['radius'], 3), not_overlaid=True))

    return {
        'type': vtype, 'template': tpl, 'owned': owned,
        'roles': {id(o): r for r, group in (('linework', linework), ('stem', stems), ('ring', rings),
                                             ('body_fill', fills)) for o, *_ in group},
        'preserved_in_envelope': preserved, 'excluded_layer_paths': excluded,
        'port_contacts': [o for o, _, _ in partial],
        'body_radius_pt': round(disc['radius'] if disc is not None else (rho_ring or 0.0), 3),
        'ring_radius_pt': None if rho_ring is None else round(rho_ring, 3),
        'stem': None if stem is None else [[round(float(v), 3) for v in p] for p in stem],
        'coverage': {k: round(v, 3) for k, v in coverage.items()},
        'tolerance_pt': tol,
        'symbol_layer': layers.get(symbol_oc),
        'disc': None if disc is None else {k: _plain(v) for k, v in disc.items()},
        'established': established,
        'ledger': ledger,
    }


def _plain(v):
    if isinstance(v, np.ndarray):
        return [_plain(x) for x in v.tolist()]
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, (np.floating, float)):
        return round(float(v), 4)
    if isinstance(v, (np.integer,)):
        return int(v)
    return v


def _disc_partition(cand_fills, frame, W, tol):
    """Body-disc correspondence for filled candidates (all in the symbol layer). Returns (fills, disc, detached):
    fills: [(obj, samples, edge excess, mesh component size)] established as disc pieces; disc: fitted centre, radius
    and coverage, or None if the candidates do not form a disc concentric with the symbol; detached: {'other': [(obj,
    samples)] candidates that are not disc pieces (re-examined as 'other'), 'shared': [obj] fill paths with both}."""
    parts, owner = [], []
    for i, (o, _) in enumerate(cand_fills):
        for sp in o.subpaths:
            if len(sp):
                parts.append(_local(frame, sp))
                owner.append(i)
    detached = {'other': [], 'shared': []}
    fit = fit_disc(parts)
    if fit is None:
        return [], None, detached
    comp = mesh_components(parts)
    area = {}
    for k, P in enumerate(parts):
        area[comp[k]] = area.get(comp[k], 0.0) + _area(P)
    main = max(area, key=lambda c: area[c])
    kept = []
    for i, (o, S) in enumerate(cand_fills):
        mine = [k for k in range(len(parts)) if owner[k] == i]
        flags = [comp[k] == main for k in mine]
        if any(flags) and not all(flags):
            detached['shared'].append(o)
        elif not all(flags):
            detached['other'].append((o, S))
        else:
            kept.append(i)
    # refit on the connected partition only, then require every vertex inside the fitted disc edge
    for _ in range(2):
        fit = fit_disc([parts[k] for k in range(len(parts)) if owner[k] in kept])
        if fit is None:
            return [], None, detached
        c, R, n_rim = fit
        excess = {i: max(float((np.hypot(*(parts[k] - c).T) - R).max()) for k in range(len(parts)) if owner[k] == i)
                  for i in kept}
        out = [i for i in kept if excess[i] > DISC_EDGE_TOL_PT]
        if not out:
            break
        detached['other'].extend(cand_fills[i] for i in out)
        kept = [i for i in kept if i not in out]
        if not kept:
            return [], None, detached
    else:
        return [], None, detached
    if np.hypot(*c) > tol or not (BODY_RANGE[0] * W - tol <= R <= BODY_RANGE[1] * W + tol):
        return [], None, detached
    objs = [cand_fills[i][0] for i in kept]
    Rw = R + float(np.hypot(*c)) + 1
    mask, px = _raster_fills(objs, frame, Rw)
    n = mask.shape[0]
    yy, xx = np.mgrid[0:n, 0:n]
    inside = np.hypot((xx + .5) / px - Rw - c[0], (yy + .5) / px - Rw - c[1]) <= R
    coverage = float((mask & inside).sum() / max(1, inside.sum()))
    size = sum(1 for k in range(len(parts)) if comp[k] == main)
    fills = [(cand_fills[i][0], cand_fills[i][1], excess[i], size) for i in kept]
    return fills, {'centre': c, 'radius': R, 'rim_vertices_used': n_rim, 'pieces': len(kept),
                   'partition_subpaths': size, 'coverage': coverage, 'edge_tolerance_pt': DISC_EDGE_TOL_PT,
                   'mesh_tolerance_pt': MESH_TOL_PT}, detached


def summary(manifest, layers):
    """JSON-safe description of a manifest (for records and the UI)."""
    def d(o):
        return {'stream': o.stream, 'span': [o.start, o.end], 'paint': o.paint, 'layer': layers.get(o.oc),
                'bbox': [round(float(v), 2) for v in o.bbox()]}
    states = {}
    for e in manifest.get('ledger', ()):
        states[e['state']] = states.get(e['state'], 0) + 1
    return {'type': manifest['type'], 'owned': len(manifest['owned']),
            'owned_roles': sorted(manifest['roles'].get(id(o), 'unclassified') for o in manifest['owned']),
            'unrelated_paths_in_envelope_preserved': [d(o) for o in manifest['preserved_in_envelope']],
            'excluded_layer_paths_preserved': len(manifest['excluded_layer_paths']),
            'port_contacts_preserved': len(manifest['port_contacts']),
            'body_radius_pt': manifest['body_radius_pt'], 'ring_radius_pt': manifest['ring_radius_pt'],
            'stem': manifest['stem'], 'coverage': manifest['coverage'], 'tolerance_pt': manifest['tolerance_pt'],
            'symbol_layer': manifest.get('symbol_layer'), 'disc': manifest.get('disc'),
            'states': states, 'established': manifest.get('established', [])}
