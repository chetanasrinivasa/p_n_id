"""Recognition benchmark: display of the existing, committed synthetic transformation benchmark results.

Nothing is recomputed here: the page reads evaluation/results/p2f/ (produced by evaluation/benchmark.py) and the
existing heatmap. These are SYNTHETIC results generated from the legend reference symbols, not customer-drawing
accuracy.
"""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

import ui_shell as ui

ui.setup()
esc = ui.esc
RES = Path(__file__).resolve().parents[1] / 'evaluation' / 'results' / 'p2f'
NAME = 'tenova-vector-signature'


@st.cache_data(show_spinner=False)
def load(mtime):
    return json.loads((RES / f'benchmark_results_{NAME}.json').read_text())


ui.header('Recognition benchmark')
ui.banner()
path = RES / f'benchmark_results_{NAME}.json'
if not path.exists():
    st.info('No benchmark results are available in evaluation/results/p2f/.')
    st.stop()
b = load(path.stat().st_mtime)
p = b['positives']
suites = b['by_suite']
detected = p['n'] - p['missed']
ui.kpis([
    ('pos', 'Synthetic positive symbols', p['n'], ui.NAVY, 'Manual valve symbols generated from the legend references.'),
    ('cor', 'Correct classifications', p['correct'], ui.GREEN, 'Classified as the generated valve type.'),
    ('det', 'Detected (incl. abstentions)', detected, ui.NAVY,
     'Correct, ambiguous or unknown: the symbol was found, though not always classified.'),
    ('mis', 'Missed detections', p['missed'], ui.AMBER, 'Generated symbols not proposed at all.'),
    ('wrong', 'Wrong classifications', p['wrong'], ui.NAVY, 'Classified as a different valve type in this benchmark.'),
    ('rot', 'Rotation tests passed', f"{suites['rotation_5deg']['correct']} / {suites['rotation_5deg']['n']}",
     ui.GREEN, 'Systematic rotations in 5° steps.'),
    ('rand', 'Random-angle tests passed', f"{suites['random_angle']['correct']} / {suites['random_angle']['n']}",
     ui.GREEN, 'Random rotation angles.'),
])

left, right = st.columns([58, 42], gap='small')
with left, st.container(border=True, key='card_bench'):
    ui.card_title('Synthetic transformation benchmark',
                  esc(f"Recognition method {b['recognizer']['name']} {b['recognizer']['version']} · library "
                      f"{b['dataset']['library_version']} · seed {b['dataset']['seed']} · "
                      f"{b['objects']} objects"))
    st.markdown('<div class="tv-banner">These are <b>synthetic transformation benchmark results</b> generated from '
                'the legend reference symbols. They measure invariance to rotation, scale, stroke and similar '
                'transformations. They are <b>not</b> customer-drawing accuracy and say nothing about whole-sheet '
                'recall on real P&amp;IDs.</div>', unsafe_allow_html=True)
    ui.sec('Results by transformation suite')
    st.dataframe(pd.DataFrame([{'Suite': k.replace('_', ' '), 'Symbols': v['n'], 'Correct': v['correct'],
                                'Wrong': v['wrong'], 'Ambiguous': v['ambiguous'], 'Unknown': v['unknown'],
                                'Missed': v['missed'], 'Recall': f"{v['recall']:.0%}"}
                               for k, v in suites.items()]), hide_index=True, width='stretch', height=38 + 35 * len(suites))
    ui.sec('Results by valve type')
    st.dataframe(pd.DataFrame([{'Valve type': k, 'Symbols': v['n'], 'Correct': v['correct'], 'Wrong': v['wrong'],
                                'Ambiguous': v['ambiguous'], 'Missed': v['missed'], 'Recall': f"{v['recall']:.0%}"}
                               for k, v in b['by_class'].items()]), hide_index=True, width='stretch')
    ui.sec('Lookalikes and actuated valves (negatives)')
    neg = b['negatives']
    st.caption(f"{sum(v['n'] for v in neg.values())} negative objects in {len(neg)} groups; "
               f"{sum(v['classified_as_valve'] for v in neg.values())} classified as a manual valve.")
with right, st.container(border=True, key='card_heatmap'):
    ui.card_title('Orientation heatmap', 'Outcome per valve type and rotation angle (existing benchmark figure)')
    hm = RES / f'heatmap_{NAME}.png'
    if hm.exists():
        st.image(str(hm), width='stretch', caption='Synthetic benchmark, measured once; not recomputed on page load.')
    else:
        st.info('Heatmap not available.')
    ui.sec('Run details')
    st.markdown(ui.kv([('Recognition time', esc(f"{b['time']['recognize_s']} s ({b['time']['ms_per_object']} ms per "
                                                  'object)')),
                       ('Benchmark PDF', esc(f"{b['dataset']['pdf']} · sha256 {b['dataset']['pdf_sha256'][:16]}…")),
                       ('Precision definition', esc(b['precision_definition']))]), unsafe_allow_html=True)
    st.caption(b['note'])
