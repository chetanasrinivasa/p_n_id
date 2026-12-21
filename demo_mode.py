"""Live-correction gate: read-only demonstration mode by default (P3A demo safety).

Every workflow path that writes a corrected PDF (main page overlay or vector approval, Engineering validation
page correction transactions) calls require_live_correction() before doing any work. Live correction is DISABLED
unless the environment variable TENOVA_LIVE_CORRECTION is exactly 'enabled' when the call is made.

Reason: the C-01 remediation (symbol ownership and independent replacement verification) has not been
independently re-verified. Until it is, the application is demonstrated read-only: recognition, pipeline context,
validation findings with their certainty, evidence, engineer resolutions and decisions all remain available, and
no corrected PDF is produced. Enabling live correction is a deliberate developer action, not a UI option.
"""
from __future__ import annotations

import os

ENV = 'TENOVA_LIVE_CORRECTION'
READ_ONLY_NOTICE = ('READ-ONLY DEMONSTRATION MODE: live correction is disabled. Independent re-verification found '
                    'an unresolved replacement-integrity defect (C-01), so no corrected PDF is produced. Findings, '
                    'evidence and engineer decisions are recorded only.')


class CorrectionDisabled(RuntimeError):
    pass


def live_correction_enabled():
    return os.environ.get(ENV) == 'enabled'


def require_live_correction():
    if not live_correction_enabled():
        raise CorrectionDisabled(READ_ONLY_NOTICE)


def mode_label():
    return ('LIVE CORRECTION ENABLED (developer mode; not independently re-verified)' if live_correction_enabled()
            else 'READ-ONLY DEMONSTRATION MODE')
