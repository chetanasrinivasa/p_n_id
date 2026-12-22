#!/usr/bin/env bash
# TENOVA P&ID Engineering Workbench — management demonstration (SIMULATED approvals; not for engineering use).
# Usage: workbench_ui/run.sh [port]   (default 8507). Production correction must stay disabled.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -n "${TENOVA_LIVE_CORRECTION+x}" ]]; then
  echo "Refusing to start: unset TENOVA_LIVE_CORRECTION (production correction must stay disabled)." >&2
  exit 1
fi
# default interpreter: the main checkout's .venv, found through the shared git directory (works from any worktree)
REPO_VENV="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)/../.venv/bin/python"
PY="${TENOVA_PYTHON:-$REPO_VENV}"
[[ -x "$PY" ]] || PY="$(pwd)/../tenova_valve_poc/.venv/bin/python"
# --runner.postScriptGC false: Streamlit otherwise runs a full garbage collection after every script run, including
# each progress-poll rerun of a running Preview/Apply. With a drawing's parsed geometry held in the session (about
# 1.4 million Python objects; 0.29 s per full collection, 0.48 s with two sessions) that holds the interpreter lock
# long enough to starve the backend worker thread. Python's own generational collection still runs normally.
exec env -u TENOVA_OWNERSHIP_STORE TENOVA_SIMULATED_DEMO=enabled PYTHONDONTWRITEBYTECODE=1 \
  "$PY" -m streamlit run workbench_ui/app.py \
  --server.port "${1:-8507}" --server.headless true --browser.gatherUsageStats false --runner.postScriptGC false \
  --client.showSidebarNavigation false --client.toolbarMode minimal \
  --theme.base light --theme.primaryColor "#087F8C" --theme.backgroundColor "#F5F7FA" \
  --theme.secondaryBackgroundColor "#EEF2F6" --theme.textColor "#1F2933" --theme.borderColor "#D9E2EC" \
  --theme.baseFontSize 16 --theme.baseRadius medium \
  --theme.font "Inter, 'Segoe UI', 'Source Sans', sans-serif" \
  --theme.dataframeHeaderBackgroundColor "#E6EDF3" --theme.sidebar.backgroundColor "#FFFFFF"
