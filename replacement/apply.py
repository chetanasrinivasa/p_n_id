"""Approved vector replacement: guards, edit, save, independent verification.

apply_vector() writes the revised copy only if the verification is accepted.
It never falls back to the graphical overlay (engine.apply); a failure raises
ReplacementError and leaves no output file.

Verification outcomes (P3A, finding M-01): every check is PASS, FAIL or
INCONCLUSIVE. INCONCLUSIVE is never counted as passed. Acceptance policy
(accepted()): no check FAILs and every MANDATORY check PASSes. Only the
raster re-recognition check is non-mandatory, because its own control (the
original symbol recognised from its rendering) can fail near hatch or
equipment; it is then reported as INCONCLUSIVE.

The verification does not trust the editor's deletion set (P3A, finding C-01):
it re-derives the ownership manifest from the original file, audits the
removed ink against the type template with a separate raster method, proves
that every unrelated path (including those inside the symbol envelope)
survives, and limits permitted rendered change to the removed and inserted ink
rather than exempting the whole envelope.

Phase 3 (generalized uniform-scale replacement): eleven further mandatory checks
(replacement/uniform_verify.py), measured again from the saved file: target
identity, uniform scaling (affine fit against the re-isolated template),
legend proportions, scale within the configured policy, port and pipe-end
alignment, connecting pipes unchanged at full precision, exact removal,
unrelated geometry at full precision, collision clearance, layer structure
and saved-document integrity after reopening. An edit record without a
uniform plan fails. No existing check is removed or relaxed.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import fitz
import numpy as np

import engine
from recognition import library as reclib, pipeline, rendered
from recognition.ocr import read_tag

from . import contentstream as cs
from .annotations import page_annots
from . import ownership
from . import ownership_engine
from . import progress_stages
from .vector_replace import (KEYWORDS, ReplacementError, _layer, _signature, demo_title, edit_document,
                             establish_ownership, frame_from_candidate)

STAMP = fitz.Rect(1600, 1050, 1820, 1100)   # same verified-blank region as the overlay baseline
STAMP_TEXT = ('DEMO ONLY - NOT FOR ENGINEERING USE\n'
              'Vector symbol replaced in PDF; valve ID/specification not revised.')
NEAR = 1.0   # pt: re-detected candidate must be within this distance of the reviewed one


PASS, FAIL, INCONCLUSIVE = 'PASS', 'FAIL', 'INCONCLUSIVE'


def _check(name, ok, detail='', mandatory=True):
    return {'check': name, 'status': PASS if ok else FAIL, 'passed': bool(ok), 'mandatory': mandatory,
            'detail': detail}


def _inconclusive(name, detail, mandatory=False):
    return {'check': name, 'status': INCONCLUSIVE, 'passed': False, 'mandatory': mandatory, 'detail': detail}


def _status(c):
    return c.get('status', PASS if c['passed'] else FAIL)


def accepted(checks):
    """Acceptance policy: no FAIL, and every mandatory check PASS (an inconclusive mandatory check rejects)."""
    return bool(checks) and all(_status(c) != FAIL for c in checks) and \
        all(_status(c) == PASS for c in checks if c.get('mandatory', True))


def tally(checks):
    """Counts by outcome, for display and records."""
    st = [_status(c) for c in checks]
    return {'pass': st.count(PASS), 'fail': st.count(FAIL), 'inconclusive': st.count(INCONCLUSIVE),
            'total': len(st), 'mandatory': sum(1 for c in checks if c.get('mandatory', True))}


def _find(cands, center, tol=NEAR):
    hits = [c for c in cands if np.hypot(c['center'][0] - center[0], c['center'][1] - center[1]) <= tol]
    return hits[0] if len(hits) == 1 else None


def _redetect(path, center, lib):
    """Fresh generalized detection (no OCR) plus OCR of the one target tag."""
    res = pipeline.detect(str(path), lib, ocr=False)
    c = _find(res['candidates'], center)
    tag = None
    if c is not None:
        with fitz.open(path) as doc:
            tag = read_tag(doc[c['page']], c['center'], c['orientation'])
    return res, c, tag


def apply_vector(drawing, spec, report, output, confirm=False, lib=None):
    """Replace the reviewed symbol with the specification's type by editing vector content. Returns a change
    record including the verification; raises ReplacementError (no output written) on any failure."""
    if not confirm:
        raise ReplacementError('Explicit engineer confirmation and approval required')
    lib = lib or reclib.load()
    drawing, spec, output = Path(drawing), Path(spec), Path(output)
    if engine.digest(drawing) != report['source_sha256'] or engine.digest(spec) != report['rule']['spec_sha256']:
        raise ReplacementError('Input changed; rerun recognition')
    f, rule = report['finding'], report['rule']
    if f.get('provisional_result') != 'MISMATCH':
        raise ReplacementError('No provisional mismatch to correct')
    target_type, source_type = f['expected'], f['actual']
    if output.resolve() in (drawing.resolve(), spec.resolve()):
        raise ReplacementError('Never overwrite inputs')
    if output.exists():
        raise ReplacementError('Choose a new output path')
    c = next(c for c in report['candidates'] if c['id'] == f['candidate_id'])

    # Reconfirm the symbol against the source document, independent of cached results.
    progress_stages.report('source')
    before, cur, tag = _redetect(drawing, c['center'], lib)
    if cur is None or (cur['recognition_status'], cur['type']) != ('classified', source_type):
        raise ReplacementError('Stale or ambiguous detection: the reviewed symbol is not re-detected as '
                               f'{source_type}')
    if (tag or {}).get('parsed') != rule['valve_number']:
        raise ReplacementError(f"Valve tag no longer reads {rule['valve_number']} at the reviewed symbol")

    src = drawing.read_bytes()
    doc = fitz.open(stream=src, filetype='pdf')   # in-memory copy; the input file is never opened for writing
    try:
        if len(doc) != 1:
            raise ReplacementError('Only one-page drawings are supported')
        page = doc[cur['page']]
        before_png = engine.render(page)
        rec = edit_document(doc, cur['page'], cur, target_type, lib, before['candidates'])
        stamped = ('vector-replacement' in (doc.metadata.get('keywords') or '')
                   and 'DEMO ONLY' in page.get_textbox(STAMP))
        if not stamped:   # an earlier vector-replacement copy already carries the stamp: do not stamp twice
            if not page.rect.contains(STAMP) or np.min(before_png[int(STAMP.y0 * 2):int(STAMP.y1 * 2),
                                                                  int(STAMP.x0 * 2):int(STAMP.x1 * 2)]) < 250:
                raise ReplacementError('No verified blank stamp region')
            if page.insert_textbox(STAMP, STAMP_TEXT, fontsize=8, color=(.65, .1, .1)) < 0:
                raise ReplacementError('Stamp does not fit')
        rec['stamp_added'] = not stamped
        meta = doc.metadata
        meta.update(title=demo_title(), keywords=KEYWORDS,
                    subject=f'Synthetic rule; engineer-confirmed; {source_type} -> {target_type} vector replacement '
                            f'in layer {rec["layer"]}')
        doc.set_metadata(meta)
        tmp = output.with_name(output.stem + '.pending.pdf')
        doc.save(tmp, garbage=0)
    finally:
        doc.close()
    try:
        progress_stages.report('verify')
        ver = verify(drawing, tmp, report['source_sha256'], rec, cur, before, tag, source_type, target_type, lib)
        if not ver['passed']:
            failed = '; '.join(f"{ch['check']} ({_status(ch)})" for ch in ver['checks']
                               if _status(ch) == FAIL or (ch.get('mandatory', True) and _status(ch) != PASS))
            err = ReplacementError(f'Vector replacement failed verification: {failed}')
            err.verification = ver
            raise err
        tmp.rename(output)
    finally:
        if tmp.exists():
            tmp.unlink()
    rec_public = {k: v for k, v in rec.items() if k not in ('removed_signatures', 'expected_inserted_items')}
    return {'status': 'APPLIED_VECTOR_REPLACEMENT', 'method': 'content-stream vector replacement (P2D)',
            'valve_number': rule['valve_number'], 'from': source_type, 'to': target_type,
            'source_sha256': report['source_sha256'], 'spec_sha256': rule['spec_sha256'],
            'output_sha256': engine.digest(output), 'edit': rec_public,
            'approved_region': ver['approved_region'], 'stamp_region': tuple(STAMP), 'verification': ver,
            'time': dt.datetime.now().astimezone().isoformat(timespec='seconds'),
            'limitations': 'Valve identification code and tag text unchanged; association human-confirmed; '
                           'no native CAD change; no engineering release'}


# --------------------------------------------------------------------------- verification

def _paths(path):
    with fitz.open(path) as doc:
        page = doc[0]
        objs = cs.page_paths(doc, page)
        layers = cs.oc_layers(doc, page)
        return objs, layers


def _objects(doc):
    out = {}
    for x in range(1, doc.xref_length()):
        try:
            obj = doc.xref_object(x, compressed=True)
            stream = doc.xref_stream(x) if doc.xref_is_stream(x) else None
        except Exception:
            continue
        out[x] = (obj, stream)
    return out


def _only_fonts_added(a, b, xref):
    """Does a resource dictionary differ only by added /Font entries (the stamp)?"""
    for key in ('Properties', 'ExtGState', 'XObject', 'ColorSpace', 'Pattern', 'Shading', 'ProcSet', 'Properties'):
        if a.xref_get_key(xref, key) != b.xref_get_key(xref, key):
            return False
    fa, fb = a.xref_get_key(xref, 'Font'), b.xref_get_key(xref, 'Font')
    if fa[0] == 'null':
        return True
    return fa[0] == fb[0] == 'dict' and set(re.findall(r'/(\S+?)\s', fa[1])) <= set(re.findall(r'/(\S+?)\s', fb[1]))


def _render_layer_off(path, layer_name):
    """Render with one layer hidden in the default configuration (reloaded so the viewer state applies)."""
    with fitz.open(path) as doc:
        xref = next(x for x, v in doc.get_ocgs().items() if v['name'] == layer_name)
        doc.set_layer(-1, off=[xref])
        data = doc.tobytes()
    with fitz.open(stream=data, filetype='pdf') as doc:
        return engine.render(doc[0])


def _ink_mask(page_rect, paths, scale=2, pad_pt=1.0):
    """Rendered footprint (at `scale`) of the given path objects, dilated by pad_pt: where a justified
    symbol change may show. Drawn on a blank page so nothing else contributes."""
    with fitz.open() as doc:
        pg = doc.new_page(width=page_rect.width, height=page_rect.height)
        sh = pg.new_shape()
        for o in paths:
            lw = max(o.state.get('w', 1.0) * np.sqrt(abs(np.linalg.det(o.ctm[:2, :2]))), 0.3) if o.stroked else 0.3
            for sp in o.subpaths:
                if len(sp) >= 2:
                    sh.draw_polyline([fitz.Point(*q) for q in sp])
                    sh.finish(color=(0, 0, 0), fill=(0, 0, 0) if o.filled and len(sp) >= 3 else None,
                              width=lw + 2 * pad_pt, closePath=False, lineCap=1, lineJoin=1)
        sh.commit()
        img = engine.render(pg, scale)
    return np.any(img < 250, axis=2)


def _raster_audit(removed, frame, manifest, px=8):
    """Independent of ownership.resolve's vector sampling: rasterise the removed ink and the type template
    in the symbol frame and require removed ink inside the (dilated) template, and the template linework
    covered by removed ink. Returns (ok, detail)."""
    from PIL import Image, ImageDraw
    W, H = frame.width, frame.height
    tol = manifest['tolerance_pt']
    R = max(W, H) / 2 + 2
    n = int(np.ceil(2 * R * px))

    def canvas():
        img = Image.new('L', (n, n), 0)
        return img, ImageDraw.Draw(img)

    def to_px(P):
        return [tuple(v) for v in (np.asarray(P, float) + R) * px]

    tpl_img, t = canvas()
    core_img, c = canvas()
    exp = manifest.get('expected_geometry_pt')
    if exp is not None:
        from . import raster_support
        # Refine the raster grid, not the approved geometric tolerance.
        audit_px = max(px, 32)
        try:
            ok, (count, outside, covered, fill_covered) = raster_support.audit_paths(
                exp, removed, frame, tol, audit_px)
        except ValueError as exc:
            return False, f'Unsupported raster audit geometry: {exc}'
        return ok, (f'{count} removed-ink pixels, {outside} outside the approved template '
                    f'{manifest["template"]["template_id"]} v{manifest["template"]["version"]}; '
                    f'template linework covered {covered:.0%}; support covered {fill_covered:.0%} '
                    f'(raster, {audit_px} px/pt; combined continuous support and raster gate: '
                    f'{"PASS" if ok else "REFUSED"}; not an independent saved-document verifier)')
    lines = ownership.template_lines(frame, manifest['template']['lines'])
    segs = list(lines.values()) + ([tuple(np.array(p) for p in manifest['stem'])] if manifest['stem'] else [])
    for a, b in segs:
        t.line(to_px([a, b]), fill=255, width=max(1, int(round(2 * tol * px))))
        c.line(to_px([a, b]), fill=255, width=1)
    for rho, filled in ((manifest['ring_radius_pt'], False),
                        (manifest['body_radius_pt'] if manifest['template']['body'] == 'disc' else None, True)):
        if rho:
            box = to_px([[-rho - tol, -rho - tol], [rho + tol, rho + tol]])
            t.ellipse(box, fill=255 if filled else None, outline=255, width=max(1, int(round(2 * tol * px))))
    rem_img, r = canvas()
    for o in removed:
        for sp in o.subpaths:
            P = ownership._local(frame, sp)
            if o.filled and len(P) >= 3:
                r.polygon(to_px(P), fill=255)
            elif len(P) >= 2:
                r.line(to_px(P), fill=255, width=1)
    T, C, X = (np.asarray(i) > 0 for i in (tpl_img, core_img, rem_img))
    outside = int((X & ~T).sum())
    from PIL import ImageFilter
    Xd = np.asarray(rem_img.filter(ImageFilter.MaxFilter(2 * int(round(tol * px)) + 1))) > 0
    covered = float((C & Xd).sum() / max(1, C.sum()))
    return outside == 0 and covered >= 0.9, (f'{int(X.sum())} removed-ink pixels, {outside} outside the {manifest["type"]} '
                                             f'template; template linework covered {covered:.0%} (raster, {px} px/pt)')


def verify(original, output, source_sha, rec, cand, before, tag_before, source_type, target_type, lib):
    """Independent checks on the saved revised copy (re-read from disk). See module doc for the policy."""
    checks = []
    frame = frame_from_candidate(cand)
    env = frame.search_box(.5 + .25)   # envelope + margin, used only to locate the symbol for reporting
    region = (env[0] - 1, env[1] - 1, env[2] + 1, env[3] + 1)

    # -- documents and structure
    checks.append(_check('Original drawing unchanged (SHA-256 matches validated input)',
                         engine.digest(original) == source_sha, source_sha[:16]))
    checks.append(_check('Revised PDF is a separate file', Path(original).resolve() != Path(output).resolve()))
    with fitz.open(original) as a, fitz.open(output) as b:
        checks.append(_check('Page count and page size preserved',
                             len(a) == len(b) and a[0].rect == b[0].rect, f'{len(a)} page(s), {tuple(a[0].rect)}'))
        checks.append(_check('Layers (OCGs) preserved: names, objects, default visibility',
                             a.get_ocgs() == b.get_ocgs(), f'{len(a.get_ocgs())} layers'))
        ann_xa, ann_xb = [x.xref for x in page_annots(a[0])], [x.xref for x in page_annots(b[0])]
        checks.append(_check('Annotations preserved', ann_xa == ann_xb, f'{len(ann_xa)} annotations'))
        checks.append(_check('Marked DEMO ONLY (metadata and stamp)',
                             'DEMO ONLY' in (b.metadata.get('title') or '') and bool(b[0].search_for('DEMO ONLY'))))
        oa, ob = _objects(a), _objects(b)
        allowed = {rec['content_stream_xref'], a[0].xref}
        info = a.xref_get_key(-1, 'Info')
        if info[0] == 'xref':
            allowed.add(int(info[1].split()[0]))
        res = a.xref_get_key(a[0].xref, 'Resources')
        if res[0] == 'xref' and _only_fonts_added(a, b, int(res[1].split()[0])):
            allowed.add(int(res[1].split()[0]))   # an indirect resource dictionary gains the stamp's font
        changed = sorted(x for x in oa if x not in allowed and oa[x] != ob.get(x))
        checks.append(_check('No other PDF object or shared resource modified', not changed,
                             f'{len(oa) - len(allowed)} objects compared byte-for-byte; edited: content stream '
                             f'{rec["content_stream_xref"]}, page dictionary (stamp), document info'
                             + (f'; CHANGED: {changed[:10]}' if changed else '')))

        # -- ownership: re-derived from the original file, not taken from the edit record
        try:
            manifest = establish_ownership(a, a[0], frame, source_type, lib)
            man_err = None
        except ReplacementError as e:
            manifest, man_err = None, str(e)
    if manifest is None:
        checks.append(_check('Ownership manifest re-derived from the original document', False, man_err))
        return {'passed': False, 'checks': checks, 'approved_region': region,
                'time': dt.datetime.now().astimezone().isoformat(timespec='seconds')}
    owned = manifest['owned']
    own_spans = sorted((o.stream, o.start, o.end) for o in owned)
    rec_spans = sorted((r.get('stream', owned[0].stream), *r['span']) for r in rec['removed'])
    checks.append(_check('Removed paths are exactly the ownership manifest re-derived from the original document',
                         own_spans == rec_spans,
                         f'{len(rec_spans)} removed by the edit, {len(own_spans)} owned by the {source_type} '
                         f'(template {manifest["template"]}); '
                         f'{len(manifest["preserved_in_envelope"])} unrelated path(s) in the envelope'
                         + ('' if own_spans == rec_spans else
                            f'; NOT OWNED but removed: {sorted(set(rec_spans) - set(own_spans))[:5]}; '
                            f'owned but kept: {sorted(set(own_spans) - set(rec_spans))[:5]}')))
    ok, detail = _raster_audit(owned, frame, manifest)
    checks.append(_check(f'Removed ink lies on the {source_type} template and accounts for it (raster audit)',
                         ok, detail))

    # -- vector and layer integrity
    oa_paths, la = manifest['_objs'], manifest['_layers']
    ob_paths, lb = _paths(output)
    owned_ids = set(map(id, owned))
    sig_a = [_signature(o, la) for o in oa_paths]
    keep_a = [s for o, s in zip(oa_paths, sig_a) if id(o) not in owned_ids]
    sig_b = [_signature(o, lb) for o in ob_paths]
    k = 0
    while k < min(len(keep_a), len(sig_b)) and keep_a[k] == sig_b[k]:
        k += 1
    m = 0
    while m < min(len(keep_a), len(sig_b)) - k and keep_a[-1 - m] == sig_b[-1 - m]:
        m += 1
    inserted = ob_paths[k:len(ob_paths) - m]
    untouched_ok = k + m == len(keep_a) and len(inserted) == rec['inserted_count']
    checks.append(_check('All other vector paths identical and in the same drawing order',
                         untouched_ok, f'{len(keep_a)} of {len(sig_a)} original paths unchanged; '
                                       f'{len(owned)} owned paths removed; {len(inserted)} inserted'))
    near = manifest['preserved_in_envelope'] + manifest['port_contacts'] + manifest['excluded_layer_paths']
    from collections import Counter
    have = Counter(sig_b)
    need = Counter(_signature(o, la) for o in near)
    missing = sum(max(0, v - have[s]) for s, v in need.items())
    checks.append(_check('Unrelated paths in and around the symbol envelope preserved',
                         missing == 0,
                         f"{len(manifest['preserved_in_envelope'])} unrelated in the envelope, "
                         f"{len(manifest['port_contacts'])} port contacts, "
                         f"{len(manifest['excluded_layer_paths'])} text/hatch-layer paths; {missing} missing"))
    pipe_layers = set(lib.config.get('pipe_gap_generator', {}).get('pipe_layers', ()))
    pipes_a = [s for s in sig_a if s[0] in pipe_layers]
    pipes_b = [s for s in sig_b if s[0] in pipe_layers]
    checks.append(_check('Pipeline segments and endpoints unchanged', pipes_a == pipes_b,
                         f'{len(pipes_a)} paths in {", ".join(sorted(pipe_layers))}'))
    with fitz.open(original) as a, fitz.open(output) as b:
        def words(p):
            return [w[:5] for w in p.get_text('words') if not fitz.Rect(w[:4]).intersects(STAMP)]
        wa, wb = words(a[0]), words(b[0])
        ann_a = [(x.info.get('content'), tuple(x.rect)) for x in page_annots(a[0])]
        ann_b = [(x.info.get('content'), tuple(x.rect)) for x in page_annots(b[0])]
    checks.append(_check('Text unchanged (page text and SHX text annotations), apart from the stamp',
                         wa == wb and ann_a == ann_b, f'{len(wa)} words, {len(ann_a)} SHX annotations'))
    geo_removed = Counter(_signature(o, la)[4] for o in owned)
    geo_kept = Counter(s[4] for s in keep_a)
    still = sum(max(0, Counter(s[4] for s in sig_b)[g] - geo_kept[g]) for g in geo_removed)
    checks.append(_check(f'Original {source_type} geometry absent from revised PDF', still == 0,
                         f'{still} removed path geometries found again'))
    layer_ok = inserted and all(_layer(o, lb) == rec['layer'] for o in inserted)
    st = rec['stroke_state']
    strokes = [o for o in inserted if o.stroked and not o.filled]
    state_ok = strokes and all({k2: o.state[k2] for k2 in ('w', 'J', 'j', 'RG', 'CS')} == st for o in strokes)
    with fitz.open(original) as a, fitz.open(output) as b:
        xa, xb = cs.oc_xrefs(a, a[0]), cs.oc_xrefs(b, b[0])
    removed_ocg = {xa.get(o.oc) for o in owned}
    inserted_ocg = {xb.get(o.oc) for o in inserted}
    checks.append(_check('Replacement belongs to the same optional-content group object as the removed symbol',
                         removed_ocg == inserted_ocg == {rec['ocg_xref']} and rec['ocg_xref'] is not None,
                         f"removed paths: OCG object {sorted(map(str, removed_ocg))}; inserted paths: OCG object "
                         f"{sorted(map(str, inserted_ocg))} via /{rec['oc_property']} (same object number in both files)"))
    checks.append(_check(f'Replacement in the same layer ({rec["layer"]}) with the original stroke properties',
                         bool(layer_ok and state_ok),
                         f"layer {sorted({str(_layer(o, lb)) for o in inserted})}; stroke w={st['w']} J={st['J']} "
                         f"j={st['j']} colour {st['RG']}"))
    exp = rec['expected_inserted_items']
    dev = _max_deviation(inserted, exp)
    checks.append(_check('Replacement geometry placed at the symbol frame (scale, orientation)',
                         dev is not None and dev < 0.02, f'max deviation {dev:.4f} pt' if dev is not None else
                         'geometry mismatch'))

    # -- independent reprocessing of the revised PDF
    after, new, tag_after = _redetect(output, cand['center'], lib)
    ok_cls = new is not None and (new['recognition_status'], new['type']) == ('classified', target_type)
    checks.append(_check(f'Revised PDF re-recognised from vectors: {target_type} at the symbol location',
                         ok_cls, f"{new['type']} ({new['recognition_status']}, {new['match_score']:.2f})"
                         if new else 'no candidate at location'))
    ports_ok = new is not None and np.allclose([[p['x'], p['y']] for p in new['ports']],
                                               rec['frame']['ports'], atol=.05)
    flags_before = [p['connected'] for p in cand.get('ports', [])] or [True, True]
    checks.append(_check('Connection ports unchanged (position and connection state)',
                         ports_ok and [p['connected'] for p in new['ports']] == flags_before,
                         '; '.join(f"({p['x']:.2f}, {p['y']:.2f}) {'connected' if p['connected'] else 'open'}"
                                   for p in new['ports']) if new else ''))
    checks.append(_check('Valve tag still read identically after replacement',
                         (tag_after or {}).get('parsed') == (tag_before or {}).get('parsed') is not None,
                         f"before {(tag_before or {}).get('parsed')}, after {(tag_after or {}).get('parsed')}"))

    def key(c):
        return (round(c['center'][0], 1), round(c['center'][1], 1))
    others_a = {key(c): (c['type'], c['recognition_status'], tuple(c['bbox'])) for c in before['candidates']
                if np.hypot(c['center'][0] - cand['center'][0], c['center'][1] - cand['center'][1]) > frame.width}
    others_b = {key(c): (c['type'], c['recognition_status'], tuple(c['bbox'])) for c in after['candidates']
                if np.hypot(c['center'][0] - cand['center'][0], c['center'][1] - cand['center'][1]) > frame.width}
    diff = set(others_a.items()) ^ set(others_b.items())
    checks.append(_check('All other recognised symbols unchanged', not diff,
                         f'{len(others_a)} other candidates compared' + (f'; differences {sorted(diff)[:4]}' if diff
                                                                          else '')))

    # -- rendered integrity: changes only where removed or inserted ink lies (not the whole envelope)
    with fitz.open(original) as a, fitz.open(output) as b:
        ra, rb = engine.render(a[0]), engine.render(b[0])
        allowed_px = _ink_mask(a[0].rect, list(owned) + list(inserted))
    if ra.shape != rb.shape or allowed_px.shape != ra.shape[:2]:
        checks.append(_check('No rendered change outside the replaced symbol ink and stamp', False, 'size changed'))
    else:
        diff_px = np.any(ra != rb, axis=2)
        n_all = int(diff_px.sum())
        diff_px &= ~allowed_px
        x0, y0, x1, y1 = (int(v * 2) for v in STAMP)
        diff_px[y0:y1, x0:x1] = False
        out = int(diff_px.sum())
        checks.append(_check('No rendered change outside the replaced symbol ink and stamp',
                             out == 0 and n_all > 0,
                             f'{n_all} changed pixels at 2x; {out} outside the removed/inserted ink (dilated 1 pt) '
                             f'and the stamp; allowed area {int(allowed_px.sum())} px vs envelope '
                             f'{int((region[2] - region[0]) * (region[3] - region[1]) * 4)} px'))
    name = f'Layer visibility: with {rec["layer"]} hidden, the symbol disappears in both, nothing else differs'
    off_a, off_b = _render_layer_off(original, rec['layer']), _render_layer_off(output, rec['layer'])
    x0, y0, x1, y1 = (int(v * 2) for v in region)
    hides = bool(np.any(ra[y0:y1, x0:x1] != off_a[y0:y1, x0:x1]))   # control: hiding the layer removes the symbol
    n, outside = _diff_outside(off_a, off_b, [tuple(STAMP)])
    checks.append(_check(name, hides and outside == 0,
                         f'{n} changed pixels at 2x, {outside} outside the stamp; layer hides the original symbol: '
                         f'{hides}'))
    rb_cls = rendered.classify_rendered_pdf(output, cand, lib)
    ra_cls = rendered.classify_rendered_pdf(original, cand, lib)
    control = (ra_cls['status'], ra_cls['type']) == ('classified', source_type)
    ok = (rb_cls['status'], rb_cls['type']) == ('classified', target_type)
    detail = (f"original renders as {ra_cls['type']} ({ra_cls['status']}); revised renders as "
              f"{rb_cls['type']} ({rb_cls['status']}, {rb_cls['confidence']:.2f})")
    name = f'Rendered region re-recognised as {target_type} (raster only, non-mandatory)'
    if control:
        checks.append(_check(name, ok, detail, mandatory=False))
    else:   # the raster classifier cannot read this location even in the original: no evidence either way
        checks.append(_inconclusive(name, 'control failed: the original symbol is not recognised from its '
                                          'rendering at this location (adjacent equipment / hatch). ' + detail))
    # -- Phase 3: generalized uniform-scale replacement, measured again from the saved file
    if rec.get('uniform_plan') is None:
        checks.append(_check('Generalized uniform-scale replacement plan recorded', False,
                             'edit record has no uniform plan; the stretching frame mapping is not accepted'))
    else:
        from . import uniform_verify
        try:
            for name, ok, detail in uniform_verify.checks(original, output, rec, cand, before, target_type, lib, frame,
                                                          owned, oa_paths, la, ob_paths, lb, inserted, STAMP):
                checks.append(_check(name, ok, detail))
        except Exception as e:   # noqa: BLE001  a check that cannot run fails the replacement
            checks.append(_check('Phase 3 uniform-scale checks completed', False, f'{type(e).__name__}: {e}'))
    return {'passed': accepted(checks), 'checks': checks, 'approved_region': region,
            'ownership': ownership_engine.summary(manifest, la), 'tally': tally(checks),
            'policy': 'accepted only if no check FAILs and every mandatory check PASSes; INCONCLUSIVE is never '
                      'counted as passed',
            'time': dt.datetime.now().astimezone().isoformat(timespec='seconds')}


def _diff_outside(a, b, boxes, scale=2):
    """(changed pixels, changed pixels outside boxes); zero changes is allowed."""
    if a.shape != b.shape:
        return -1, -1
    mask = np.any(a != b, axis=2)
    n = int(mask.sum())
    for x0, y0, x1, y1 in boxes:
        mask[max(0, int(y0 * scale)):int(np.ceil(y1 * scale)), max(0, int(x0 * scale)):int(np.ceil(x1 * scale))] = False
    return n, int(mask.sum())


def target_type_has_fill(lib, t):
    sym = lib.by_type.get(t)
    return bool(sym is not None and len(sym.fills))


def _max_deviation(inserted, expected):
    if len(inserted) != len(expected):
        return None
    dev = 0.0
    for o, items in zip(inserted, expected):
        if [op for op, _ in o.items] != [op for op, _ in items]:
            return None
        for (_, pa), (_, pb) in zip(o.items, items):
            if len(pa):
                dev = max(dev, float(np.abs(np.asarray(pa, float) - np.asarray(pb, float)).max()))
    return dev
