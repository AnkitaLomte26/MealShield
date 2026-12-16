# MealShield optional Microsoft Foundry integration

## Current verification status

The offline core runs without Azure credentials. The optional adapter has been
checked against the installed Microsoft Agent Framework SDK, including execution
of its real three-executor graph using explicitly fake model responses. That
checks Python integration and safeguards; it is **not a live Foundry test or a
measurement of a model's extraction quality**.

No Azure resources, agents or deployments were created while preparing this
project. The participant's earlier live workflow trace recorded three calls
and 24.482 seconds. The updated build needs an authenticated run on the
participant's existing deployment. See [VALIDATION_REPORT.md](VALIDATION_REPORT.md).

## 1. Install the optional packages

Use the new MealShield virtual environment from the main README, not the earlier
AdGuard environment. In PowerShell, from the MealShield project folder:

```powershell
python -m pip install -r requirements-foundry.txt
```

The pinned direct packages were installed and imported on Python 3.12.16 during
preparation on 3 December 2026. Their package metadata supports Python 3.11,
including your Python 3.11.5. A Windows/Python 3.11 live run still needs verification.

| Component | Pinned version |
| --- | --- |
| agent-framework-foundry | 1.16.2 |
| agent-framework-core | 1.26.0 |
| agent-framework-openai | 1.18.2 |
| azure-ai-projects | 2.11.0 |
| azure-identity | 1.27.1 |
| python-dotenv | 1.2.4 |

## 2. Use the existing project and model deployment

The easiest configuration uses three application-owned role agents over the same
existing Foundry model deployment. It does not create three named portal agents.

Add these fields to the local `.env` file (keep the actual values local):

```dotenv
FOUNDRY_PROJECT_ENDPOINT=https://YOUR-RESOURCE.services.ai.azure.com/api/projects/YOUR-PROJECT
MEALSHIELD_FOUNDRY_MODE=model
MEALSHIELD_MODEL_DEPLOYMENT=YOUR-EXACT-DEPLOYMENT-NAME
```

Use the project endpoint from your working AdGuard setup. A model deployment name
is not necessarily the model's catalogue name. For example, if your existing
deployment is called `gpt-oss-120b-1`, use that exact name. This adapter sends text
and asks for JSON in the prompt; it does not request images or a reasoning summary.
Availability of the Responses endpoint for your chosen model is verified only by
the live request.

The adapter also accepts `AZURE_AI_PROJECT_ENDPOINT` as an endpoint fallback. The
`FOUNDRY_PROJECT_ENDPOINT` value takes precedence when both are set.

The SDK uses `AzureCliCredential`. Your existing `az login` session may already be
enough. If authentication fails, sign in to the intended subscription locally:

```powershell
az login
```

In the app, open **Foundry lab**, choose **Recall extraction only** or
**Three-role assistance workflow**, and click **Run with Microsoft Foundry**.
Start with extraction only to verify your model endpoint on one notice.

For the evaluation split from PowerShell, run:

```powershell
python validate.py --mode foundry --split evaluation
```

That command performs extraction on the three evaluation notices, then applies
the same deterministic matcher used for the baseline. It loads reference scopes
only for scoring; it does not include those references in extraction prompts.

Opening the offline app, importing the adapter or loading `.env` makes no model
request. A live run consumes your existing Azure deployment's allowance.

## Alternative: connect to three existing prompt agents

If the direct model path is unavailable, the adapter also supports the same
`FoundryAgent` pattern used in the working AdGuard prototype. First configure three
existing prompt agents with the MealShield role instructions, using a text model
available in your project. Disable reasoning summaries if the model rejects them.
Use no hosted tools for this bounded prototype.

```dotenv
FOUNDRY_PROJECT_ENDPOINT=https://YOUR-RESOURCE.services.ai.azure.com/api/projects/YOUR-PROJECT
MEALSHIELD_FOUNDRY_MODE=agents
MEALSHIELD_EXTRACTOR_AGENT=mealshield-extractor
MEALSHIELD_EXTRACTOR_VERSION=1
MEALSHIELD_INVESTIGATOR_AGENT=mealshield-investigator
MEALSHIELD_INVESTIGATOR_VERSION=1
MEALSHIELD_RECOVERY_AGENT=mealshield-recovery
MEALSHIELD_RECOVERY_VERSION=1
```

Replace each version with the actual published version string. They are required
in this mode so a later portal edit does not silently change the evaluated agent.
The adapter will not create, publish or edit these agents for you.

The exact proposed role instructions are in `AGENT_INSTRUCTIONS` in
`mealshield/foundry_adapter.py`. Print a role's text for review before copying it
to the matching Foundry prompt agent:

```powershell
python -c "from mealshield.foundry_adapter import AGENT_INSTRUCTIONS; print(AGENT_INSTRUCTIONS['extractor'])"
python -c "from mealshield.foundry_adapter import AGENT_INSTRUCTIONS; print(AGENT_INSTRUCTIONS['investigator'])"
python -c "from mealshield.foundry_adapter import AGENT_INSTRUCTIONS; print(AGENT_INSTRUCTIONS['recovery'])"
```

Stored Foundry prompt-agent instructions and tool configuration are authoritative.
Client-side instructions cannot replace them. Do not point this mode at the old
advertising agents and assume the Python role prompt replaces their domain rules.

## What the graph actually does

`FoundryMealShield.run_case_assistance` builds a genuine Microsoft Agent Framework
`WorkflowBuilder` graph with three executors:

1. **Extract recall conditions.** The first role receives only whitelisted source
   fields. Expected labels and reference scopes are excluded. Its response must
   match the requested JSON schema and quote exact source substrings. Package
   sizes are included when the notice restricts them. Grounding validation uses
   the same core function as the baseline, including explicit unit spellings,
   display-separated UPCs and supported date formats.
2. **Explain missing evidence.** The second role receives the caller's deterministic
   assessment and proposes narrowly scoped questions. Suggested fields must match
   the supplied missing fields for the identified receiving record.
3. **Explain checked alternatives.** The third role receives existing recipe
   candidates and their check results. Its explanation may reference only listed
   recipes. It cannot create inventory or approve anything.

The caller's assessment and candidates are copied, never mutated. They were
computed under the currently approved scope, **not recomputed from the new draft
extraction**. The result includes `assessment_provenance`. If the current scope is
supplied, it reports differences in the structured criteria; if omitted, it says
comparison was unavailable. Both explanatory agents receive this boundary.

The draft extraction is not silently substituted into the operational case. In
the app, review every criterion and the full linked notice, then explicitly use
**Apply reviewed extraction to the replay** to run the deterministic core again.
That action records the reviewer and source/draft hashes, then refreshes
inventory findings, inspection tasks, dependent plans and approval state.
Incomplete drafts and source snapshot changes block application.
The app's replay workflow remains the authoritative demonstration of inventory,
recipe and approval logic. Model explanations are labelled drafts.

Each role gets one request and, only if its JSON or grounding validation fails,
one repair attempt. A single-notice extraction therefore makes at most two adapter
invocations; the full successful three-role graph makes three, or up to six if
each needs a repair. Authentication, transport and timeout errors are not retried
by the adapter. SDK-internal HTTP retry behavior is not observable in this count.

The default per-invocation timeout is 120 seconds. A failed extraction skips the
later roles. A failed investigation skips the recovery explanation. The user
receives the failure instead of a fabricated successful response.

## API contract

```python
from mealshield.foundry_adapter import FoundryMealShield

# Configuration only: no Azure request is made here.
client = FoundryMealShield.from_env()

# In an async function, explicitly request one live extraction:
result = await client.extract_notice(notice)
# result keys: scope, valid, validation_errors, attempts, error, metrics,
# requires_human_scope_review, validation_limit

# Or run the three-role assistance graph:
result = await client.run_case_assistance(
    notice, assessment, candidates, assessment_scope=current_reviewed_scope
)
# result keys: extraction, investigation, recovery, trace, metrics, runner,
# provider, assessment_provenance, operational_state_changed, human_review_required
```

An assessment should include `delivery_id`, `status`, and `missing_fields` for each
record. Candidates should be a list of objects containing `recipe_id` (or `id`)
and their deterministic check results. Those objects may include additional
explanatory fields, but expected test labels should never be supplied.

`valid: true` means the output passed the implemented schema and literal-grounding
checks. It does not establish that the model found every applicable condition,
correctly interpreted a conjunction, or proved food safety. Every returned scope
sets `requires_human_scope_review: true`.

For reproducibility, the returned attempts retain raw model output, validation
errors, elapsed time and sanitized exception type/HTTP status. Secret-bearing SDK
exception messages are not saved. Measurements identify their provider; fake
callables are explicitly labelled `injected_test_callable`.

## Offline SDK verification

```powershell
python -m unittest discover -s tests -p test_foundry_adapter.py -v
```

The tests check literal quotations, invented identifiers, duplicate JSON keys,
label leakage, bounded repair, transport failure, allowed recipe references and
unchanged operational inputs. With the optional SDK installed, one test runs the
actual Agent Framework graph using a fake provider. It does not contact Azure.

If `agent_framework` is not installed, that one integration test is skipped and
the other adapter tests can still run. Never describe fake-provider results as a
successful Azure test or measured model accuracy.

## Official implementation references

Checked on 3 December 2026:

- [Microsoft Foundry model provider](https://learn.microsoft.com/en-us/agent-framework/agents/providers/microsoft-foundry): application-owned `Agent` and `FoundryChatClient` pattern.
- [Microsoft Foundry Agent Service](https://learn.microsoft.com/en-us/agent-framework/integrations/by-component/agent-services/foundry): named/versioned `FoundryAgent`, authoritative stored instructions, text run APIs and timeout configuration.
- [Workflow Builder and Execution](https://learn.microsoft.com/en-us/agent-framework/concepts/workflows/builder-and-execution?pivots=programming-language-python): graph construction and `WorkflowRunResult.get_outputs()`.
- [Workflow Executors](https://learn.microsoft.com/en-us/agent-framework/concepts/workflows/executors): typed executor handlers and terminal outputs.

Keep the submission's assistance disclosure truthful. The contest rulebook's
permitted extent of external AI assistance remains a question for the organizer;
these implementation files do not resolve that rule interpretation.
