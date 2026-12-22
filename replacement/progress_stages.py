"""Observable processing stages of a replacement (reporting only).

The backend calls ``report(key)`` when it actually reaches a stage. A caller that wants to observe them (the
Correction Studio's background job) installs a callback for the duration of one backend call with
``reporting(callback)``; the callback lives in a context variable, so it belongs to the calling thread only.

Reporting never influences processing: without a callback ``report`` does nothing, and an exception raised by a
callback is logged and swallowed, so an observer can neither abort nor alter a transaction. Stages are reported in
the order the backend performs them; there are no estimated percentages.
"""
from __future__ import annotations

import contextlib
import contextvars
import logging

STAGES = (
    ('prepare', 'Preparing replacement'),
    ('source', 'Verifying source valve geometry'),
    ('align', 'Aligning replacement symbol'),
    ('write', 'Applying vector changes'),
    ('verify', 'Verifying saved drawing'),
    ('revalidate', 'Revalidating components and connectivity'),
    ('finalize', 'Finalizing corrected PDF'),
)
PREVIEW_STAGES = ('prepare', 'source', 'align')     # a preview never edits, saves or revalidates
LABEL = dict(STAGES)

_CALLBACK = contextvars.ContextVar('tenova_replacement_stage_callback', default=None)
_LOG = logging.getLogger('tenova.replacement.stages')


def report(key):
    if key not in LABEL:
        raise ValueError(f'unknown stage {key!r}')
    cb = _CALLBACK.get()
    if cb is None:
        return
    try:
        cb(key)
    except Exception:   # noqa: BLE001  an observer must never affect the transaction
        _LOG.warning('stage callback failed for %s', key, exc_info=True)


@contextlib.contextmanager
def reporting(callback):
    """Install `callback(stage_key)` for this thread's backend call (None: no reporting)."""
    token = _CALLBACK.set(callback)
    try:
        yield
    finally:
        _CALLBACK.reset(token)
