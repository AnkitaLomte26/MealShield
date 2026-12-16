# MealShield

A school kitchen has a delivery of spinach, a recall notice and 120 lunches to prepare. The lot number is missing. Which meals need to be put on hold, and what could the kitchen serve instead?

MealShield is a **Python and Streamlit prototype** that follows a recall from the receiving record to a replacement meal. It shows which evidence is missing, checks alternative recipes against available stock and declared restrictions, and asks a manager to review the revised plan.

[Sample review packet](examples/MealShield_Review_Packet.md) · [Demo walkthrough](RUNBOOK.md#first-interaction-to-try) · [Test results](examples/unit_tests.txt) · [Foundry setup](FOUNDRY_SETUP.md)

> **Simulation only.** The demo uses historical FDA excerpts and fictional school records. It cannot establish food safety or provide live recall guidance.

## Try it in under a minute

The command-line replay needs only Python 3.12 and the bundled data. It makes no network requests.

```bash
git clone https://github.com/AnkitaLomte26/MealShield.git
cd MealShield
python run_demo.py
```

The replay follows one delivery through six changes. The key moment is step 4, when a corrected lot number invalidates an approval that was valid under the previous record.

| Step | New information or action | Effect on the plan |
| --- | --- | --- |
| 1 | The receiving record has no lot number | Block the spinach meal and request inspection |
| 2 | Staff record lot `R18000` | The lot falls outside this notice. Move the plan to review |
| 3 | A manager approves version 2 | Record the approval against that version |
| 4 | Staff correct the lot to `R17742` | Match the recall, exclude the delivery and revoke the earlier approval |
| 5 | Staff select a pea and rice bowl | Check stock and restrictions for 120 servings |
| 6 | A manager reviews the replacement | Record a new approval and export the audit trail |

Inspect the [recorded case](examples/demo_run.json) or open the new files in `outputs/` after running the replay.

## Run the dashboard

Create and activate a virtual environment from the project directory. On Windows, use `.venv\Scripts\Activate.ps1` in PowerShell for the activation step.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open the local address printed by Streamlit. Select **Inspection tasks** and locate `NORTH-SPINACH` at Maple Grove. Use the two lot numbers in the table to reproduce the correction. The dashboard starts offline without an Azure subscription.

## How the system makes decisions

```mermaid
flowchart TD
    A[Historical recall notice] --> B[Reviewed recall criteria]
    C[Delivery records] --> D{Match status}
    B --> D
    D -->|Missing evidence| E[Inspection task]
    E -->|Correction| C
    D -->|Match| F[Exclude delivery]
    D -->|No match for this notice| G[Check available stock]
    F --> G
    G --> H[Check quantities and restrictions]
    H -->|Feasible recipe| I[Manager review]
    H -->|Insufficient evidence or stock| J[Hold plan]
    I --> K[Versioned approval and audit log]
```

- **Recall matching** compares product identifiers, package sizes, lots and date ranges. An incomplete record can remain unresolved.
- **Meal recovery** evaluates eight predefined recipes across three simulated kitchens with 33 deliveries. Each plan uses the stock at its own kitchen.
- **Human review** ties approvals to the evidence used for the plan. A relevant correction triggers reassessment and can invalidate prior approval.
- **Optional AI assistance** uses three Microsoft Agent Framework roles with Microsoft Foundry. They extract criteria with source quotations, explain inspection tasks and summarise checked recovery options. Python rules control inventory and plan eligibility. The model cannot approve a plan.

To enable the optional workflow, follow [FOUNDRY_SETUP.md](FOUNDRY_SETUP.md). Live requests use your own configured deployment and may incur charges. Keep credentials and local configuration out of Git.

## Reproduce the checks

With the dashboard environment active, install the optional packages to run all framework and UI tests. The test suite uses a scripted provider for model interactions.

```bash
python -m pip install -r requirements-foundry.txt
python -m unittest discover -s tests -v
python prepare_sources.py --self-test
python validate.py
```

| Check | Result for this release | Evidence |
| --- | --- | --- |
| Automated tests | 64 passed, 0 skipped with both dependency sets | [Test log](examples/unit_tests.txt) |
| Regular expression extraction | 18 of 30 status labels agreed | [Baseline results](examples/validation_baseline_all_excerpts.json) |
| Matching with curated recall criteria | 30 of 30 status labels agreed | [Reference results](examples/validation_reference_all_excerpts.json) |

The two offline evaluations use the same 30 synthetic cases and six historical excerpts. The curated run checks the matching rules with prepared inputs. It does **not** measure AI extraction accuracy. See [validation notes](VALIDATION_REPORT.md) for earlier experiments and limitations.

## Project guide

| Path | Purpose |
| --- | --- |
| [app.py](app.py) | Streamlit interface and review actions |
| [mealshield/core.py](mealshield/core.py) | Recall comparisons, inventory allocation, approval and invalidation |
| [mealshield/foundry_adapter.py](mealshield/foundry_adapter.py) | Three-role workflow, source checks and response validation |
| [data](data/) | Historical excerpts, reference criteria, synthetic test cases and [sources](data/SOURCES.md) |
| [tests](tests/) | Core rules, dashboard interactions, adapter and end-to-end regression checks |
| [RUNBOOK.md](RUNBOOK.md) | Windows instructions and detailed operational walkthrough |

This repository packages the 8 December 2026 validation build. The original [engineering report](FINAL_TECHNICAL_REPORT.md), [development log](DEVELOPMENT_LOG.md) and [AI assistance record](AUTHORSHIP.md) document its origin. The application stores state in a local session. It has no institutional deployment, authenticated manager accounts or persistent production database.
