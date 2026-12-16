# MealShield development log

## December 8, 2026

The problem remains food-recall investigation and next-meal recovery for school
kitchens. The build uses three simulated kitchens, eight predefined recipes,
one meal service, the existing Python and Streamlit application, and the existing
Foundry integration.

### Repository audit

| Area | Starter behavior and audit finding | Work completed |
| --- | --- | --- |
| `app.py`, Streamlit theme | Four operational sections and a separate Foundry tab. JSON was the main review surface. The inspection form accepted only a lot, even when a task requested other fields. | Made active criteria visible, put exact evidence and field comparisons next to review, added task-driven fields, quantity tables and a visible invalidation message. |
| `mealshield/core.py` | Deterministic matcher and versioned planning already worked. Evidence could accept a formatted UPC suffix or a short date within a longer date. An above-the-fold approval could be submitted after the core recomputed a changed but still feasible draft. | Tightened evidence boundaries, required a meaningful applicability condition for exclusions, added missing-stock tasks and bound the approval action to the displayed fingerprint. |
| `mealshield/foundry_adapter.py` | Real three-executor graph, grounded JSON drafts and one repair. A saved live example flagged `12 oz` versus `12-ounce` as a scope difference. Exact citation alone could miss omissions. | Canonicalized supported display formats, kept evidence literal, and added checks for explicit enumerations, date conditions and some all-lots exceptions. Model output remains advisory. |
| Apply and reassess | A checkbox took a validated model draft into the case without an identified scope reviewer or specific review audit event. | Require an identified reviewer, completeness and the same source snapshot. Record source and draft hashes, refresh assessment and plan state, and make repeated application idempotent. |
| `mealshield/demo.py` and `run_demo.py` | Starter already exercised missing lot, correction, approval invalidation and recipe replacement. | Reused the core candidate checker in the dashboard and included active criteria in the review packet. Preserved the six-step replay. |
| `validate.py`, regex baseline and fixture data | Six short historical source excerpts and 30 synthetic cases. The ZIP omitted both historical live JSON outputs and Azure settings. | Kept fixture rows and the regex baseline intact. Added offline saved-run diagnosis with a source-hash check and field comparison. |
| `prepare_sources.py`, dependency files and tests | Source preparation is opt-in. The project separates offline and optional cloud dependencies. | Reinstalled the pinned dependencies, ran parser and application checks, and added targeted regressions for the changed paths. |

### Evidence and decisions

- The untouched starter scored 18/30 for the regex baseline and 30/30 for the
  curated-reference route. The finished build reproduced both.
- Normalization retains exact lot codes, significant zeroes and source quotes.
  The matcher still uses conservative evidence checks. Supported US date formats
  are canonicalized for the bundled FDA sources.
- Foundry's investigator and recovery roles explain the case snapshot provided
  at run time. Only the reviewed-scope action changes the operational case.
- New test conditions use synthetic inputs. Test doubles execute no Azure requests.
- The two exact historical disagreements still require the original six-notice
  benchmark report. See [VALIDATION_REPORT.md](VALIDATION_REPORT.md).
- The participant set the project scope and ran the earlier local Foundry work.
  ChatGPT assisted with this build. See [AUTHORSHIP.md](AUTHORSHIP.md).

## December 8 follow-up verification

The regression suite passed again (61 tests). The command `python benchmark.py` reproduced 18/30 baseline and 30/30 reference, with zero uncertain cases excluded. The six-step operational replay and the synthetic parser test passed. A temporary injected report verified recursive discovery and disagreement reporting. A changed source hash was rejected. No Azure requests were made. Three accessible MealShield ZIPs and the accessible project trees omitted the historical six-notice Foundry report. The Windows Downloads folder was unavailable in the verification environment.

## Final release review

The final offline suite passed 64 tests. ChatGPT assisted with the changed-scope integration test, missing restriction/manifest handling, role summaries, Windows launcher and final technical report. The participant retains responsibility for live verification and competition submission. See [FINAL_TECHNICAL_REPORT.md](FINAL_TECHNICAL_REPORT.md).
