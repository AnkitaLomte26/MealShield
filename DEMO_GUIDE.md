# MealShield demo and architecture guide

MealShield helps a school food-service manager investigate a recall, collect
missing delivery evidence and approve a checked replacement for the next meal.
The demo uses three simulated kitchens, eight predefined recipes and a historical
January 2022 FDA recall replay.

## Run it on your Windows machine

For the final live rehearsal, run `.\Verify-Live.cmd` from the inner MealShield directory. It reuses your existing Azure project. For offline-only setup, follow the commands below.

Extract the release into a new folder and open the inner MealShield directory in
PowerShell. Keep your previous project folder so its original Foundry outputs
remain available.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

For the live rehearsal, install `requirements-foundry.txt` in that environment
and use your existing local Azure CLI sign-in and configured gpt-oss-120b
deployment. Follow [FOUNDRY_SETUP.md](FOUNDRY_SETUP.md). Keep your endpoint settings
private and credentials off-screen.

## Rehearsal checklist

- [ ] Open **Investigation**. Point out that Maple Grove's `NORTH-SPINACH` has a
  missing lot. Its result is **Possible match** and the existing plan is blocked.
- [ ] For the live demonstration, go to **Foundry lab**, select **Three-role
  assistance workflow**, and run it on the existing deployment. Expand the trace
  and verify the three role outputs and measured duration. Compare the criteria
  with the linked FDA source. Tick the review box and apply the draft only if
  the criteria are complete and correct. The source reviewer and new plan version
  will appear in the audit. Applying criteria can shift the version numbers below.
- [ ] In **Inspection tasks**, record the staged lot `R18000`. It is outside
  the supplied lot list. Confirm that the task closes, and review and approve
  the current Maple Grove meal plan.
- [ ] Return to **Inspection tasks**, change that observation to `R17742` and
  tick the correction box. It matches the notice. In **Meal recovery**, show the
  blocked draft, the spinach shortage and the prior approval invalidation.
- [ ] Choose **Pea and rice bowl**, create the draft for 120 servings, verify the
  quantities, and record the new approval. In **Evidence & audit**, show the
  observation, invalidation and new approval events.
- [ ] For a quick infeasibility check off camera, raise servings to 10,000.
  All eight recipes should be blocked by a shortage or restriction. Reset
  before recording.

The same offline sequence starts at version 1, reaches review and approval at
version 2, invalidates it at version 3, and approves the replacement at version
4. Use the recorded case history to verify those transitions.

## How to defend the implementation

```mermaid
flowchart TD
    S["Historical notice"] --> E["Foundry extracts criteria"]
    E --> V{"Evidence checks pass"}
    V -->|"Repair once"| E
    V -->|"Validated draft"| H{"Manager reviews full source"}
    H -->|"Apply"| M["Deterministic inventory reassessment"]
    M --> T["Field-specific inspection tasks"]
    T -->|"Staff observation"| M
    M --> P["Recompute dependent meal drafts"]
    P --> A{"Review current version"}
    A -->|"Approve"| R["Versioned approval"]
    P -->|"Inputs changed"| I["Invalidate prior approval"]
```

| Question | Implementation to show |
| --- | --- |
| Where is Microsoft Agent Framework used? | `mealshield/foundry_adapter.py` builds a real `WorkflowBuilder` graph. It sequences extraction, investigation explanation, and explanation of existing checked recovery candidates. The two explanation roles use the case snapshot active when the run starts. |
| What does Foundry contribute? | It turns unstructured notice text into reviewable fields and suggests explanations for existing findings. It returns a JSON draft and exact quotations. Missing conditions, ambiguous text and provider failures require review. |
| What happens after the manager applies a valid draft? | `apply_reviewed_scope` records the reviewer and source/draft hashes. `assess_case` reruns matching for each delivery, refreshes tasks, and recomputes dependent drafts. The live graph itself works on a copy. |
| How does a missing field affect the result? | `match_delivery` keeps a record unresolved when the evidence required to establish a match or exclusion is absent. A confirmed exclusion is scoped to the supplied recall. Similar names can surface candidates. |
| How are recovery plans checked? | `propose_plan` checks the predefined recipe's recorded ingredient quantities, available deliveries at that kitchen, compatible units, declared allergens and configured restrictions. Duplicate ingredient demands are aggregated. Held stock is unavailable. Shortages block the draft. |
| When does an approval expire? | The plan fingerprint covers its recipe, constraints, relevant stock and assessments, and source versions. A changed fingerprint creates a new version, preserves the old approval in history as invalidated, and requires a fresh review. |
| What was measured? | This build reproduced 18/30 regex and 30/30 curated-reference labels on six short historical excerpts with synthetic records. The participant's earlier 28/30 Foundry run is reported separately. The earlier three-call workflow trace records 24.482 seconds of software runtime. See the test report for what was run again. |

This is a single-session historical prototype. Its checks cover the available
records and configured restrictions. Physical food safety, cross-contact,
full nutrition compliance and staff identity require separate verification.

## Remaining submission checks

- [ ] Retrieve the earlier `validation_foundry_all_excerpts.json` to identify
  the original two disagreements. The saved-file diagnostic makes zero model calls.
- [ ] Rehearse the updated **Three-role assistance workflow** after local sign-in
  and retain the actual trace. If permitted within your existing deployment
  allowance, run the following command to record a fresh six-excerpt comparison.

  ```powershell
  .\.venv\Scripts\python.exe validate.py --mode foundry --output-dir outputs/release
  ```

- [ ] Confirm permitted AI-assisted coding, dashboard design and supporting
  documentation with the organizer. Confirm any required disclosure and refer
  to `AUTHORSHIP.md`. Organizer clarification is unresolved.
- [ ] Verify the portal cutoff, required fields, description and supporting
  document on the submission form. The public event page names December 10.
  The starter notes conflicting deadline zones. Aim to finish by 6:00 PM IST
  on December 10 as a personal buffer. Confirm the starter's stated video
  limits of three minutes and 150 MB in the form.
- [ ] Personally record, edit and submit your video. Use your own explanation
  and use only benchmark figures you can substantiate. Keep .env, access
  tokens, private endpoints and unrelated work out of the recording and upload.

[Microsoft event](https://www.microsoft.com/en-us/events/local-events/microsoft-agent-a-thon) · [Organizer event and judging information](https://founderz.com/skilling/agent-a-thon-fz/sign-up/) · [Organizer rules link](https://aka.ms/AgentathonRules)
