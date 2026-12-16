"""Boundary and operational tests; all products/records below are synthetic."""

from copy import deepcopy
import unittest

from mealshield.core import (
    apply_reviewed_scope, approve_plan, assess_case, candidate_plans, create_case, inspect_delivery,
    match_delivery, propose_plan, validate_scope,
)


def fixture():
    notice = {"id": "TEST", "title": "Synthetic checker test", "url": "https://example.invalid/test",
              "published_date": "2026-03-01", "text": (
                  "Acme recalls Spinach in 12-ounce bags. UPC 012345678905. "
                  "Lots A001 and A003. Best by March 10, 2026. This is an injected test notice.")}
    scope = {"notice_id": "TEST", "product_name": "Spinach", "brand": "Acme", "upcs": ["012345678905"],
             "lots": ["A001", "A003"], "lot_range": None, "best_by_dates": ["2026-03-10"],
             "date_range": None, "all_lots": False, "scope_complete": True, "reviewed": True,
             "package_sizes": ["12 oz"], "notes": ["Synthetic test only."],
             "evidence": [{"field": "brand", "quote": "Acme"},
                          {"field": "product_name", "quote": "Spinach"},
                          {"field": "upcs", "quote": "UPC 012345678905."},
                          {"field": "lots", "quote": "Lots A001 and A003."},
                          {"field": "best_by_dates", "quote": "Best by March 10, 2026."},
                          {"field": "package_sizes", "quote": "12-ounce"}]}
    delivery = {"id": "greens-A", "kitchen_id": "A", "ingredient_id": "greens", "product_name": "Spinach",
                "brand": "Acme", "upc": "012345678905", "lot": "A001", "best_by": "2026-03-10",
                "package_size": "12 oz", "quantity": 5, "unit": "kg", "allergens": [],
                "metadata_complete": True, "version": 1}
    return notice, scope, delivery


def scenario():
    notice, scope, delivery = fixture()
    delivery["lot"] = None
    def ingredient(name, quantity):
        return {"ingredient_id": name, "quantity_per_serving": quantity, "unit": "kg",
                "allergens": [], "metadata_complete": True}
    def recipe(rid, name, ingredients):
        return {"id": rid, "name": name, "ingredients": ingredients, "allergens": [],
                "metadata_complete": True, "version": 1}
    rice = {**deepcopy(delivery), "id": "rice-A", "ingredient_id": "rice", "brand": "Field",
            "product_name": "Rice", "upc": "999999999999", "lot": "R01", "quantity": 3}
    lentils = {**deepcopy(rice), "id": "lentils-A", "ingredient_id": "lentils", "product_name": "Lentils", "quantity": 2}
    other = {**deepcopy(rice), "id": "rice-B", "kitchen_id": "B", "quantity": 3}
    data = {"scenario_id": "injected-test", "kitchens": [
        {"id": "A", "name": "Kitchen A", "restricted_allergens": ["peanut"], "restricted_ingredients": [], "constraint_version": 1},
        {"id": "B", "name": "Kitchen B", "restricted_allergens": [], "restricted_ingredients": [], "constraint_version": 1}],
        "deliveries": [delivery, rice, lentils, other],
        "recipes": [recipe("greens-rice", "Greens and rice", [ingredient("greens", 0.1), ingredient("rice", 0.1)]),
                    recipe("lentils-rice", "Lentils and rice", [ingredient("lentils", 0.1), ingredient("rice", 0.1)]),
                    recipe("rice", "Rice", [ingredient("rice", 0.1)])],
        "menus": [{"kitchen_id": "A", "recipe_id": "greens-rice", "servings": 20},
                  {"kitchen_id": "B", "recipe_id": "rice", "servings": 10}]}
    case = create_case(data)
    assess_case(case, [scope], [notice])
    return case, notice, scope


class RecallComparisonTests(unittest.TestCase):
    def setUp(self):
        self.notice, self.scope, self.delivery = fixture()

    def test_supported_exact_match(self):
        self.assertEqual(validate_scope(self.scope, self.notice), [])
        self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "MATCH")

    def test_upc_lookalike_is_not_fuzzy_match(self):
        self.delivery["upc"] = "012345678906"
        self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "NO_MATCH")
        self.delivery["upc"] = "12345678905"  # Do not strip/repair missing leading zero.
        self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "UNABLE")

    def test_missing_lot_does_not_establish_non_match(self):
        self.delivery["lot"] = None
        result = match_delivery(self.scope, self.delivery)
        self.assertEqual(result["status"], "POSSIBLE")
        self.assertEqual(result["missing_fields"], ["lot"])

    def test_conflicting_brand_with_matching_upc_is_unable(self):
        self.delivery["brand"] = "A different brand"
        self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "UNABLE")

    def test_incomplete_scope_cannot_exclude_different_lot_or_upc(self):
        self.scope["scope_complete"] = False
        self.delivery["lot"] = "A999"
        self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "POSSIBLE")
        self.delivery["upc"] = "999999999999"
        self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "UNABLE")

    def test_quote_punctuation_change_rejected(self):
        self.scope["evidence"][3]["quote"] = "Lots A001 and A003!"
        self.assertTrue(any("character-exact" in e for e in validate_scope(self.scope, self.notice)))

    def test_invented_identifier_rejected_despite_valid_quote(self):
        self.scope["lots"].append("A002")
        self.assertTrue(any("A002" in e for e in validate_scope(self.scope, self.notice)))

    def test_enumerated_lots_cannot_be_interpolated_into_range(self):
        self.scope["lots"] = []
        self.scope["lot_range"] = {"start": "A001", "end": "A003"}
        self.scope["evidence"] = [e for e in self.scope["evidence"] if e["field"] != "lots"]
        self.scope["evidence"].append({"field": "lot_range", "quote": "Lots A001 and A003."})
        self.assertTrue(any("explicitly stated interval" in e for e in validate_scope(self.scope, self.notice)))
        self.notice["text"] += " Lots A001 through A003."
        self.scope["evidence"][-1]["quote"] = "Lots A001 through A003."
        self.assertEqual(validate_scope(self.scope, self.notice), [])

    def test_enumerated_dates_do_not_prove_an_interval(self):
        self.notice["text"] += " Dates March 10, 2026 and March 12, 2026."
        self.scope["best_by_dates"] = []
        self.scope["date_range"] = {"start": "2026-03-10", "end": "2026-03-12"}
        self.scope["evidence"] = [e for e in self.scope["evidence"] if e["field"] != "best_by_dates"]
        self.scope["evidence"].append({"field": "date_range", "quote": "Dates March 10, 2026 and March 12, 2026."})
        self.assertTrue(any("explicitly stated interval" in e for e in validate_scope(self.scope, self.notice)))
        self.notice["text"] += " Dates between March 10, 2026 and March 12, 2026."
        self.scope["evidence"][-1]["quote"] = "Dates between March 10, 2026 and March 12, 2026."
        self.assertEqual(validate_scope(self.scope, self.notice), [])

    def test_malformed_evidence_returns_errors_without_crash(self):
        self.scope["evidence"].append({"field": ["lots"], "quote": "Lots A001 and A003."})
        self.assertTrue(any("Unknown evidence field" in e for e in validate_scope(self.scope, self.notice)))
        self.assertEqual(match_delivery(None, self.delivery)["status"], "UNABLE")

    def test_evidence_rejects_shorter_date_and_printed_upc_suffix(self):
        self.notice["text"] += " Best by 03/10/2026. UPC 4 012345678905."
        self.scope["best_by_dates"] = ["2020-03-10"]
        self.scope["evidence"] = [
            {**e, "quote": "Best by 03/10/2026."} if e["field"] == "best_by_dates"
            else {**e, "quote": "UPC 4 012345678905."} if e["field"] == "upcs" else e
            for e in self.scope["evidence"]
        ]
        errors = validate_scope(self.scope, self.notice)
        self.assertTrue(any("2020-03-10" in error for error in errors))
        self.assertTrue(any("012345678905" in error for error in errors))

    def test_completeness_flag_alone_cannot_exclude(self):
        self.scope.update(lots=[], best_by_dates=[], all_lots=False)
        self.delivery["upc"] = "999999999999"
        self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "UNABLE")

    def test_explicit_conflicting_identity_is_never_excluded(self):
        self.delivery["upc"] = "999999999999"
        self.delivery["conflicts"] = ["Photographed UPC conflicts with receipt UPC."]
        self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "UNABLE")

    def test_no_upc_requires_exact_brand_product_and_package(self):
        self.scope["upcs"] = []
        self.delivery["upc"] = None
        self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "MATCH")
        self.delivery["package_size"] = None
        self.assertEqual(match_delivery(self.scope, self.delivery)["missing_fields"], ["package_size"])
        self.delivery["package_size"] = "12 oz"
        self.delivery["product_name"] = "Baby spinach leaf"
        self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "POSSIBLE")

    def test_package_disagreement_is_conflict_when_upc_matches(self):
        self.delivery["package_size"] = "16 oz"
        self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "UNABLE")

    def test_range_is_inclusive_and_prefix_specific(self):
        self.scope["lots"] = []
        self.scope["lot_range"] = {"start": "A001", "end": "A003"}
        for lot in ("A001", "A002", "A003"):
            self.delivery["lot"] = lot
            self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "MATCH")
        for lot in ("A004", "A000", "B002", "A02"):
            self.delivery["lot"] = lot
            self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "NO_MATCH")

    def test_date_range_is_inclusive(self):
        self.scope["best_by_dates"] = []
        self.scope["date_range"] = {"start": "2026-03-10", "end": "2026-03-12"}
        for day in ("2026-03-10", "2026-03-11", "2026-03-12"):
            self.delivery["best_by"] = day
            self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "MATCH")
        self.delivery["best_by"] = "2026-03-13"
        self.assertEqual(match_delivery(self.scope, self.delivery)["status"], "NO_MATCH")


class InvestigationWorkflowTests(unittest.TestCase):
    def test_missing_evidence_task_then_inspection_then_plan(self):
        case, _, _ = scenario()
        task = next(t for t in case["tasks"] if t.get("delivery_id") == "greens-A")
        self.assertEqual(task["fields"], ["lot"])
        self.assertIn("batch / lot", task["instruction"])
        self.assertEqual(case["plans"]["A"]["status"], "BLOCKED")
        inspect_delivery(case, "greens-A", {"lot": "A999"}, "Staff member")
        self.assertEqual(case["assessments"]["greens-A"]["status"], "NO_MATCH")
        self.assertEqual(case["plans"]["A"]["status"], "READY_FOR_REVIEW")
        self.assertEqual(next(t for t in case["tasks"] if t.get("delivery_id") == "greens-A")["status"], "RESOLVED")

    def test_observation_overwrite_needs_explicit_correction(self):
        case, _, _ = scenario()
        inspect_delivery(case, "greens-A", {"lot": "A999"}, "Staff")
        with self.assertRaises(ValueError):
            inspect_delivery(case, "greens-A", {"lot": "A001"}, "Staff")
        self.assertEqual(case["deliveries"][0]["lot"], "A999")

    def test_approval_invalidated_by_relevant_inspection(self):
        case, _, _ = scenario()
        inspect_delivery(case, "greens-A", {"lot": "A999"}, "Staff")
        approval = approve_plan(case, "A", "Manager")
        self.assertEqual(approval["status"], "APPROVED")
        inspect_delivery(case, "greens-A", {"lot": "A001"}, "Staff", correction=True)
        self.assertIsNone(case["plans"]["A"]["approval"])
        self.assertEqual(case["plans"]["A"]["status"], "BLOCKED")
        self.assertEqual(case["plans"]["A"]["approval_history"][-1]["status"], "INVALIDATED")
        self.assertTrue(any(e["event"] == "approval_invalidated" for e in case["audit"]))

    def test_irrelevant_kitchen_stock_preserves_approval(self):
        case, _, _ = scenario()
        propose_plan(case, "A", "lentils-rice", 20)
        approval = deepcopy(approve_plan(case, "A", "Manager"))
        inspect_delivery(case, "rice-B", {"quantity": 1}, "Staff", correction=True)
        self.assertEqual(case["plans"]["A"]["approval"], approval)

    def test_recall_expansion_invalidates_approval(self):
        case, notice, scope = scenario()
        inspect_delivery(case, "greens-A", {"lot": "A999"}, "Staff")
        approve_plan(case, "A", "Manager")
        expanded_notice, expanded_scope = deepcopy(notice), deepcopy(scope)
        expanded_notice["text"] += " Additional affected lot A999."
        expanded_scope["lots"].append("A999")
        expanded_scope["evidence"].append({"field": "lots", "quote": "Additional affected lot A999."})
        assess_case(case, [expanded_scope], [expanded_notice])
        self.assertEqual(case["plans"]["A"]["status"], "BLOCKED")
        self.assertIsNone(case["plans"]["A"]["approval"])

    def test_reviewed_extraction_reassesses_and_requires_same_source(self):
        case, notice, scope = scenario()
        inspect_delivery(case, "greens-A", {"lot": "A999"}, "Staff")
        first = approve_plan(case, "A", "Manager")
        draft = {key: value for key, value in scope.items() if key != "reviewed"}
        draft["scope_complete"] = False
        with self.assertRaisesRegex(ValueError, "incomplete"):
            apply_reviewed_scope(case, draft, notice, "Manager")
        draft["scope_complete"] = True
        with self.assertRaisesRegex(ValueError, "source snapshot changed"):
            apply_reviewed_scope(case, draft, {**notice, "text": notice["text"] + " Extra."}, "Manager")
        self.assertEqual(case["plans"]["A"]["approval"], first)
        apply_reviewed_scope(case, draft, notice, "Manager")
        self.assertEqual(case["scopes"][0]["review"]["actor"], "Manager")
        self.assertIsNone(case["plans"]["A"]["approval"])
        self.assertEqual(case["assessments"]["greens-A"]["status"], "NO_MATCH")
        before = deepcopy(case)
        apply_reviewed_scope(case, draft, notice, "Manager")
        self.assertEqual(case, before)

    def test_changed_but_feasible_draft_rejects_stale_approval(self):
        case, _, _ = scenario()
        plan = propose_plan(case, "A", "rice", 10)
        case["deliveries"][1]["quantity"] = 2
        with self.assertRaisesRegex(ValueError, "draft changed"):
            approve_plan(case, "A", "Manager", expected_fingerprint=plan["input_fingerprint"])
        self.assertEqual(case["plans"]["A"]["status"], "READY_FOR_REVIEW")
        self.assertIsNone(case["plans"]["A"]["approval"])

    def test_unreviewed_ai_scope_cannot_approve(self):
        case, notice, scope = scenario()
        scope["reviewed"] = False
        assess_case(case, [scope], [notice])
        propose_plan(case, "A", "lentils-rice", 20)
        with self.assertRaises(ValueError):
            approve_plan(case, "A", "Manager")

    def test_approval_rechecks_cached_assessment(self):
        case, _, _ = scenario()
        inspect_delivery(case, "greens-A", {"lot": "A999"}, "Staff")
        # Deliberate stale-cache injection, simulating an externally edited case.
        case["deliveries"][0]["lot"] = "A001"
        with self.assertRaises(ValueError):
            approve_plan(case, "A", "Manager")

    def test_impossible_quantity_returns_shortage(self):
        case, _, _ = scenario()
        plan = propose_plan(case, "A", "lentils-rice", 100)
        self.assertEqual(plan["status"], "BLOCKED")
        self.assertGreater(next(x for x in plan["requirements"] if x["ingredient_id"] == "lentils")["shortage"], 0)

    def test_duplicate_ingredient_lines_cannot_double_spend_stock(self):
        case, _, _ = scenario()
        case["recipes"][2]["ingredients"] *= 2
        plan = propose_plan(case, "A", "rice", 20)
        self.assertEqual(plan["requirements"][0]["required"], 4)
        self.assertEqual(plan["requirements"][0]["shortage"], 1)
        self.assertEqual(sum(a["quantity"] for a in plan["allocations"]), 3)

    def test_missing_manifest_and_declared_allergen_block(self):
        case, _, _ = scenario()
        case["recipes"][1]["metadata_complete"] = False
        self.assertEqual(propose_plan(case, "A", "lentils-rice", 10)["status"], "BLOCKED")
        case["recipes"][1]["metadata_complete"] = True
        case["recipes"][1]["ingredients"][0]["allergens"] = ["peanut"]
        self.assertEqual(propose_plan(case, "A", "lentils-rice", 10)["status"], "BLOCKED")

    def test_constraints_change_invalidates_current_approval(self):
        case, _, _ = scenario()
        propose_plan(case, "A", "lentils-rice", 20)
        approve_plan(case, "A", "Manager")
        case["kitchens"][0]["restricted_ingredients"] = ["lentils"]
        assess_case(case, case["scopes"], case["notices"])
        self.assertIsNone(case["plans"]["A"]["approval"])
        self.assertEqual(case["plans"]["A"]["status"], "BLOCKED")

    def test_candidate_checks_are_pure(self):
        case, _, _ = scenario()
        before = deepcopy(case)
        candidates = candidate_plans(case, "A", 20)
        self.assertEqual(len(candidates), 3)
        self.assertEqual(case, before)

    def test_stock_held_for_unknown_identity(self):
        case, _, _ = scenario()
        case["deliveries"][2]["upc"] = None
        case["deliveries"][2]["brand"] = None
        assess_case(case, case["scopes"], case["notices"])
        plan = propose_plan(case, "A", "lentils-rice", 10)
        self.assertEqual(plan["status"], "BLOCKED")
        self.assertEqual(next(x for x in plan["requirements"] if x["ingredient_id"] == "lentils")["available"], 0)

    def test_missing_stock_metadata_opens_task_and_inspection_rechecks_plan(self):
        case, _, _ = scenario()
        rice = case["deliveries"][1]
        rice.update(quantity=None, unit=None, allergens=None, metadata_complete=False)
        assess_case(case, case["scopes"], case["notices"])
        plan = propose_plan(case, "A", "rice", 10)
        self.assertEqual(plan["status"], "BLOCKED")
        task = next(t for t in case["tasks"] if t["delivery_id"] == "rice-A")
        self.assertEqual(set(task["fields"]), {"quantity", "unit", "allergens", "metadata_complete"})
        inspect_delivery(case, "rice-A", {"quantity": "1250", "unit": "G", "allergens": [],
                                        "metadata_complete": True}, "Staff", correction=True)
        plan = case["plans"]["A"]
        self.assertEqual(plan["status"], "READY_FOR_REVIEW")
        self.assertEqual(plan["requirements"][0]["available"], 1.25)
        self.assertEqual(next(t for t in case["tasks"] if t["delivery_id"] == "rice-A")["status"], "RESOLVED")

    def test_restricted_stock_and_shortages_can_leave_no_feasible_recipe(self):
        case, _, _ = scenario()
        inspect_delivery(case, "rice-A", {"allergens": [" PEANUT "]}, "Staff", correction=True)
        self.assertTrue(all(plan["status"] == "BLOCKED" for plan in candidate_plans(case, "A", 10)))


if __name__ == "__main__":
    unittest.main()
