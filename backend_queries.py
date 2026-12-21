"""Read-only structured projections of existing recognition/validation/connectivity.

No new engineering rules, severity ratings, geometry matching or connections.
"""
from __future__ import annotations

import copy
from collections import Counter, defaultdict

import fitz
import numpy as np


def plain(value):
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, np.ndarray, fitz.Rect, fitz.Point, fitz.Matrix)):
        return [plain(v) for v in value]
    if isinstance(value, np.generic):
        return value.item()
    return value


def counts(instances):
    c = Counter(r['recognition_status'] for r in instances)
    known = c['classified'] + c['ambiguous'] + c['unknown'] + sum(v for k, v in c.items() if k.startswith('rejected'))
    return {'total_candidates': len(instances), 'classified': c['classified'], 'ambiguous': c['ambiguous'],
            'unknown': c['unknown'], 'rejected': sum(v for k, v in c.items() if k.startswith('rejected')),
            'other': len(instances) - known, 'by_status': dict(sorted(c.items())),
            'qualification': 'Candidate observations, not confirmed asset counts or accuracy'}


def _line_names(component):
    a = component.get('pipeline_association') or {}
    t = a.get('line_tag') or {}
    return [v for v in [t.get('normalized'), t.get('raw_text'), *a.get('candidates', [])] if v]


def _identity_values(component):
    label = (component.get('pipeline_association') or {}).get('valve_label') or {}
    return [component['instance_id'], component.get('valve_number'), label.get('valve_number'),
            *label.get('number_candidates', [])]


def search(instances, tags, component_id=None, type_id=None, pipeline_tag=None):
    match = lambda needle, values: needle is None or any(str(needle).casefold() in str(v).casefold()
                                                       for v in values if v is not None)
    components = [r for r in instances if match(component_id, _identity_values(r))
                  and match(type_id, [r['type_id']]) and match(pipeline_tag, _line_names(r))]
    pipelines = [t for t in tags if match(pipeline_tag, [t['pipeline_id'], t.get('normalized'), t['raw_text']])]
    if pipeline_tag is None and (component_id is not None or type_id is not None):
        pipelines = []
    return {'components': copy.deepcopy(components), 'pipelines': copy.deepcopy(pipelines), 'counts': counts(components),
            'filters': {'component_id': component_id, 'type_id': type_id, 'pipeline_tag': pipeline_tag},
            'matching': 'Literal case-insensitive substring; component filters combine with AND; observed OCR/label identities and pipeline matches retain uncertainty'}


def inventory(instances, tags, type_ids, group_by):
    groups = {}
    if group_by == 'type':
        groups = {t: {'group_id': t, 'type_id': t, 'components': []} for t in type_ids}
        for r in instances:
            key = r['type_id'] or '__untyped__'
            groups.setdefault(key, {'group_id': key, 'type_id': r['type_id'], 'components': []})['components'].append(r)
    elif group_by == 'pipeline':
        for t in tags:
            name = t.get('normalized') or t['raw_text']
            key = f'p{t["page"]+1}:{name}'
            g = groups.setdefault(key, {'group_id': key, 'page': t['page'], 'pipeline_tag': name,
                                        'pipeline_ids': [], 'components': []})
            g['pipeline_ids'].append(t['pipeline_id'])
        for r in instances:
            a = r.get('pipeline_association') or {}
            line = a.get('line_tag') or {}
            name = line.get('normalized') or line.get('raw_text')
            if not name:
                name = '__ambiguous__' if a.get('state') == 'ambiguous' else '__unassigned__'
            key = f'p{r["page"]+1}:{name}'
            groups.setdefault(key, {'group_id': key, 'page': r['page'], 'pipeline_tag': name,
                                     'pipeline_ids': [], 'components': []})['components'].append(r)
    else:
        raise ValueError('group_by must be type or pipeline')
    out = []
    for key in sorted(groups):
        g = copy.deepcopy(groups[key])
        g['counts'] = counts(g['components'])
        g['association_state_counts'] = dict(Counter((r.get('pipeline_association') or {}).get('state', 'unassociated')
                                                      for r in g['components']))
        out.append(g)
    return {'group_by': group_by, 'groups': out, 'counts': counts(instances),
            'qualification': 'Each candidate occurs once; provisional grouping is not verified line membership'}


def _location(instance):
    if not instance:
        return {'page': None, 'bbox': None, 'center': None}
    return {k: plain(instance.get(k)) for k in ('page', 'bbox', 'center')}


def quality(candidates, instances, tags, analysis=None):
    from association.linenumber import parse_line
    from validation import execute
    from validation.run import VALVE_TYPES
    by_id = {r['instance_id']: r for r in instances}
    findings = []
    def record(fid, kind, rule, status, locations, evidence, component_ids=(), severity=None):
        locations = plain(locations)
        return {'finding_id': fid, 'kind': kind, 'rule': plain(rule), 'severity': severity,
                'severity_basis': 'supplied by source' if severity is not None else 'not assigned by source; no engineering severity inferred',
                'status': status, 'locations': locations, 'location': locations[0] if locations else _location(None),
                'component_ids': list(component_ids), 'evidence': plain(evidence)}
    if analysis is not None:
        rules = {r['rule_id']: r for r in analysis['ruleset']['rules']}
        for f in analysis['findings']:
            cid = f.get('candidate_id')
            findings.append(record(f['finding_id'], 'engineering_validation',
                {'kind': 'extracted_specification', 'ids': f.get('governing_rules', []),
                 'sources': [rules[r] for r in f.get('governing_rules', []) if r in rules]}, f['status'],
                [_location(by_id.get(cid))], f, [cid] if cid in by_id else [], f.get('severity')))
        for name, result in sorted(analysis.get('psm_lines', {}).items()):
            locations = [{'page': t['page'], 'bbox': t['rect'], 'center': None} for t in tags if t.get('normalized') == name]
            findings.append(record('PSM:'+name, 'psm_line_validation', {'id': 'validation.psm.check_line',
                'kind': 'existing_psm_check', 'source': analysis.get('psm_document')}, result['status'], locations,
                {'pipeline_tag': name, 'result': result, 'psm_sha256': analysis.get('psm_sha256')}))
    tags_by_norm = {t['normalized']: t for t in tags if t.get('normalized')}
    facts = []
    for cid, c in {c['id']: c for c in candidates}.items():
        if c['recognition_status'] in ('classified', 'ambiguous') and c['type'] in VALVE_TYPES:
            facts.append(execute.valve_facts(c, (by_id.get(cid) or {}).get('pipeline_association'), tags_by_norm))
    duplicates = defaultdict(list)
    for fact in execute.flag_duplicate_identities(facts):
        number = fact['valve_id_evidence'].get('duplicate_of')
        if number:
            duplicates[number].append(fact)
    for number, group in sorted(duplicates.items()):
        ids = [f['candidate_id'] for f in group]
        findings.append(record('DUPLICATE_ID:'+number, 'identity_diagnostic',
            {'id': 'validation.execute.flag_duplicate_identities', 'kind': 'existing_diagnostic'}, 'REVIEW_REQUIRED',
            [_location(by_id[cid]) for cid in ids], {'valve_number': number, 'facts': group,
                'qualification': 'Established identity appears on multiple candidate instances; no asset identity resolved'}, ids))
    for t in tags:
        parsed = parse_line(t['raw_text']).as_dict()
        if not parsed['valid_format']:
            findings.append(record('TAG_FORMAT:'+t['pipeline_id'], 'tag_format_diagnostic',
                {'id': 'association.linenumber.parse_line', 'kind': 'existing_parser'}, 'REVIEW_REQUIRED',
                [{'page': t['page'], 'bbox': t['rect'], 'center': None}], {'pipeline_id': t['pipeline_id'], 'parsed': parsed,
                    'qualification': 'Parser-format diagnostic, not an engineering noncompliance decision'}))
    return {'findings': findings, 'checks': [
        {'id': 'duplicate_identity', 'enabled': True, 'scope': 'Existing reconciled, established valve identities only'},
        {'id': 'pipeline_tag_format', 'enabled': True, 'scope': 'Extracted pipeline-tag candidates only; malformed text excluded by candidate extraction is not checked'},
        {'id': 'engineering_rules', 'enabled': analysis is not None, 'scope': 'Supplied specification/PSM only; no rules invented'}],
        'validation_summary': copy.deepcopy(analysis.get('summary')) if analysis else None,
        'qualification': 'Original statuses and uncertainty retained; COMPLIANT/NOT_EVALUATED results are included, not all records are defects'}


def relationships(result, extent):
    """Only exact-port, supported, unbranched relationships from the existing graph walk."""
    net = result['network'];adj = net.adjacency()
    allowed = {s['edge_id'] for s in extent['segments']}
    branches = []
    for n, edges in sorted(adj.items()):
        touched = sorted(set(edges) & allowed)
        if touched and len(edges) >= 3:
            branches.append({'node_id': n, 'point': list(net.nodes[n]), 'incident_edge_ids': list(edges),
                'in_extent_edge_ids': touched, 'state': 'uncertain' if n in net.uncertain_junctions else 'provisional',
                'qualification': 'Graph branch; engineering line identity through this branch is not verified'})
    eligible = {}
    for v in result['valves']:
        eid = net.valve_edge.get(v['valve_id'])
        ports = v.get('evidence', {}).get('connectivity', {}).get('ports', [])
        if (eid in allowed and v['state'] in ('algorithmically_supported', 'engineer_verified')
                and len(ports) == 2 and all(p['contact'] == 'exact' for p in ports)
                and len(net.edges[eid].contents) == 1 and not net.edges[eid].boundary()):
            eligible[v['valve_id']] = v
    pairs = {}
    for cid, v in sorted(eligible.items()):
        eid = net.valve_edge[cid];edge = net.edges[eid]
        for start in (edge.a, edge.b):
            path = [eid]
            for kind, other, crossed in net.walk(start, eid, adj):
                if kind != 'edge' or other not in allowed or any(x['kind'] in
                        ('tee', 'reducer', 'unclassified', 'uncertain_junction') for x in crossed):
                    break
                e = net.edges[other]
                path.append(other)
                ids = [c['valve_id'] for c in e.contents if c['kind'] == 'valve']
                if ids:
                    if len(ids) == 1 and ids[0] in eligible and ids[0] != cid:
                        a, b = sorted([cid, ids[0]])
                        canonical = path if cid == a else list(reversed(path))
                        pair = pairs.setdefault((a, b), {'source_instance_id': a, 'target_instance_id': b,
                            'path_edge_ids': canonical, 'alternative_path_edge_ids': [],
                            'connectivity_status': 'algorithmically_supported', 'engineer_verified': False,
                            'evidence': 'Exact source/target ports; existing graph walk without branch or uncertain/component boundaries'})
                        if canonical != pair['path_edge_ids'] and canonical not in pair['alternative_path_edge_ids']:
                            pair['alternative_path_edge_ids'].append(canonical)
                            pair['connectivity_status'] = 'ambiguous_multiple_paths'
                    break
    return {'branches': branches,
            'component_relationships': [p for p in pairs.values() if p['connectivity_status'] == 'algorithmically_supported'],
            'uncertain_relationships': [p for p in pairs.values() if p['connectivity_status'] != 'algorithmically_supported'],
            'extent_status': extent['extent_status'], 'boundaries': copy.deepcopy(extent['boundaries']),
            'qualification': 'Partial graph evidence only; no all-pairs, proximity links or engineer verification inferred'}


def public_transaction(transaction):
    out = copy.deepcopy(transaction)
    for step in out.get('steps', []):
        step['checks'] = [{'name': c.get('check'), 'passed': c.get('passed'),
                           'mandatory': c.get('mandatory', True), 'detail': c.get('detail', ''),
                           'status': c.get('status')} for c in step.get('change', {}).get('verification', {}).get('checks', [])]
    return out
