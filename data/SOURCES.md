# MealShield historical reference dataset

Prepared on 3 December 2026 for a bounded prototype validation exercise. This is a small, deliberately selected microbenchmark, not a representative food-recall dataset or a live recall feed.

## Provenance and authorship

The six source records are factual identifier snapshots of company announcements hosted on the US Food and Drug Administration website. Their complete linked pages were inspected when preparing the fixtures. The FDA hosts these company notices as a public service; its hosting does not endorse the products or companies.

`official_notices.json` contains short exact phrases copied from the listed pages, joined with newlines. Each snapshot has 15–23 whitespace-delimited words. **A snapshot is neither a continuous quotation nor the full announcement.** The field `snapshot_is_joined_excerpts` makes that limitation explicit. Paragraph structure, health advice, contact details, photographs and most explanatory context have deliberately not been reproduced. Product photographs and logos are not included.

`reference_scopes.json` contains separately curated structured interpretations for checking extraction. It is ground truth for this limited exercise and must not be passed to an extraction model. Exact source evidence snippets are substrings of the saved snapshot, with no changed punctuation inside a quotation. Dates are normalized to ISO in structured fields; those normalized values are interpretations of the displayed dates, not verbatim source quotations.

`evaluation_cases.json` contains **30 invented receiving records** paired with the six notices. Kitchen identifiers, quantities, alternative brand names, incorrect identifiers and receiving descriptions are synthetic. None is evidence of an actual school purchase, inventory position, food-service deployment, harm or current recalled stock.

ChatGPT assisted with source selection, fixture drafting and initial verification. The participant must independently review the material and comply with the organizer's rules on tool assistance and disclosure. No claim is made that these files are solely human-authored or that the contest organizer has approved their use.

## Sources

| Fixture | FDA publication date | Split | Recorded identification criteria | Official source |
| --- | --- | --- | --- | --- |
| FDA-LIDL-SPINACH-2022 | 2022-01-19 | Development | One frozen spinach product; two enumerated lots; one best-by date; one pack size; no UPC in announcement text | [FDA notice](https://www.fda.gov/safety/recalls-market-withdrawals-safety-alerts/frozen-food-development-recalls-lidl-branded-chopped-spinach-because-possible-health-risk) |
| FDA-HEARTY-RICE-2024 | 2024-02-01 | Development | One printed product identity; UPC; one lot with a significant leading zero; expiry; pack size | [FDA notice](https://www.fda.gov/safety/recalls-market-withdrawals-safety-alerts/hearty-acquisitions-llc-issues-allergy-alert-undeclared-soy-tomato-basil-rice-exp-3222024) |
| FDA-LIDL-VEGETABLES-2024 | 2024-12-20 | Development | One vegetable product and UPC; all lots; one pack size | [FDA notice](https://www.fda.gov/safety/recalls-market-withdrawals-safety-alerts/lidl-recalls-taste-deutschland-buttered-vegetables-due-undeclared-milk-allergens) |
| FDA-ASLI-CINNAMON-2024 | 2024-08-30 | Evaluation | One cinnamon product; UPC; one lot; pack size; no expiry criterion | [FDA notice](https://www.fda.gov/safety/recalls-market-withdrawals-safety-alerts/asli-fine-foods-recalls-asli-cinnamon-powder-7-oz-because-possible-health-risk) |
| FDA-SUNSPROUT-2022 | 2022-12-29 | Evaluation | Expanded four-lot notice for one sprout product; inclusive best-by interval; two included package sizes; no UPC in text | [FDA expanded notice](https://www.fda.gov/safety/recalls-market-withdrawals-safety-alerts/sunsprout-enterprises-voluntarily-expands-recall-four-lots-alfalfa-sprouts-due-potential) |
| FDA-MIGHTY-TAHINI-2023 | 2023-05-03 | Evaluation | One tahini product; UPC; one expiration date; pack size; no independent lot number published | [FDA notice](https://www.fda.gov/safety/recalls-market-withdrawals-safety-alerts/rushdi-foods-issues-voluntary-recall-one-lot-their-mighty-sesame-organic-tahini-109-oz-squeeze-0) |

All sources were retrieved on 2026-12-03. `published_date` is FDA publication date, which can differ from company announcement date. Historical termination banners are not used to infer current safety, and the demo is a replay of supplied criteria rather than a current alert.

## Interpretation boundaries

- Each fixture uses a single product notice to avoid incorrectly combining a UPC from one row with the lot or expiry from another product. The original sources describe their particular pack formats; those formats are included as `package_sizes` and receiving records carry `package_size`.
- Scope criteria for a record are conjunctive: product identity, any required lot, and any required best-by constraint must all agree. Enum values are alternatives within one field. Numeric-looking lot codes remain strings.
- This conservative validation protocol requires a published source UPC to be observed before confirming product identity. Exact brand, name and pack text without that UPC remains a possible match. When the source publishes no UPC, exact observed brand, product and package identity are the fallback. This is a prototype review policy, not a legal rule claimed from the FDA notice.
- The Sun Sprouts source is the expanded December 29 notice. Its four codes are an enumeration, not an inferred numeric range. Its date range includes both endpoints. No other source was modified to create an artificial range.
- The all-lots vegetable notice contains distribution dates elsewhere on the source page. They were not transformed into best-by limits. Distribution geography is not treated as evidence that an otherwise matching package is excluded.
- The Mighty Sesame source identifies its affected production by expiration date; the dataset does not invent a separate lot ID just because the announcement uses the word “lot.”
- `scope_complete` is a human-review annotation of the selected historical identification scope. Exact quotation checks can detect changed or unsupported text; they cannot prove that the interpretation includes every legally or operationally relevant condition. It must not be auto-approved because JSON validation passed.
- A deterministic `NO_MATCH` is limited to the supplied historical notice and observed identifiers. It is never a food-safety clearance, proof of safe handling or a claim that no other recall applies.
- Missing identity, missing required identifiers, ambiguous names and inconsistent records are deliberately represented. Similar names discover candidates only; a model must not rewrite an unclear identifier into a match.

## Split and evaluation procedure

Three notices and their 15 cases are marked `development`; the other three and their 15 cases are marked `evaluation`. Freeze extraction logic and prompts after development, then run the evaluation partition once and log the versions. These supplied labels are visible to the implementer, so this is a **reserved evaluation partition**, not a guarantee of a blinded test or a model-unseen dataset. Any tuning after seeing evaluation failures must be disclosed, and a fresh set is then needed for an unbiased final comparison.

Both baseline extraction and model extraction must receive the same saved source text. The matching engine must be the same for both. Expected statuses, expected missing fields, rationales and reference scopes belong only to the scoring side. Score missing-field accuracy separately from disposition accuracy where a case has an explicit expected task.

The excerpts are intentionally short and remove much of the difficulty of reading full recall announcements. Success here demonstrates basic extraction, identifier handling and workflow feasibility only. It does not establish performance on arbitrary notices, scans, multilingual documents, revised recalls, complex multi-product tables or real kitchens. A useful next evaluation would include full licensed snapshots and independently reviewed labels.

No benchmark results, model calls, staff-time savings, safety outcomes or adoption measurements are asserted by this dataset. Those must be produced by actual runs and labelled accurately.

## Preparing fuller source text locally

The bundled excerpts support control-flow checks. For a more realistic extraction exercise, explicitly run the source preparer from the project directory:

```powershell
python prepare_sources.py --self-test
python prepare_sources.py --split development --output outputs/full_notices-development.json
```

Freeze parser settings and prompts after development, then prepare the evaluation partition:

```powershell
python prepare_sources.py --split evaluation --output outputs/full_notices-evaluation.json
```

`--split all` is also available. The script fetches only the six linked HTTPS FDA pages, rejects redirects outside `fda.gov`/`www.fda.gov`, imposes download size and timeout limits, and writes only under `outputs/`. It records the final URL, retrieval timestamp, original HTML hash, canonical-text hash and parser version. It fails visibly without an excerpt fallback or replacement of an existing cache if any selected source cannot be fetched or recognized.

The HTML parser decodes entities, normalizes layout whitespace and preserves table cell order with separators. This canonical plain text is not byte-identical to the HTML or a guarantee that merged cells, images, links and footnotes were interpreted correctly. Inspect it against the official pages before approving extracted conditions. A changed page or a blocking page may need a parser adjustment; the script never silently accepts the whole HTML body as an announcement.

**Complete source caches are for local evaluation and must be excluded from the distributed ZIP and submission material.** The source-preparer self-test uses invented HTML. No full notices were downloaded by that test, and no full-source baseline/model benchmark is claimed. Keep reference scopes and expected outcomes on the scoring side when passing the new cache as extraction input.
