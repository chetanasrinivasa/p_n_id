# Architecture: TENOVA P&ID valve recognition, validation and correction (internal PoC)

Everything runs locally: Python, PyMuPDF, NumPy, Tesseract and Streamlit. No external services, no neural networks,
no Autodesk integration. Input documents are never modified.

```
                       ┌───────────────────────── Streamlit UI (localhost) ─────────────────────────┐
                       │ app.py  (DEFAULT page: P1 workbench, single-rule demo, P2A/P2B/P2D views)  │
                       │ pages/1_Engineering_validation.py  (P2C/P2E multi-rule review + corrections)│
                       └───────────────┬──────────────────────────────────────┬─────────────────────┘
                                       │ state + rules                         │ state + rules
                               workbench.py (P1 state)                 review.py (P2C/P2E state, audit)
                                       │                                       │
 ┌──────────── inputs (read-only) ─────┼───────────────────────────────────────┼─────────────────────────┐
 │ P&ID PDF (Autodesk layered vector)  │   Specification PDF (synthetic)       │   PSM .docx (actual)    │
 └──────┬──────────────────────────────┴───────────────┬───────────────────────┴──────────┬──────────────┘
        │                                              │                                  │
        ▼                                              ▼                                  ▼
 recognition/  (P2A, P2F)                     validation/rules.py (P2C)          validation/psm.py (P2C)
  documents → primitives (layers from the        spec PDF → Rule[] with source      fluid→class index,
  content-stream interpreter, P3A) → candidates
  (end pairs, pipe gaps, collinear merge)       page/section/row, issues            size ranges + provenance,
  → features → signature classification         legacy single-rule format           line checks
  → classified / ambiguous / rejected /                │                                  │
    unknown; OCR tags (Tesseract)                      │                                  │
  interface.py: Recognizer protocol,                   │                                  │
  prediction + benchmark formats                       │                                  │
        │ candidates (+ports)                          │                                  │
        ▼                                              │                                  │
 association/  (P2B)                                   │                                  │
  contentstream-correct layers → pipe network          │                                  │
  (snap, T-junctions, crossings, arrows, terminals)    │                                  │
  line tags (SHX text, Annex 1 parser, OCR check)      │                                  │
  valve → line: supported / provisional /              │                                  │
  ambiguous / unresolved / engineer verified           │                                  │
        │ drawing facts (certain / uncertain)          │                                  │
        └──────────────────────────┬───────────────────┘──────────────────────────────────┘
                                   ▼
                     validation/execute.py (P2C, deterministic)
                      selectors yes/no/unknown → priority → COMPLIANT / MISMATCH / REVIEW_REQUIRED /
                      CONFLICTING_RULES / NOT_EVALUATED; valve-code vs symbol (PSM key)
                                   │ findings
                                   ▼
                     engineer, per finding (review.py, P3A M-05):
                       resolve a specific uncertainty (scope / line / valve number) → re-evaluate
                       acknowledge / reject (no correction)
                       authorise a correction: authoritative MISMATCH, or conflict + deliberate type + rationale
                                   │ authorised corrections (bound to analysis_id: input + engine hashes)
                                   ▼
                     review.apply_corrections (P2E): one transaction over
                     replacement/apply.apply_vector (P2D, P3A C-01) per finding:
                       re-detect → ownership resolution against the legend template (ownership.py;
                       ambiguous or unsupported → refuse) → content-stream edit in the same OCG layer →
                       save copy → independent verification (ownership re-derived from the original,
                       unrelated paths preserved, rendered diff only in symbol ink; PASS/FAIL/INCONCLUSIVE)
                       → else refuse, roll back, no overlay
                                   │ corrected copy (DEMO stamped) + change report + audit
                                   ▼
                     review.revalidate: recognition + association + validation of the copy with the same
                     resolutions; complete revised findings kept and compared fact by fact
```

## Modules and responsibilities

| Area | Module | Phase | Notes |
|---|---|---|---|
| Baseline recognition, single-rule validation, overlay correction | `engine.py` | P0/P1 | Unchanged baseline; still the default path on the main page |
| Workbench state and evidence | `workbench.py`, `app.py` | P1–P2D | Main page; stale-input protection, integrity checks |
| Generalized recognition | `recognition/` | P2A, P2F | Legend-driven library `symbol_library.json`; no training |
| Recognizer interface and benchmark | `recognition/interface.py`, `evaluation/benchmark.py` | P2F | Exchange formats for other recognizers (e.g. YOLO) |
| Pipeline network and association | `association/` (`config.json` for layers and tolerances) | P2B | Layer roles configurable; no line number propagated through branches |
| Specification rules, PSM, execution | `validation/` | P2C | Extraction separate from execution; unknown stays unknown |
| Vector replacement | `replacement/` | P2D | Content-stream interpreter; same OCG; verification; no overlay fallback |
| Multi-finding review, corrections, revalidation, audit | `review.py`, `pages/1_Engineering_validation.py` | P2C/P2E | Transactional; duplicate and stale protection |
| Symbol ownership (P3A) | `replacement/ownership.py`, `replacement/errors.py` | P3A | Template-based ownership manifest; fail-closed structure checks |
| Content fingerprints (P3A) | `fingerprint.py` | P3A | Content hashes of configuration, legend and engine for caches and analysis ids |
| Read-only demonstration gate (P3A) | `demo_mode.py` | P3A | Every workflow that writes a corrected PDF refuses unless `TENOVA_LIVE_CORRECTION=enabled` |
| Evaluation and evidence | `evaluation/` | all | Customer-derived outputs are git-ignored |

## Trust boundaries and safeguards

- **Inputs are read-only.** Uploads are copied to a per-session temporary directory. Edits use in-memory copies,
  and outputs are new files whose SHA-256 is recorded.
- **Every automated result carries its certainty.** Engineer approval is required before any change to a drawing.
  Uncertain recognition or applicability never produces an authoritative mismatch.
- **Corrected PDFs are DEMO copies.** They are stamped, and valve codes and native attributes are unchanged. They
  are not native Autodesk projects.
- **Separation of stages in correction (P3A C-01).** Localisation (recognition), classification, ownership
  resolution, replacement planning, document modification and verification are separate. The verifier does not
  trust the editor's deletion set: it re-derives the ownership manifest from the original document.
- **Evidence certainty (P3A H-03/H-06).** Facts are certain, engineer_resolved, uncertain, conflicting or unknown.
  Rule selectors are three-valued; only established facts (certain or engineer_resolved) give an authoritative
  result. A potentially applicable higher-priority rule, an unresolved exception or a failed specification row that
  may apply blocks an authoritative result.
- **Completeness (P3A H-05/H-07).** Specification extraction and PSM index completeness are reported; an
  extraction failure is never evidence of compliance or prohibition. A rule's valve-number match needs an
  established drawing scope.
- **Freshness (P3A M-02).** `analysis_id` hashes the inputs as stored on disk, the engine/configuration content
  and the engineer resolutions; every decision, correction and revalidation re-checks it.
- **Scope.** Multi-page drawings are refused in the integrated workflow (P3A M-06).
- **One PDF interpretation (P3A).** Layer membership for recognition, association and replacement comes from the
  same content-stream interpreter; recognition matches PyMuPDF `get_drawings()` geometry to interpreter paths and
  records agreement statistics.
- **Read-only by default (P3A).** Live correction is disabled unless deliberately enabled, and is not declared safe
  before independent re-verification.
- **Transactions (P3A).** All per-step work and publication are inside the transaction guard; publication is a
  pending file, hash check and rename; the correction ledger changes in one assignment after publication.
