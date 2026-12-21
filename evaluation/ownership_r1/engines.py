"""Feasibility prototypes of ownership architectures (P4 Phase 2B-R1). NOT production code: nothing in the
application imports this module, and it never edits a document.

Engine A: reference-driven template correspondence.
  The expected component geometry is a reference template fixed IN ADVANCE (the project legend for real drawings;
  the independent clean construction for synthetic batteries). Its pose (position, rotation, uniform scale, mirror)
  is estimated from the candidate's LINEWORK only, by iterative closest-point alignment to the reference strokes.
  Body dimensions come from the reference and that pose, never from candidate fills. In the reference frame:
  - a stroke is a correspondence candidate only if every arc-length sample lies within EPS_LINE of reference stroke
    ink;
  - a fill is a correspondence candidate only if every subpath lies within EPS_LINE of the reference fill region
    (one-sided maximum distance, attained at vertices), and its region is well defined under both fill rules
    (simple, interior-disjoint subpaths); a path with corresponding and non-corresponding subpaths is Shared;
  - candidate fills must be pairwise interior-disjoint by exact area (no resolution threshold);
  - candidate strokes must not draw the same ink twice;
  - the candidates must cover every reference stroke, and both the reference area they explain and their TOTAL
    area must equal the reference fill area within DELTA_COV (excess area counts against the candidate);
  - a type may have several approved template variants (legend, engineer-enrolled); exactly one may explain the
    candidate, or all that do must give the same path set;
  - any other path touching reference ink is Ambiguous; disjoint paths are Protected; extra paths never become owned.
Engine C: conservative hybrid = engine A + structural provenance.
  Additionally the owned set must be one contiguous run in the content stream and its serialization (paint class
  and subpath vertex counts, in stream order) must equal the reference's. Otherwise the candidate is routed to
  engineer review (state REVIEW), never accepted automatically. Representation differences can therefore only
  REDUCE authority.

Tolerances are fractions of the port spacing (scale invariant). Exact areas make decisions independent of raster
resolution and of vertex repetition.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from replacement import contentstream as cs
from replacement import ownership as ow

from . import geometry as G

EPS_LINE = 0.006      # stroke correspondence (fraction of port spacing; 0.10 pt at W = 17)
EPS_TOUCH = 0.012     # contact with reference ink
STEP = 0.004          # arc-length sampling step
DELTA_COV = 0.01      # tolerance on total fill area versus the reference fill area
DELTA_OV = 1e-6       # pairwise interior overlap of candidate fills, relative to the smaller area
LINE_COVER = 0.98
POSE_SCALE = 0.05     # |s - 1| allowed between recognition scale and linework-estimated scale
POSE_SHIFT = 0.05
REVIEW = 'Review'     # engine C: geometric correspondence without structural correspondence


@dataclass
class Reference:
    vtype: str
    source: str
    strokes: list = field(default_factory=list)     # (polyline iso, closed)
    fills: list = field(default_factory=list)       # Region iso
    serialization: tuple = ()
    mirrored: bool = False
    normalisation: dict = None

    @property
    def fill_area(self):
        return sum(r.area for r in self.fills)

    @property
    def half_height(self):
        ys = [abs(p[1]) for poly, _ in self.strokes for p in poly] or [0.5]
        return max(ys)

    def mirror(self):
        m = np.array([1.0, -1.0])
        return Reference(self.vtype, self.source + ' (mirrored)', [(p * m, c) for p, c in self.strokes],
                         [G.Region([P * m for P in r.polys]) for r in self.fills], self.serialization, True,
                         self.normalisation)

    def stroke_samples(self):
        return np.vstack([G.resample(p, STEP, c) for p, c in self.strokes]) if self.strokes else np.zeros((0, 2))


def path_class(o):
    return 'fill' if o.filled else ('stroke' if o.stroked else 'none')


def serialization(objs):
    run = sorted(objs, key=lambda o: (o.stream, o.start))
    return tuple((path_class(o), tuple(len(G.clean(sp, closed=o.filled)) for sp in o.subpaths)) for o in run)


def iso(frame, pts):
    return ow._local(frame, pts) / frame.width


def reference_from_paths(vtype, source, paths, frame, allow_overlap=False):
    ref = Reference(vtype, source)
    for o in sorted(paths, key=lambda o: (o.stream, o.start)):
        subs = [iso(frame, sp) for sp in o.subpaths if len(sp)]
        if o.filled:
            r = G.Region(subs)
            if r.unsupported:
                raise ValueError(f'reference {source}: {r.unsupported}')
            ref.fills.append(r)
        elif o.stroked:
            for P in subs:
                closed = len(P) > 2 and np.hypot(*(P[0] - P[-1])) < 1e-6
                ref.strokes.append((P, closed))
    # normalise to the reference's own port spacing: end strokes at x = -0.5 and +0.5, centred on the axis
    P = np.vstack([p for p, _ in ref.strokes])
    c = np.array([(P[:, 0].min() + P[:, 0].max()) / 2, (P[:, 1].min() + P[:, 1].max()) / 2])
    k = 1.0 / (P[:, 0].max() - P[:, 0].min())
    ref.strokes = [((p - c) * k, cl) for p, cl in ref.strokes]
    ref.fills = [G.Region([(Q - c) * k for Q in r.polys]) for r in ref.fills]
    ref.normalisation = {'centre_offset': c.tolist(), 'scale': k}
    for i in range(len(ref.fills)):
        for j in range(i + 1, len(ref.fills)):
            if ref.fills[i].inter(ref.fills[j]) > DELTA_OV * min(ref.fills[i].area, ref.fills[j].area):
                if not allow_overlap:
                    raise ValueError(f'reference {source}: overlapping reference fills')
                ref.source += ' [reference fills overlap]'
                break
        else:
            continue
        break
    ref.serialization = serialization(paths)
    return ref


# ------------------------------------------------------------------------------------------------ references
REFERENCES = {}


_BASE_TOL = None


def set_tolerance(k=1.0):
    """Scale every correspondence tolerance by k (sensitivity experiment). Units are fractions of port spacing."""
    global EPS_LINE, EPS_TOUCH, DELTA_COV, _BASE_TOL
    if _BASE_TOL is None:
        _BASE_TOL = (EPS_LINE, EPS_TOUCH, DELTA_COV)
    EPS_LINE, EPS_TOUCH, DELTA_COV = (v * k for v in _BASE_TOL)
    return {'EPS_LINE': EPS_LINE, 'EPS_TOUCH': EPS_TOUCH, 'DELTA_COV': DELTA_COV, 'scale': k}


def configure(name, **kw):
    """Select the reference set: 'legend' (PSO-0100), 'codex' (Codex clean fixture), 'dev' (developer fixtures)."""
    REFERENCES.clear()
    REFERENCES.update(BUILDERS[name](**kw))
    REFERENCES['_name'] = name


def _legend_refs():
    import fitz
    from recognition import library
    lib = library.load()
    root = Path(__file__).resolve().parents[2]
    out = {}
    ex = tuple(lib.config['legend']['exclude_layers'])
    with fitz.open(root / lib.config['legend']['file']) as doc:
        objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
    for spec in lib.config['symbols']:
        t = spec['type']
        if t not in ow.TEMPLATES:
            continue
        x0, y0, x1, y1 = spec['legend_region']
        sel = [o for o in objs if not o.clip and o.subpaths and layers.get(o.oc) not in ex and o.bbox() is not None
               and x0 <= o.bbox()[0] and y0 <= o.bbox()[1] and o.bbox()[2] <= x1 and o.bbox()[3] <= y1]
        out[t] = reference_from_paths(t, f'legend PSO-0100 region {spec["legend_region"]}', sel, lib.by_type[t].frame)
    return out


def _codex_refs(clean_pdf=None):
    import fitz
    from replacement.vector_replace import frame_from_candidate
    clean_pdf = clean_pdf or os.environ['TENOVA_R1_CODEX_CLEAN']
    fr = frame_from_candidate({'center': (100., 100.), 'angle_deg': 0, 'scale': {'port_spacing': 20, 'end_length': 12}})
    with fitz.open(clean_pdf) as doc:
        objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
    sel = [o for o in objs if not o.clip and o.subpaths and layers.get(o.oc) == 'VALVES']
    return {'butterfly': reference_from_paths('butterfly', f'Codex clean fixture {Path(clean_pdf).name}', sel, fr)}


def _dev_refs():
    import sys
    import fitz
    from replacement.vector_replace import frame_from_candidate
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / 'tests'))
    import fixtures_ownership as F
    out = {}
    for vt, syms in (('butterfly', F.butterfly()), ('ball', F.ball()), ('gate', F.bowtie()),
                     ('globe', F.bowtie() + [F.FPath('disc', 'symbol', [F.circle(F.DISC_R)], filled=True, closed=True,
                                                     space='pt')])):
        fx = F.Fixture(f'reference_{vt}', syms + F.pipes(), vtype=vt)
        with fitz.open(F.write(fx)) as doc:
            objs = cs.page_paths(doc, doc[0])
            ids = F.identify(fx, [o for o in objs if not o.clip and o.subpaths])
            sel = [o for o in objs if id(o) in ids and ids[id(o)] in fx.symbol_ids]
        out[vt] = reference_from_paths(vt, f'developer construction {vt}', sel, frame_from_candidate(F.frame_args(fx)))
    return out


def _enrolled_refs(objs=None, layers=None, enrol=()):
    """Legend references plus templates enrolled from drawing instances.

    Stands in for engineer enrolment (Approach D): an engineer inspects one instance of a symbol variant that the
    legend does not show and approves it as a template.  Here the enrolled instance's paths are the production
    resolver's owned set for that instance; the experiment reports the source instance separately, since its own
    correspondence with itself is circular.  `enrol` is a sequence of (label, vtype, frame)."""
    out = {t: [r] for t, r in _legend_refs().items()}
    for label, vtype, frame in enrol:
        m = ow.resolve(objs, layers, frame, vtype, ())
        ref = reference_from_paths(vtype, f'enrolled from drawing instance {label}', m['owned'], frame,
                                   allow_overlap=True)
        out.setdefault(vtype, []).append(ref)
    return out


BUILDERS = {'legend': _legend_refs, 'codex': _codex_refs, 'dev': _dev_refs, 'enrolled': _enrolled_refs}


# ------------------------------------------------------------------------------------------------ engine
class Refusal(ow.OwnershipError):
    pass


def _refuse(state, msg, paths=()):
    raise Refusal(msg, state, paths)


def _pose(ref, strokes_iso):
    """Similarity mapping instance iso coordinates to reference coordinates, from linework only (ICP)."""
    X = np.vstack([G.resample(P, STEP) for P in strokes_iso])
    Y = ref.stroke_samples()
    s, R, t = 1.0, np.eye(2), np.zeros(2)
    for _ in range(12):
        Xm = (s * (R @ X.T)).T + t
        d1 = np.hypot(*(Xm[:, None, :] - Y[None, :, :]).transpose(2, 0, 1))
        nx = d1.argmin(1)
        ny = d1.argmin(0)
        src = np.vstack([X, X[ny]])
        dst = np.vstack([Y[nx], Y])
        s, R, t = G.umeyama(src, dst)
    Xm = (s * (R @ X.T)).T + t
    res = float(np.hypot(*(Xm[:, None, :] - Y[None, :, :]).transpose(2, 0, 1)).min(1).max())
    return s, R, t, res


def resolve(objs, layers, frame, vtype, exclude=(), structural=False):
    """Exactly one approved template variant of the type must explain the candidate."""
    refs = REFERENCES.get(vtype)
    if refs is None:
        _refuse(ow.UNSUPPORTED, f'no independent reference template for type {vtype!r}')
    if isinstance(refs, Reference):
        return _resolve_one(refs, objs, layers, frame, vtype, exclude, structural)
    ok, fails = [], []
    for ref in refs:
        try:
            ok.append(_resolve_one(ref, objs, layers, frame, vtype, exclude, structural))
        except Refusal as e:
            fails.append((ref.source, e))
    if len(ok) == 1:
        ok[0]['variant'] = ok[0]['disc']['reference']
        ok[0]['variant_refusals'] = [f'{src}: {e}' for src, e in fails]
        return ok[0]
    if len(ok) > 1:
        spans = {tuple(sorted((o.stream, o.start) for o in m['owned'])) for m in ok}
        if len(spans) == 1:
            ok[0]['variant'] = ' | '.join(m['disc']['reference'] for m in ok)
            return ok[0]
        _refuse(ow.AMBIGUOUS, 'several template variants explain the candidate with different path sets')
    state = REVIEW if any(e.state == REVIEW for _, e in fails) else ow.AMBIGUOUS
    _refuse(state, ' || '.join(f'[{src}] {e}' for src, e in fails))


def _resolve_one(ref0, objs, layers, frame, vtype, exclude=(), structural=False):
    W = frame.width
    hy0 = ref0.half_height
    box = frame.search_box(.5 + 0.1)
    cand = []
    for o in objs:
        if o.clip or not o.subpaths:
            continue
        bb = o.bbox()
        if bb is None or bb[2] < box[0] or bb[0] > box[2] or bb[3] < box[1] or bb[1] > box[3]:
            continue
        cand.append((o, [iso(frame, sp) for sp in o.subpaths if len(sp)]))
    # Pose linework is selected per orientation (reference and its mirror image): a stroke is a pose stroke
    # only if every sample lies near that orientation's reference linework in the recognition frame.  The
    # orientation must also explain every reference stroke; a missing reference stroke is non-conformance,
    # not a reason to let ICP shrink the instance onto a partial match.
    best = None
    for ref in (ref0, ref0.mirror()):
        rl = [p if not c else np.vstack([p, p[:1]]) for p, c in ref.strokes]
        pose_strokes = []
        for o, subs in cand:
            if o.stroked and not o.filled and layers.get(o.oc) not in exclude:
                S = np.vstack([G.resample(P, STEP) for P in subs])
                if (np.abs(S[:, 0]) <= .5 + EPS_TOUCH).all() and (np.abs(S[:, 1]) <= hy0 + EPS_TOUCH).all():
                    d = np.min([G.polyline_dist(S, p) for p in rl], axis=0)
                    if (d <= 0.05).all():
                        pose_strokes.append(subs)
        if not pose_strokes:
            continue
        X = np.vstack([G.resample(P, STEP) for subs in pose_strokes for P in subs])
        covered = all((np.hypot(*(G.resample(p, STEP)[:, None, :] - X[None, :, :]).transpose(2, 0, 1)).min(1)
                        <= 0.05).mean() >= LINE_COVER for p in rl)
        if not covered:
            continue
        s_, R_, t_, res = _pose(ref, [P for subs in pose_strokes for P in subs])
        if best is None or res < best[4]:
            best = (ref, s_, R_, t_, res)
    if best is None:
        _refuse(ow.AMBIGUOUS, 'the linework does not reproduce every stroke of the reference template '
                              '(non-conformant to the legend symbol)')
    ref, s, R, t, res = best
    if abs(s - 1) > POSE_SCALE or np.hypot(*t) > POSE_SHIFT or abs(np.arctan2(R[1, 0], R[0, 0])) > 0.1:
        _refuse(ow.AMBIGUOUS, f'linework pose differs from the recognition frame (scale {s:.3f}, shift {np.hypot(*t):.3f})')

    def tr(P):
        return (s * (R @ np.asarray(P).T)).T + t
    rstrokes = [(p if not c else np.vstack([p, p[:1]])) for p, c in ref.strokes]
    hy = ref.half_height

    def ref_ink_dist(Pts):
        d = [G.polyline_dist(Pts, p) for p in rstrokes] or [np.full(len(Pts), np.inf)]
        dm = np.min(d, axis=0)
        for r in ref.fills:
            inside = G.point_in_polys(Pts, r.polys)
            dm = np.where(inside, 0.0, dm)
            for P in r.polys:
                dm = np.minimum(dm, G.polyline_dist(Pts, np.vstack([P, P[:1]])))
        return dm

    def ref_ink_fill_dist(Pts):
        dm = np.full(len(Pts), np.inf)
        for r in ref.fills:
            inside = G.point_in_polys(Pts, r.polys)
            for Pp in r.polys:
                dm = np.minimum(dm, G.polyline_dist(Pts, np.vstack([Pp, Pp[:1]])))
            dm = np.where(inside, 0.0, dm)
        return dm

    ledger, cs_strokes, cs_fills, protected, ports = [], [], [], [], []
    for o, subs in cand:
        T = [tr(P) for P in subs]
        S = np.vstack([G.resample(P, STEP, closed=o.filled) for P in T])
        inn = (np.abs(S[:, 0]) <= .5 + EPS_TOUCH) & (np.abs(S[:, 1]) <= hy + EPS_TOUCH)
        if not inn.any():
            continue
        if layers.get(o.oc) in exclude:
            protected.append(o)
            ledger.append((o, ow.PROTECTED, 'excluded layer'))
            continue
        if not inn.all():
            Si = S[inn]
            if ((np.abs(Si[:, 0]) < ow.INTERIOR) & (np.abs(Si[:, 1]) < ow.INTERIOR * 2 * hy)).any():
                _refuse(ow.AMBIGUOUS, 'a path of another object crosses the symbol body', [o])
            at_port = np.min([np.hypot(*(Si - p).T) for p in (np.array([-.5, 0]), np.array([.5, 0]))], axis=0) <= 2 * EPS_TOUCH
            rest = Si[~at_port]
            if len(rest) and (np.min([G.polyline_dist(rest, p) for p in rstrokes], axis=0) <= EPS_TOUCH).any():
                _refuse(ow.SHARED, 'a path extending beyond the symbol shares its linework away from the ports', [o])
            ports.append(o)
            ledger.append((o, ow.PROTECTED, 'port contact'))
            continue
        if o.filled:
            reg = G.Region(T)
            touch = bool((ref_ink_dist(S) <= EPS_TOUCH).any())
            if reg.unsupported:
                if touch:
                    _refuse(ow.UNSUPPORTED, f'fill touching the symbol: {reg.unsupported}', [o])
                protected.append(o)
                ledger.append((o, ow.PROTECTED, 'disjoint (unsupported region, not touching)'))
                continue
            inside = sum(reg.inter(r) for r in ref.fills)
            frac = inside / reg.area if reg.area > 0 else 0.0
            # every subpath separately: area fraction inside, and one-sided maximum distance (attained at vertices,
            # so independent of vertex repetition) from the subpath to the reference region
            per = []
            for Q in reg.polys:
                sub = G.Region([Q])
                fin = sum(sub.inter(r) for r in ref.fills) / sub.area if sub.area > 0 else 0.0
                out_d = float(ref_ink_fill_dist(Q).max()) if ref.fills else np.inf
                per.append((fin, out_d))
            # correspondence of a subpath is its one-sided maximum distance to the reference region (a bound on
            # every point of its ink, attained at vertices); the inside-area fraction is recorded only
            corr = [od <= EPS_LINE for fin, od in per]
            if ref.fills and all(corr):
                cs_fills.append((o, reg, frac))
            elif ref.fills and any(corr):
                _refuse(ow.SHARED, 'one filled path draws both reference body geometry and other geometry', [o])
            elif inside > 0 or touch:
                _refuse(ow.AMBIGUOUS, f'a filled path touches the {vtype} but does not correspond to the reference '
                                      f'body ({frac:.0%} of its area inside)', [o])
            else:
                protected.append(o)
                ledger.append((o, ow.PROTECTED, 'disjoint from reference ink'))
            continue
        d = np.min([G.polyline_dist(S, p) for p in rstrokes], axis=0) if rstrokes else np.full(len(S), np.inf)
        if (d <= EPS_LINE).all():
            cs_strokes.append((o, S, float(d.max())))
        elif (ref_ink_dist(S) <= EPS_TOUCH).any():
            _refuse(ow.AMBIGUOUS, f'a stroked path touches the {vtype} but does not correspond to the reference', [o])
        else:
            protected.append(o)
            ledger.append((o, ow.PROTECTED, 'disjoint from reference ink'))

    owned = [o for o, *_ in cs_strokes] + [o for o, *_ in cs_fills]
    if not owned:
        _refuse(ow.AMBIGUOUS, 'no path corresponds to the reference')
    counts = {}
    for o in owned:
        counts[o.oc] = counts.get(o.oc, 0) + 1
    sym_oc = max(counts, key=counts.get)
    if sym_oc is None:
        _refuse(ow.UNSUPPORTED, 'symbol has no optional-content provenance')
    bad = [o for o in owned if o.oc != sym_oc]
    if bad:
        _refuse(ow.AMBIGUOUS, 'corresponding geometry in another optional-content property (cross-layer)', bad)
    for i, (a, Sa, _) in enumerate(cs_strokes):
        for j, (b, Sb, _) in enumerate(cs_strokes):
            if i == j:
                continue
            ends = np.vstack([Sb[[0, -1]]])
            near = np.min([np.hypot(*(Sa - e).T) for e in ends], axis=0) <= 2 * EPS_LINE
            on = (G.polyline_dist(Sa, Sb) <= EPS_LINE / 2) & ~near
            if on.mean() >= 0.5:
                _refuse(ow.SHARED, 'two paths draw the same reference linework', [a, b])
    for i in range(len(cs_fills)):
        for j in range(i + 1, len(cs_fills)):
            a, ra, _ = cs_fills[i]
            b, rb, _ = cs_fills[j]
            ov = ra.inter(rb)
            if ov > DELTA_OV * min(ra.area, rb.area):
                _refuse(ow.SHARED, f'filled paths overlap ({ov / min(ra.area, rb.area):.1%} of the smaller): '
                                   'overlaid or duplicated body geometry', [a, b])
    coverage = {}
    allS = np.vstack([S for _, S, _ in cs_strokes]) if cs_strokes else np.zeros((0, 2))
    for k, p in enumerate(rstrokes):
        Rs = G.resample(p, STEP)
        coverage[f'stroke_{k}'] = float((G.polyline_dist(Rs, allS) <= EPS_LINE).mean()) if len(allS) else 0.0
    if ref.fills:
        # both the reference area explained by owned fills and the TOTAL owned fill area must equal the reference
        # area: area inside the correspondence band but outside the reference is excess, not coverage
        coverage['fill_area_ratio'] = sum(r.area * f for _, r, f in cs_fills) / ref.fill_area
        coverage['owned_fill_area_ratio'] = sum(r.area for _, r, _ in cs_fills) / ref.fill_area
    short = {k: v for k, v in coverage.items() if (k.startswith('stroke') and v < LINE_COVER)
             or (k in ('fill_area_ratio', 'owned_fill_area_ratio') and abs(v - 1) > DELTA_COV)}
    if short:
        _refuse(ow.AMBIGUOUS, 'corresponding paths do not reproduce the reference: ' +
                ', '.join(f'{k} {v:.3f}' for k, v in sorted(short.items())))
    painted = sorted((o for o in objs if not o.clip and o.subpaths), key=lambda o: (o.stream, o.start))
    pos = {id(o): k for k, o in enumerate(painted)}
    idx = sorted(pos[id(o)] for o in owned)
    interleaved = [painted[k] for k in range(idx[0], idx[-1] + 1) if id(painted[k]) not in {id(x) for x in owned}]
    ser_ok = serialization(owned) == ref.serialization
    if structural:
        if interleaved:
            _refuse(REVIEW, f'{len(interleaved)} other painted path(s) interleaved with the symbol run', interleaved)
        if not ser_ok:
            _refuse(REVIEW, 'geometric correspondence holds but the serialization differs from the reference: '
                            'engineer review required')
    r_ref = np.sqrt(ref.fill_area / np.pi) if ref.fills else 0.0
    W_true = W / s
    roles = {id(o): 'stroke' for o, *_ in cs_strokes}
    roles.update({id(o): 'fill' for o, *_ in cs_fills})
    return {'type': vtype, 'owned': owned, 'roles': roles, 'preserved_in_envelope': protected,
            'port_contacts': ports, 'excluded_layer_paths': [], 'template': ow.TEMPLATES.get(vtype),
            'body_radius_pt': round(r_ref * W_true, 3), 'ring_radius_pt': None, 'stem': None,
            'tolerance_pt': ow.TOL_PT, 'coverage': {k: round(v, 4) for k, v in coverage.items()},
            'disc': {'radius_source': 'reference x linework pose', 'reference': ref.source,
                     'pose': {'scale': round(s, 5), 'shift': round(float(np.hypot(*t)), 5), 'residual': round(res, 5),
                              'mirrored': ref.mirrored}},
            'established': [{'span': [o.stream, o.start, o.end], 'role': roles[id(o)]} for o in owned],
            'structural': {'serialization_matches_reference': ser_ok, 'interleaved': len(interleaved)},
            'ledger': ledger}


def establish(doc, page, frame, vtype, lib=None, structural=False):
    structure = {}
    objs = cs.page_paths(doc, page, structure)
    layers = cs.oc_layers(doc, page)
    problems = ow.check_page_structure(doc, page, structure)
    if problems:
        _refuse(ow.UNSUPPORTED, 'Unsupported PDF structure: ' + '; '.join(problems))
    ex = tuple(lib.config['drawing']['exclude_layers']) if lib is not None else ()
    m = resolve(objs, layers, frame, vtype, ex, structural)
    problems = ow.check_owned_state(doc, page, m['owned'], frame, cs.oc_xrefs(doc, page), set(doc.get_ocgs()))
    if problems:
        _refuse(ow.UNSUPPORTED, 'Unsupported graphics state: ' + '; '.join(problems))
    m['_objs'], m['_layers'] = objs, layers
    return m


ENGINES = {'A': lambda *a, **k: establish(*a, **k, structural=False),
           'C': lambda *a, **k: establish(*a, **k, structural=True)}
