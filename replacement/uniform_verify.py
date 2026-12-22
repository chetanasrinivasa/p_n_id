"""Phase 3 saved-file checks for generalized (uniform-scale) replacement.

Added to replacement.apply.verify() alongside the existing checks, none of which is removed or relaxed. Every
check here is computed from the two documents re-read from disk (the original and the revised copy), the legend,
and the configured policy. The only things taken from the edit record are the template's identity (legend, or
which drawing block) and the content-stream xref; the template's paths, the source ports, the pipe connections
and the inserted geometry are all measured again. In particular the inserted geometry is never compared with the
editor's own plan here (the existing check does that); it is compared with the independently re-isolated template.
"""
from __future__ import annotations

import math
from collections import Counter

import fitz
import numpy as np

from . import contentstream as cs
from . import ownership_engine
from . import uniform_target as ut
from .annotations import page_annots
from .errors import ReplacementError


def exact_signature(o, layers):
    """Full-precision identity of a painted path: layer, paint, clip, graphics state, CTM and raw operands."""
    st = tuple(sorted((k, repr(v)) for k, v in o.state.items()))
    raw = tuple((op, tuple(float(x) for x in vals)) for op, vals in o.raw_items)
    return (layers.get(o.oc) if o.oc else None, o.paint, o.clip, st, tuple(np.round(o.ctm.ravel(), 12)), raw)


def _points(items):
    return [np.asarray(q, float) for _, pts in items for q in pts]


def fit(template_items, inserted_items):
    """Least-squares affine and similarity fits taking the template's points onto the inserted points."""
    X = np.array([p for items in template_items for p in _points(items)])
    Y = np.array([p for items in inserted_items for p in _points(items)])
    A = np.hstack([X, np.ones((len(X), 1))])
    M, *_ = np.linalg.lstsq(A, Y, rcond=None)
    L = M[:2, :2]
    sv = np.linalg.svd(L, compute_uv=False)
    affine_res = float(np.abs(A @ M - Y).max())
    # similarity (Umeyama, no reflection)
    mx, my = X.mean(0), Y.mean(0)
    Xc, Yc = X - mx, Y - my
    U, S, Vt = np.linalg.svd(Xc.T @ Yc)
    d = np.sign(np.linalg.det(U @ Vt))
    D = np.diag([1, d])
    R = U @ D @ Vt
    s = float((S * np.diag(D)).sum() / (Xc ** 2).sum())
    sim_res = float(np.abs(s * Xc @ R - Yc).max())
    return {'points': len(X), 'singular_values': [float(v) for v in sv],
            'anisotropy': float(sv.max() / sv.min() - 1), 'determinant': float(np.linalg.det(L)),
            'affine_residual_pt': affine_res, 'similarity_scale': s, 'similarity_residual_pt': sim_res,
            'similarity_rotation_deg': float(math.degrees(math.atan2(R[0, 1], R[0, 0])))}


def _template(rec, target_type, lib, before, oa_paths, la, policy):
    from . import vector_replace as vr
    prov = rec.get('replacement_source') or {}
    if prov.get('kind') == 'legend':
        paths, meas, _ = vr.legend_template(lib, target_type, policy)
        return paths, meas, 'legend'
    if prov.get('kind') == 'drawing_block':
        hit = [c for c in before['candidates'] if c['id'] == prov.get('id') and c['type'] == target_type
               and np.allclose(c['center'], prov['center'], atol=0.01)]
        if len(hit) != 1:
            raise ReplacementError('template drawing block not found again in the original detections')
        df = vr.frame_from_candidate(hit[0])
        man = ownership_engine.verify(oa_paths, la, df, target_type,
                                      ownership_engine.store_for(lib).approved_for(target_type),
                                      tuple(lib.config['drawing']['exclude_layers']))
        meas = ut.end_strokes(man['owned'], df.center, df.u, df.width, 'donor', policy['end_stroke_equal_length_tol_pt'])
        return man['owned'], meas, f"drawing block {hit[0]['id']}"
    raise ReplacementError(f'unknown template kind {prov.get("kind")!r}')


def checks(original, output, rec, cand, before, target_type, lib, frame, owned, oa_paths, la, ob_paths, lb,
           inserted, stamp):
    """Returns a list of (name, ok, detail) for the Phase 3 checks; all are mandatory."""
    out = []
    try:
        policy = ut.load_policy()
    except Exception as e:   # noqa: BLE001  any failure to read the policy fails the replacement
        return [('Phase 3 scale policy loaded', False, f'{type(e).__name__}: {e}')]
    ver = policy['verification']

    # -- template, re-isolated independently
    try:
        tpaths, tmeas, tname = _template(rec, target_type, lib, before, oa_paths, la, policy)
    except ReplacementError as e:
        return [('Target template re-isolated independently (legend or qualified drawing block)', False, str(e))]

    # 1. target identity (structure)
    same = (len(tpaths) == len(inserted)
            and all(t.paint == i.paint and [op for op, _ in t.items] == [op for op, _ in i.items]
                    for t, i in zip(tpaths, inserted)))
    out.append((f'Target symbol identity: inserted paths have the {target_type} template structure ({tname})', same,
                f'{len(inserted)} inserted, {len(tpaths)} template paths; paint and construction operators '
                + ('match' if same else 'DIFFER')))
    if not same:
        return out

    # 2. uniform scaling (affine fit)
    f = fit([t.items for t in tpaths], [i.items for i in inserted])
    ok = (f['anisotropy'] <= ver['max_anisotropy'] and f['determinant'] > 0
          and f['similarity_residual_pt'] <= ver['max_similarity_residual_pt'])
    out.append(('Uniform scaling: inserted geometry is one similarity of the template (no separate width/height '
                'scale, no mirror)', ok,
                f"affine fit over {f['points']} points: singular values {f['singular_values'][0]:.6f} / "
                f"{f['singular_values'][1]:.6f}, anisotropy {f['anisotropy'] * 100:.4f} % (limit "
                f"{ver['max_anisotropy'] * 100:.4f} %), determinant {f['determinant']:.6f}; similarity scale "
                f"{f['similarity_scale']:.6f}, rotation {f['similarity_rotation_deg']:.3f} deg, max residual "
                f"{f['similarity_residual_pt']:.5f} pt"))

    # 3. proportions, from the measured end strokes of the saved geometry
    try:
        src = ut.end_strokes(owned, frame.center, frame.u, frame.width, 'source (original file)',
                             policy['end_stroke_equal_length_tol_pt'])
        new = ut.end_strokes(inserted, (src['ports'][0] + src['ports'][1]) / 2, src['axis'], src['spacing'],
                             'inserted (revised file)')
    except ReplacementError as e:
        out.append(('Legend proportions preserved (end length / port spacing of the inserted symbol)', False, str(e)))
        return out
    p_t, p_n = tmeas['height'] / tmeas['spacing'], new['height'] / new['spacing']
    dev = abs(p_n / p_t - 1)
    out.append(('Legend proportions preserved (end length / port spacing of the inserted symbol)',
                dev <= ver['max_proportion_deviation'],
                f'template {p_t:.5f}, inserted {p_n:.5f}, deviation {dev * 100:.4f} % '
                f'(limit {ver["max_proportion_deviation"] * 100:.4f} %)'))

    # 4. scale within the configured policy (recomputed from the measurements, not taken from the record)
    ev = ut.evaluate_scale(src, tmeas, policy)
    s_meas = new['spacing'] / tmeas['spacing']
    ok = ev['accepted'] and abs(s_meas - ev['scale']) <= 1e-4 and abs(f['similarity_scale'] - ev['scale']) <= 1e-4
    out.append((f'Uniform scale within policy {policy["policy_id"]} (same size class, port-spacing tolerance)', ok,
                f"scale {ev['scale']:.6f} (inserted end strokes give {s_meas:.6f}); size class {ev['source_class']} "
                f"source / {ev['template_class']} template; port-spacing difference {ev['port_spacing_delta_pt']:.4f} "
                f"pt; {ev['reason']}"))

    # 5. connection ports and pipe ends
    owned_ids = {id(o) for o in owned}
    conns = ut.pipe_connections(oa_paths, owned_ids, src, la, policy)
    try:
        ut.check_connections(conns, src, policy, 'source (original file)')
        conn_err = None
    except ReplacementError as e:
        conn_err = str(e)
    al = ut.port_alignment(inserted, src, conns, policy, 'inserted (revised file)')
    pipe_ok = all(p['distance_to_target_end_stroke_pt'] <= policy['pipe_endpoint_axial_tol_pt'] and p['within_stroke']
                  for p in al['pipe_ends'])
    ok = conn_err is None and al['max_port_error_pt'] <= policy['port_alignment_tol_pt'] and pipe_ok
    out.append(('Connection ports: inserted end strokes on the source ports, unchanged pipe ends on the new end '
                'strokes', ok,
                (conn_err + '; ' if conn_err else '') +
                f"port error {al['port_error_pt'][0]:.5f} / {al['port_error_pt'][1]:.5f} pt (limit "
                f"{policy['port_alignment_tol_pt']} pt); pipe ends to target end stroke: "
                + ', '.join(f"port {p['port']} {p['layer']} {p['distance_to_target_end_stroke_pt']:.5f} pt"
                            f"{'' if p['within_stroke'] else ' OUTSIDE stroke'}" for p in al['pipe_ends'])))

    # 6. connecting pipeline segments unchanged, full precision
    sig_b = Counter(exact_signature(o, lb) for o in ob_paths)
    pipes = list({id(c['object']): c['object'] for cs_ in conns for c in cs_}.values())
    missing = [o for o in pipes if sig_b[exact_signature(o, la)] < 1]
    out.append(('Connecting pipeline segments unchanged (raw operands, CTM, state and layer at full precision)',
                bool(pipes) and not missing,
                f'{len(pipes)} segment(s) ending at the ports; {len(missing)} changed or missing'))

    # 7. exact removal and 8. unrelated geometry, full precision
    sa = [exact_signature(o, la) for o in oa_paths]
    sb = [exact_signature(o, lb) for o in ob_paths]
    ins_ids = {id(o) for o in inserted}
    removed = Counter(sa) - Counter(sb)
    added = Counter(sb) - Counter(sa)
    want = Counter(exact_signature(o, la) for o in owned)
    out.append(('Exact source removal: original minus revised is exactly the re-derived ownership manifest '
                '(full precision)', removed == want and sum(added.values()) == len(inserted),
                f'{sum(removed.values())} path(s) gone, {len(owned)} owned; {sum(added.values())} new, '
                f'{len(inserted)} inserted'))
    keep_a = [s for o, s in zip(oa_paths, sa) if id(o) not in owned_ids]
    keep_b = [s for o, s in zip(ob_paths, sb) if id(o) not in ins_ids]
    out.append(('Unrelated geometry preserved at full precision and in drawing order', keep_a == keep_b,
                f'{len(keep_a)} unrelated paths compared (raw operands, CTM, state, layer)'))

    # 9. collision clearance on the saved file
    with fitz.open(output) as b:
        boxes = [('word', tuple(w[:4])) for w in b[0].get_text('words') if not fitz.Rect(w[:4]).intersects(stamp)]
        boxes += [('annotation' if b.xref_get_key(a.xref, 'AP')[0] != 'null' else 'annotation_without_appearance',
                   tuple(a.rect)) for a in page_annots(b[0])]
    strokes = [o for o in inserted if o.stroked and not o.filled]
    half = ut._obj_half_width(strokes[0]) if strokes else 0.0
    col = ut.collisions(inserted, half, owned, [o for o in ob_paths if id(o) not in ins_ids], boxes, lb, policy)
    out.append(('Collision clearance: inserted symbol touches nothing the original symbol did not touch',
                not col['new_contacts'],
                f"{col['objects_checked']} nearby objects; {len(col['allowed_contacts'])} contact(s) the original "
                f"also had (pipe ends); {len(col['new_contacts'])} new; clearance to untouched objects "
                f"{col['clearance_pt']} pt; {len(col['report_only_overlaps'])} overlap(s) with invisible SHX-text "
                f"annotation boxes (reported only)" + (f"; NEW: {col['new_contacts'][:3]}" if col['new_contacts'] else '')))

    # 10. layer structure
    with fitz.open(original) as a, fitz.open(output) as b:
        ocg_a = {x: a.xref_object(x, compressed=True) for x in a.get_ocgs()}
        ocg_b = {x: b.xref_object(x, compressed=True) for x in b.get_ocgs()}
        ocp_a, ocp_b = a.xref_get_key(a.pdf_catalog(), 'OCProperties'), b.xref_get_key(b.pdf_catalog(), 'OCProperties')
        if ocp_a[0] == 'xref':
            ocp_a = (ocp_a, a.xref_object(int(ocp_a[1].split()[0]), compressed=True))
            ocp_b = (ocp_b, b.xref_object(int(ocp_b[1].split()[0]), compressed=True)) if ocp_b[0] == 'xref' else ocp_b
        props_a, props_b = cs.properties(a, a[0]), cs.properties(b, b[0])
    layers_in = {lb.get(o.oc) for o in inserted}
    layers_out = {la.get(o.oc) for o in owned}
    ok = ocg_a == ocg_b and ocp_a == ocp_b and props_a == props_b and layers_in == layers_out and len(layers_out) == 1
    out.append(('Original PDF layer structure preserved (OCG objects, /OCProperties, page /Properties; inserted '
                'symbol in the removed symbol\'s layer)', ok,
                f'{len(ocg_a)} OCG objects byte-identical: {ocg_a == ocg_b}; /OCProperties identical: {ocp_a == ocp_b}; '
                f'/Properties identical: {props_a == props_b}; inserted layer {sorted(map(str, layers_in))}, removed '
                f'layer {sorted(map(str, layers_out))}'))

    # 11. saved document integrity after reopening
    problems = []
    try:
        with fitz.open(output) as b:
            if b.is_repaired:
                problems.append('MuPDF had to repair the file')
            if b.needs_pass or b.is_encrypted:
                problems.append('encrypted')
            for x in b[0].get_contents():
                try:
                    cs.tokenize(b.xref_stream(x))
                except Exception as e:   # noqa: BLE001
                    problems.append(f'content stream {x}: {e}')
            n_paths = len(cs.page_paths(b, b[0]))
            b[0].get_pixmap(matrix=fitz.Matrix(.25, .25), alpha=False)
            data = b.tobytes()
        with fitz.open(stream=data, filetype='pdf') as c:
            if len(cs.page_paths(c, c[0])) != n_paths:
                problems.append('re-serialised copy parses differently')
    except Exception as e:   # noqa: BLE001
        problems.append(f'{type(e).__name__}: {e}')
    out.append(('Saved-document integrity after reopening (no repair, streams parse, page renders, re-serialises)',
                not problems, '; '.join(problems) or f'{len(ob_paths)} paths parsed; render and re-serialisation OK'))
    return out
