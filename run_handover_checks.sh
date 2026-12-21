#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ -n "${TENOVA_LIVE_CORRECTION+x}" ]]; then
  echo 'Unset TENOVA_LIVE_CORRECTION before running handover checks.' >&2
  exit 1
fi
python_bin="${TENOVA_PYTHON:-$PWD/.venv/bin/python}"
[[ -x "$python_bin" ]] || { echo 'Create .venv first; see README.md.' >&2; exit 2; }
exec env -u TENOVA_OWNERSHIP_STORE -u TENOVA_SIMULATED_DEMO -u TENOVA_WORKBENCH_AUTOLOAD   PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/tests:$PWD${PYTHONPATH:+:$PYTHONPATH}"   "$python_bin" -m unittest -v   test_geometry_exact test_geometry_checkpoint test_golden_reference   test_backend_queries test_backend_workbench.PipelineExtentTest test_workbench_studio_visual   test_workbench_ui.AppShellTest
