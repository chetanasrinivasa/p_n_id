"""Deterministic rule execution: drawing facts x extracted rules -> findings.

Evidence semantics (P3A, findings H-03 / H-06). Every fact carries a certainty:
- 'certain'            established from the drawing (e.g. supported association, agreeing label and OCR);
- 'engineer_resolved'  explicitly resolved by a named engineer (association confirmed, identity resolved);
- 'uncertain'          provisional interpretation (provisional association, uncorroborated OCR);
- 'conflicting'        competing evidence that has not been reconciled (OCR crops or labels disagree,
                       number found on several symbols); the raw readings are kept;
- 'unknown'            no evidence.
Only 'certain' and 'engineer_resolved' are ESTABLISHED.

Facts per valve (all drawing-derived; nothing taken from the specification):
- valve number: embedded valve label text (P2B) reconciled with the P2A OCR reading (all readings kept);
- symbol type and recognition status (P2A);
- valve nominal size: valve label;
- pipeline attributes (line number, fluid, class, line size): P2B association;
- duty: not shown on P&IDs, therefore unknown.

Three-valued rule applicability: each selector is TRUE ('yes'), FALSE ('no') or UNKNOWN. A selector is FALSE only
when an ESTABLISHED fact contradicts it: a provisional or conflicting non-match is UNKNOWN, never an exclusion.
A POSITIVE valve-ID match (selector or listed exception) additionally needs the specification's drawing scope to be
established for this drawing: the same number on another drawing proves nothing. An established, different number
excludes regardless of scope. An unknown, provisional or conflicting identity leaves exception membership UNKNOWN. A rule applies when every selector is TRUE, is excluded when any is FALSE, otherwise its
applicability is UNKNOWN.

Outcomes:
- NOT_EVALUATED: no rule applies or may apply (or the symbol is not evidenced as a process valve);
- CONFLICTING_RULES: rules of the governing (highest) priority apply and require different types;
- REVIEW_REQUIRED: a rule of governing priority (or higher than any applying rule) may apply but its
  applicability is unknown, a specification row that may apply could not be extracted (H-05), or the symbol
  classification is not certain. A provisional result is given, never an authoritative mismatch;
- COMPLIANT / MISMATCH: all governing rules apply with established facts, agree, no unextracted row may apply,
  and the symbol is classified.
"""
from __future__ import annotations

from collections import Counter

from association.linenumber import parse_line, size_value

STATUSES = ('MISMATCH', 'CONFLICTING_RULES', 'REVIEW_REQUIRED', 'COMPLIANT', 'NOT_EVALUATED')
CERTAIN_ASSOC = ('algorithmically_supported', 'engineer_verified')
ESTABLISHED = ('certain', 'engineer_resolved')
OCR_MIN_CONFIDENCE = 85.0   # Tesseract word confidence for an OCR-only identity to count as established
NO_SCOPE = {'established': False, 'status': 'not_checked', 'note': 'drawing scope of the specification not checked'}


def _line_facts(assoc, tags_by_norm):
    """Pipeline attributes with certainty: {'line', 'fluid', 'piping_class', 'line_size'} -> (value, certainty)."""
    out = {k: (None, 'unknown') for k in ('line', 'fluid', 'piping_class', 'line_size')}
    if not assoc:
        return out, 'no association record'
    state = assoc['state']
    if assoc.get('engineer'):
        p = parse_line(assoc['engineer']['confirmed_line'])
        lines, cert = [p.as_dict()], 'engineer_resolved'
    elif assoc.get('line_tag'):
        lines = [assoc['line_tag']['parsed']]
        cert = 'certain' if state in CERTAIN_ASSOC else 'uncertain'
    elif state == 'ambiguous' and assoc.get('candidates'):
        lines = [tags_by_norm[c]['parsed'] for c in assoc['candidates'] if c in tags_by_norm]
        cert = 'ambiguous'
    else:
        return out, f'association {state}'
    fields = {'line': 'normalized', 'fluid': 'fluid', 'piping_class': 'piping_class', 'line_size': 'size_in'}
    for k, f in fields.items():
        vals = {l.get(f) for l in lines}
        if len(vals) == 1 and None not in vals:
            v = vals.pop()
            # an attribute shared by every candidate line of an ambiguous association is established
            out[k] = (v, cert if cert != 'ambiguous' else ('certain' if k != 'line' else 'uncertain'))
        elif cert == 'ambiguous':
            out[k] = (sorted(v for v in vals if v), 'unknown')
    return out, f'association {state}' + (' (engineer-confirmed line)' if cert == 'engineer_resolved' else '')


def valve_identity(candidate, label):
    """Reconcile every identity reading (H-06). Returns ((value, certainty, explanation), evidence)."""
    ocr = candidate.get('ocr') or {}
    lab_nums = sorted(set(label.get('number_candidates') or ([label['valve_number']] if label.get('valve_number')
                                                              else [])))
    ocr_vals = sorted(set(ocr.get('conflicting_values') or ([candidate['valve_number']]
                                                            if candidate.get('valve_number') else [])))
    conf = ocr.get('confidence')
    ev = {'label_numbers': lab_nums, 'ocr_values': ocr_vals, 'ocr_status': ocr.get('status'), 'ocr_confidence': conf,
          'ocr_raw': ocr.get('raw')}
    if label.get('engineer_resolved'):
        r = label['engineer_resolved']
        return (r['valve_number'], 'engineer_resolved', f"resolved by {r['reviewer']}: {r.get('note') or 'no note'}"), ev
    readings = set(lab_nums) | set(ocr_vals)
    if len(lab_nums) > 1:
        return (None, 'conflicting', f"several valve numbers in the label region: {', '.join(lab_nums)}"), ev
    if ocr.get('status') == 'ocr_conflict':
        # preserved even when the embedded label supplies a plausible number
        if lab_nums and lab_nums[0] in ocr_vals:
            return (lab_nums[0], 'uncertain', f"label {lab_nums[0]}, but OCR crops disagree "
                                              f"({', '.join(ocr_vals)}): not corroborated"), ev
        return (None, 'conflicting', f"OCR crops disagree ({', '.join(ocr_vals)})"
                + (f'; label {lab_nums[0]}' if lab_nums else '')), ev
    if len(readings) > 1:
        return (None, 'conflicting', f"label text {', '.join(lab_nums)} and OCR {', '.join(ocr_vals)} disagree"), ev
    if lab_nums:
        return (lab_nums[0], 'certain', 'valve label (drawing text)' + (', OCR agrees' if ocr_vals else '')), ev
    if ocr_vals:
        strong = ocr.get('status') in (None, 'read') and conf is not None and conf >= OCR_MIN_CONFIDENCE
        return (ocr_vals[0], 'certain' if strong else 'uncertain',
                'OCR of valve tag' + ('' if strong else f" only, confidence {conf if conf is not None else 'n/a'} "
                                                       f"({ocr.get('status') or 'read'}): not corroborated")), ev
    return (None, 'unknown', 'valve number not read'), ev


def valve_facts(candidate, assoc, tags_by_norm):
    label = (assoc or {}).get('valve_label') or {}
    vid, id_evidence = valve_identity(candidate, label)
    line, why = _line_facts(assoc, tags_by_norm)
    code = label.get('valve_code')
    code_type = label.get('code_type')
    on_network = bool(assoc and assoc.get('evidence', {}).get('inline_edge') is not None)
    return {'candidate_id': candidate['id'], 'center': candidate['center'], 'bbox': candidate['bbox'],
            'valve_id': vid, 'valve_id_evidence': id_evidence,
            'symbol_type': candidate['type'], 'recognition_status': candidate['recognition_status'],
            'valve_size': (size_value(label.get('size_in')), 'certain' if label.get('size_in') else 'unknown'),
            'valve_size_raw': label.get('size_in'), 'valve_code': code, 'valve_code_type': code_type,
            'line': line, 'association_state': (assoc or {}).get('state'), 'association_note': why,
            'duty': (None, 'unknown'), 'on_network': on_network,
            'evidenced_valve': on_network or bool(id_evidence['label_numbers'])}


def flag_duplicate_identities(facts):
    """A valve number established on more than one symbol is not an identity (H-06)."""
    n = Counter(f['valve_id'][0] for f in facts if f['valve_id'][1] in ESTABLISHED and f['valve_id'][0])
    for f in facts:
        v, c, why = f['valve_id']
        if v and c in ESTABLISHED and n[v] > 1 and c != 'engineer_resolved':
            f['valve_id'] = (None, 'conflicting', f'valve number {v} appears on {n[v]} symbols ({why})')
            f['valve_id_evidence']['duplicate_of'] = v
    return facts


def _sel(name, fact, test, show):
    v, c = fact
    if isinstance(v, list):
        if v and not any(test(x) for x in v):
            return 'unknown', (f"{name}: none of the candidate lines ({', '.join(map(str, v))}) matches, but the "
                               'association is ambiguous')
        return 'unknown', f'{name} not known' + (f' (candidates {", ".join(map(str, v))})' if v else '')
    if c not in ESTABLISHED and c != 'uncertain' or v is None:
        return 'unknown', f'{name} not known'
    ok = test(v)
    if c == 'uncertain':   # a provisional non-match is not an exclusion (H-03)
        return 'unknown', f"{name} {show(v)} {'matches' if ok else 'does not match'} but is provisional"
    tag = ' (engineer-resolved)' if c == 'engineer_resolved' else ''
    return ('yes' if ok else 'no'), f'{name} {show(v)}{tag}' + (' matches' if ok else ' does not match')


def rule_applies(rule, f, found_ids, scope=NO_SCOPE):
    res = []
    vid, c, _ = f['valve_id']
    scoped = scope.get('established')
    scope_why = f"the specification's drawing scope is not established for this drawing ({scope.get('note')})"
    if rule.valve_ids:
        if c in ESTABLISHED:
            if vid not in rule.valve_ids:
                res.append(('no', f"valve {vid}"))
            elif scoped:
                res.append(('yes', f"valve {vid}"))
            else:   # the same number on another drawing proves nothing
                res.append(('unknown', f"valve {vid} matches, but {scope_why}"))
        elif all(v in found_ids for v in rule.valve_ids):
            # valve numbers are unique on a drawing: the rule's valves are established on other symbols
            res.append(('no', f"valve number {c} here; {', '.join(rule.valve_ids)} identified elsewhere"))
        else:   # provisional or conflicting identity
            res.append(('unknown', f"valve number {c}" + (f' ({vid})' if vid else '')))
    if rule.line:
        res.append(_sel('line', f['line']['line'], lambda v: v == rule.line, str))
    if rule.fluid:
        res.append(_sel('fluid', f['line']['fluid'], lambda v: v == rule.fluid, str))
    if rule.piping_class:
        res.append(_sel('class', f['line']['piping_class'], lambda v: v == rule.piping_class, str))
    if rule.size_min is not None or rule.size_max is not None:
        lo = -1e9 if rule.size_min is None else rule.size_min
        hi = 1e9 if rule.size_max is None else rule.size_max
        res.append(_sel('valve size', f['valve_size'], lambda v: lo - 1e-9 <= v <= hi + 1e-9, lambda v: f'{v:g}"'))
    if rule.duty:
        res.append(('unknown', f'duty "{rule.duty}" not shown on the drawing'))
    if rule.exceptions:
        if c in ESTABLISHED:
            if vid in rule.exceptions:
                res.append(('no', f"valve {vid} is listed as an exception") if scoped else
                           ('unknown', f"valve {vid} is listed as an exception, but {scope_why}"))
        elif all(v in found_ids for v in rule.exceptions):
            pass   # every excepted valve is established on another symbol: this one is not among them
        else:   # unknown, provisional or conflicting identity: exception membership unresolved (H-03)
            res.append(('unknown', f"exception for valve(s) {', '.join(rule.exceptions)} cannot be resolved: "
                                   f"valve number {c}" + (f' ({vid})' if vid else '')))
    if any(r == 'no' for r, _ in res):
        verdict = 'no'
    elif all(r == 'yes' for r, _ in res):
        verdict = 'yes'
    else:
        verdict = 'unknown'
    return verdict, res


def _failed_rows_that_may_apply(f, ruleset, found_ids, scope):
    """Specification rows that could not be extracted completely (H-05) and are not excluded by an established
    fact. Their partially read selectors are evaluated; an unreadable selector counts as UNKNOWN."""
    out = []
    for issue in getattr(ruleset, 'issues', None) or []:
        partial = issue.get('partial_rule')
        if partial is None:   # nothing readable (e.g. unrecognised table): may apply to every valve
            out.append((issue, None, 'unknown'))
            continue
        verdict, _ = rule_applies(partial, f, found_ids, scope)
        if verdict != 'no':
            out.append((issue, partial, verdict))
    return out


def evaluate(facts, ruleset, context=None):
    """context: {'scope': {'established': bool, 'status', 'note'}}; without it the drawing scope is not
    established and valve-number selectors stay UNKNOWN."""
    scope = (context or {}).get('scope') or NO_SCOPE
    facts = flag_duplicate_identities(facts)
    found_ids = {f['valve_id'][0] for f in facts if f['valve_id'][1] in ESTABLISHED}
    findings = []
    for f in facts:
        base = {'finding_id': f"F-{f['candidate_id']}", 'candidate_id': f['candidate_id'], 'facts': f,
                'valve_number': f['valve_id'][0], 'valve_number_certainty': f['valve_id'][1],
                'symbol_type': f['symbol_type'], 'code_consistency': _code_consistency(f)}
        if not f['evidenced_valve']:
            findings.append({**base, 'status': 'NOT_EVALUATED', 'required_type': None, 'governing_rules': [],
                             'explanation': 'symbol is neither on the process pipe network nor labelled as a valve '
                                            '(possibly a legend or table symbol); not evaluated', 'rules': []})
            continue
        evals = []
        for r in ruleset.rules:
            verdict, reasons = rule_applies(r, f, found_ids, scope)
            evals.append({'rule': r, 'verdict': verdict, 'reasons': reasons})
        failed = _failed_rows_that_may_apply(f, ruleset, found_ids, scope)
        cand = [e for e in evals if e['verdict'] in ('yes', 'unknown')]
        trace = [{'rule_id': e['rule'].rule_id, 'verdict': e['verdict'], 'priority': e['rule'].priority,
                  'required_type': e['rule'].required_type, 'reasons': [t for _, t in e['reasons']]} for e in evals]
        incomplete = [{'row': i.get('row'), 'problems': i['problems'], 'verdict': v} for i, _, v in failed]
        if not cand:
            excluded = [e for e in evals if any('exception' in t for _, t in e['reasons'])]
            out = {**base, 'status': 'NOT_EVALUATED', 'required_type': None, 'governing_rules': [],
                   'explanation': 'no rule applies' + (f" ({', '.join(e['rule'].rule_id for e in excluded)}"
                                                       ' excluded by exception)' if excluded else ''),
                   'rules': trace}
            if incomplete:
                out.update(status='REVIEW_REQUIRED', provisional_result=None, incomplete_specification=incomplete,
                           explanation='no extracted rule applies, but ' + _incomplete_text(incomplete))
            findings.append(out)
            continue
        top = max(e['rule'].priority for e in cand)
        gov = [e for e in cand if e['rule'].priority == top]
        types = sorted({e['rule'].required_type for e in gov})
        unknown = [e for e in gov if e['verdict'] == 'unknown']
        lower = [e for e in cand if e['rule'].priority < top]
        out = {**base, 'governing_rules': [e['rule'].rule_id for e in gov],
               'overridden_rules': [e['rule'].rule_id for e in lower if e['verdict'] == 'yes'], 'rules': trace,
               'required_type': types[0] if len(types) == 1 else None, 'required_types': types}
        sym_certain = f['recognition_status'] == 'classified'
        if len(types) > 1 and not unknown:
            out.update(status='CONFLICTING_RULES', explanation=(
                f"rules {', '.join(e['rule'].rule_id for e in gov)} (priority {top}) apply and require "
                f"{' vs '.join(types)}"))
        elif unknown or len(types) > 1:
            why = '; '.join(t for e in unknown for r, t in e['reasons'] if r == 'unknown')
            prov = None
            if len(types) == 1:
                prov = ('would comply' if f['symbol_type'] == types[0] else 'would not comply') if sym_certain else None
            out.update(status='REVIEW_REQUIRED', provisional_result=prov, explanation=(
                f"applicability of {', '.join(e['rule'].rule_id for e in unknown)} unknown: {why}"
                + (f"; if it applies the valve {prov}" if prov else '')))
        elif not sym_certain:
            out.update(status='REVIEW_REQUIRED', provisional_result=None, explanation=(
                f"rule {', '.join(out['governing_rules'])} requires {types[0]}, but the symbol classification is "
                f"{f['recognition_status']}; no mismatch is asserted"))
        elif f['symbol_type'] == types[0]:
            out.update(status='COMPLIANT', explanation=f"{f['symbol_type']} as required by {', '.join(out['governing_rules'])}")
        else:
            out.update(status='MISMATCH', explanation=(
                f"drawing shows {f['symbol_type']}; {', '.join(out['governing_rules'])} requires {types[0]}"))
        blocking = [x for (i, p, v), x in zip(failed, incomplete) if p is None or p.priority is None or p.priority >= top]
        if blocking and out['status'] in ('COMPLIANT', 'MISMATCH', 'CONFLICTING_RULES'):
            prov = {'COMPLIANT': 'would comply', 'MISMATCH': 'would not comply'}.get(out['status'])
            out.update(status='REVIEW_REQUIRED', provisional_result=prov, incomplete_specification=blocking,
                       explanation=out['explanation'] + '; but ' + _incomplete_text(blocking)
                       + ' (not authoritative until the specification is extracted completely)')
        if f['association_state'] == 'ambiguous' and out['status'] in ('COMPLIANT', 'MISMATCH'):
            out['explanation'] += ('; the pipeline association is ambiguous, but the attributes used are shared by '
                                   'every candidate line')
        findings.append(out)
    return findings


def _incomplete_text(items):
    rows = [f"row {i['row']['table_row']} on page {i['row']['page']}" if i.get('row') else 'an unrecognised table'
            for i in items]
    return (f"{len(items)} specification row(s)/table(s) that could not be extracted may apply "
            f"({'; '.join(rows[:3])}{'…' if len(rows) > 3 else ''})")


def _code_consistency(f):
    """Drawing-internal check using the actual PSM valve-ID reading key (second letter = valve type)."""
    ct = f['valve_code_type']
    if not ct or f['recognition_status'] != 'classified':
        return {'status': 'not_checkable', 'detail': 'no valve code or symbol not classified'}
    ok = ct == f['symbol_type']
    return {'status': 'consistent' if ok else 'inconsistent',
            'detail': f"valve code {f['valve_code']} denotes {ct} (PSM valve ID key); symbol is {f['symbol_type']}"}


def summary(findings):
    return {s: sum(x['status'] == s for x in findings) for s in STATUSES}
