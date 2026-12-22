"""Background execution of one SIMULATED correction transaction, with observable stages (UI side only).

Why a background thread: a transaction takes 1-2 minutes per valve. Executed inside the Streamlit script run, the page
is frozen for that time (faded, no running indicator, an empty progress bar), and any interaction queues a rerun whose
control exception (a BaseException) can be raised inside the backend's progress callback, aborting the transaction
without a recorded outcome. Here the backend call runs in a worker thread that never calls Streamlit, so the page stays
live, a second submission is refused, and every job ends in exactly one terminal state.

Stages are not estimated. A backend that reports its stages (the optional ``stage`` callback of
``BackendSession.apply_requests`` / ``preview``, see replacement.progress_stages) tells the job each stage as it
reaches it. For a session without stage reporting, stages are observed from the backend transaction itself (the
progress callback, then the files the backend writes in its private working directory: step_<k>.pending.pdf while
the step is verified, step_<k>.pdf after a verified step, .manual_pending_<n>.pdf while the verified document is
published). No percentages are invented. The backend, its checks and its approval mechanism are used unchanged.

Previews run the same way (``start_preview``): the read-only backend preview in a worker thread, so the page stays
live and shows the preview stages. A working copy runs at most one job, preview or correction, at a time.
"""
from __future__ import annotations

import inspect
import logging
import threading
import time
import traceback
import uuid
import weakref
from pathlib import Path

LOG = logging.getLogger('tenova.workbench.correction')
if not LOG.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s'))
    LOG.addHandler(_h)
    LOG.setLevel(logging.INFO)
    LOG.propagate = False

from replacement import progress_stages

STAGES = list(progress_stages.STAGES)       # each is a point the backend reaches and reports
STAGE_LABEL = dict(STAGES)
PREVIEW_STAGES = [(k, STAGE_LABEL[k]) for k in progress_stages.PREVIEW_STAGES]
# Without backend stage reporting, the observable transaction artefacts mark these stages
_OBSERVED = {'check': 'prepare', 'replace': 'write', 'verify': 'verify', 'revalidate': 'revalidate',
             'publish': 'finalize'}
TERMINAL = ('applied', 'failed', 'rejected', 'error')
PREVIEW_TERMINAL = ('done', 'error')

_ACTIVE: dict = {}            # id(session) -> latest job of that working copy
_PREVIEWS: dict = {}          # id(session) -> latest preview job of that working copy
_ACTIVE_LOCK = threading.Lock()


# Raised from the backend's progress callback, i.e. inside the transaction's try block but before the first edit.
# Deliberately not worded like the legacy app's injection ("after the first verified step"), which demo_correction.explain
# describes; this one is explained by the Studio page itself.
INJECTED = 'Workbench failure demonstration: controlled failure raised inside the transaction, before the first edit'


class Busy(RuntimeError):
    """A correction is already running on this working copy."""


def _get(session, table=None):
    with _ACTIVE_LOCK:
        ref, job = (_ACTIVE if table is None else table).get(id(session), (None, None))
    return job if ref is not None and ref() is session else None   # ids of discarded sessions may be reused


def _busy_locked(session):
    """With _ACTIVE_LOCK held: the running job (correction or preview) of this working copy, if any."""
    for table, running_state in ((_ACTIVE, 'running'), (_PREVIEWS, 'running')):
        ref, cur = table.get(id(session), (None, None))
        if ref is not None and ref() is session and cur['state'] == running_state:
            return cur
    return None


def _supports_stage(fn):
    try:
        return 'stage' in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False


def _stage_recorder(job):
    def stage(key):
        if job['state'] == 'running' and key != job['stage']:
            job['stage'] = key
            job['timeline'].append((key, time.time()))
            LOG.info('job %s stage: %s', job['id'], key)
    return stage


def running(session) -> dict | None:
    j = _get(session)
    return j if j and j['state'] == 'running' else None


def latest(session) -> dict | None:
    """The most recent job of this working copy, running or finished (lets a page re-adopt a job whose submitting
    script run was superseded by a newer run)."""
    return _get(session)


def _observe(job, root: Path):
    """Current stage from the backend's own transaction artefacts (read-only observation), for sessions without
    stage reporting."""
    if job['state'] != 'running':
        return job['stage']
    if not job.get('step'):
        return _OBSERVED['check']
    if any(root.glob('.manual_pending_*.pdf')):
        return _OBSERVED['publish']
    k, n = job['step'][0] + 1, job['step'][1]
    tx = sorted(root.glob('manual_tx_*'), key=lambda p: p.stat().st_mtime)
    if not tx:
        return _OBSERVED['revalidate'] if job['stage'] in ('verify', 'revalidate') else job['stage']
    d = tx[-1]
    if (d / f'step_{k}.pending.pdf').exists():
        return _OBSERVED['verify']
    if (d / f'step_{k}.pdf').exists():
        return _OBSERVED['revalidate'] if k == n else _OBSERVED['verify']
    return _OBSERVED['replace']


def _classify(exc) -> str:
    """Refusals raised before any edit are safety rejections; anything else is an execution failure."""
    import backend_workbench as bw
    import simulated_demo as sd
    from replacement.errors import ReplacementError
    return 'rejected' if isinstance(exc, (bw.BackendError, sd.SimulatedDemoDisabled, ReplacementError)) else 'error'


def start(session, request: dict, reviewer: str, *, inject_failure=False, poll=0.25) -> dict:
    """Start one transaction for one request. Raises Busy if this working copy already has a running job."""
    reported = _supports_stage(session.apply_requests)
    job = {'id': uuid.uuid4().hex[:8], 'kind': 'apply', 'state': 'running', 'stage': 'prepare', 'step': None,
           'timeline': [('prepare', time.time())], 'started': time.time(), 'ended': None,
           'stages_reported_by_backend': reported,
           'request': dict(request), 'result': None, 'error': None, 'diagnostics': None}
    with _ACTIVE_LOCK:
        cur = _busy_locked(session)
        if cur is not None:
            raise Busy('A correction is already running on this working copy' if cur.get('kind', 'apply') == 'apply'
                       else 'A preview is running on this working copy')
        _ACTIVE[id(session)] = (weakref.ref(session), job)
    root = Path(session.root)
    LOG.info('job %s start: %s -> %s (instance %s)', job['id'], request.get('source_type'),
             request.get('target_type'), request.get('instance_id'))

    def progress(i, n, iid):
        job['step'] = (i, n, iid)
        if inject_failure:
            raise RuntimeError(INJECTED)

    def watch():
        while job['state'] == 'running':
            s = _observe(job, root)
            if s != job['stage']:
                job['stage'] = s
                job['timeline'].append((s, time.time()))
                LOG.info('job %s stage: %s', job['id'], s)
            time.sleep(poll)

    def work():
        # The terminal state is published last (after result, error and end time), so a reader that sees a terminal
        # state always sees a complete job.
        req = {k: request[k] for k in ('instance_id', 'target_type', 'source_sha256') if k in request}
        state = 'error'
        try:
            kw = {'stage': _stage_recorder(job)} if reported else {}
            res = session.apply_requests([req], confirm=True, reviewer=reviewer, progress=progress, **kw)
            job['result'] = res
            if res.get('status') == 'APPLIED':
                state = 'applied'
            else:
                state = 'failed'
                job['error'] = res.get('failure')
                LOG.warning('job %s failed and rolled back: %s', job['id'], res.get('failure'))
        except Exception as e:                       # refused before any edit, or unexpected failure
            job['error'] = f'{type(e).__name__}: {e}'
            job['diagnostics'] = traceback.format_exc()
            state = _classify(e)
            LOG.warning('job %s %s: %s\n%s', job['id'], state, job['error'], job['diagnostics'])
        except BaseException as e:                   # never leave a job without a terminal state
            job['error'] = f'{type(e).__name__}: {e}'
            job['diagnostics'] = traceback.format_exc()
            state = 'error'
            LOG.error('job %s aborted: %s\n%s', job['id'], job['error'], job['diagnostics'])
            raise
        finally:
            job['ended'] = time.time()
            job['state'] = state
            LOG.info('job %s %s after %.1f s', job['id'], state, job['ended'] - job['started'])

    if not reported:
        threading.Thread(target=watch, name=f'wb-watch-{job["id"]}', daemon=True).start()
    threading.Thread(target=work, name=f'wb-job-{job["id"]}', daemon=True).start()
    return job


def latest_preview(session) -> dict | None:
    return _get(session, _PREVIEWS)


def start_preview(session, instance_id: str, target_type: str, key=None, info=None) -> dict:
    """Run the read-only backend preview in a worker thread. Raises Busy while this working copy runs any job.
    The job ends 'done' (result: the backend's preview, eligible or not) or 'error' (the exception)."""
    reported = _supports_stage(session.preview)
    job = {'id': uuid.uuid4().hex[:8], 'kind': 'preview', 'key': key, 'state': 'running', 'stage': 'prepare',
           'timeline': [('prepare', time.time())], 'started': time.time(), 'ended': None,
           'stages_reported_by_backend': reported,
           'request': {**(info or {}), 'instance_id': instance_id, 'target_type': target_type},
           'result': None, 'error': None}
    with _ACTIVE_LOCK:
        cur = _busy_locked(session)
        if cur is not None:
            raise Busy('A correction is already running on this working copy' if cur.get('kind', 'apply') == 'apply'
                       else 'A preview is already running on this working copy')
        _PREVIEWS[id(session)] = (weakref.ref(session), job)
    LOG.info('preview %s start: %s -> %s', job['id'], instance_id, target_type)

    def work():
        state = 'error'
        try:
            kw = {'stage': _stage_recorder(job)} if reported else {}
            job['result'] = session.preview(instance_id, target_type, **kw)
            state = 'done'
        except Exception as e:                       # shown as a refusal by the page, never hidden
            job['error'] = f'{type(e).__name__}: {e}'
            LOG.warning('preview %s error: %s', job['id'], job['error'])
        except BaseException as e:
            job['error'] = f'{type(e).__name__}: {e}'
            raise
        finally:
            job['ended'] = time.time()
            job['state'] = state
            LOG.info('preview %s %s after %.1f s', job['id'], state, job['ended'] - job['started'])

    threading.Thread(target=work, name=f'wb-preview-{job["id"]}', daemon=True).start()
    return job


def wait(job, timeout=None):
    """Block until the job (correction or preview) is terminal (tests and scripts only)."""
    t0 = time.time()
    while job['state'] == 'running':
        if timeout is not None and time.time() - t0 > timeout:
            raise TimeoutError(job['id'])
        time.sleep(0.1)
    return job
