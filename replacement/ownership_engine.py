"""Approach C ownership verification engine (P4 Phase 2B-R2): the ONLY automatic ownership mechanism.

Contract: P4_PHASE2B_R1_OWNERSHIP_CONTRACT.md (as amended in R2). Recognition and ownership are separate: the
recognised type and frame only select which approved templates are tried and bound the pose; recognition confidence
is not an input. Expected component geometry comes from an APPROVED template (template_library), never from the
candidate: body size, ring and stem follow from the template under a linework-only similarity pose bounded against
the recognition frame.

Per candidate, for each approved template variant (and its mirror image where allowed):

N2 pose        linework-only ICP; |s-1| <= 0.05, shift <= 0.05 W, rotation <= 0.1 rad; every template stroke must be
               reproduced by candidate linework (else the variant does not apply).
N3 correspondence  every subpath of an owned path lies within eps_line of template ink of its class: strokes by
               arc-length samples of adaptively flattened curves; fills by their vertices plus an exact area bound
               (area outside the template <= eps_line x perimeter). Measurements ignore redundant vertices.
N4 exclusivity owned fills pairwise interior-disjoint by exact area; reference area explained and TOTAL owned fill
               area both within delta_area of the template area; no linework drawn twice.
N5 provenance  one optional-content property; corresponding geometry elsewhere is a competing explanation.
N6 competing   any path within eps_touch of template ink that is not wholly corresponding is Shared (partly
               corresponding), Ambiguous (touching / crossing / covering) or Unsupported (region not computable);
               each of these refuses. Paths extending beyond the symbol may meet template linework only at the ports.
N7 structure   owned paths form one contiguous run of painted paths and their serialization signature equals the
               template's; otherwise the candidate needs ENGINEER REVIEW (never automatic).
N9 semantics   fill rule and holes exact (geometry_exact.Region); crossing/tangent/self-intersecting fills, clips other
               than a strict rectangle containing the symbol, non-uniform CTMs, forms, patterns: Unsupported.

Variant arbitration: automatic only if every automatic variant owns the identical path set, no review proposal owns
a different set, and no other approved variant that is fully reproduced by the candidate treats an owned path as foreign
(Shared/Ambiguous/Unsupported); otherwise Ambiguous or Review. The removal set is never expanded beyond corresponding paths.
"""
from __future__ import annotations

import numpy as np

from . import contentstream as cs
from . import geometry_exact as G
from . import ownership as ow
from . import template_library as TL

ESTABLISHED, PROTECTED, AMBIGUOUS, SHARED, UNSUPPORTED = (ow.ESTABLISHED, ow.PROTECTED, ow.AMBIGUOUS, ow.SHARED,
                                                          ow.UNSUPPORTED)
REVIEW = 'Review'
STATES = (ESTABLISHED, PROTECTED, AMBIGUOUS, SHARED, UNSUPPORTED, REVIEW)
ENGINE = 'ownership_engine C (P4 2B-R2)'
STEP = 0.004              # arc-length sampling step (fraction of W)
POSE_SELECT = 0.05        # candidate linework within this distance of template linework seeds the pose
POSE_SCALE, POSE_SHIFT, POSE_ROT = 0.05, 0.05, 0.1
LINE_COVER = 0.98
OVERLAP_REL = 1e-6
INTERIOR = 0.45


class ReviewRequired(ow.OwnershipError):
    """Geometric correspondence holds for at least one approved template, but automatic ownership is not
    established (structure, interleaving, or competing variants). Carries the proposals for engineer review."""

    def __init__(self, message, proposals, ledger=()):
        super().__init__(message, REVIEW, [o for p in proposals for o in p['owned']], ledger)
        self.proposals = proposals


def _refuse(state, msg, paths=(), ledger=()):
    raise ow.OwnershipError(msg, state, paths, ledger)


# ------------------------------------------------------------------------------------------------ candidates

class Cand:
    __slots__ = ('o', 'cls', 'rule', 'subs', 'layer')

    def __init__(self, o, subs, layer):
        self.o, self.subs, self.layer = o, subs, layer
        self.cls = TL.path_class(o)
        self.rule = TL.fill_rule(o.paint) if o.filled else None


def candidates(objs, layers, frame, margin=0.15):
    box = frame.search_box(.5 + margin)
    tr = TL.iso_transform(frame)
    out = []
    for o in objs:
        if o.clip or not o.subpaths:
            continue
        bb = o.bbox()
        if bb is None or bb[2] < box[0] or bb[0] > box[2] or bb[3] < box[1] or bb[1] > box[3]:
            continue
        subs = TL.subpaths_of(o, tr)
        if subs:
            out.append(Cand(o, subs, layers.get(o.oc)))
    return out


def _samples(subs):
    return np.vstack([G.resample(P, STEP, closed=c) for P, c in subs])


# ------------------------------------------------------------------------------------------------ pose

def _icp(c, X):
    Y = c.stroke_samples(STEP)
    s, R, t = 1.0, np.eye(2), np.zeros(2)
    for _ in range(12):
        Xm = (s * (R @ X.T)).T + t
        d = np.hypot(*(Xm[:, None, :] - Y[None, :, :]).transpose(2, 0, 1))
        nx, ny = d.argmin(1), d.argmin(0)
        s, R, t = G.umeyama(np.vstack([X, X[ny]]), np.vstack([Y[nx], Y]))
    Xm = (s * (R @ X.T)).T + t
    res = float(np.hypot(*(Xm[:, None, :] - Y[None, :, :]).transpose(2, 0, 1)).min(1).max())
    return s, R, t, res


def pose(c, cands, exclude):
    """(s, R, t, residual) mapping candidate iso coordinates to template coordinates, or a refusal reason."""
    hy0 = c.half_height
    lim = .5 + c.eps_touch
    pose_subs = []
    for k in cands:
        if k.cls != 'stroke' or k.layer in exclude:
            continue
        S = _samples(k.subs)
        if (np.abs(S[:, 0]) <= lim).all() and (np.abs(S[:, 1]) <= hy0 + c.eps_touch).all() and \
                (c.stroke_distance(S) <= POSE_SELECT).all():
            pose_subs += [G.resample(P, STEP, closed=cl) for P, cl in k.subs]
    if not pose_subs:
        return None, 'no linework corresponds to the template'
    X = np.vstack(pose_subs)
    for P, closed in c.strokes:
        R_ = G.resample(P, STEP, closed=closed)
        if (np.hypot(*(R_[:, None, :] - X[None, :, :]).transpose(2, 0, 1)).min(1) <= POSE_SELECT).mean() < LINE_COVER:
            return None, 'the linework does not reproduce every stroke of the template'
    s, R, t, res = _icp(c, X)
    rot = abs(np.arctan2(R[1, 0], R[0, 0]))
    if abs(s - 1) > POSE_SCALE or np.hypot(*t) > POSE_SHIFT or rot > POSE_ROT:
        return None, (f'linework pose differs from the recognition frame (scale {s:.3f}, shift {np.hypot(*t):.3f}, '
                      f'rotation {np.degrees(rot):.1f} deg)')
    return (s, R, t, res), None


# ------------------------------------------------------------------------------------------------ one variant

def _outcome(c, stage, state=None, reason=None, paths=(), ledger=(), owned=(), extra=None):
    return {'template': c, 'stage': stage, 'state': state, 'reason': reason, 'paths': list(paths),
            'ledger': list(ledger), 'owned': list(owned), **(extra or {})}


def _coverage(c, strokes, fills):
    """Template coverage by the corresponding paths, and the measures outside their limits."""
    e = c.eps_line
    coverage = {}
    # Distances are measured within individual subpaths, in template coordinates.
    # Stacking their vertices would invent segments across unpainted gaps.
    all_subpaths = [sub for _, subs, _ in strokes for sub in subs]
    for n, (P, closed) in enumerate(c.strokes):
        Rs = G.resample(P, STEP, closed=closed)
        coverage[f'stroke_{n}'] = float((np.min(
            [G.polyline_dist(Rs, sub) for sub in all_subpaths], axis=0) <= e).mean()) if all_subpaths else 0.0
    if c.fills:
        A = c.fill_area
        coverage['fill_area_explained'] = sum(x for _, _, x in fills) / A
        coverage['fill_area_owned'] = sum(r.area for _, r, _ in fills) / A
    short = {n: v for n, v in coverage.items() if (n.startswith('stroke') and v < LINE_COVER) or
             (n.startswith('fill') and abs(v - 1) > c.delta_area)}
    return coverage, short


def _reference_path_fills(c, owned, tr):
    """One-to-one support correspondence for explicitly reviewed overlapping fills.

    No union-only explanation is sufficient: path multiplicity, paint class,
    fill rule, contour structure and bidirectional support must all match the
    independent reference. All ordinary templates retain N4 exclusivity.
    """
    if c.t['provenance'].get('fill_policy') != 'reference_paths':
        return None
    from .vector_support import contains_support
    ordered = sorted(owned, key=lambda k: (k.o.stream, k.o.start))
    if len(ordered) != len(c.t['paths']):
        return None
    result = {}
    mirror = np.array([1., -1.]) if c.mirrored else np.ones(2)
    for k, ref in zip(ordered, c.t['paths']):
        if k.cls != ref['class'] or (k.cls == 'fill' and k.rule != ref.get('rule')):
            return None
        actual = [(tr(P), cl) for P, cl in k.subs]
        reference = [(np.asarray(q['points']) * mirror, q['closed']) for q in ref['subpaths']]
        a_sig = TL.signature_of([{'class': k.cls, 'rule': k.rule, 'subpaths': [
            {'points': P, 'closed': cl} for P, cl in actual]}])
        if a_sig != TL.signature_of([ref]):
            return None
        def support(subs, rule):
            if rule is None:
                lines = [np.vstack([P, P[:1]]) if cl else P for P, cl in subs]
                return {'strokes': lines, 'fills': [], 'holes': []}, [(subs, None)]
            reg = G.Region([P for P, _ in subs], rule)
            if reg.unsupported:
                raise ValueError(reg.unsupported)
            # Zero-area fill subpaths still have vector identity. Match their
            # boundaries explicitly; an empty fill set must not explain them.
            deg = [np.vstack([P, P[:1]]) for P in reg.degenerate if len(P) >= 2]
            pos = [P for P, sg in reg.signed if sg > 0]
            neg = [P for P, sg in reg.signed if sg < 0]
            geometry = {'strokes': deg, 'fills': [pos] if pos else [], 'holes': [neg] if pos else []}
            parts = [(subs, rule)] if pos else []
            parts += [([(P, False)], None) for P in deg]
            return geometry, parts
        try:
            er, rp = support(reference, k.rule)
            ea, ap = support(actual, k.rule)
            if not contains_support(er, ap, c.eps_line) or not contains_support(ea, rp, c.eps_line):
                return None
        except ValueError:
            return None
        if k.cls == 'fill':
            result[id(k.o)] = G.Region([P for P, _ in reference], k.rule)
    return result


def evaluate(c, cands, painted, exclude):
    """Evaluate one compiled template variant. stage: 0 not applicable (pose), 1 refused, 2 incomplete,
    3 review, 4 automatic."""
    p, why = pose(c, cands, exclude)
    if p is None:
        return _outcome(c, 0, AMBIGUOUS, why)
    s, R, t, res = p

    def tr(P):
        return (s * (R @ np.asarray(P, float).T)).T + t
    hy = c.half_height
    e, et = c.eps_line, c.eps_touch
    tpl_pts = [c.stroke_samples(STEP)] + [np.vstack(r.contours) for r in c.fills if r.contours]
    tpl_pts = np.vstack([x for x in tpl_pts if len(x)])
    ledger, strokes, fills, ports, blockers = [], [], [], [], []

    def note(k, state, reason, **ev):
        ledger.append({'path': k.o, 'state': state, 'reason': reason, 'evidence': ev})

    def block(state, reason, k):
        # a path that prevents ownership under this variant; classification continues so that the variant's
        # completeness (is the template fully explained with these paths foreign?) is known for arbitration
        blockers.append((state, reason, k))
        note(k, state, reason)

    for k in cands:
        T = [(tr(P), cl) for P, cl in k.subs]
        S = _samples(T)
        inn = (np.abs(S[:, 0]) <= .5 + et) & (np.abs(S[:, 1]) <= hy + et)
        if not inn.any():
            if k.cls == 'fill':
                reg = G.Region([P for P, _ in T], k.rule)
                if not reg.unsupported and reg.contains(tpl_pts).any():
                    block(AMBIGUOUS, 'a filled path of another object covers the symbol', k)
                    continue
            continue
        if k.layer in exclude:
            note(k, PROTECTED, 'excluded layer (text/hatch)')
            continue
        if not inn.all():
            Si = S[inn]
            if ((np.abs(Si[:, 0]) < INTERIOR) & (np.abs(Si[:, 1]) < INTERIOR * 2 * hy)).any():
                block(AMBIGUOUS, 'a path of another object crosses the symbol body', k)
                continue
            at_port = np.min([np.hypot(*(Si - q).T) for q in (np.array([-.5, 0]), np.array([.5, 0]))], axis=0) <= 2 * et
            rest = Si[~at_port]
            if len(rest) and (c.ink_distance(rest) <= et).any():
                block(SHARED, 'a path extending beyond the symbol meets its linework away from the ports', k)
                continue
            ports.append(k.o)
            note(k, PROTECTED, 'port contact')
            continue
        if k.cls == 'fill':
            reg = G.Region([P for P, _ in T], k.rule)
            touch = bool((c.ink_distance(S) <= et).any()) or (not reg.unsupported and bool(reg.contains(tpl_pts).any()))
            if reg.unsupported:
                if touch:
                    block(UNSUPPORTED, f'fill touching the symbol: {reg.unsupported}', k)
                    continue
                note(k, PROTECTED, f'disjoint; region not computed ({reg.unsupported})')
                continue
            contours = reg.contours + reg.degenerate
            per = [float(c.fill_distance(Q).max()) if c.fills else np.inf for Q in contours]
            inside = sum(reg.inter(f) for f in c.fills if not f.unsupported)
            outside = max(0.0, reg.area - inside)
            area_ok = outside <= e * reg.perimeter + 1e-12
            corr = [d <= e for d in per]
            if c.fills and all(corr) and area_ok:
                fills.append((k, reg, inside))
            elif c.fills and any(corr):
                block(SHARED, 'one filled path draws both template body geometry and other geometry', k)
            elif touch:
                frac = inside / reg.area if reg.area > 0 else 0.0
                block(AMBIGUOUS, f'a filled path touches the symbol but does not correspond to the template body '
                                 f'({frac:.0%} of its area inside)', k)
            else:
                note(k, PROTECTED, 'disjoint from template ink')
            continue
        if k.cls == 'stroke':
            per = [float(c.stroke_distance(G.resample(P, STEP, closed=cl)).max()) for P, cl in T]
            if all(d <= e for d in per):
                strokes.append((k, [G.resample(P, STEP, closed=cl) for P, cl in T], max(per)))
            elif any(d <= e for d in per):
                block(SHARED, 'one stroked path draws both template linework and other geometry', k)
            elif (c.ink_distance(S) <= et).any():
                block(AMBIGUOUS, 'a stroked path touches the symbol but does not correspond to the template', k)
            else:
                note(k, PROTECTED, 'disjoint from template ink')
            continue
        note(k, PROTECTED, 'not painted')
    owned = [k for k, *_ in strokes] + [k for k, *_ in fills]
    per_path = _reference_path_fills(c, owned, tr)
    if per_path is not None:
        fills = [(k, reg, reg.inter(per_path[id(k.o)])) for k, reg, _ in fills]
    coverage, short = _coverage(c, strokes, fills)
    if blockers:
        order = {UNSUPPORTED: 0, SHARED: 1, AMBIGUOUS: 2}
        first = min(blockers, key=lambda b: order.get(b[0], 3))
        reasons = list(dict.fromkeys(f'{b[1]}' for b in blockers))
        return _outcome(c, 1, first[0], '; '.join(reasons), [b[2].o for b in blockers], ledger,
                        extra={'complete': bool(owned) and not short})
    if not owned:
        return _outcome(c, 1, AMBIGUOUS, 'no path corresponds to the template', (), ledger)
    if c.t['provenance'].get('fill_policy') == 'reference_paths' and per_path is None:
        return _outcome(c, 1, AMBIGUOUS,
                        'individual reference path correspondence is not established; union coverage is insufficient',
                        [k.o for k in owned], ledger)
    # N5 provenance
    ocs = {}
    for k in owned:
        ocs[k.o.oc] = ocs.get(k.o.oc, 0) + 1
    sym_oc = max(ocs, key=ocs.get)
    if sym_oc is None:
        return _outcome(c, 1, UNSUPPORTED, 'symbol paths have no optional-content provenance',
                        [k.o for k in owned], ledger)
    bad = [k.o for k in owned if k.o.oc != sym_oc]
    if bad:
        return _outcome(c, 1, AMBIGUOUS, 'corresponding geometry in another optional-content property', bad, ledger)
    # N4 exclusivity
    for i, (a, a_subs, _) in enumerate(strokes):
        Sa = np.vstack(a_subs)
        for j, (b, b_subs, _) in enumerate(strokes):
            if i == j:
                continue
            ends = np.vstack([sub[[0, -1]] for sub in b_subs])
            near = np.min([np.hypot(*(Sa - q).T) for q in ends], axis=0) <= 2 * e
            on = (np.min([G.polyline_dist(Sa, sub) for sub in b_subs], axis=0) <= e / 2) & ~near
            if on.mean() >= 0.5:
                return _outcome(c, 1, SHARED, 'two paths draw the same template linework', [a.o, b.o], ledger)
    for i in range(len(fills)):
        for j in range(i + 1, len(fills)):
            (a, ra, _), (b, rb, _) = fills[i], fills[j]
            if ra.area <= 0 or rb.area <= 0:
                continue
            ov = ra.inter(rb)
            if per_path is None and ov > OVERLAP_REL * min(ra.area, rb.area):
                return _outcome(c, 1, SHARED, f'filled paths overlap ({ov / min(ra.area, rb.area):.2%} of the smaller): '
                                              'overlaid or duplicated body geometry', [a.o, b.o], ledger)
    if short:
        return _outcome(c, 2, AMBIGUOUS, 'corresponding paths do not reproduce the template: ' +
                        ', '.join(f'{n} {v:.3f}' for n, v in sorted(short.items())), [k.o for k in owned], ledger)
    # N7 structure
    owned_o = sorted((k.o for k in owned), key=lambda o: (o.stream, o.start))
    pos = {id(o): i for i, o in enumerate(painted)}
    idx = sorted(pos[id(o)] for o in owned_o)
    ids = {id(o) for o in owned_o}
    interleaved = [painted[i] for i in range(idx[0], idx[-1] + 1) if id(painted[i]) not in ids]
    by_o = {id(k.o): k for k in owned}
    sig = TL.signature_of([{'class': by_o[id(o)].cls, 'rule': by_o[id(o)].rule,
                            'subpaths': [{'points': P.tolist(), 'closed': cl} for P, cl in by_o[id(o)].subs]}
                           for o in owned_o])
    for k in owned:
        note(k, ESTABLISHED, 'corresponds to the template')
    review = []
    if interleaved:
        review.append(f'{len(interleaved)} other painted path(s) interleaved with the symbol run')
    if sig != c.t['structure']:
        def counts(sg):
            n = {'stroke': 0, 'fill': 0}
            for cls, _, subs in sg:
                n[cls] = n.get(cls, 0) + 1
            return f"{n['stroke']} stroked + {n['fill']} filled path(s)"
        review.append('geometric correspondence holds but the path structure differs from the template (template: '
                      f"{counts(c.t['structure'])}; candidate: {counts(sig)}); extra paths may be foreign geometry "
                      'within the tolerance band, which the PDF cannot distinguish (contract 6.2): inspect each path')
    roles = {id(k.o): 'stroke' for k, *_ in strokes}
    roles.update({id(k.o): 'fill' for k, *_ in fills})
    extra = {'pose': {'scale': round(s, 6), 'shift': round(float(np.hypot(*t)), 6),
                      'rotation_deg': round(float(np.degrees(np.arctan2(R[1, 0], R[0, 0]))), 4),
                      'residual': round(res, 6), 'mirrored': c.mirrored},
             'pose_raw': (s, R, t), 'coverage': coverage, 'roles': roles, 'ports': ports, 'symbol_oc': sym_oc,
             'interleaved': interleaved, 'signature': sig,
             'max_distance': {id(k.o): d for k, _, d in strokes}, 'review_reasons': review}
    if review:
        return _outcome(c, 3, REVIEW, '; '.join(review), owned_o, ledger, owned_o, extra)
    return _outcome(c, 4, ESTABLISHED, None, (), ledger, owned_o, extra)


# ------------------------------------------------------------------------------------------------ candidate level

def compiled_variants(templates):
    out = []
    for t in templates:
        out.append(TL.Compiled(t))
        if t.get('mirror_allowed'):
            out.append(TL.Compiled(t, mirrored=True))
    return out


def _spans(owned):
    return tuple(sorted((o.stream, o.start, o.end) for o in owned))


def _reference_supports_removed(outcome, frame):
    """Rank only otherwise-identical automatic explanations by the mandatory gate.

    A sampled correspondence can hold for multiple approved references while
    only one continuously explains the ink. This never changes removal sets,
    competing-variant vetoes or tolerances; saved-file verification repeats it.
    """
    from . import raster_support
    c = outcome['template']
    scale = outcome['pose_raw'][0]
    tolerance = round(c.eps_line * frame.width / scale, 4)
    try:
        return raster_support.audit_paths(_expected_geometry_pt(c, outcome['pose_raw'], frame),
                                          outcome['owned'], frame, tolerance, 32)[0]
    except ValueError:
        return False


def verify(objs, layers, frame, vtype, templates, exclude=()):
    """Ownership manifest for an automatic decision; raises OwnershipError (refusal) or ReviewRequired."""
    # Consensus sources cannot be their own independent ownership reference.
    # Reject by position conservatively even when this low-level entry point has
    # no document hash (saved sequential copies retain the same source positions).
    def independent(t):
        refs = t.get('provenance', {}).get('reference_instances', ())
        return not any(np.linalg.norm(np.asarray(r.get('center', [np.inf, np.inf])) - frame.center) < 1e-3
                       for r in refs)
    templates = [t for t in templates if t.get('component_type') == vtype and TL.is_approved(t) and independent(t)]
    if not templates:
        _refuse(UNSUPPORTED, f'no approved ownership template for type {vtype!r}')
    cands = candidates(objs, layers, frame)
    painted = sorted((o for o in objs if not o.clip and o.subpaths), key=lambda o: (o.stream, o.start))
    outs = [evaluate(c, cands, painted, tuple(exclude)) for c in compiled_variants(templates)]
    autos = [x for x in outs if x['stage'] == 4]
    reviews = [x for x in outs if x['stage'] == 3]
    if autos:
        sets = {_spans(x['owned']) for x in autos}
        if len(sets) > 1:
            _refuse(AMBIGUOUS, 'approved template variants explain the candidate with different path sets',
                    [o for x in autos for o in x['owned']])
        if any(_spans(x['owned']) not in sets for x in reviews):
            raise ReviewRequired('competing explanation: another approved variant proposes a different path set',
                                 [_proposal(x, frame) for x in autos + reviews])
        owned_ids = {id(o) for o in autos[0]['owned']}
        vetoes = [x for x in outs if x['stage'] == 1 and x.get('complete')
                  and any(id(o) in owned_ids for o in x['paths'])]
        if vetoes:   # another approved variant fully explains the candidate with an owned path as foreign
            raise ReviewRequired('competing explanation: ' + '; '.join(
                f"[{x['template'].id}] treats owned path(s) as not belonging to the symbol ({x['reason']})"
                for x in vetoes), [_proposal(x, frame) for x in autos])
        # All ownership-set, review and competing-explanation checks above are
        # mandatory. Only choose between references that own the SAME paths.
        compatible = [x for x in autos if _reference_supports_removed(x, frame)] if len(autos) > 1 else []
        chosen = compatible[0] if compatible else autos[0]
        return _manifest(chosen, [x['template'].id for x in autos], frame, vtype, outs)
    if reviews:
        raise ReviewRequired('engineer review required: ' + ' | '.join(f"[{x['template'].id}] {x['reason']}"
                                                                         for x in reviews),
                             [_proposal(x, frame) for x in reviews])
    best = max(outs, key=lambda x: x['stage'])
    msg = ' || '.join(f"[{x['template'].id}] {x['reason']}" for x in sorted(outs, key=lambda x: -x['stage']))
    _refuse(best['state'] or AMBIGUOUS, msg, best['paths'], best['ledger'])


def _expected_geometry_pt(c, pose_raw, frame):
    s, R, t = pose_raw
    W = frame.width

    def back(P):
        return ((R.T @ (np.asarray(P, float) - t).T).T / s) * W
    return {'strokes': [back(np.vstack([P, P[:1]]) if closed else P).tolist() for P, closed in c.strokes],
            'fills': [[back(Q).tolist() for Q, sg in r.signed if sg > 0] for r in c.fills],
            'holes': [[back(Q).tolist() for Q, sg in r.signed if sg < 0] for r in c.fills]}


def _residual(c, frame, s):
    W = frame.width / s
    return {'eps_line_W': c.eps_line, 'eps_touch_W': c.eps_touch, 'delta_area': c.delta_area,
            'eps_line_pt': round(c.eps_line * W, 4), 'tolerance_basis': c.t['tolerance']['basis'],
            'statement': 'owned ink lies within eps_line of the approved template; owned fill area within delta_area '
                         'of the template area. Foreign geometry inside this band that also matches the template '
                         'structure cannot be distinguished from the PDF (contract section 6.2).'}


def _template_ref(c):
    t = c.t
    return {'template_id': t['template_id'], 'version': t['version'], 'variant': t['variant'],
            'component_type': t['component_type'], 'mirrored': c.mirrored, 'content_sha256': TL.content_hash(t),
            'approved_by': t['approval'].get('approved_by'), 'provenance_kind': t['provenance'].get('kind')}


def _proposal(x, frame):
    c = x['template']
    return {'template': _template_ref(c), 'owned': x['owned'], 'reasons': x.get('review_reasons') or [x['reason']],
            'ledger': x['ledger'], 'pose': x.get('pose'), 'coverage': x.get('coverage'),
            'interleaved': x.get('interleaved', []), 'waivable': True,
            'expected_geometry_pt': _expected_geometry_pt(c, x['pose_raw'], frame) if 'pose_raw' in x else None,
            'residual_bound': _residual(c, frame, x['pose']['scale']) if x.get('pose') else None}


def _manifest(x, agreeing, frame, vtype, outs):
    c = x['template']
    s, R, t = x['pose_raw']
    W = frame.width
    owned = x['owned']
    ledger = x['ledger']
    owned_ids = {id(o) for o in owned}
    preserved = [e['path'] for e in ledger if e['state'] == PROTECTED and e['reason'].startswith('disjoint')
                 and id(e['path']) not in owned_ids]
    excluded = [e['path'] for e in ledger if e['state'] == PROTECTED and e['reason'].startswith('excluded')]
    ring = [P for P, cl in c.strokes if cl and G.corners(P, True) == 0]
    ring_r = float(np.mean([np.hypot(*Q.T).mean() for Q in ring])) * W / s if ring else None
    body_r = float(np.sqrt(c.fill_area / np.pi)) * W / s if c.fills else None
    est = [{'stream': o.stream, 'span': [o.start, o.end], 'role': x['roles'][id(o)],
            'evidence': {'max_distance_W': round(x['max_distance'].get(id(o), 0.0), 6), 'template': c.id}}
           for o in owned]
    return {'engine': ENGINE, 'decision': 'automatic', 'type': vtype, 'owned': owned, 'roles': x['roles'],
            'preserved_in_envelope': preserved, 'port_contacts': x['ports'], 'excluded_layer_paths': excluded,
            'template': _template_ref(c), 'agreeing_variants': agreeing,
            'variant_outcomes': [{'template': y['template'].id, 'stage': y['stage'], 'state': y['state'],
                                  'reason': y['reason']} for y in outs],
            'body_radius_pt': None if body_r is None else round(body_r, 3),
            'ring_radius_pt': None if ring_r is None else round(ring_r, 3), 'stem': None,
            'tolerance_pt': round(c.eps_line * W / s, 4), 'coverage': {k: round(v, 4) for k, v in x['coverage'].items()},
            'pose': x['pose'], 'symbol_layer': x['symbol_oc'], 'structure': x['signature'],
            'expected_geometry_pt': _expected_geometry_pt(c, x['pose_raw'], frame),
            'residual_bound': _residual(c, frame, s), 'established': est, 'ledger': ledger}


# ------------------------------------------------------------------------------------------------ page level

def strict_clip_problems(objs, owned, frame):
    """Every clip in effect for an owned path must be a strict axis-aligned rectangle containing the symbol."""
    env = frame.search_box(.5 + .25)
    clips = [o for o in objs if o.clip]
    for o in owned:
        for bbox, _ in o.state.get('clip', ()):
            src = [c for c in clips if c.bbox() is not None and bbox is not None and np.allclose(c.bbox(), bbox)]
            if not src or not all(_strict_rect(c.items) for c in src):
                return ['a clipping path that is not verifiably a rectangle']
            if not (bbox[0] <= env[0] and bbox[1] <= env[1] and bbox[2] >= env[2] and bbox[3] >= env[3]):
                return ['a clipping path that does not contain the symbol']
    return []


def _strict_rect(items):
    pts = [np.asarray(p[0], float) for op, p in items if op in ('m', 'l')]
    ops = [op for op, _ in items]
    if any(op == 'c' for op in ops) or ops.count('m') != 1:
        return False
    if len(pts) == 5 and np.allclose(pts[0], pts[4]):
        pts = pts[:4]
    if len(pts) != 4:
        return False
    P = np.array(pts)
    for i in range(4):
        a, b = P[i], P[(i + 1) % 4]
        if not (abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6):
            return False
    xs, ys = sorted(set(np.round(P[:, 0], 6))), sorted(set(np.round(P[:, 1], 6)))
    return len(xs) == 2 and len(ys) == 2 and abs(G.area(P)) > 0 and \
        abs(abs(G.area(P)) - (xs[1] - xs[0]) * (ys[1] - ys[0])) < 1e-6 * max(1.0, abs(G.area(P)))


def store_for(lib):
    st = getattr(lib, 'template_store', None)
    return st if st is not None else TL.TemplateStore()


def establish(doc, page, frame, vtype, lib, store=None):
    """Page-level automatic ownership: structure checks, engine verification, graphics-state checks."""
    structure = {}
    # Geometry only: a session cache (replacement.geometry_cache, bound to the exact document content) may supply
    # the parse of an unmodified page; it returns exactly what page_paths returns. No decision below changes.
    gc = getattr(lib, 'geometry_cache', None)
    objs = gc.page_paths(doc, page, structure) if gc is not None else cs.page_paths(doc, page, structure)
    layers = cs.oc_layers(doc, page)
    problems = ow.check_page_structure(doc, page, structure)
    if problems:
        _refuse(UNSUPPORTED, 'Unsupported PDF structure for safe editing: ' + '; '.join(problems))
    store = store or store_for(lib)
    ex = tuple(lib.config['drawing']['exclude_layers'])
    try:
        m = verify(objs, layers, frame, vtype, store.approved_for(vtype), ex)
    except ReviewRequired as r:
        for p in r.proposals:
            p['graphics_state_problems'] = state_problems(doc, page, objs, p['owned'], frame)
            p['waivable'] = not p['graphics_state_problems']
        r.objs, r.layers = objs, layers
        raise
    problems = state_problems(doc, page, objs, m['owned'], frame)
    if problems:
        _refuse(UNSUPPORTED, 'Unsupported graphics state for safe replacement: ' + '; '.join(problems), m['owned'])
    m['_objs'], m['_layers'] = objs, layers
    return m


def state_problems(doc, page, objs, owned, frame):
    return ow.check_owned_state(doc, page, owned, frame, cs.oc_xrefs(doc, page), set(doc.get_ocgs())) + \
        strict_clip_problems(objs, owned, frame)


def summary(m, layers):
    """JSON-safe description of an automatic manifest (records and UI)."""
    def d(o):
        return {'stream': o.stream, 'span': [o.start, o.end], 'paint': o.paint, 'layer': layers.get(o.oc),
                'bbox': [round(float(v), 2) for v in o.bbox()]}
    states = {}
    for e in m.get('ledger', ()):
        states[e['state']] = states.get(e['state'], 0) + 1
    return {'engine': m.get('engine'), 'decision': m.get('decision'), 'type': m['type'], 'owned': len(m['owned']),
            'owned_roles': sorted(m['roles'].get(id(o), '?') for o in m['owned']),
            'template': m.get('template'), 'agreeing_variants': m.get('agreeing_variants'),
            'unrelated_paths_in_envelope_preserved': [d(o) for o in m['preserved_in_envelope']],
            'excluded_layer_paths_preserved': len(m['excluded_layer_paths']),
            'port_contacts_preserved': len(m['port_contacts']), 'coverage': m['coverage'], 'pose': m.get('pose'),
            'body_radius_pt': m['body_radius_pt'], 'ring_radius_pt': m['ring_radius_pt'],
            'tolerance_pt': m['tolerance_pt'], 'residual_bound': m.get('residual_bound'), 'states': states,
            'established': m.get('established', [])}


# ------------------------------------------------------------------------------------------------ calibration

def measure_instance(objs, layers, frame, template, spans):
    """Maximum deviation (fraction of W) between an engineer-confirmed genuine instance (its exact path spans) and
    the template, in both directions, under the linework pose. Used only for tolerance calibration."""
    want = {tuple(s) for s in spans}
    sel = [o for o in objs if (o.stream, o.start, o.end) in want]
    if len(sel) != len(want):
        raise TL.TemplateError('instance path spans not found in the document')
    best = None
    for c in compiled_variants([template]):
        cands = candidates(sel, layers, frame)
        p, why = pose(c, cands, ())
        if p is None:
            continue
        s, R, t, _ = p
        dev = 0.0
        inst = []
        for k in cands:
            T = [((s * (R @ P.T)).T + t, cl) for P, cl in k.subs]
            if k.cls == 'fill':
                dev = max(dev, float(np.max([c.fill_distance(P).max() for P, _ in T])))
            else:
                S = _samples(T)
                inst.append(S)
                dev = max(dev, float(c.stroke_distance(S).max()))
        if inst:
            I = np.vstack(inst)
            for P, closed in c.strokes:
                Rs = G.resample(P, STEP, closed=closed)
                dev = max(dev, float(np.hypot(*(Rs[:, None, :] - I[None, :, :]).transpose(2, 0, 1)).min(1).max()))
        if best is None or dev < best:
            best = dev
    if best is None:
        raise TL.TemplateError('instance linework does not pose against the template')
    return best
