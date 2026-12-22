# Five-minute internal demo script, read-only (redesigned workbench)

This script is for an internal demonstration only. It uses the redesigned workbench on branch
`feature/demo-workbench-ui`, served at **http://localhost:8503**.

- **No live correction.** The application runs in read-only demonstration mode. The independent re-verification
  (P3B) found an unresolved replacement-integrity defect (C-01), so corrected-PDF generation is disabled. The script
  never produces a corrected PDF.
- **Synthetic specifications.** The valve specifications are synthetic. The PSM is the actual project document.

For the earlier layout, see `INTERNAL_DEMO_READY.md` and the tag `internal-demo-ready`. That version gives
different counts (44 findings).

## Before the audience joins (about 5 minutes)

```
cd ~/Projects/Tenova/tenova_valve_poc-ui           # worktree of feature/demo-workbench-ui
git log --oneline -1                               # expect the branch head (8a64220 or later)
env -u TENOVA_LIVE_CORRECTION ../tenova_valve_poc/.venv/bin/streamlit run app.py --server.port 8503
```

1. Open **http://localhost:8503** only. The apps on 8501 and 8502 serve the older UI from the main checkout; close
   those tabs.
2. On all three header tabs (*Drawing review*, *Engineering validation*, *Recognition benchmark*), check that:
   - the header chip reads **READ-ONLY DEMONSTRATION MODE**;
   - the amber banner names the C-01 defect.
3. Rehearse once. The first analysis takes about 30–40 s.

| File | Path (in the worktree) |
|---|---|
| Drawing | `inputs/214THP1-DOINA-PSO-3005-001-02.pdf` |
| Demo specification (Drawing review) | `demo_customer_spec.pdf` |
| Multi-rule synthetic specification | `specs/synthetic/SYN-VSS-001_revA.pdf` and `_revB.pdf` |
| PSM | `inputs/214THP1-SPINM-PSM-1000-001-7P00.docx` |

Uploads go in the **Documents** panel on the left, under *Upload or replace documents*.

**If anything fails live:**
- Say so, and continue with `INTERNAL_DEMO_READY.md` and `P3A_REMEDIATION_REPORT.md` (sections 2–4).
- Do not retry with different settings.
- Do not enable live correction.

## Script

| Time | Action | What to say |
|---|---|---|
| 0:00–0:40 | **Drawing review.** Upload the drawing and `demo_customer_spec.pdf`. Under *Recognition method* choose *Generalized recognition*, then *Run recognition & validation*. The KPI strip shows 37 valve candidates, 24/37 IDs read, 21 identified pipelines and 13 uncertain IDs. Valve **4300** is selected; the inspector on the right shows it. | Symbols are recognised from the PDF vectors against the project legend (PSO-0100), with no training data. Every result is labelled classified, ambiguous, rejected or unknown. Uncertain identifications are counted separately and flagged for review. Hover the **?** on a KPI to show what it counts. |
| 0:40–1:10 | Set *View* to **Pipeline connectivity**, then *Extent* **Zoom 4×**. In the inspector, show *Engineering context*: line `QCW-24"-AD01JS-FA00.3695`, association **Provisional**. Point at *Actual symbol vs required symbol*: butterfly on the drawing, ball in the legend. | The line is traced from the drawing, but it is **provisional**: the second direction reaches its tag only beyond a reducer, which is not independent confirmation. Other valves are supported, provisional, ambiguous or unresolved; the colours show which. The required symbol comes from a synthetic requirement. Under *Review decision*, the read-only notice replaces the approve button. |
| 1:10–1:50 | Click the header tab **Engineering validation**. Upload the drawing, `SYN-VSS-001_revA.pdf` and the PSM, then *Run validation* (about 35 s). Point at the Documents panel: the specification is marked **SYNTHETIC**; the PSM is the actual project document with an **incomplete** index. | This is a multi-rule specification together with the actual PSM. Rules carry page and section provenance. The specification is a registered synthetic fixture. Drawing scope comes from the drawing's own title-block text. The PSM index extraction is reported as incomplete: 4 fluid-index blocks have no unique class. |
| 1:50–2:50 | KPI strip: 37 validation findings, of which 1 mismatch, 13 review required, 1 rule conflict, 13 compliant, 9 not evaluated. Show the **Result basis** column. Select **4307** (authoritative mismatch, SYN-R02), then **4305** (SYN-R05 and SYN-R06, both priority 90, require gate vs globe), then **1179** (duty "Double block" not shown on the drawing). Open the **PSM line checks** tab: line `DR-3"-AD01JR-FA00.3542` is outside the explicit 0.5"–2" range. | Each finding states whether it rests on established facts ("authoritative") or on an uncertain fact, and why. A finding that depends on uncertain evidence stays *Review required*, with its provisional outcome shown. PSM checks come from the actual PSM and are kept apart from the synthetic valve rules. "Authoritative" is this prototype's internal state, not an engineering certification. |
| 2:50–3:50 | Select **4300**: *Review required*, *would not comply*, with no *Authorise correction* button. Open *Resolve uncertainty (engineer)*. Enter a reviewer and a basis, choose line `QCW-24"-AD01JS-FA00.3695`, then *Confirm pipeline line*. 4300 becomes **Mismatch**. Enter a reviewer and click *Authorise correction*. Scroll to **Corrections and reports**: the correction is listed as *not applied (read-only mode)*. | The engineer resolves the specific uncertainty. The resolution is attributed and audited, and the findings are re-evaluated. The authorisation is recorded as a decision, but this build cannot apply it: correction stays disabled while the replacement-integrity defect is open. |
| 3:50–4:20 | Download *Validation report (JSON)* and open the *Audit log*. Optional: upload `_revB.pdf` and run again. The findings change to 2 mismatches and 0 conflicts: 4305 becomes a mismatch, and 4300 stays *Review required* but would comply. All decisions are discarded. | Changing the specification changes the findings with no code change, and decisions made on the old inputs do not carry over. |
| 4:20–5:00 | Optional: the **Recognition benchmark** tab. Then close with the limitations; open *Limitations and open items* under the banner. | The benchmark is a **synthetic** transformation benchmark (704 symbols, 652 correct, 32 missed), not accuracy on customer drawings. An independent review found defects; P3A remediated many of them. The independent re-verification closed some and found others still open, including the critical replacement-integrity defect, so live correction remains disabled. All results come from one drawing. The specifications are synthetic. The association reference annotation was AI-authored. Whole-sheet recall has not been measured. |

**Do not demonstrate:**
- live correction (it is disabled), or any corrected PDF, including pre-recorded ones;
- the 4305 conflict resolution as a correction;
- approval of any *Review required* finding;
- uploads of documents other than those listed above.

**Do not claim:**
- production readiness, or that live correction is safe;
- accuracy on unseen drawings, or that the benchmark measures it;
- that association has no wrong results in general;
- that nothing is guessed, or that uncertainty can never become authoritative;
- that the review findings are closed.
