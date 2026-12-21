"""Structural provenance evidence in the actual Autodesk-exported PDFs (P4 Phase 2B-R1, Approach B). Read only.

For PSO-3005 (drawing) and PSO-0100 (legend) it records:
- document-level identity carriers (tagged-PDF structure tree, MCIDs, PieceInfo, XMP, Form XObjects, annotations);
- content-stream operator statistics, marked-content tags and the kind of property each BDC references;
- granularity of optional-content blocks and q/Q blocks (how many painted paths each contains);
- for each classified ball/butterfly/globe/gate candidate: the blocks enclosing the paths the current resolver
  would own, the operators separating that run from its neighbours, and whether any structural boundary delimits it;
- repeated serialization signatures among drawing symbols and legend symbols.

    python -m evaluation.ownership_r1.structure_probe --out DIR
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

import fitz  # noqa: E402
import numpy as np  # noqa: E402

from recognition import library, pipeline  # noqa: E402
from replacement import contentstream as cs, ownership as ow  # noqa: E402
from replacement.vector_replace import frame_from_candidate  # noqa: E402

DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
LEGEND = ROOT / 'inputs' / '214THP1-DOINA-PSO-0100-001-02-ISO.pdf'
STRUCT_OPS = {'q', 'Q', 'cm', 'BDC', 'BMC', 'EMC', 'gs', 'w', 'J', 'j', 'M', 'd', 'RG', 'rg', 'G', 'g', 'K', 'k',
              'CS', 'cs', 'SC', 'sc', 'SCN', 'scn', 'Do', 'BT', 'ET', 'W', 'W*', 'ri', 'i', 'sh'}


def document_level(doc):
    cat = doc.pdf_catalog()
    ck = doc.xref_get_keys(cat)
    page = doc[0]
    pk = doc.xref_get_keys(page.xref)
    return {'catalog_keys': ck, 'page_keys': pk,
            'tagged_struct_tree': 'StructTreeRoot' in ck, 'mark_info': doc.xref_get_key(cat, 'MarkInfo')[1],
            'piece_info_catalog': 'PieceInfo' in ck, 'piece_info_page': 'PieceInfo' in pk,
            'xmp_metadata_bytes': len(doc.get_xml_metadata() or ''),
            'producer': doc.metadata.get('producer'), 'creator': doc.metadata.get('creator'),
            'content_streams': len(page.get_contents()), 'xobjects': len(page.get_xobjects()),
            'images': len(page.get_images()), 'annotations': len(list(page.annots())), 'ocgs': len(doc.get_ocgs())}


def stream_structure(doc, page):
    """Operator counts, BDC tags/properties, and block spans (logical stream position = (stream, offset))."""
    props = cs.properties(doc, page)
    ocgs = set(doc.get_ocgs())
    ops, kinds, bdc_tags, bdc_props = Counter(), Counter(), Counter(), Counter()
    mcid = 0
    mc_stack, q_stack = [], []
    mc_blocks, q_blocks = [], []
    for si, x in enumerate(page.get_contents()):
        toks = cs.tokenize(doc.xref_stream(x))
        for k, t in enumerate(toks):
            kinds[t.kind] += 1
            if t.kind != 'op':
                continue
            ops[t.value] += 1
            pos = (si, t.start)
            if t.value == 'BDC':
                tag = toks[k - 2].value if k >= 2 and toks[k - 2].kind == 'name' else '?'
                arg = toks[k - 1]
                if arg.kind == 'name':
                    xr = props.get(arg.value)
                    kind = 'OCG' if xr in ocgs else ('property(non-OCG)' if xr else 'unresolved name')
                    pname = arg.value
                else:
                    kind, pname = 'inline dictionary', None
                    j = k - 1
                    while j > 0 and toks[j].kind != 'dict_open':
                        if toks[j].kind == 'name' and toks[j].value == 'MCID':
                            mcid += 1
                        j -= 1
                bdc_tags[tag] += 1
                bdc_props[kind] += 1
                mc_stack.append({'tag': tag, 'prop': pname, 'kind': kind, 'start': pos})
            elif t.value == 'BMC':
                tag = toks[k - 1].value if toks[k - 1].kind == 'name' else '?'
                bdc_tags['BMC:' + tag] += 1
                mc_stack.append({'tag': tag, 'prop': None, 'kind': 'BMC', 'start': pos})
            elif t.value == 'EMC' and mc_stack:
                b = mc_stack.pop()
                b['end'] = (si, t.end)
                b['depth'] = len(mc_stack)
                mc_blocks.append(b)
            elif t.value == 'q':
                q_stack.append({'start': pos})
            elif t.value == 'Q' and q_stack:
                b = q_stack.pop()
                b['end'] = (si, t.end)
                b['depth'] = len(q_stack)
                q_blocks.append(b)
    return {'operators': dict(ops.most_common()), 'token_kinds': dict(kinds), 'bdc_tags': dict(bdc_tags),
            'bdc_property_kinds': dict(bdc_props), 'mcid_entries': mcid,
            'unclosed_marked_content': len(mc_stack), 'unclosed_q': len(q_stack)}, mc_blocks, q_blocks


def innermost(blocks, pos):
    best = None
    for i, b in enumerate(blocks):
        if b['start'] <= pos < b['end'] and (best is None or blocks[best]['start'] < b['start']):
            best = i
    return best


def boundary_ops(doc, page, a, b):
    """Operators strictly between logical positions a and b (path construction excluded)."""
    out = []
    for si, x in enumerate(page.get_contents()):
        if si < a[0] or si > b[0]:
            continue
        for t in cs.tokenize(doc.xref_stream(x)):
            if t.kind == 'op' and a < (si, t.start) < b and t.value in STRUCT_OPS:
                out.append(t.value)
    return out


def signature(objs, frame):
    """Serialization signature (paint, subpath vertex counts) and canonical geometry of an ordered path run."""
    run = sorted(objs, key=lambda o: (o.stream, o.start))
    ser = tuple((o.paint, tuple(len(sp) for sp in o.subpaths)) for o in run)
    geo = [np.round(ow._local(frame, sp) / frame.width, 3).tolist() for o in run for sp in o.subpaths]
    return ser, geo


def analyse(path, candidates, lib, exclude, label):
    with fitz.open(path) as doc:
        page = doc[0]
        dl = document_level(doc)
        stats, mcb, qb = stream_structure(doc, page)
        objs = cs.page_paths(doc, page)
        layers = cs.oc_layers(doc, page)
        painted = sorted((o for o in objs if not o.clip and o.subpaths), key=lambda o: (o.stream, o.start))
        mc_count, q_count = Counter(), Counter()
        for o in painted:
            mc_count[innermost(mcb, (o.stream, o.start))] += 1
            q_count[innermost(qb, (o.stream, o.start))] += 1
        sizes = sorted(mc_count.values())
        qsizes = sorted(v for k, v in q_count.items() if k is not None)
        gran = {'painted_paths': len(painted), 'marked_content_blocks': len(mcb),
                'paths_outside_marked_content': mc_count.get(None, 0),
                'oc_block_paths_median': float(np.median(sizes)) if sizes else 0, 'oc_block_paths_max': max(sizes or [0]),
                'oc_blocks_with_one_path': sum(1 for s in sizes if s == 1),
                'q_blocks': len(qb), 'paths_outside_q': q_count.get(None, 0),
                'q_block_paths_median': float(np.median(qsizes)) if qsizes else 0, 'q_block_paths_max': max(qsizes or [0])}
        pos = {id(o): k for k, o in enumerate(painted)}
        rows = []
        for cid, vtype, frame in candidates:
            r = {'candidate': cid, 'type': vtype}
            try:
                m = ow.resolve(objs, layers, frame, vtype, exclude)
            except ow.OwnershipError as e:
                r.update(resolved=False, refusal=str(e)[:120])
                rows.append(r)
                continue
            owned = sorted(m['owned'], key=lambda o: (o.stream, o.start))
            idx = sorted(pos[id(o)] for o in owned)
            first, last = painted[idx[0]], painted[idx[-1]]
            prev_ = painted[idx[0] - 1] if idx[0] > 0 else None
            next_ = painted[idx[-1] + 1] if idx[-1] + 1 < len(painted) else None
            mc_ids = {innermost(mcb, (o.stream, o.start)) for o in owned}
            q_ids = {innermost(qb, (o.stream, o.start)) for o in owned}
            before = boundary_ops(doc, page, (prev_.stream, prev_.end), (first.stream, first.start)) if prev_ else ['<start>']
            after = boundary_ops(doc, page, (last.stream, last.end), (next_.stream, next_.start)) if next_ else ['<end>']
            mc_size = [mc_count[i] for i in mc_ids]
            ser, geo = signature(owned, frame)
            r.update(resolved=True, owned=len(owned), layer=m['symbol_layer'],
                     oc_blocks=len(mc_ids), oc_block_paths=mc_size,
                     oc_block_exclusive=(len(mc_ids) == 1 and mc_size == [len(owned)]),
                     q_blocks=len(q_ids - {None}), q_block_paths=[q_count[i] for i in q_ids if i is not None],
                     ops_before_run=before, ops_after_run=after,
                     delimited_before=any(o in ('q', 'Q', 'BDC', 'BMC', 'EMC', 'Do') for o in before),
                     delimited_after=any(o in ('q', 'Q', 'BDC', 'BMC', 'EMC', 'Do') for o in after),
                     state_change_before=any(o in STRUCT_OPS for o in before),
                     state_change_after=any(o in STRUCT_OPS for o in after),
                     neighbour_layers=[str(layers.get(prev_.oc)) if prev_ else None, str(layers.get(next_.oc)) if next_ else None],
                     serialization=ser, canonical_geometry=geo, line_width=sorted({o.state['w'] for o in owned}),
                     ctm=sorted({tuple(np.round(o.ctm.ravel(), 6)) for o in owned}))
            rows.append(r)
    return {'label': label, 'document': dl, 'streams': stats, 'granularity': gran, 'symbols': rows}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    if os.environ.get('TENOVA_LIVE_CORRECTION'):
        raise SystemExit('refusing to run with TENOVA_LIVE_CORRECTION set')
    lib = library.load()
    res = pipeline.detect(str(DRAWING), lib, ocr=False)
    dc = [(c['id'], c['type'], frame_from_candidate(c)) for c in res['candidates']
          if c['recognition_status'] == 'classified' and c['type'] in ow.TEMPLATES]
    lc = [(f'legend:{t}', t, lib.by_type[t].frame) for t in ('butterfly', 'ball', 'globe', 'gate')]
    d = analyse(DRAWING, dc, lib, tuple(lib.config['drawing']['exclude_layers']), 'PSO-3005')
    g = analyse(LEGEND, lc, lib, tuple(lib.config['legend']['exclude_layers']), 'PSO-0100')
    # repeated serialization families and their relation to the legend
    fam = defaultdict(list)
    for r in d['symbols']:
        if r.get('resolved'):
            fam[(r['type'], json.dumps(r['serialization']))].append(r['candidate'])
    leg = {r['type']: json.dumps(r['serialization']) for r in g['symbols'] if r.get('resolved')}
    families = [{'type': t, 'instances': len(v), 'candidates': v, 'same_serialization_as_legend': leg.get(t) == s,
                 'paths': len(json.loads(s))} for (t, s), v in sorted(fam.items())]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'structure_probe.json').write_text(json.dumps({'drawing': d, 'legend': g, 'families': families},
                                                         indent=1, default=str))
    summ = {'drawing_document': d['document'], 'drawing_granularity': d['granularity'],
            'drawing_bdc': d['streams']['bdc_tags'], 'drawing_bdc_kinds': d['streams']['bdc_property_kinds'],
            'drawing_mcid': d['streams']['mcid_entries'],
            'legend_document': g['document'], 'legend_granularity': g['granularity'], 'families': families}
    resolved = [r for r in d['symbols'] if r.get('resolved')]
    summ['drawing_symbols'] = {
        'resolved': len(resolved), 'refused': len(d['symbols']) - len(resolved),
        'oc_block_exclusive': sum(r['oc_block_exclusive'] for r in resolved),
        'delimited_before_and_after_by_q_or_marked_content': sum(r['delimited_before'] and r['delimited_after'] for r in resolved),
        'any_state_change_before_and_after': sum(r['state_change_before'] and r['state_change_after'] for r in resolved),
        'ops_before': Counter(tuple(r['ops_before_run']) for r in resolved).most_common(6),
        'ops_after': Counter(tuple(r['ops_after_run']) for r in resolved).most_common(6),
        'oc_block_paths': sorted({p for r in resolved for p in r['oc_block_paths']}),
        'neighbour_layers': Counter(tuple(r['neighbour_layers']) for r in resolved).most_common(6)}
    (out / 'structure_summary.json').write_text(json.dumps(summ, indent=1, default=str))
    print(json.dumps(summ, indent=1, default=str))


if __name__ == '__main__':
    main()
