# Internal demonstration checkpoint (`internal-demo-ready`)

For the internal management demonstration on 2026-12-18. Internal PoC: **not production software, not an
engineering tool.** The demonstration is **read-only**: no corrected PDF is produced.

## Why read-only

An independent review (`CODEX_INDEPENDENT_REVIEW.md`) found that the earlier vector correction could delete
unrelated drawing geometry and still report success (C-01). P3A remediates this, and the remediation passes its
regression tests (`P3A_REMEDIATION_REPORT.md`). **It has not been independently re-verified**, so live correction
is disabled by default in the application, in the backend as well as in the UI. It is not offered in the
demonstration.

## Launch

```
cd ~/Projects/Tenova/tenova_valve_poc
git checkout internal-demo-ready        # detached at the tag; or: git checkout internal-demo-stable
source .venv/bin/activate
streamlit run app.py                    # http://localhost:8501
```

- Stop any Streamlit started from an older branch first: it runs the old code.
- Do **not** set `TENOVA_LIVE_CORRECTION`. Both pages show "READ-ONLY DEMONSTRATION MODE" in the header; if they
  do not, stop and restart from the tag.
- First analysis on a page takes about 30–40 s (recognition and PSM loading).

Files to upload (only the unchanged supplied files):

| Purpose | File |
|---|---|
| Drawing | `inputs/214THP1-DOINA-PSO-3005-001-02.pdf` |
| Main page specification | `demo_customer_spec.pdf` |
| Multi-rule synthetic specification | `specs/synthetic/SYN-VSS-001_revA.pdf` (optionally `_revB.pdf`) |
| PSM (optional) | `inputs/214THP1-SPINM-PSM-1000-001-7P00.docx` |

The script is in `DEMO_SCRIPT.md`.

## Supported in the demonstration

- Symbol recognition from PDF vectors against the project legend; each symbol classified, ambiguous, rejected or
  unknown.
- Drawing-derived pipeline context per valve (supported, provisional, ambiguous, unresolved), with the reasons
  and the traced path.
- Multi-rule validation against the synthetic specification with page/row provenance, and line checks against the
  actual PSM. Each finding states whether it is **authoritative** or **UNCERTAIN** (and why) in the
  *Result basis* column.
- Explicit, attributed engineer resolution of a specific uncertainty (pipeline line, valve number, drawing scope),
  with re-evaluation.
- Engineer decisions: acknowledge, reject, or authorise a correction (authorisation is recorded only).
- Validation report and audit log download (JSON).

## Not supported or disabled

- Applying any correction (overlay or vector) and downloading a corrected PDF: **disabled** (read-only mode).
- Multi-page drawings: refused at upload.
- Updating valve codes, tags or the native Autodesk model: never supported.

## Limitations to state

- One development drawing; recognition and association were tuned on it.
- The specification is synthetic; its rule semantics are this PoC's model, not Tenova's.
- The association ground truth was annotated by AI after seeing results, not by an engineer.
- The PSM index extraction is incomplete for four blocks; affected checks stay REVIEW_REQUIRED.
- Session-only state; reviewer names are self-entered.
- The review findings are remediated but **not independently re-verified**; a second independent review will judge
  the fixes.

## For developers only (not in the demonstration)

`TENOVA_LIVE_CORRECTION=enabled streamlit run app.py` re-enables the correction workflow for development and
testing. It is not independently re-verified and must not be used to produce drawings for anyone.
