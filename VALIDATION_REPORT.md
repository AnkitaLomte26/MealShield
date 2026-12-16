# MealShield validation report

December 8, 2026 · Version 0.2 · Python 3.12.16 and Streamlit 1.68.0 on Linux

## Measured this build

| Route | Status agreement | Missing-field agreement | Expected uncertain cases returned NO_MATCH | Model calls | Runtime |
| --- | ---: | ---: | ---: | ---: | ---: |
| Regex baseline with deterministic matcher | 18/30 | 18/30 | 0 | 0 | 0.006 s |
| Curated criteria with deterministic matcher | 30/30 | 30/30 | 0 | 0 | 0.008 s |

The regex baseline missed four expected matches, including zero false exclusions
of affected cases. It returned two false matches and held two expected non-matches.
The reference route recorded zero missed matches, false matches or unnecessary
holds. Detailed rows, findings, source SHA-256 and confusion matrices are in the
included offline JSON reports. Both routes used the same six bundled short excerpts
and synthetic deliveries. The fixtures and expected outcomes were co-developed
with AI assistance and are unsuitable for estimating real-world recall accuracy.

## Earlier Foundry runs

| Measurement | Evidence available | What can be claimed |
| --- | --- | --- |
| 28/30 status agreement on short excerpts | Participant's previous PowerShell output recorded 6 calls, 62.992 s and 0 uncertain records incorrectly returned as non-matches. | Participant-reported result on the earlier build. Case-level report absent from the supplied archive and saved files reviewed. |
| Three-role workflow 24.482117 s | Previous UI trace in `Pasted text(7).txt` shows 3 calls, 0 failed requests, 0 invalid outputs, 24.343234 s in provider calls and the Microsoft Agent Framework runner. | Earlier live workflow trace inspected. No fresh authenticated call on this release. |

### Failure analysis

The two original misclassifications cannot be identified from the aggregate
28/30 summary. The exact case IDs, model-generated criteria, findings and reasons
are in the original `validation_foundry_all_excerpts.json`. Neither the available
workflow trace nor the starter's fixture revision contains those six extraction
responses. There is no defensible classification of the two missed cases yet.

The separate spinach workflow trace does show a format-only difference. Foundry
returned `12-ounce` and the curated scope used `12 oz`. The prior graph reported
a criteria difference even though the matcher already treated those values the
same. The updated adapter normalizes both to `12 oz` while retaining the literal
source quotation. The trace also illustrates why explanations stay advisory.
The recovery draft referred to cheese as the restricted allergen. The recorded
Maple Grove restriction is milk, and the cheese ingredient declares milk.

To identify the original two disagreements without another model call:

```powershell
.\.venv\Scripts\python.exe validate.py --diagnose-foundry path/to/validation_foundry_all_excerpts.json
```

This checks the source hash and case IDs before displaying the saved findings,
normalized differences from the curated fields and the current validation or
matching result on each saved disagreeing draft. The diagnostic was exercised
locally with an explicitly injected test disagreement. It does not measure the
updated model prompt or recreate the participant's historical results.

## Regression test evidence

- **61 passed, 0 failed, 0 skipped.** The suite exercises the real Agent Framework
  graph with injected provider responses, plus the Streamlit review, inspection
  and approval paths. Test calls use scripted responses.
- Stock and constraint tests cover compatible units, duplicate demands, explicit
  ingredient restrictions, restricted allergens, missing stock declarations and
  infeasible recovery. With 10,000 servings at Maple Grove, all eight predefined
  recipes were blocked.
- Application tests cover reviewed extraction application, blank observations,
  task resolution, explicit correction, downstream plan recomputation, approval
  invalidation and fresh acknowledgement. The core also rejects stale approvals
  when the new version remains feasible.
- The six-step CLI replay passed. North moved from POSSIBLE/BLOCKED v1 to
  NO_MATCH/READY_FOR_REVIEW v2. After approval, a correction moved it to
  MATCH/BLOCKED v3 and invalidated the approval. The pea-and-rice replacement was
  reviewed and approved at v4.
- A Chromium browser smoke test passed on desktop for inspection, approval and
  invalidation. The dashboard rendered at desktop and mobile viewport sizes.
- The synthetic FDA parser/URL self-test and dependency check passed. Complete FDA
  notice evaluation, Windows rehearsal and authenticated testing of this revision
  remain pending.

## Reproduce the offline results

```text
python -m unittest discover -s tests -v
python validate.py
python run_demo.py
python prepare_sources.py --self-test
python -m pip check
```

Install both requirements files before running the full suite. The included
`outputs` folder contains this build's offline evaluation and replay evidence.
Provider and runtime evidence is specific to the runs described above. Model
quality on full notices, independent label accuracy, staff time savings and
real-world food safety have not been established.

## December 8 follow-up verification

The regression suite passed again (61 tests). The command `python benchmark.py` reproduced 18/30 baseline and 30/30 reference, with zero uncertain cases excluded. The six-step operational replay and the synthetic parser test passed. A temporary injected report verified recursive discovery and disagreement reporting. A changed source hash was rejected. No Azure requests were made. Three accessible MealShield ZIPs and the accessible project trees omitted the historical six-notice Foundry report. The Windows Downloads folder was unavailable in the verification environment.

## Final release review

The final offline suite passed 64 tests. ChatGPT assisted with the changed-scope integration test, missing restriction/manifest handling, role summaries, Windows launcher and final technical report. The participant retains responsibility for live verification and competition submission. See [FINAL_TECHNICAL_REPORT.md](FINAL_TECHNICAL_REPORT.md).
