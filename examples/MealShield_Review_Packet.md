# MealShield investigation and recovery packet

**Historical replay. All kitchen records and staff entries are synthetic.**

Source: Lidl chopped spinach historical recall (2022)
URL: https://www.fda.gov/safety/recalls-market-withdrawals-safety-alerts/frozen-food-development-recalls-lidl-branded-chopped-spinach-because-possible-health-risk
Source publication: 2022-01-19

A no-match finding concerns only the supplied recall criteria. It is not food-safety clearance.

## Active recall criteria

```json
[
  {
    "notice_id": "FDA-LIDL-SPINACH-2022",
    "product_name": "Frozen Chopped Spinach",
    "brand": "Lidl",
    "upcs": [],
    "lots": [
      "R17742",
      "R17963"
    ],
    "lot_range": null,
    "best_by_dates": [
      "2023-09-10"
    ],
    "date_range": null,
    "all_lots": false,
    "scope_complete": true,
    "package_sizes": [
      "12 oz"
    ],
    "evidence": [
      {
        "field": "product_name",
        "quote": "Frozen Chopped Spinach"
      },
      {
        "field": "brand",
        "quote": "Lidl"
      },
      {
        "field": "lots",
        "quote": "lot # R17742 or R17963"
      },
      {
        "field": "best_by_dates",
        "quote": "best by date of 09/10/23."
      },
      {
        "field": "package_sizes",
        "quote": "12-ounce"
      },
      {
        "field": "scope_complete",
        "quote": "specific lots"
      }
    ],
    "notes": [
      "Single product notice: Lidl frozen chopped spinach in 12-ounce bags. The two lot codes and common best-by date are conjunctive criteria. No UPC is published in the announcement text; none has been invented.",
      "Manually curated historical reference. Full linked announcement was inspected; source text here consists of selected exact phrases only. Scope completeness is a reference-curation annotation, not a model assertion or food-safety clearance.",
      "The fixture receiving records assume the stated package formats and product identity have been inspected. Jurisdiction and distribution locations are context, not exclusion rules."
    ],
    "reviewed": true
  }
]
```

## Receiving-record assessments

### NORTH-SPINACH
Status: Matches the supplied recall criteria
Observed lot: R17742
Record version: 3
- Observed product identity and every supplied lot/date condition match.

### EAST-SPINACH
Status: Matches the supplied recall criteria
Observed lot: R17742
Record version: 1
- Observed product identity and every supplied lot/date condition match.

### WEST-SPINACH
Status: No match to the supplied recall criteria
Observed lot: R18000
Record version: 1
- The observed lot is outside the complete enumerated lot list.

## Current meal plans

### Maple Grove
Recipe: PEA_RICE; servings: 120
Plan version: 4; status: READY_FOR_REVIEW
Approval: {"status": "APPROVED", "actor": "Synthetic manager review", "at": "2026-12-08T18:06:07+00:00", "plan_version": 4, "input_fingerprint": "2bba3f70f18ee942d37a7781830f75108b15ba60f1ca4467850fda772432ba81", "source_versions": {"FDA-LIDL-SPINACH-2022": "7024f4a5fbac7773"}, "recipe_version": 1, "constraint_version": 1, "inventory_versions": {"NORTH-PEAS": 1, "NORTH-RICE": 1, "NORTH-OIL": 1}}

### Riverside
Recipe: SPINACH_LENTILS; servings: 100
Plan version: 1; status: BLOCKED
Approval: null
- Shortage: spinach needs 3.00 kg; only 0 kg passes the recorded checks.

### Hillview
Recipe: SPINACH_RICE; servings: 80
Plan version: 1; status: READY_FOR_REVIEW
Approval: null

## Exact source excerpt

specific lots
Lidl branded 12-ounce packages of Frozen Chopped Spinach
lot # R17742 or R17963
best by date of 09/10/23.

## Limits

Prototype checks cover recorded quantities, declared ingredients and configured restrictions. They do not certify nutritional compliance, cross-contact control, product safety, or staff identity.

## Audit events

```json
[
  {
    "sequence": 1,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "case_created",
    "actor": "system",
    "scenario_id": "historical-school-replay-001"
  },
  {
    "sequence": 2,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "assessments_updated",
    "actor": "system",
    "revision": 2
  },
  {
    "sequence": 3,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "plan_proposed",
    "actor": "system",
    "kitchen_id": "NORTH",
    "recipe_id": "SPINACH_RICE",
    "version": 1,
    "status": "BLOCKED"
  },
  {
    "sequence": 4,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "plan_proposed",
    "actor": "system",
    "kitchen_id": "EAST",
    "recipe_id": "SPINACH_LENTILS",
    "version": 1,
    "status": "BLOCKED"
  },
  {
    "sequence": 5,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "plan_proposed",
    "actor": "system",
    "kitchen_id": "WEST",
    "recipe_id": "SPINACH_RICE",
    "version": 1,
    "status": "READY_FOR_REVIEW"
  },
  {
    "sequence": 6,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "inspection_recorded",
    "actor": "Synthetic staff observation",
    "delivery_id": "NORTH-SPINACH",
    "correction": false,
    "changes": {
      "lot": {
        "before": null,
        "after": "R18000"
      }
    }
  },
  {
    "sequence": 7,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "assessments_updated",
    "actor": "system",
    "revision": 3
  },
  {
    "sequence": 8,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "plan_proposed",
    "actor": "system",
    "kitchen_id": "NORTH",
    "recipe_id": "SPINACH_RICE",
    "version": 2,
    "status": "READY_FOR_REVIEW"
  },
  {
    "sequence": 9,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "plan_approved",
    "actor": "Synthetic manager review",
    "kitchen_id": "NORTH",
    "plan_version": 2
  },
  {
    "sequence": 10,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "inspection_recorded",
    "actor": "Synthetic staff correction",
    "delivery_id": "NORTH-SPINACH",
    "correction": true,
    "changes": {
      "lot": {
        "before": "R18000",
        "after": "R17742"
      }
    }
  },
  {
    "sequence": 11,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "assessments_updated",
    "actor": "system",
    "revision": 4
  },
  {
    "sequence": 12,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "approval_invalidated",
    "actor": "system",
    "kitchen_id": "NORTH",
    "previous_version": 2,
    "new_version": 3
  },
  {
    "sequence": 13,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "plan_proposed",
    "actor": "system",
    "kitchen_id": "NORTH",
    "recipe_id": "SPINACH_RICE",
    "version": 3,
    "status": "BLOCKED"
  },
  {
    "sequence": 14,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "plan_proposed",
    "actor": "Synthetic manager choice",
    "kitchen_id": "NORTH",
    "recipe_id": "PEA_RICE",
    "version": 4,
    "status": "READY_FOR_REVIEW"
  },
  {
    "sequence": 15,
    "at": "2026-12-08T18:06:07+00:00",
    "event": "plan_approved",
    "actor": "Synthetic manager review",
    "kitchen_id": "NORTH",
    "plan_version": 4
  }
]
```