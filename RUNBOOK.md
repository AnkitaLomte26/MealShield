# MealShield — validation build

Food-recall investigation and next-meal recovery for school kitchens.

For the final review, start with [FINAL_TECHNICAL_REPORT.md](FINAL_TECHNICAL_REPORT.md).
On Windows, run `.\Verify-Live.cmd` in the extracted project for the live rehearsal.

**Version 0.2 · December 8, 2026.** The default demo runs offline. The
participant previously reported a live Foundry extraction benchmark. See
[VALIDATION_REPORT.md](VALIDATION_REPORT.md) for the available evidence and current
results, and [DEMO_GUIDE.md](DEMO_GUIDE.md) for the rehearsal and submission checks.

## Start on Windows

Extract the project ZIP into a folder you own, open the contained
`MealShield` folder in VS Code, and open its PowerShell terminal. With Python 3.11 or later:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe validate.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Using the virtual environment's Python directly avoids PowerShell activation-policy
issues and ambiguity with the existing Conda base environment. Streamlit will show
the local address in your terminal. No Azure credentials are needed for this step.

## First interaction to try

This is a **January 2022 historical replay**, with three fictional kitchens and
synthetic staff observations. It is not a current alert or a recommendation to use
expired food. The source link opens the original FDA announcement.

1. In **Investigation**, inspect Maple Grove / `NORTH-SPINACH`: the lot is missing,
   an inspection task is open, and the spinach meal plan is blocked.
2. In **Inspection tasks**, enter the synthetic observation `R18000` and save it.
   This lies outside the supplied historical lot list. The finding is limited to
   that notice; it does not mean the food has been certified safe.
3. In **Meal recovery**, inspect Maple Grove's quantities and approve the current
   version after ticking the review acknowledgement.
4. Return to **Inspection tasks**, change the lot to `R17742`, mark it as a
   correction and save. The plan is recalculated and its old approval invalidated.
5. Select **Pea and rice bowl**, create the revised draft, inspect its quantities
   and record a fresh approval. The old acknowledgement does not carry forward.
6. In **Evidence & audit**, download the review packet. Export case JSON if you
   want to retain the complete session record.

The same sequence can be verified without the UI:

```powershell
.\.venv\Scripts\python.exe run_demo.py
```

It writes an actual synthetic-run trace and review packet to `outputs/`.

## What is implemented

| Component | Behavior |
| --- | --- |
| Recall comparison | Exact identifiers, explicit lot/date ranges, package sizes and conservative uncertainty. Product-name similarity only discovers candidates. |
| Evidence checks | Character-exact quotations; values must be supported by the relevant quote. Ranges require interval wording, not merely two endpoints. |
| Missing evidence | Specific tasks identify the field needed for the receiving record. Corrections to existing observations must be explicit. |
| Meal recovery | Eight predefined recipes; recorded inventory quantities, units, declared allergens and kitchen ingredient restrictions. No invented stock. |
| Plan approval | Review records are tied to the plan and its relevant inputs. Material changes invalidate approval. |
| Human scope review | Model-extracted scopes require a separate explicit review before operational approval. Bundled fixtures simulate that review for the demo. |
| Audit and export | Structured event history, case JSON and an evidence-linked review packet. |
| Foundry adapter | Three application-owned role agents and a real Microsoft Agent Framework workflow; live calls are explicitly initiated. |

The three model roles extract source conditions, explain missing evidence, and
explain already-checked recovery alternatives. The deterministic core controls
inventory arithmetic, comparisons and approvals. Agent suggestions never approve
a plan or change physical inventory. The assistance graph's new draft extraction
does not silently replace the scope used for the caller's existing assessments.

## Connect the existing Microsoft Foundry project

Use your existing Microsoft Foundry project and gpt-oss-120b deployment.
The deployment name is the exact name shown in your project.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-foundry.txt
Copy-Item .env.example .env
```

Set `FOUNDRY_PROJECT_ENDPOINT` and `MEALSHIELD_MODEL_DEPLOYMENT` in `.env`, using the
exact deployment name from your project. Do not put access tokens or account
passwords in a file or chat. The adapter uses the existing local `az login` session.
The configuration example is a template; it contains no working credentials.

Open **Foundry lab**, choose **Recall extraction only**, then select
**Run with Microsoft Foundry**. Inspect the actual response, source quotations,
validation errors, call count and elapsed time. A live run uses your Azure
deployment's allowance. The separate **Three-role assistance workflow** option
exercises the Agent Framework graph.

See [FOUNDRY_SETUP.md](FOUNDRY_SETUP.md) for tested SDK versions, the alternative
named-agent configuration, role instructions, model-compatibility caveats and
failure handling. Do not repurpose the advertising agents without changing their
stored instructions: client-side text is not a substitute for their configuration.

## Evaluation: what each result means

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe validate.py
```

- **Reference fixture check:** compares the deterministic matcher with 30 curated
  expected labels over six historical notices. It is not an AI accuracy score.
- **Regex baseline:** extracts from the same source text and uses the same matcher.
  It never loads reference scopes or expected labels. Its outputs are review drafts.
- **Foundry comparison:** runs only with `--mode foundry`. Expected answers stay
  in the scoring process and are excluded from model input. Keep the earlier
  output in a separate directory to preserve the original evidence.

Inspect the earlier two disagreements without calling Azure:

```powershell
.\.venv\Scripts\python.exe validate.py --diagnose-foundry path/to/validation_foundry_all_excerpts.json
```

The bundled source texts are short joined exact phrases, **not full announcements**.
The 15 development and 15 evaluation cases are synthetic, selected and not
independently blinded. A fixture score cannot establish performance on real notices.
The regex baseline has been revised after diagnostic inspection; do not describe
its current scores as a frozen independent test.

### Full-source feasibility gate

Prepare full source snapshots locally and inspect them before comparing extractors:

```powershell
.\.venv\Scripts\python.exe prepare_sources.py --self-test
.\.venv\Scripts\python.exe prepare_sources.py --split development --output outputs/full_notices-development.json
.\.venv\Scripts\python.exe validate.py --mode baseline --split development --notices outputs/full_notices-development.json
.\.venv\Scripts\python.exe validate.py --mode foundry --split development --notices outputs/full_notices-development.json
```

The source downloader fails visibly when extraction is blocked or page structure
is unrecognized. It never silently substitutes the small fixture excerpts. Its
live FDA-page parsing still needs verification; only its synthetic parser test
has been run during preparation. Store full notices locally and omit them from
distributed archives. For the evaluation split, freeze prompts/parser first,
prepare `full_notices-evaluation.json`, then repeat with `--split evaluation`.

Review critical identifier errors, false exclusions, unnecessary holds, uncertainty
handling, failed requests, runtime and call counts. Software runtime is not staff
time saved. If simpler extraction works as well, retain the useful workflow and
simplify the model's role. Do not claim the feasibility gate has passed while the
live comparison is pending.

## Scope and limits

Three simulated kitchens, one meal service, eight predefined recipes. One current
recipe plan per kitchen; quantities are local to each kitchen. There is no shared
warehouse allocation, real stock reservation, multi-user identity verification,
durable database, alert monitoring, messaging or production integration. Session
state is browser-session memory; downloads preserve a record.

Recorded ingredient checks do not cover cross-contact, all labelling requirements,
full USDA nutrition rules or physical food safety. The bundled `reviewed=True`
flags mean simulated fixture review, not review by a qualified food professional.
Independent review of source interpretations and labels remains necessary.

## Submission preparation

Use the [demo and submission checklist](DEMO_GUIDE.md). The participant records,
edits and submits the video. Check the submission portal cutoff and confirm
permitted AI assistance and disclosure under the organizer's rules. See
[AUTHORSHIP.md](AUTHORSHIP.md) for the assistance record.

## Files

- `app.py`: local Streamlit interface.
- `mealshield/core.py`: deterministic matching, plans and approvals.
- `mealshield/foundry_adapter.py`: optional live model roles and framework graph.
- `mealshield/baseline.py`: inspectable regex baseline.
- `mealshield/demo.py`: fictional kitchen scenario and exports.
- `validate.py`: labelled-case evaluation with isolated ground truth.
- `run_demo.py`: repeatable synthetic operational test.
- `prepare_sources.py`: explicit download/canonicalization of full FDA source pages.
- `data/`: bounded source excerpts, curated scopes, synthetic cases and provenance.
- `tests/`: core, adapter and optional UI checks.
- `VALIDATION_REPORT.md`: measured results and benchmark failure analysis.
- `DEVELOPMENT_LOG.md`: repository audit and changes.
- `DEMO_GUIDE.md`: demonstration, architecture and remaining submission checks.

Read the source comments and tests before extending behavior. Replace the small
controlled fixtures with reviewed, more representative cases as the project matures.

Run `python benchmark.py` for the offline benchmark and recursive discovery of historical Foundry results in this release and your Downloads/MealShield folder. Each saved result is identified by its full path.
