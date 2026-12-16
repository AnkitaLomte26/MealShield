# MealShield | Final technical review

**December 8, 2026 · Microsoft Agent-a-Thon Level 3 Architect**

MealShield is an intelligent food-recall investigation and next-meal recovery system for school kitchens. Its single-service demonstration follows 33 synthetic deliveries across three kitchens and checks eight predefined recipes. A manager can trace a blocked meal back to the specific notice, delivery observation and plan version that caused the decision.

## Does the AI extraction actually affect inventory?

Yes. The dashboard takes the extractor's validated scope, shows it alongside the active criteria and the source, and requires the reviewer to acknowledge completeness. Applying it calls `apply_reviewed_scope`. That function validates the draft and current source snapshot, records the named reviewer and hashes, and invokes `assess_case`. Each delivery gets a new comparison. The planner then recomputes stock eligibility, shortages and dependent drafts. A changed plan fingerprint revokes an existing approval.

Two checks establish different parts of this behavior.

| Check | Observed outcome |
| --- | --- |
| Archived live spinach extraction, replayed locally | The original model response from the participant's saved three-role trace passed the current validator. Its 12-ounce package became `12 oz`. Applying the reviewed scope reassessed all 33 deliveries. Its applicability agreed with the active criteria, so zero delivery labels changed. |
| Changed criterion through the full dashboard and real WorkflowBuilder with a scripted provider | A staged source amendment added lot `R18000`. Before review, its delivery retained `NO_MATCH` and its approved plan. After review, the delivery changed to `MATCH`, its spinach allocation disappeared, the plan became blocked, and the old approval entered invalidation history. The synthetic amendment exists only in the test. |

A fresh Azure request against this release still requires the participant's local sign-in. The archived replay and injected test made zero Azure calls.

## Architecture and responsibility

| Component | Input and behavior | Authority and failure handling |
| --- | --- | --- |
| Foundry extractor | Reads whitelisted notice fields and produces structured identity, package, lot and date conditions with exact source quotations. | Schema, evidence and applicability checks run locally. Invalid JSON or unsupported criteria allow one repair. An invalid extraction skips downstream roles. |
| Foundry investigator | Receives the currently assessed deliveries and draft scope differences. Explains uncertainty and proposes field-specific inspection questions. | Suggested fields must belong to the identified delivery's missing evidence. The deterministic task list remains authoritative. Invalid investigation skips recovery. |
| Foundry recovery explainer | Receives the current checked recipe candidates and their issues. Explains feasible alternatives and shortages. | Candidate IDs must exist. Free-text explanations still require human interpretation. Recipe eligibility, quantities and approvals come from the planner. |
| Microsoft Agent Framework | `FoundryMealShield.build_case_workflow` connects three executors in order. The terminal result includes role outputs, attempts, timings and provenance. | Authentication and transport failures surface through the adapter. A live call requires explicit action in Foundry lab. |
| Matching and inspection | Exact identifiers, package units and explicit lot/date conditions drive comparisons. Staff submit observed fields or explicitly correct an earlier observation. | Missing evidence can keep a delivery unresolved. A supported exclusion applies only to the selected notice. Observations trigger reassessment. |
| Planning and approval | Aggregates ingredient demand, checks compatible units, available stock, declared allergens and kitchen restrictions. A manager reviews the displayed version. | Malformed ingredient manifests, missing kitchen restrictions and shortages block approval. Relevant stock, source, recipe or restriction changes invalidate prior approval. |
| Streamlit case | Investigation, inspection tasks, meal recovery, evidence and Foundry review share one session case. Case JSON and a Markdown packet support inspection after the demo. | Actor names are prototype acknowledgements. Session reset clears operational state. |

## Measured evaluation

| Measure | Result | Interpretation |
| --- | --- | --- |
| Release regression suite | 64 passed, 0 skipped | Includes UI, actual framework execution with scripted responses, source grounding, provider failures, stock, restrictions and approval. |
| Regex extraction | 18/30 status labels | Four expected matches missed, two false matches. Zero uncertain records returned as non-matches. |
| Curated reference criteria | 30/30 status labels, 30/30 missing-field sets | Isolates the deterministic matcher on co-developed fixtures. Zero uncertain records returned as non-matches. |
| Earlier Foundry extraction | Participant reported 28/30 in 62.992 seconds across six calls | Historical aggregate only. The two disagreements remain unidentified. |
| Earlier three-role Foundry workflow | 24.482117 seconds, three calls | Inspected historical trace. Runtime is software elapsed time. |
| Six-step operational replay | Passed | Missing lot, staff observation, first approval, correction and invalidation, replacement draft, second approval. |
| Infeasible demand | All eight recipes blocked at 10,000 servings at Maple Grove | The checker could not allocate the requested quantities. |

The tests use six bounded historical US recall excerpts and synthetic receiving records. They cannot quantify generalization to new full notices or real school operations. Exact quotations help verify provenance, while a manager must still check completeness and meaning. Recorded stock declarations cannot establish physical food safety, cross-contact control or nutrition compliance. The model can misdescribe a constraint in prose. In the earlier trace it described cheese as the restriction where the recorded allergen was milk.

## Release package verification

The 37-entry ZIP was extracted into a new directory. Both requirements files installed into a fresh Python 3.12 virtual environment. The dependency check, all 64 tests, both offline benchmarks, the six-step replay and the source-parser self-test passed there. Chromium exercised the dashboard observation, approval and invalidation sequence on desktop and rendered the mobile layout. The explicit packaging manifest includes code, fixtures, pinned direct dependencies, tests, measured outputs, the Windows launcher and review documents. It excludes local environments and private configuration. A scan found no private keys, common access-token patterns or storage account keys. The configuration template contains placeholders. Python, Azure CLI for live use, and an existing deployment are external prerequisites.

## Competition criteria audit

| Organizer criterion | Evidence a judge can inspect | Boundary on the claim |
| --- | --- | --- |
| Innovation | Use the same reviewed scope to connect a recall investigation, inspection task, meal recalculation and version-specific approval. Show the audit trail from source to corrected plan. | The contribution is the integrated workflow. Novelty against all existing products has not been established. |
| Usability | Show the missing field, stock needed versus eligible quantity, plain-language invalidation message and fresh approval control. Role summaries sit above the expandable technical trace. | Application tests and desktop/mobile browser checks demonstrate functionality. No school staff usability study was conducted. |
| Impact potential | A single corrected lot changes an actionable decision across the delivery and next meal. The demo exposes the blocked stock and a feasible alternative for 120 planned servings. | These are simulated servings. Staff time saved, waste reduction and real meals protected have not been measured. |

[Organizer judging criteria and December 10 deadline](https://founderz.com/skilling/agent-a-thon-fz/sign-up/)

## Final demonstration checklist

1. Extract the archive into a fresh folder. In the inner MealShield directory, open PowerShell and run the command below. It installs the pinned direct dependencies in a local environment, checks the existing Azure CLI session, prompts for missing model settings when needed, and launches Streamlit. Use the existing Foundry deployment. The launcher makes no inference request.
   
   ```powershell
   .\Verify-Live.cmd
   ```

2. In **Foundry lab**, select **Three-role assistance workflow** and start it when ready to use the existing deployment allowance. Check all three role results, duration, and exact evidence. Inspect the original notice, apply only a correct and complete extraction, then download the live trace. This is the one remaining authenticated test. A fresh six-notice benchmark is optional if claiming a new model score.
3. In **Inspection tasks**, record the staged `NORTH-SPINACH` lot `R18000`. Review Maple Grove's 120-serving plan and approve the displayed version. Correct the lot to `R17742`. Show the new recall finding, shortage and invalidated approval. Select **Pea and rice bowl**, inspect the quantities and approve the replacement.
4. Show **Evidence & audit**. Export the review packet. Explain which decisions the model proposed and which the manager approved. Keep private configuration and sign-in screens outside the video.
5. Personally verify the portal instructions, applicable video limits, deadline timezone and AI-assistance disclosure. Personally record, edit and submit the entry. The archive includes the authorship and development records.

**Outstanding blockers.** Windows execution and a fresh authenticated graph run require the participant's machine. Eligibility of the documented AI-assisted development and presentation materials requires confirmation against the organizer's terms. The historical 28/30 disagreements limit benchmarking claims and do not prevent demonstrating the application. There is no new live accuracy or latency claim for this build.
