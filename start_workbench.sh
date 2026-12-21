#!/usr/bin/env bash
# ZIP-compatible local launcher. Existing workbench_ui/run.sh expects a Git worktree.
set -euo pipefail
cd "$(dirname "$0")"
if [[ -n "${TENOVA_LIVE_CORRECTION+x}" ]]; then
  echo 'Refusing to start: unset TENOVA_LIVE_CORRECTION. Production correction stays disabled.' >&2
  exit 1
fi
port="${1:-8510}"
mode="${2:---read-only}"
[[ "$port" =~ ^[0-9]+$ ]] && ((port >= 1024 && port <= 65535)) || { echo 'Invalid local port.' >&2; exit 2; }
[[ "$mode" == '--read-only' || "$mode" == '--simulate' ]] || { echo 'Use: ./start_workbench.sh [port] [--read-only|--simulate]' >&2; exit 2; }
python_bin="${TENOVA_PYTHON:-$PWD/.venv/bin/python}"
[[ -x "$python_bin" ]] || { echo 'Create .venv and install requirements-handover.txt first; see README.md.' >&2; exit 2; }
unset TENOVA_OWNERSHIP_STORE TENOVA_SIMULATED_DEMO TENOVA_WORKBENCH_AUTOLOAD
if [[ "$mode" == '--simulate' ]]; then
  export TENOVA_SIMULATED_DEMO=enabled
fi
export PYTHONDONTWRITEBYTECODE=1
exec "$python_bin" -m streamlit run workbench_ui/app.py   --server.address localhost --server.port "$port" --server.headless true --browser.gatherUsageStats false   --client.showSidebarNavigation false --client.toolbarMode minimal   --theme.base light --theme.primaryColor '#087F8C' --theme.backgroundColor '#F5F7FA'   --theme.secondaryBackgroundColor '#EEF2F6' --theme.textColor '#1F2933' --theme.borderColor '#D9E2EC'   --theme.baseFontSize 16 --theme.baseRadius medium   --theme.font "Inter, 'Segoe UI', 'Source Sans', sans-serif"   --theme.dataframeHeaderBackgroundColor '#E6EDF3' --theme.sidebar.backgroundColor '#FFFFFF'
