# Correction Studio UX redesign: handover for independent verification

**Not for engineering use.** SIMULATED approvals. Production correction disabled. C-01 open. Production NO-GO.
Nothing here closes C-01 or claims production readiness.

## Where

| Item | Value |
|---|---|
| Baseline (the app on port 8509) | `feature/correction-studio-manual` at 8742bb4 |
| This branch | `feature/correction-studio-visual-review` (worktree `local_evidence/p4_correction_studio_visual_20261220/worktree`) |
| History | c0a71da: Codex merged backend 35e5c55 (a read-only query layer). 4771254: checkpoint of Codex's uncommitted layout, unchanged. The following commit completes the redesign. |
| Start | `TENOVA_WORKBENCH_AUTOLOAD=1 workbench_ui/run.sh 8513`, run from the worktree. `run.sh` refuses to start if `TENOVA_LIVE_CORRECTION` is set. |
| Not merged | No branch was merged and nothing was pushed. |

## Root cause of "Apply disabled, no result" (fixed in 8742bb4, carried forward)

The 1–2 minute transaction ran inside the Streamlit script run. Any interaction during it started a new script run,
and the outcome of the old one was lost: no result and no Apply button. The backend was correct throughout: its lock
and its stale-hash checks prevented a double edit. Now `workbench_ui/jobs.py` runs the unchanged
`BackendSession.apply_requests` in a worker thread. Each job ends in exactly one terminal state. Progress is observed
from the backend's own transaction files (no percentages, no timers).

## What changed in this branch (UI only)

- `workbench_ui/views/studio_visual.py` (routed from `app.py`) and `workbench_ui/studio_theme.py`: the redesigned
  Studio.
- `app.py`: the banner is replaced on every workspace by the header's Demo mode indicator. The sidebar starts
  collapsed when the documents load automatically (`TENOVA_WORKBENCH_AUTOLOAD=1`).
- The other five workspaces (Symbol Library, Drawing Explorer, Component Recognition, Pipeline Explorer, Engineering
  Validation) use the same frame: `views/workspace.py` and `workspace_theme.py`. Only their layout changed: the same
  adapter calls, selections, filters and navigation remain. Screenshots at both sizes:
  `local_evidence/p4_correction_studio_visual_20261220/screenshots/workspaces/`.
- `state.py`: document hashes sit in a collapsed *Document details* section on the Studio.
- `viewer.py`: Studio toolbar labels and sizes, and path overlays for the preview geometry.
- `jobs.py`: stage labels reworded only. The stage keys and how stages are observed are unchanged.
- `run.sh`: the interpreter is found from any worktree.

No recognition, ownership, replacement, raster or integrity algorithm was changed by the UI work. Two read paths were
later made faster without changing any result (next section). Codex's merged
backend commit 35e5c55 adds read-only queries and preview geometry, and wraps transactions with `public_transaction`,
which only adds keys.

## Speed-ups (read paths only; results identical)

These changes were requested after a 4300 correction took 11 minutes on a heavily loaded machine. The profile showed
two repeated reads.

| Change | Where | Why it is result-identical |
|---|---|---|
| `replacement/annotations.page_annots(page)` replaces `page.annots()` | `replacement/apply.py` (verification), `association/scene.py`, `validation/run.py` | PyMuPDF's `annots()` reloads each annotation by walking the list from its start, which is quadratic. 1,202 annotations cost about 2.4 s per pass, and verification made 5 passes. `page_annots` walks the list once, then yields the same annotations in the same /Annots order with the same exclusions (links, popups, widgets). It is a generator, so it keeps the page alive as `annots()` does. |
| Memoised `contentstream.tokenize` | `replacement/contentstream.py` | Tokenisation is a pure function of the stream bytes. Results are cached by the exact bytes in a bounded LRU of 12 streams, and every call returns a new list. Tokens are only read, never mutated. Failures are not cached. The parser itself (`_tokenize`) is unchanged. |

Tests: `tests/test_read_speedups.py`. It compares the helper with `page.annots()` on PSO-3005 and PSO-0100 (over 1,000
annotations each) and on a synthetic page with links, widgets and popups. It also compares the token cache with
uncached tokenisation, and checks that the cache never shares a list, stays bounded and does not cache failures.

Equivalence run: the real 4300 → ball correction, on this branch and on an unchanged `git archive` of 215e65d.

- Same status (APPLIED).
- The same 24 checks, with the same names, statuses and details.
- Byte-identical content streams in the corrected PDF.

The only differences were run-to-run noise, also seen between two runs of the unchanged code:

- the template `provenance.extracted_at` timestamp, which feeds the template content hash;
- the random PDF trailer `/ID`.

The apply step took 83 s before and 51 s after on the same moderately loaded machine. It took 121 s before and 73 s
after with three runs in parallel.

## Safety points to verify

1. Success is shown only when `_verified(job)` holds:
   - the backend reports APPLIED;
   - the original is unchanged;
   - revalidation passed;
   - every mandatory check is PASS.
   An applied but unverified result is shown as *Correction not verified*, and Save PDF stays disabled
   (`studio_visual._verified`, `_unverified`).
2. Save PDF is enabled only for the verified working copy whose SHA equals the current head, and is disabled while a
   correction runs. The exported file is the backend's own corrected PDF, which carries the DEMO ONLY stamp and
   metadata.
3. The original PDF is never written. Corrections go to the backend's disposable working copy.
4. Refusals come from the backend preview, for example "routed to engineer review". A component already corrected is
   blocked in the UI before preview, and the backend also refuses a duplicate.
5. The approval is explicitly SIMULATED. `TENOVA_LIVE_CORRECTION` is never set.

## How to verify

```bash
python -m unittest tests.test_workbench_studio_visual tests.test_workbench_studio tests.test_workbench_ui \
       tests.test_backend_queries tests.test_backend_requests tests.test_read_speedups
python -m unittest discover -s tests          # full regression
```

`test_workbench_studio` applies the real 4300 butterfly → ball correction through the worker; it takes about
2–3 minutes. In the browser, on PSO-3005:

1. Butterfly valve → 4300 → Ball valve → Preview replacement → tick the approval → Apply correction.
2. Watch the progress panel.
3. Expect *Correction successful*, 23/23 mandatory and 1/1 supplementary checks.
4. Save PDF. Expect the file to:
   - open without repair;
   - keep its 19 layers;
   - go from 22,081 to 22,075 paths;
   - carry the DEMO ONLY stamp.

## Known limitations

- Stages are only those the backend observably reaches. Ownership and placement happen in one backend call, so they
  are shown as one stage. A very short stage may not appear.
- A running correction cannot be cancelled from the page.
- The failure-injection demonstration expander of the previous Studio is not on this screen. Failure paths are covered
  by the job tests.
- Verification groups are assigned by check-name prefix. The test pins all 24 current names, so a new backend check
  would fall into *Document integrity* until it is mapped.
- Wide tables in the side panels (Component Recognition, Engineering Validation) scroll horizontally at 1366 px.
