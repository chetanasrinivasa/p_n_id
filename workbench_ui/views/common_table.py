"""Row-selectable table kept in step with the shared selection (drawing click <-> table row)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

S = st.session_state


def selectable_table(key, rows, ids, selected_id, height=None, column_config=None, column_order=None):
    """Render rows (list of dicts) with single-row selection. Returns the id of the row the user selected in this run
    if it differs from selected_id, else None. A selection made elsewhere is mirrored into the table."""
    marker = '_prog_' + key
    want = [ids.index(selected_id)] if selected_id in ids else []
    if S.get(marker) != (selected_id, tuple(ids)):
        S[key] = {'selection': {'rows': want, 'columns': [], 'cells': []}}
        S[marker] = (selected_id, tuple(ids))
    df = pd.DataFrame(rows)
    ev = st.dataframe(df, key=key, on_select='rerun', selection_mode='single-row', hide_index=True,
                      use_container_width=True, height=height or 'auto', column_config=column_config,
                      column_order=column_order)
    picked = list(ev.selection.rows) if ev is not None else []
    if picked and picked[0] < len(ids) and ids[picked[0]] != selected_id:
        S[marker] = (ids[picked[0]], tuple(ids))
        return ids[picked[0]]
    return None
