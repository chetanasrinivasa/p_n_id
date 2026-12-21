"""Line tags -> pipe edges -> valves.

Association states (explicit; never upgraded silently):
- algorithmically_supported: a single line number reached from the valve either without crossing any
  tee, reducer, unclassified in-line component or uncertain junction, or as two INDEPENDENT observations
  (P3A, finding H-02): different tag annotations on different pipe edges, reached by walks that share no
  edge, neither crossing a reducer, unclassified component or uncertain junction. No conflicting tag;
  nominal size consistent where both sizes are known.
- provisional: a single line number reached, but only across a tee, reducer, unclassified component or
  uncertain junction, or only as one observation (e.g. both walks reach the same tag around a loop), or
  with a size inconsistency.

Physical connectivity (network ports, port_evidence) is kept separate from attribute propagation
(sides: tag identity, the edge it is attached to, the traversal path and what was crossed).
- ambiguous: different line numbers reached, or the tag itself could belong to more than one pipe.
- unresolved: no line number reachable (e.g. drain branches without a tag) or the valve is not connected.
- engineer_verified: set only by an engineer action (engineer_verify), with reviewer and time.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

import numpy as np

from .linenumber import is_line_candidate, parse_line, size_value
from .network import Network, Scene, _seg_point_dist

STATES = ('algorithmically_supported', 'provisional', 'ambiguous', 'unresolved', 'engineer_verified')


def _rect_dist(rect, p):
    x0, y0, x1, y1 = rect
    dx = max(x0 - p[0], 0, p[0] - x1)
    dy = max(y0 - p[1], 0, p[1] - y1)
    return float(np.hypot(dx, dy))


def extract_line_tags(scene: Scene):
    tags = []
    for t in scene.texts:
        if is_line_candidate(t['text']):
            parsed = parse_line(t['text'])
            tags.append({'id': f'L{len(tags) + 1:02d}', 'raw_text': t['text'], 'text_source': t['source'],
                         'rect': [round(v, 2) for v in t['rect']], 'vertical': t['vertical'],
                         'parsed': parsed.as_dict(), 'normalized': parsed.normalized,
                         'attached_edge': None, 'attachment': None, 'attachment_status': 'unassociated',
                         'candidates': []})
    return tags


def _pipe_edges(net):
    E = [e for e in net.edges if e is not None and e.kind == 'pipe']
    S = np.array([[*e.p0, *e.p1] for e in E], float).reshape(-1, 4)
    return E, S


def _run_key(net, eid):
    """Edges joined through degree-2 nodes and in-line valves form one run (used to tell whether two
    candidate pipes for a tag are really the same line)."""
    adj = net.adjacency()
    seen, stack = {eid}, [eid]
    while stack:
        e = net.edges[stack.pop()]
        for n in (e.a, e.b):
            if len(adj[n]) != 2:
                continue
            for f in adj[n]:
                fe = net.edges[f]
                if f not in seen and not fe.boundary():
                    seen.add(f)
                    stack.append(f)
    return min(seen)


def attach_tags(net: Network, tags):
    tol = net.cfg['tolerances_pt']
    E, S = _pipe_edges(net)
    if not len(S):
        return
    owner = {}   # each leader belongs to the tag nearest to one of its ends (no leader serves two tags)
    for li, pl in enumerate(net.scene.leaders):
        dists = [(min(_rect_dist(t['rect'], pl[0]), _rect_dist(t['rect'], pl[-1])), k) for k, t in enumerate(tags)]
        if dists:
            d, k = min(dists)
            if d <= tol['leader_to_tag']:
                owner[li] = k
    horiz = np.abs(S[:, 3] - S[:, 1]) <= 0.5
    vert = np.abs(S[:, 2] - S[:, 0]) <= 0.5
    for ti, tag in enumerate(tags):
        x0, y0, x1, y1 = tag['rect']
        cands = []
        # 1. leader lines from the tag to a pipe
        for li, pl in enumerate(net.scene.leaders):
            if owner.get(li) != ti:
                continue
            ends = [pl[0], pl[-1]]
            dists = [_rect_dist(tag['rect'], p) for p in ends]
            k = int(np.argmin(dists))
            far = np.asarray(ends[1 - k], float)
            d, _, _ = _seg_point_dist(S, far)
            for i in np.where(d <= tol['leader_to_pipe'])[0]:
                cands.append({'edge': E[i].id, 'kind': 'leader', 'distance': round(float(d[i]), 2),
                              'leader_end': [round(float(c), 1) for c in far]})
        # 2. text placed along the pipe (parallel, close, overlapping in extent)
        lo, hi = tol['tag_above_pipe']
        if tag['vertical']:
            for i in np.where(vert)[0]:
                px = S[i, 0]
                a, b = sorted((S[i, 1], S[i, 3]))
                ov = max(0.0, min(b, y1) - max(a, y0)) / max(y1 - y0, 1e-6)
                gap = min(abs(px - x1) if lo <= px - x1 <= hi else 1e9, abs(x0 - px) if lo <= x0 - px <= hi else 1e9)
                if ov >= tol['tag_min_overlap'] and gap < 1e9:
                    cands.append({'edge': E[i].id, 'kind': 'alignment', 'distance': round(float(gap), 2),
                                  'overlap': round(ov, 2)})
        else:
            for i in np.where(horiz)[0]:
                py = S[i, 1]
                a, b = sorted((S[i, 0], S[i, 2]))
                ov = max(0.0, min(b, x1) - max(a, x0)) / max(x1 - x0, 1e-6)
                gap = min(abs(py - y1) if lo <= py - y1 <= hi else 1e9, abs(y0 - py) if lo <= y0 - py <= hi else 1e9)
                if ov >= tol['tag_min_overlap'] and gap < 1e9:
                    cands.append({'edge': E[i].id, 'kind': 'alignment', 'distance': round(float(gap), 2),
                                  'overlap': round(ov, 2)})
        tag['candidates'] = cands
        if not cands:
            continue
        rank = lambda c: (0 if c['kind'] == 'leader' else 1, c['distance'])
        cands.sort(key=rank)
        best = cands[0]
        rivals = [c for c in cands[1:] if c['kind'] == best['kind']
                  and c['distance'] - best['distance'] <= tol['tag_ambiguity_margin']
                  and _run_key(net, c['edge']) != _run_key(net, best['edge'])]
        tag['attached_edge'] = best['edge']
        tag['attachment'] = best
        if rivals:
            tag['attachment_status'] = 'ambiguous'
            tag['rival_edges'] = sorted({c['edge'] for c in rivals})
        else:
            tag['attachment_status'] = 'attached'
            net.edges[best['edge']].tags.append(tag['id'])


def _side(net, start, came_from, tags_by_id, adj):
    path = []
    for kind, val, crossed in net.walk(start, came_from, adj):
        if kind == 'stop':
            return {'tag': None, 'stop': val, 'crossed': crossed, 'path_edges': path}
        path.append(val)
        e = net.edges[val]
        found = [tags_by_id[t] for t in e.tags]
        if found:
            distinct = sorted({t['normalized'] or t['raw_text'] for t in found})
            return {'tag': found[0]['id'], 'tag_edge': val, 'tags_on_edge': distinct, 'stop': 'line tag found',
                    'crossed': crossed, 'path_edges': path}
    return {'tag': None, 'stop': 'walk ended', 'crossed': [], 'path_edges': path}


def associate_valves(net: Network, tags):
    tags_by_id = {t['id']: t for t in tags}
    adj = net.adjacency()
    out = []
    for v in net.scene.valves:
        rec = {'valve_id': v['id'], 'type': v['type'], 'recognition_status': v['status'],
               'center': [round(c, 2) for c in v['center']], 'orientation': v.get('orientation'),
               'valve_label': v.get('label'), 'valve_number_ocr': v.get('valve_number_ocr'),
               'port_nodes': net.valve_ports.get(v['id']), 'line_tag': None, 'state': None, 'evidence': {},
               'reasons': []}
        eid = net.valve_edge.get(v['id'])
        ports = net.port_evidence.get(v['id'], [])
        rec['evidence']['connectivity'] = {'ports': [{'contact': p['contact'], 'chosen': p['chosen'],
                                                      'competing': [c for c in p['candidates'] if c['compatible']
                                                                    and c is not p['chosen']]} for p in ports]}
        if any(p['contact'] == 'ambiguous' for p in ports):
            # competing contacts at a port leave the connection unestablished, even when a pipe-gap pairing
            # produced an in-line edge for the valve (H-01)
            rec.update(state='ambiguous', reasons=['competing pipe contacts at a valve port: which pipe the '
                                                   'valve connects to is not established'])
            out.append(rec)
            continue
        if eid is None:
            rec.update(state='unresolved', reasons=['valve ports not connected to the process pipe network'])
            out.append(rec)
            continue
        e = net.edges[eid]
        inline_boundary = [c for c in e.contents if c['kind'] in ('reducer', 'unclassified')]
        sides = [_side(net, e.a, eid, tags_by_id, adj), _side(net, e.b, eid, tags_by_id, adj)]
        rec['evidence'].update({'inline_edge': eid, 'shares_gap_with': [c for c in e.contents if
                                                                         c.get('valve_id') != v['id']],
                                'sides': sides})
        found = [s for s in sides if s['tag']]
        names = sorted({n for s in found for n in s['tags_on_edge']})
        if not found:
            rec.update(state='unresolved', reasons=[f"no line tag reached: {', '.join(s['stop'] for s in sides)}"])
            out.append(rec)
            continue
        boundary = lambda s: [c for c in s['crossed'] if c['kind'] in ('tee', 'reducer', 'unclassified',
                                                                        'uncertain_junction')]
        hard = lambda s: [c for c in s['crossed'] if c['kind'] in ('reducer', 'unclassified', 'uncertain_junction')]
        line_break = None
        if len(names) > 1:
            clean_sides = [s for s in found if not boundary(s) and len(s['tags_on_edge']) == 1]
            if len(clean_sides) == 1 and not inline_boundary:
                # one side has the tag on the valve's own run; the other line number is only reached across a
                # tee/reducer/component, i.e. the line changes there (a line break), not at the valve
                other = [s for s in found if s is not clean_sides[0]][0]
                line_break = {'other_line': other['tags_on_edge'], 'beyond': sorted({c['kind'] for c in boundary(other)})}
                found = clean_sides
            else:
                rec.update(state='ambiguous', candidates=names,
                           reasons=['different line numbers reached from the valve: ' + ' vs '.join(names)])
                out.append(rec)
                continue
        tag = tags_by_id[found[0]['tag']]
        rec['line_tag'] = {'id': tag['id'], 'raw_text': tag['raw_text'], 'normalized': tag['normalized'],
                           'parsed': tag['parsed'], 'attachment': tag['attachment']}
        clean = [s for s in found if not boundary(s)] and not inline_boundary
        # independent observations (H-02): distinct tag annotations on distinct edges, disjoint walks, and no
        # reducer / unclassified component / uncertain junction on the way (those may change line attributes)
        obs = [s for s in found if not hard(s)]
        both = (len(obs) == 2 and obs[0]['tag'] != obs[1]['tag'] and obs[0]['tag_edge'] != obs[1]['tag_edge']
                and not set(obs[0]['path_edges']) & set(obs[1]['path_edges']) and not inline_boundary)
        rec['evidence']['observations'] = [{'tag': s['tag'], 'tag_edge': s['tag_edge'], 'path_edges': s['path_edges'],
                                            'independent_evidence': s in obs} for s in found]
        reasons = []
        vs, ls = size_value(v.get('label', {}).get('size_in')), size_value(tag['parsed'].get('size_in'))
        crossed_reducer = any(c['kind'] == 'reducer' for s in found for c in s['crossed']) or \
            any(c['kind'] == 'reducer' for c in inline_boundary)
        size_ok = None if vs is None or ls is None else abs(vs - ls) < 1e-6
        rec['evidence']['size'] = {'valve_label_size_in': v.get('label', {}).get('size_in'),
                                   'line_size_in': tag['parsed'].get('size_in'), 'consistent': size_ok,
                                   'reducer_on_path': crossed_reducer}
        if clean:
            reasons.append('line tag on the same run as the valve (no tee, reducer or unclassified component between)')
        if both:
            reasons.append('same line number reached independently in both directions')
        elif len(found) == 2:
            if found[0]['tag'] == found[1]['tag'] or found[0]['tag_edge'] == found[1]['tag_edge']:
                reasons.append('both directions reach the same tag annotation: one observation, not two')
            elif set(found[0]['path_edges']) & set(found[1]['path_edges']):
                reasons.append('the two walks share pipe edges (loop): not independent')
            elif len(obs) < 2:
                reasons.append('the other direction reaches the line number only beyond a reducer, unclassified '
                               'component or uncertain junction: corroboration, not independent evidence')
        for s in found:
            b = boundary(s)
            if b:
                reasons.append('crossed: ' + ', '.join(sorted({c['kind'] for c in b})))
        if line_break:
            reasons.append(f"other direction reaches {', '.join(line_break['other_line'])} only beyond "
                           f"{', '.join(line_break['beyond'])} (line break there)")
            rec['evidence']['line_break'] = line_break
        state = 'algorithmically_supported' if (clean or both) else 'provisional'
        if size_ok is False:
            state = 'provisional'
            reasons.append(f"valve size {v['label']['size_in']}\" differs from line size {tag['parsed']['size_in']}\""
                           + (' (reducer on path)' if crossed_reducer else ''))
        if inline_boundary:
            reasons.append('valve shares an in-line gap with: ' + ', '.join(c['kind'] for c in inline_boundary))
        rec.update(state=state, reasons=reasons)
        out.append(rec)
    return out


def engineer_verify(record, reviewer, line_tag_normalized, note=''):
    """Only an engineer's explicit confirmation produces engineer_verified (the automatic state is kept)."""
    if not reviewer or not reviewer.strip():
        raise ValueError('engineer verification needs the reviewer name')
    if not line_tag_normalized:
        raise ValueError('engineer verification needs the confirmed line number')
    return {**record, 'automatic_state': record.get('automatic_state', record['state']), 'state': 'engineer_verified',
            'engineer': {'reviewer': reviewer.strip(), 'confirmed_line': line_tag_normalized, 'note': note,
                         'at': datetime.now(timezone.utc).isoformat(timespec='seconds')}}


def analyze_scene(scene: Scene, cfg):
    t0 = time.perf_counter()
    net = Network(scene, cfg)
    t1 = time.perf_counter()
    tags = extract_line_tags(scene)
    attach_tags(net, tags)
    vals = associate_valves(net, tags)
    t2 = time.perf_counter()
    counts = {s: sum(r['state'] == s for r in vals) for s in STATES}
    return {'network': net, 'line_tags': tags, 'valves': vals, 'state_counts': counts,
            'summary': net.summary(),
            'timings': {'network_s': round(t1 - t0, 3), 'association_s': round(t2 - t1, 3)}}


def analyze(path, detections, cfg=None, page_no=0, ocr_check=False):
    """Drawing-derived pipeline context for the recognised valves of one page."""
    import fitz
    from .scene import build_scene, load_config, ocr_line_tag, ocr_compare
    cfg = cfg or load_config()
    t0 = time.perf_counter()
    scene = build_scene(path, detections, cfg, page_no)
    t1 = time.perf_counter()
    res = analyze_scene(scene, cfg)
    res['timings']['scene_s'] = round(t1 - t0, 3)
    if ocr_check:
        t2 = time.perf_counter()
        with fitz.open(path) as doc:
            for t in res['line_tags']:
                o = ocr_line_tag(doc[page_no], t['rect'], t['vertical'])
                t['raw_ocr'] = o
                t['ocr_agrees_with_embedded_text'] = ocr_compare(t['raw_text'], o.get('raw'))
        res['timings']['ocr_check_s'] = round(time.perf_counter() - t2, 3)
    res['timings']['total_s'] = round(time.perf_counter() - t0, 3)
    res['config_version'] = cfg['version']
    return res


def public(res):
    """JSON-serialisable view (network object replaced by its summary and geometry)."""
    net = res['network']
    return {k: v for k, v in res.items() if k != 'network'} | {
        'edges': [{'id': e.id, 'kind': e.kind, 'p0': [round(c, 2) for c in e.p0], 'p1': [round(c, 2) for c in e.p1],
                   'layer': e.layer, 'contents': e.contents, 'tags': e.tags} for e in net.edges if e is not None],
        'terminals': [{'node': n, **t} for n, t in net.terminals.items()],
        'crossings': net.crossings}
