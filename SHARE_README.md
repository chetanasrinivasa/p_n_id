# TENOVA valve PoC: Phase 3 code package

**Source:** local branch `implementation/generalized-valve-phase3`, commit `777fe0c` (Phase 3 implementation
checkpoint, code identical to `c614962`). Exported with `git archive`, so it holds committed files only.

**Status:** under independent validation and not merged. Proof of concept, not for engineering use. Approvals are
SIMULATED and production correction is disabled (`TENOVA_LIVE_CORRECTION` must stay unset). Independent review item
C-01 is CRITICAL and open.

**Not included:** the customer documents (see `inputs/PLACE_CUSTOMER_FILES_HERE.md`), images rendered from the
customer drawing, generated evidence, and the git history.

## Where to start

| Read | For |
|---|---|
| `GENERALIZED_REPLACEMENT_PHASE3.md` | Phase 3 design, scale policy, verification, results, limitations |
| `CODEX_PHASE3_HANDOVER.md` | Review priorities and how to reproduce |
| `BACKEND_INTERFACE_CONTRACT.md` | The backend interface used by the application |
| `GENERALIZED_REPLACEMENT_PHASE2.md` | Why the earlier replacement distorted symbols |

The Phase 3 code is in `replacement/uniform_target.py` (geometry and policy), `replacement/scale_policy.json`
(provisional policy), `replacement/uniform_verify.py` (11 saved-file checks), `replacement/vector_replace.py`
(`plan_uniform`), `replacement/apply.py` (`verify`), and `tests/test_uniform_replacement.py`.

## Running

Python 3.12 with PyMuPDF 1.26.7, numpy, shapely, Pillow and streamlit. Tests use `unittest`:
`python -m unittest tests.test_uniform_replacement`. Workbench (simulated demo): `workbench_ui/run.sh 8507`.
