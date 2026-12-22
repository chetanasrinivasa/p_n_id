"""Layer-preserving vector replacement of one recognised valve symbol (P2D, hardened in P3A).

Instead of painting over the old symbol (engine.draw_ball_overlay) or redacting
a rectangle (which also removes or alters neighbouring geometry), this edits
the page content stream directly. The stages are kept separate:

1. Candidate localisation and classification: recognition (frame, type).
2. Primitive ownership (replacement/ownership.py): which painted paths belong
   to the symbol, matched against the type's structural template. Unrelated
   paths inside the envelope are preserved; ambiguous ownership, incomplete
   coverage and unsupported PDF structure/graphics state refuse the edit.
   (P2D removed every path inside the envelope: finding C-01.)
3. Replacement planning (Phase 3, plan_uniform): the legend symbol (PSO-0100)
   or the drawing's own block of the target type (itself ownership-resolved)
   placed by translation, rotation and ONE uniform scale that takes the
   template's measured end-stroke midpoints exactly onto the source's measured
   end-stroke midpoints. Width and height are never fitted independently. The
   configurable policy (replacement/uniform_target.py, scale_policy.json)
   decides size class, scale tolerance, pipe connection and collisions, and
   refuses otherwise. The earlier frame mapping (replacement_paths), which fits
   port spacing and end length separately, is kept only for the read-only
   legacy callers and tests that document it; no editor path uses it.
4. Document modification: remove exactly the owned byte spans (plus empty
   `q ... Q` wrappers that only held their state) and insert the replacement
   at the same position in the same stream, so it sits in the same
   marked-content block (/OC layer), under the same CTM and stroke state. A
   content stream referenced by more than one page/object is copied first.
5. Independent verification of the saved file: replacement/apply.py. It
   re-derives the ownership manifest from the original document rather than
   trusting the edit record.

Nothing falls back to an overlay: any failed precondition or verification
raises ReplacementError and no output is written.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

import fitz
import numpy as np

from recognition import library as reclib
from recognition.candidates import Frame
from recognition.primitives import Primitives
from recognition.pipeline import classify_frame

from . import contentstream as cs
from . import geometry_cache
from . import ownership
from . import ownership_engine
from . import progress_stages
from . import uniform_target as ut
from .annotations import page_annots
from .errors import ReplacementError  # noqa: F401  (re-exported)

ENVELOPE_TOL = 0.04          # canonical units around the end-stroke box
INTERIOR = 0.45              # foreign paths entering |x|,|y| < this are refused
ASPECT_TOL = 0.05            # target ratio must be within 5 % of the replacement's legend ratio
STATE_OPS = {'w', 'J', 'j', 'M', 'd', 'ri', 'i', 'gs'}
TEXT_LAYERS_DEFAULT = ('ITTEXT', 'Text', '99FORMATO', 'IHHATCH')


# --------------------------------------------------------------------------- geometry helpers

def frame_from_candidate(c):
    a = np.radians(c.get('angle_deg', 0.0))
    u = np.array([np.cos(a), np.sin(a)])
    n = np.array([-u[1], u[0]])
    sc = c.get('scale')
    if sc:
        w, h = sc['port_spacing'], sc['end_length']
    else:   # baseline engine candidate: horizontal, bbox spans ports x end strokes
        x0, y0, x1, y1 = c['bbox']
        w, h = x1 - x0, y1 - y0
    return Frame(np.asarray(c['center'], float), u, n, float(w), float(h), np.zeros((2, 4)))


def _clip_enters(p, q, lim):
    """Does segment p-q (canonical) pass through the open box |x|,|y| < lim? (Liang-Barsky)"""
    t0, t1 = 0.0, 1.0
    d = q - p
    for k in range(2):
        for s in (-1, 1):
            num = lim - s * p[k]
            den = s * d[k]
            if abs(den) < 1e-12:
                if num <= 0:
                    return False
                continue
            t = num / den
            if den > 0:
                t1 = min(t1, t)
            else:
                t0 = max(t0, t)
            if t0 >= t1:
                return False
    return True


def _enters_interior(obj, frame, lim=INTERIOR):
    for sp in obj.subpaths:
        c = frame.to_canonical(sp)
        if len(c) == 1 and (np.abs(c[0]) < lim).all():
            return True
        for a, b in zip(c[:-1], c[1:]):
            if _clip_enters(a, b, lim):
                return True
    return False


def _layer(obj, layers):
    return layers.get(obj.oc) if obj.oc else None


def _signature(obj, layers, nd=2):
    """Comparable identity of a painted path: layer, paint operator, state and geometry."""
    geo = tuple((op, tuple(np.round(np.asarray(p, float).ravel(), nd))) for op, p in obj.items)
    st = tuple((k, str(obj.state[k])) for k in ('w', 'J', 'j', 'RG', 'rg', 'CS', 'cs', 'gs'))
    return (_layer(obj, layers), obj.paint, obj.clip, st, geo)


def _prims(objs):
    segs, slay, fills, flay = [], [], [], []
    for o in objs:
        if o.clip:
            continue
        if o.filled:
            fills.append(o.points())
            flay.append(o.oc or '')
        elif o.stroked:
            for sp in o.subpaths:
                for a, b in zip(sp[:-1], sp[1:]):
                    segs.append((*a, *b))
                    slay.append(o.oc or '')
    return Primitives(np.array(segs, float).reshape(-1, 4), np.array(slay, dtype=object), fills, flay)


# --------------------------------------------------------------------------- selection

def select_symbol(objs, layers, frame, exclude_layers=TEXT_LAYERS_DEFAULT):
    """LEGACY P2D envelope selection: every eligible path wholly inside the envelope. It does NOT establish
    ownership (finding C-01) and is no longer used to decide what is removed; see ownership_engine."""
    lim = .5 + ENVELOPE_TOL
    inside, foreign = [], []
    for o in objs:
        if o.clip or _layer(o, layers) in exclude_layers or not o.subpaths:
            continue
        c = frame.to_canonical(o.points())
        if (np.abs(c) <= lim).all():
            inside.append(o)
        elif _enters_interior(o, frame):
            foreign.append(o)
    if not inside:
        raise ReplacementError('No vector paths found inside the symbol envelope')
    if foreign:
        raise ReplacementError(
            f'{len(foreign)} path(s) of other objects cross the symbol body '
            f"({', '.join(sorted({str(_layer(o, layers)) for o in foreign}))}); they cannot be separated safely")
    if len({o.stream for o in inside}) != 1:
        raise ReplacementError('Symbol paths are spread over several content streams')
    if len({o.oc for o in inside}) != 1 or inside[0].oc is None:
        raise ReplacementError('Symbol paths are not in exactly one optional-content layer: '
                               f"{sorted({str(_layer(o, layers)) for o in inside})}")
    return inside


def check_selection(objs, selected, frame, lib, expected_type):
    """The selection alone must classify as the recognised symbol, and the page without it must not."""
    sel = set(map(id, selected))
    rest = [o for o in objs if id(o) not in sel and not o.clip]
    box = frame.search_box(1.6)
    near = [o for o in rest if o.subpaths and _bbox_overlap(o.bbox(), box)]
    with_sel = classify_frame(_prims(selected + near), frame, lib)['decision']
    without = classify_frame(_prims(near), frame, lib)['decision']
    if (with_sel['status'], with_sel['best']) != ('classified', expected_type):
        raise ReplacementError(f'Selected paths classify as {with_sel["best"]} ({with_sel["status"]}), '
                               f'not {expected_type}')
    if without['status'] == 'classified':
        raise ReplacementError(f'Removing the selection still leaves a {without["best"]} symbol')
    return with_sel, without


def _bbox_overlap(b, box):
    return b and not (b[2] < box[0] or b[0] > box[2] or b[3] < box[1] or b[1] > box[3])


# --------------------------------------------------------------------------- replacement geometry

def _legend_paths(legend_path):
    """Parsed legend page, cached per process and bound to the legend file's SHA-256 (the bytes that were hashed
    are the bytes that are parsed), so a changed legend file is never served from the cache."""
    data = Path(legend_path).read_bytes()
    return _legend_paths_bound(str(legend_path), hashlib.sha256(data).hexdigest(), data)


@lru_cache(maxsize=2)
def _legend_paths_bound(legend_path, digest, data):
    with fitz.open(stream=data, filetype='pdf') as doc:
        page = doc[0]
        return cs.page_paths(doc, page), cs.oc_layers(doc, page)


def _map_paths(src_objs, src_frame, frame):
    out = []
    for o in src_objs:
        items = [(op, [frame.to_page(src_frame.to_canonical(np.asarray(p, float))) for p in pts]) for op, pts in o.items]
        scale = np.sqrt(abs(np.linalg.det(o.ctm[:2, :2])))
        out.append({'paint': o.paint, 'items': items, 'line_width_pt': o.state['w'] * scale,
                    'J': o.state['J'], 'j': o.state['j'], 'stroked': o.stroked, 'filled': o.filled})
    return out


def find_donor(objs, layers, detections, target_type, frame, lib, exclude_center):
    """A classified instance of target_type in the same drawing with the target's proportions whose paths
    isolate cleanly: the project's own block for that variant. Same orientation preferred (keeps handedness)."""
    pool = [c for c in detections or () if c['recognition_status'] == 'classified' and c['type'] == target_type
            and abs(c['scale']['ratio'] / frame.ratio - 1) <= ASPECT_TOL
            and np.hypot(c['center'][0] - exclude_center[0], c['center'][1] - exclude_center[1]) > 1]
    pool.sort(key=lambda c: (abs(((c['angle_deg'] - frame.angle) + 90) % 180 - 90) > 2,
                             abs(c['scale']['ratio'] / frame.ratio - 1), -c['match_score']))
    for c in pool:
        df = frame_from_candidate(c)
        try:
            man = ownership_engine.verify(objs, layers, df, target_type,
                                          ownership_engine.store_for(lib).approved_for(target_type),
                                          tuple(lib.config['drawing']['exclude_layers']))
            sel = man['owned']
            check_selection(objs, sel, df, lib, target_type)
        except ReplacementError:
            continue
        return c, df, sel
    return None


def replacement_paths(lib, target_type, frame, objs=None, layers=None, detections=None, exclude_center=None):
    """Replacement geometry mapped into the target frame, and its provenance.

    Source 1: the legend symbol, when the target's proportions match it (within ASPECT_TOL).
    Source 2: otherwise, the drawing's own block of target_type with matching proportions (find_donor).
    Otherwise ReplacementError: geometry is never stretched to fit."""
    sym = lib.by_type.get(target_type)
    if sym is None or not sym.supported:
        raise ReplacementError(f'No supported library symbol for {target_type!r}')
    if abs(frame.ratio / sym.frame.ratio - 1) <= ASPECT_TOL:
        lobjs, llayers = _legend_paths(str(lib.legend_path))
        lf = sym.frame
        try:   # the legend symbol's own paths only, never other legend ink in its box
            src = ownership_engine.verify(lobjs, llayers, lf, target_type,
                                          ownership_engine.store_for(lib).approved_for(target_type),
                                          tuple(lib.config['legend']['exclude_layers']))['owned']
        except ReplacementError as e:
            raise ReplacementError(f'Legend geometry for {target_type!r} cannot be isolated: {e}') from e
        return _map_paths(src, lf, frame), {'kind': 'legend', 'symbol': target_type,
                                            'legend': lib.config['legend']['drawing_number'],
                                            'legend_region': sym.legend_region}
    donor = find_donor(objs, layers, detections, target_type, frame, lib, exclude_center) if objs else None
    if donor is None:
        raise ReplacementError(
            f'Target proportions (port spacing / end length {frame.ratio:.2f}) differ from the legend '
            f'{target_type} ({sym.frame.ratio:.2f}) by more than {ASPECT_TOL:.0%}, and no cleanly isolated '
            f'{target_type} block with these proportions exists in the drawing; geometry is not stretched to fit')
    c, df, sel = donor
    return _map_paths(sel, df, frame), {
        'kind': 'drawing_block', 'symbol': target_type, 'center': [round(v, 2) for v in c['center']],
        'orientation': c['orientation'], 'ratio': c['scale']['ratio'], 'paths': len(sel),
        'note': "project block variant not in the legend; copied from the drawing's own classified instance"}


def _line_scale(o):
    return float(np.sqrt(abs(np.linalg.det(o.ctm[:2, :2]))))


def legend_template(lib, target_type, policy):
    """The qualified legend symbol of target_type: its ownership-verified paths and measured end strokes."""
    sym = lib.by_type.get(target_type)
    if sym is None or not sym.supported:
        raise ReplacementError(f'No supported library symbol for {target_type!r}')
    lobjs, llayers = _legend_paths(str(lib.legend_path))
    try:   # the legend symbol's own paths only, never other legend ink in its box
        src = ownership_engine.verify(lobjs, llayers, sym.frame, target_type,
                                      ownership_engine.store_for(lib).approved_for(target_type),
                                      tuple(lib.config['legend']['exclude_layers']))['owned']
    except ReplacementError as e:
        raise ReplacementError(f'Legend geometry for {target_type!r} cannot be isolated: {e}') from e
    meas = ut.end_strokes(src, sym.frame.center, sym.frame.u, sym.frame.width, f'legend {target_type}',
                          policy['end_stroke_equal_length_tol_pt'])
    return src, meas, {'kind': 'legend', 'symbol': target_type, 'legend': lib.config['legend']['drawing_number'],
                       'legend_region': sym.legend_region}


def _donor_templates(objs, layers, detections, target_type, lib, exclude_center, policy, angle, want_class):
    """Classified blocks of target_type in the same drawing, of the source's size class (by their recognised
    frame; measured again below), whose paths isolate cleanly (ownership verified and selection-checked), with their
    measured end strokes. Same orientation first (only for a stable order)."""
    pool = [c for c in detections or () if c['recognition_status'] == 'classified' and c['type'] == target_type
            and c.get('scale') and np.hypot(c['center'][0] - exclude_center[0], c['center'][1] - exclude_center[1]) > 1
            and ut.size_class(c['scale']['end_length'], c['scale']['port_spacing'], policy) == want_class]
    pool.sort(key=lambda c: (abs(((c['angle_deg'] - angle) + 90) % 180 - 90) > 2, -c['match_score'], c['id']))
    for c in pool:
        df = frame_from_candidate(c)
        try:
            man = ownership_engine.verify(objs, layers, df, target_type,
                                          ownership_engine.store_for(lib).approved_for(target_type),
                                          tuple(lib.config['drawing']['exclude_layers']))
            sel = man['owned']
            check_selection(objs, sel, df, lib, target_type)
            meas = ut.end_strokes(sel, df.center, df.u, df.width, f'donor {c["id"]}',
                                  policy['end_stroke_equal_length_tol_pt'])
        except ReplacementError:
            continue
        yield sel, meas, {'kind': 'drawing_block', 'symbol': target_type, 'id': c['id'],
                          'center': [round(v, 2) for v in c['center']], 'orientation': c['orientation'],
                          'ratio': c['scale']['ratio'], 'paths': len(sel),
                          'note': "project block of the target type, copied from the drawing's own classified "
                                  "instance (ownership verified)"}


def _jsonable(v):
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items() if k != 'object'}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, np.ndarray):
        return [_jsonable(x) for x in v.tolist()]
    if isinstance(v, np.generic):
        return v.item()
    return v


def page_text_boxes(page, policy):
    col = policy['collision']
    boxes = []
    if col.get('check_text_words', True):
        boxes += [('word', tuple(w[:4])) for w in page.get_text('words')]
    if col.get('check_annotation_boxes', True):
        doc = page.parent
        # page_annots: the same annotations in the same order as page.annots(), read in linear time
        for a in page_annots(page):
            visible = doc.xref_get_key(a.xref, 'AP')[0] != 'null'
            boxes.append(('annotation' if visible else 'annotation_without_appearance', tuple(a.rect)))
    return boxes


def plan_uniform(lib, target_type, frame, selected, objs, layers, detections=None, exclude_center=None,
                 boxes=(), policy=None):
    """Generalized replacement geometry (Phase 3): the target template placed by one uniform similarity
    on the source's measured connection ports, accepted only within the configured policy.

    selected: the source symbol's ownership-established paths (removed); objs/layers: the parsed page.
    Returns (paths, provenance); provenance['uniform'] holds every measurement and decision.
    Raises ReplacementError naming the failed condition; geometry is never stretched or moved to fit."""
    policy = policy or ut.load_policy()
    if exclude_center is None:
        exclude_center = frame.center
    eq = policy['end_stroke_equal_length_tol_pt']
    src = ut.end_strokes(selected, frame.center, frame.u, frame.width, 'source', eq)
    fp = frame.ports()
    dev = max(float(np.linalg.norm(src['ports'][k] - fp[k])) for k in (0, 1))
    if dev > policy['source_frame_consistency_tol_pt']:
        raise ReplacementError(f'source: measured end-stroke ports differ from the recognised frame by {dev:.3f} pt')
    sel_ids = {id(o) for o in selected}
    conns = ut.pipe_connections(objs, sel_ids, src, layers, policy)
    ut.check_connections(conns, src, policy)
    strokes = [o for o in selected if o.stroked and not o.filled]
    half = (strokes[0].state['w'] * _line_scale(strokes[0]) / 2) if strokes else 0.0
    foreign = [o for o in objs if id(o) not in sel_ids]

    def templates():
        try:   # planner only: the session cache may supply the qualified legend template (see geometry_cache)
            gc = geometry_cache.for_lib(lib)
            yield (gc.legend_template(lib, target_type, policy, legend_template) if gc is not None
                   else legend_template(lib, target_type, policy))
        except ReplacementError as e:
            evaluations.append({'template': 'legend', 'accepted': False, 'reason': str(e)})
        src_class = ut.size_class(src['height'], src['spacing'], policy)
        if src_class is None:
            return
        n = 0
        for t in _donor_templates(objs, layers, detections, target_type, lib, exclude_center, policy, frame.angle,
                                  src_class):
            n += 1
            yield t
        if n == 0:
            evaluations.append({'template': 'drawing blocks', 'accepted': False,
                                'reason': f'no isolable {target_type} block of size class {src_class!r} in the drawing'})

    evaluations, chosen = [], None
    for tpaths, tpl, prov in templates():
        name = 'legend' if prov['kind'] == 'legend' else f"drawing block {prov['id']}"
        ev = ut.evaluate_scale(src, tpl, policy)
        row = {'template': name, **{k: v for k, v in ev.items() if k != 'policy_id'}}
        evaluations.append(row)
        if not ev['accepted']:
            continue
        T, s, rot = ut.similarity(tpl['ports'], src['ports'])
        paths = ut.transform_paths(tpaths, T, _line_scale)
        try:
            al = ut.port_alignment(paths, src, conns, policy)
            ut.check_alignment(al, policy)
            col = ut.collisions(paths, half, selected, foreign, boxes, layers, policy)
            ut.check_collisions(col)
        except ReplacementError as e:
            row.update(accepted=False, reason=str(e))
            continue
        chosen = (paths, prov, ev, T, rot, al, col)
        break
    if chosen is None:
        why = '; '.join(f"{e['template']}: {e['reason']}" for e in evaluations) or 'no qualified template'
        raise ReplacementError(f'No uniform placement of {target_type} satisfies scale policy '
                               f'{policy["policy_id"]}: {why}')
    paths, prov, ev, T, rot, al, col = chosen
    uniform = {
        'method': 'uniform similarity on measured connection ports (translation, rotation, one scale; no mirror)',
        'policy_id': policy['policy_id'], 'policy_status': policy['status'],
        'scale': ev['scale'], 'rotation_deg': rot, 'anisotropy': 0.0, 'transform_row_vector': T.tolist(),
        'size_class': ev['source_class'], 'template_class': ev['template_class'],
        'port_spacing_delta_pt': ev['port_spacing_delta_pt'],
        'source': {'ports': src['ports'], 'end_lengths_pt': src['lengths'], 'port_spacing_pt': src['spacing'],
                   'frame_port_deviation_pt': dev},
        'template': {'port_spacing_pt': ev['template_port_spacing_pt'], 'end_length_pt': ev['template_end_length_pt'],
                     'proportion': ev['template_proportion']},
        'target_end_length_pt': ev['target_end_length_pt'],
        'end_length_change_per_side_pt': ev['end_length_change_per_side_pt'],
        'port_alignment': {'port_error_pt': al['port_error_pt'], 'max_port_error_pt': al['max_port_error_pt'],
                           'pipe_ends': al['pipe_ends']},
        'connections': [[{k: v for k, v in c.items() if k not in ('object', 'far')} for c in cs_] for cs_ in conns],
        'collision': col, 'evaluations': evaluations,
        'handedness': 'template handedness kept (rotation only, no reflection)'}
    return paths, dict(prov, uniform=_jsonable(uniform))


def _fmt(v):
    s = f'{v:.3f}'.rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def emit(paths, user_from_page, stroke_state):
    """Content-stream text for the replacement, in the user space of the insertion point."""
    def tu(p):
        v = np.array([p[0], p[1], 1.0]) @ user_from_page
        return f'{_fmt(v[0])} {_fmt(v[1])}'
    lines = ['q', f"{_fmt(stroke_state['w'])} w", f"{_fmt(stroke_state['J'])} J", f"{_fmt(stroke_state['j'])} j"]
    # P3A: carry the original symbol's colour state explicitly instead of inheriting whatever is current at
    # the insertion point (a removed `q ... Q` wrapper may have held it)
    if stroke_state.get('gs'):
        lines.append(f"/{stroke_state['gs']} gs")
    for space, col, sop in (('CS', 'RG', 'CS'), ('cs', 'rg', 'cs')):
        if stroke_state.get(space):
            lines.append(f"/{stroke_state[space]} {sop}")
        if stroke_state.get(col):
            op, nums = stroke_state[col]
            lines.append(' '.join(_fmt(v) for v in nums) + f' {op}')
    for p in paths:
        body = []
        for op, pts in p['items']:
            if op == 'h':
                body.append('h')
            else:
                body.append(' '.join(tu(q) for q in pts) + f' {op}')
        if p['stroked'] and not p['filled']:
            lines += body + [p['paint']]
        else:   # filled paths keep the legend's own fill state (e.g. 0 w, 0 j)
            lines += ['q', f"{_fmt(p['j'])} j", f"{_fmt(p['line_width_pt'] / stroke_state['_scale'])} w"] + body + \
                     [p['paint'], 'Q']
    lines.append('Q')
    return ('\n' + '\n'.join(lines) + '\n').encode('latin-1')


# --------------------------------------------------------------------------- stream editing

def _wrapper_span(toks, start, end):
    """Extend [start, end) over an enclosing 'q <state ops> ... Q' that holds nothing else."""
    idx = {t.start: i for i, t in enumerate(toks)}
    i = idx.get(start)
    j = next((k for k, t in enumerate(toks) if t.end == end), None)
    if i is None or j is None:
        return start, end
    k = i - 1
    while k >= 0 and not (toks[k].kind == 'op' and toks[k].value == 'q'):
        if toks[k].kind == 'op' and toks[k].value not in STATE_OPS:
            return start, end
        if toks[k].kind not in ('op', 'num', 'name', 'arr_open', 'arr_close'):
            return start, end
        k -= 1
    if k < 0 or j + 1 >= len(toks) or not (toks[j + 1].kind == 'op' and toks[j + 1].value == 'Q'):
        return start, end
    return toks[k].start, toks[j + 1].end


def _reference_count(doc, xref):
    pat = re.compile(rf'(?<!\d){xref} 0 R')
    n = 0
    for x in range(1, doc.xref_length()):
        try:
            n += len(pat.findall(doc.xref_object(x, compressed=True)))
        except Exception:
            pass
    return n


def _private_stream(doc, page, stream_index):
    """Return a content-stream xref used only by this page; copy it first if it is shared."""
    contents = page.get_contents()
    xref = contents[stream_index]
    refs = _reference_count(doc, xref)
    if refs <= 1:
        return xref, False
    new = doc.get_new_xref()
    doc.update_object(new, '<<>>')
    doc.update_stream(new, doc.xref_stream(xref))
    contents = list(contents)
    contents[stream_index] = new
    doc.xref_set_key(page.xref, 'Contents', '[' + ' '.join(f'{c} 0 R' for c in contents) + ']')
    return new, True


def establish_ownership(doc, page, frame, vtype, lib):
    """Automatic ownership (P4 2B-R2): the Approach C engine against APPROVED templates
    (replacement.ownership_engine.establish). Raises OwnershipError on refusal and
    ownership_engine.ReviewRequired when only engineer review could authorize the removal.
    Returns the manifest (with the parsed '_objs' and '_layers')."""
    return ownership_engine.establish(doc, page, frame, vtype, lib)


def establish_ownership_legacy_2b(doc, page, frame, vtype, lib):
    """LEGACY Phase 2B resolver (ownership.resolve), superseded: independent verification NO-GO (B2-01..B2-03).
    Not used by any production path; retained only so that the 2B regression tests keep documenting its behaviour.
    Parse the page, refuse unsupported structure, and resolve which paths the symbol owns."""
    structure = {}
    objs = cs.page_paths(doc, page, structure)
    layers = cs.oc_layers(doc, page)
    problems = ownership.check_page_structure(doc, page, structure)
    if problems:
        raise ownership.OwnershipError('Unsupported PDF structure for safe editing: ' + '; '.join(problems))
    manifest = ownership.resolve(objs, layers, frame, vtype, tuple(lib.config['drawing']['exclude_layers']))
    problems = ownership.check_owned_state(doc, page, manifest['owned'], frame, cs.oc_xrefs(doc, page),
                                           set(doc.get_ocgs()))
    if problems:
        raise ownership.OwnershipError('Unsupported graphics state for safe replacement: ' + '; '.join(problems))
    manifest['_objs'], manifest['_layers'] = objs, layers
    return manifest


def edit_document(doc, page_no, candidate, target_type, lib, detections=None):
    """Perform the replacement in an open (in-memory) document. Returns the edit record."""
    page = doc[page_no]
    frame = frame_from_candidate(candidate)
    manifest = establish_ownership(doc, page, frame, candidate['type'], lib)
    objs, layers, selected = manifest['_objs'], manifest['_layers'], manifest['owned']
    with_sel, without = check_selection(objs, selected, frame, lib, candidate['type'])
    strokes = [o for o in selected if o.stroked and not o.filled]
    if not strokes:
        raise ReplacementError('Symbol has no stroked path to take stroke properties from')
    ref = strokes[0]
    progress_stages.report('align')
    new_paths, source = plan_uniform(lib, target_type, frame, selected, objs, layers, detections,
                                     candidate['center'], page_text_boxes(page, ut.load_policy()))

    progress_stages.report('write')
    xref, copied = _private_stream(doc, page, ref.stream)
    data = doc.xref_stream(xref)
    toks = cs.tokenize(data)
    spans = sorted(_wrapper_span(toks, o.start, o.end) for o in selected)
    for a, b in zip(spans[:-1], spans[1:]):
        if a[1] > b[0]:
            raise ReplacementError('Overlapping path spans in content stream')
    insert_at = next(s for s, e in spans if s <= ref.start < e)   # same CTM/state as the stroked paths
    pm = np.array([[page.transformation_matrix.a, page.transformation_matrix.b, 0],
                   [page.transformation_matrix.c, page.transformation_matrix.d, 0],
                   [page.transformation_matrix.e, page.transformation_matrix.f, 1]], float)
    user_to_page = ref.ctm @ pm
    fill_ref = next((o for o in selected if o.filled), ref)
    state = {'w': ref.state['w'], 'J': ref.state['J'], 'j': ref.state['j'], 'gs': ref.state.get('gs'),
             'CS': ref.state.get('CS'), 'RG': ref.state.get('RG'),
             'cs': fill_ref.state.get('cs'), 'rg': fill_ref.state.get('rg'),
             '_scale': np.sqrt(abs(np.linalg.det(ref.ctm[:2, :2])))}
    text = emit(new_paths, np.linalg.inv(user_to_page), state)
    out, pos = [], 0
    for s, e in spans:
        out.append(data[pos:s])
        if s == insert_at:
            out.append(text)
        pos = e
    out.append(data[pos:])
    doc.update_stream(xref, b''.join(out))
    return {
        'page': page_no, 'content_stream_xref': xref, 'stream_copied_because_shared': copied,
        'layer': _layer(ref, layers), 'oc_property': ref.oc, 'ocg_xref': cs.oc_xrefs(doc, page).get(ref.oc),
        'removed': [{'stream': o.stream, 'span': [o.start, o.end], 'paint': o.paint,
                     'bbox': [round(v, 2) for v in o.bbox()], 'oc_property': o.oc}
                    for o in selected],
        'ownership': ownership_engine.summary(manifest, layers),
        'removed_signatures': [_signature(o, layers) for o in selected],
        'inserted_count': len(new_paths), 'insert_offset': insert_at, 'replacement_source': source,
        'uniform_plan': source['uniform'],
        'stroke_state': {k: ref.state[k] for k in ('w', 'J', 'j', 'RG', 'CS')},
        'expected_inserted_items': [p['items'] for p in new_paths],
        'selection_check': {'with_selection': with_sel['best'], 'without_selection': without['status']},
        'frame': {'center': [float(v) for v in frame.center], 'angle_deg': round(frame.angle, 3),
                  'port_spacing': frame.width, 'end_length': frame.height,
                  'ports': [[round(float(v), 3) for v in p] for p in frame.ports()]},
    }


def demo_title():
    return 'DEMO ONLY - P&ID vector replacement'


KEYWORDS = 'vector-replacement P2D DEMO ONLY'


def summarize_paths(path):
    with fitz.open(path) as doc:
        page = doc[0]
        objs = cs.page_paths(doc, page)
        layers = cs.oc_layers(doc, page)
        return Counter(_layer(o, layers) for o in objs)
