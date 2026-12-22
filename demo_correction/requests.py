"""Manual geometry simulation adapter, not an engineering finding/approval workflow.

Reuses the same apply_vector and all mandatory saved-document checks as review.py.
The request manifest is an immutable local instruction record, not an invented
customer specification. Nothing here authorizes production correction.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
from pathlib import Path

import fingerprint
from backend_workbench import BackendError, digest
import simulated_demo as sd


def binding():
    h = hashlib.sha256(fingerprint.engine().encode())
    root = Path(__file__).resolve().parents[1]
    for name in ('backend_workbench.py', 'backend_queries.py', 'demo_correction/requests.py', 'simulated_demo.py',
                 'replacement/ownership_engine.py', 'replacement/template_library.py',
                 'replacement/vector_support.py', 'replacement/raster_support.py',
                 'replacement/reference_consensus.py'):
        h.update((root / name).read_bytes())
    return h.hexdigest()


def _association(v):
    return {'state': v['state'], 'line': (v.get('line_tag') or {}).get('normalized'),
            'reasons': v['reasons'], 'connectivity': v.get('evidence', {}).get('connectivity')}


def _revalidate(s, path, applied):
    from association import associate
    from recognition import pipeline
    from replacement import apply as a
    det = pipeline.detect(str(path), s.lib, ocr=s._ocr)
    nets = {0: associate.analyze(str(path), det['candidates'])}
    after = det['candidates']
    expected = {tuple(round(v, 3) for v in x['center']): x['target_type'] for x in applied}
    associations = {v['valve_id']: v for v in nets[0]['valves']}
    old_associations = {v['valve_id']: v for v in s._initial_associations}
    rows, used = [], set()
    for old in s._initial_candidates:
        cur = a._find(after, old['center'])  # same correspondence convention as mandatory saved-file verifier
        key = tuple(round(v, 3) for v in old['center'])
        want = expected.get(key, old['type'])
        ok = cur is not None
        if cur:
            used.add(cur['id'])
            ok = (cur['type'] == want and cur['recognition_status'] == old['recognition_status']
                  and cur['valve_number'] == old['valve_number'] and cur['ports'] == old['ports']
                  and [round(v, 3) for v in cur['center']] == list(key))
            va, vb = old_associations.get(old['id']), associations.get(cur['id'])
            ok = ok and ((va is None and vb is None) or (va is not None and vb is not None
                                                         and _association(va) == _association(vb)))
        rows.append({'instance_id': old['id'], 'revised_instance_id': cur['id'] if cur else None,
                     'valve_number': old['valve_number'], 'expected_type': want,
                     'actual_type': cur['type'] if cur else None, 'as_expected': bool(ok)})
    out = {'passed': all(r['as_expected'] for r in rows) and len(used) == len(after) == len(rows),
           'rows': rows, 'new_or_unmatched_candidates': sorted(set(c['id'] for c in after) - used),
           'corrected_sha256': digest(path), 'original_sha256': s._original_sha,
           'engineering_compliance': 'not asserted; manual simulated geometry requests only',
           'basis': 'Independent recognition and association on saved PDF; per-step full geometry integrity checks mandatory'}
    return out, det, nets


def revalidate(s):
    s._check_current()
    if not s._applied:
        raise BackendError('No corrected PDF')
    out, _, _ = _revalidate(s, s._head, s._applied)
    s._revalidation = out
    return copy.deepcopy(out)


def apply_requests(s, requests, confirm, reviewer, progress=None):
    from replacement import apply as a
    from demo_correction.evidence import native_accounting
    s._check_current()
    s._simulation_gate()
    if not isinstance(s._ctx, sd.DemoContext):
        raise BackendError('A simulated session is required; production correction is disabled')
    who = sd.simulated_reviewer(reviewer)
    s._ctx.authorise(who)
    if confirm is not True:
        raise BackendError('Explicit confirmation is required')
    if not isinstance(requests, (list, tuple)) or any(not isinstance(r, dict) or
            not isinstance(r.get('instance_id'), str) or not isinstance(r.get('target_type'), str) for r in requests):
        raise BackendError('Requests must contain instance_id and target_type strings')
    requests = list(requests)
    ids = [r['instance_id'] for r in requests]
    if not ids or len(set(ids)) != len(ids):
        raise BackendError('Empty or duplicate source requests refused')
    jobs = []
    for r in requests:
        c = s._candidate(r['instance_id'])
        target = r['target_type']
        if r.get('source_sha256', s._head_sha) != s._head_sha:
            raise BackendError('Stale request document hash; refresh preview')
        if s._preview_bindings.get((c['id'], target)) != s._head_sha:
            raise BackendError('A successful preview on the current document is required for each request')
        if any(x['valve_number'] == c['valve_number'] for x in s._applied):
            raise BackendError('Source was already corrected; duplicate correction refused')
        jobs.append({'instance_id': c['id'], 'source_type': c['type'], 'target_type': target,
                     'valve_number': c['valve_number'], 'center': list(c['center']), 'candidate': c})
    from replacement import progress_stages
    progress_stages.report('prepare')
    number = len(s._transactions) + 1
    tx = s.root / f'manual_tx_{number}'
    tx.mkdir()
    manifest = tx / 'MANUAL_SIMULATED_REQUESTS.json'
    manifest.write_text(json.dumps({'notice': sd.LABEL, 'request_kind': 'manual geometry simulation',
                                   'engineering_requirement': False, 'source_sha256': s._head_sha,
                                   'reviewer': who, 'requests': requests}, indent=2))
    basis_sha = digest(manifest)
    result = {'transaction': number, 'requests': copy.deepcopy(requests), 'notice': sd.LABEL,
              'request_kind': 'manual geometry simulation; not engineering requirements',
              'request_manifest_sha256': basis_sha, 'by': who, 'source_sha256': s._head_sha,
              'original_sha256': s._original_sha, 'steps': []}
    prev = s._head
    pending = s.root / f'.manual_pending_{number}.pdf'
    final = s.root / f'manual_corrected_{number}_SIMULATED.pdf'
    published = False
    try:
        for i, job in enumerate(jobs):
            if progress:
                progress(i, len(jobs), job['instance_id'])
            s._check_current()
            s._simulation_gate()
            s._ctx.authorise(who)
            output = tx / f'step_{i+1}.pdf'
            # The legacy primitive calls a geometric source/target difference MISMATCH.
            # This local adapter never installs such a record in engineering validation state.
            rep = {'source_sha256': digest(prev),
                   'rule': {'valve_number': job['valve_number'], 'spec_sha256': basis_sha},
                   'finding': {'provisional_result': 'MISMATCH', 'expected': job['target_type'],
                               'actual': job['source_type'], 'candidate_id': job['instance_id'],
                               'request_kind': 'manual_simulated_geometry'}, 'candidates': [job['candidate']]}
            with s._ctx.scope():
                ch = a.apply_vector(prev, manifest, rep, output, confirm=True, lib=s._ctx.lib)
            if not output.is_file() or digest(output) != ch['output_sha256'] or not ch['verification']['passed']:
                raise BackendError('Step output does not match verified change record')
            result['steps'].append({k: copy.deepcopy(v) for k, v in job.items() if k != 'candidate'} |
                                   {'change': ch, 'approval_mode': 'SIMULATED', 'approved_by': who})
            prev = output
        applied = s._applied + result['steps']
        progress_stages.report('revalidate')
        revision, det, nets = _revalidate(s, prev, applied)
        if not revision['passed']:
            result['revalidation'] = revision
            raise BackendError('Saved-document revalidation failed; no output published')
        progress_stages.report('finalize')
        native = native_accounting(s._original, prev)
        removed = sum(len(x['change']['edit']['removed']) for x in applied)
        inserted = sum(x['change']['edit']['inserted_count'] for x in applied)
        if not (native['removed'] == removed and native['inserted'] == inserted
                and native['layers_preserved'] and native['reopened_without_repair']
                and native['page_count_preserved'] and native['page_size_preserved'] and native['demo_stamp_present']):
            raise BackendError('Independent cumulative native path/layer/reopen accounting failed')
        shutil.copyfile(prev, pending)
        s._check_current()
        s._simulation_gate()
        output_sha = digest(pending)
        if output_sha != result['steps'][-1]['change']['output_sha256']:
            raise BackendError('Publication copy does not match verified step')
        os.link(pending, final)  # atomic publication, fails if final already exists; never overwrites
        published = True
        pending.unlink()
        result.update(status='APPLIED', output_sha256=output_sha, native_accounting=native,
                      revalidation=revision, original_unchanged=digest(s._original) == s._original_sha)
        s._head, s._head_sha = final, output_sha
        s._applied, s._revalidation = applied, revision
        s._detections, s._networks, s._network_errors = det, nets, {}
        s._preview_bindings.clear()
    except Exception as e:
        if published:
            final.unlink(missing_ok=True)
        verification = getattr(e, 'verification', None)
        result.update(status='FAILED_NO_CHANGES', failure=f'{type(e).__name__}: {e}',
                      failed_verification=verification, verified_steps_rolled_back=len(result['steps']),
                      head_unchanged=digest(s._head) == s._head_sha)
    finally:
        pending.unlink(missing_ok=True)
        shutil.rmtree(tx)
    s._transactions.append(result)
    return copy.deepcopy(result)
