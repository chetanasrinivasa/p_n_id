"""Synthetic demonstration specification: SYN-VSS-001 Rev A plus one invented explicit rule (SYN-D01: valve 4304
requires a butterfly valve), so the demonstration has a supported ball -> butterfly finding. It is built with the
existing generator (evaluation/make_synthetic_specs.build), declares itself SYNTHETIC / DEMONSTRATION ONLY, and is
written only to a temporary location. It is not a Tenova or customer requirement.
"""
from __future__ import annotations

import copy
import tempfile
from pathlib import Path

REVISION = 'DEMO-1'
DEMO_RULE = ['SYN-D01', '4304', '-', '-', '-', '-', '-', 'Butterfly valve', '100', '-']
FILENAME = 'SYN-VSS-001_revDEMO-1_SIMULATED.pdf'


def sections():
    from evaluation.make_synthetic_specs import REV_A
    s = copy.deepcopy(REV_A)
    s['4.1 Explicit valve requirements'].append(list(DEMO_RULE))
    return s


def build_bytes():
    """Deterministic PDF bytes (ReportLab invariant mode), so the analysis id is stable across runs."""
    from reportlab import rl_config
    from evaluation.make_synthetic_specs import build
    old = rl_config.invariant
    rl_config.invariant = 1
    try:
        with tempfile.TemporaryDirectory(prefix='demo_spec_') as d:
            out = Path(d) / FILENAME
            build(out, REVISION, sections(), ['SYN-D01 added for the simulated correction demonstration: valve 4304 '
                                              'requires a butterfly valve (invented rule)'])
            return out.read_bytes()
    finally:
        rl_config.invariant = old
