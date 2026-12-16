"""Offline adapter tests. Fake model outputs are test inputs, not benchmark results."""

import asyncio
import copy
import importlib.util
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from mealshield.foundry_adapter import (
    FoundryConfigurationError, FoundryMealShield, parse_json_object,
    source_only, validate_extraction,
)


NOTICE = {
    "id": "SYNTHETIC_UNIT_TEST",
    "title": "Synthetic notice for software tests",
    "url": "https://example.invalid/synthetic-unit-test",
    "published_date": "2026-01-01",
    "text": "Example Brand Peas, UPC 001234567890. Only lot A001 is recalled. 12-ounce bag."
}
SCOPE = {
    "notice_id": "SYNTHETIC_UNIT_TEST", "product_name": "Peas", "brand": "Example Brand",
    "upcs": ["001234567890"], "package_sizes": ["12 oz"], "lots": ["A001"], "lot_range": None,
    "best_by_dates": [], "date_range": None, "all_lots": False, "scope_complete": True,
    "evidence": [
        {"field": "product_name", "quote": "Example Brand Peas"},
        {"field": "brand", "quote": "Example Brand Peas"},
        {"field": "upcs", "quote": "UPC 001234567890"},
        {"field": "lots", "quote": "Only lot A001 is recalled."},
        {"field": "package_sizes", "quote": "12-ounce"},
        {"field": "scope_complete", "quote": NOTICE["text"]},
    ],
    "notes": ["Synthetic fixture, no real recall or food product."],
}


class FakeCalls:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.prompts = []

    async def __call__(self, role, prompt):
        self.prompts.append((role, prompt))
        output = self.outputs.pop(0)
        if isinstance(output, Exception):
            raise output
        return output if isinstance(output, str) else json.dumps(output)


class ExtractionValidationTests(unittest.TestCase):
    def test_valid_synthetic_scope(self):
        self.assertEqual([], validate_extraction(SCOPE, NOTICE))

    def test_quotes_are_character_exact(self):
        changed = copy.deepcopy(SCOPE)
        changed["evidence"][0]["quote"] = "Example  Brand Peas"
        self.assertTrue(any("character-exact source quotation" in x
                            for x in validate_extraction(changed, NOTICE)))

    def test_supported_quote_does_not_support_an_invented_lot(self):
        changed = copy.deepcopy(SCOPE)
        changed["lots"] = ["A002"]
        self.assertTrue(any("A002" in x for x in validate_extraction(changed, NOTICE)))

    def test_model_cannot_add_approval_field(self):
        changed = {**SCOPE, "approved": True}
        self.assertTrue(validate_extraction(changed, NOTICE))

    def test_all_lots_with_exceptions_requires_review(self):
        notice = {**NOTICE, "text": "Example Brand Peas, UPC 001234567890. 12-ounce bag. All lots except A001."}
        scope = copy.deepcopy(SCOPE)
        scope.update(lots=[], all_lots=True)
        scope["evidence"] = [e for e in scope["evidence"] if e["field"] not in {"lots", "scope_complete"}]
        scope["evidence"].append({"field": "all_lots", "quote": "All lots"})
        self.assertTrue(any("exceptions" in error for error in validate_extraction(scope, notice)))

    def test_package_size_is_required_and_must_be_grounded(self):
        changed = copy.deepcopy(SCOPE)
        changed["package_sizes"] = ["16 oz"]
        self.assertTrue(any("Package size" in x for x in validate_extraction(changed, NOTICE)))
        del changed["package_sizes"]
        self.assertTrue(any("package_sizes" in x for x in validate_extraction(changed, NOTICE)))

    def test_curated_fixtures_use_the_same_grounding_rules(self):
        # These are manually curated inputs, not synthetic model successes.
        data = Path(__file__).resolve().parents[1] / "data"
        notices = {x["id"]: x for x in json.loads((data / "official_notices.json").read_text())}
        scopes = json.loads((data / "reference_scopes.json").read_text())
        self.assertEqual(len(scopes), 6)
        for scope in scopes:
            with self.subTest(notice_id=scope["notice_id"]):
                self.assertEqual(validate_extraction(scope, notices[scope["notice_id"]]), [])

    def test_duplicate_fields_and_nonfinite_json_rejected(self):
        for text in ['{"lots":[],"lots":["A002"]}', '{"value":NaN}', '[1,2]']:
            with self.assertRaises(ValueError):
                parse_json_object(text)

    def test_ground_truth_never_added_to_source_payload(self):
        notice = {**NOTICE, "expected_status": "LEAKED_LABEL", "reference_scope": SCOPE,
                  "split": "evaluation", "rationale": "SECRET_LABEL"}
        self.assertEqual(set(source_only(notice)), {"id", "title", "url", "published_date", "text"})

    def test_from_env_needs_no_sdk_or_azure_call(self):
        with patch.dict(os.environ, {
            "FOUNDRY_PROJECT_ENDPOINT": "https://example.services.ai.azure.com/api/projects/demo",
            "MEALSHIELD_MODEL_DEPLOYMENT": "example-deployment", "MEALSHIELD_FOUNDRY_MODE": "model",
        }, clear=True):
            client = FoundryMealShield.from_env()
            self.assertEqual(client.history, [])
            self.assertEqual(client.config["model"], "example-deployment")

    def test_configuration_rejects_non_https_endpoint(self):
        with patch.dict(os.environ, {"FOUNDRY_PROJECT_ENDPOINT": "http://example.invalid",
                                     "MEALSHIELD_MODEL_DEPLOYMENT": "model"}, clear=True):
            with self.assertRaises(FoundryConfigurationError):
                FoundryMealShield.from_env()


class RequestTests(unittest.IsolatedAsyncioTestCase):
    async def test_single_call_success_is_always_a_human_review_draft(self):
        calls = FakeCalls([SCOPE])
        client = FoundryMealShield(calls)
        result = await client.extract_notice({**NOTICE, "expected_status": "LEAKED_LABEL"})
        self.assertTrue(result["valid"])
        self.assertTrue(result["requires_human_scope_review"])
        self.assertEqual(result["metrics"]["model_calls"], 1)
        self.assertNotIn("LEAKED_LABEL", calls.prompts[0][1])
        self.assertEqual(result["attempts"][0]["raw_output"], json.dumps(SCOPE))

    async def test_one_repair_can_fix_invalid_json(self):
        client = FoundryMealShield(FakeCalls(["broken JSON", SCOPE]))
        result = await client.extract_notice(NOTICE)
        self.assertTrue(result["valid"])
        self.assertEqual(result["metrics"]["model_calls"], 2)
        self.assertEqual(result["metrics"]["invalid_outputs"], 1)

    async def test_normalizes_display_formats_without_rewriting_source_quotes(self):
        old = copy.deepcopy(SCOPE)
        old["upcs"] = ["00\u202f1234 567890"]
        old["package_sizes"] = ["12‑ounce"]
        old["evidence"].append({"field": "best_by_dates", "quote": "best by 1/07/23"})
        old["best_by_dates"] = ["1/07/23"]
        notice = {**NOTICE, "text": NOTICE["text"] + " best by 1/07/23"}
        result = await FoundryMealShield(FakeCalls([old])).extract_notice(notice)
        self.assertTrue(result["valid"])
        self.assertEqual(result["scope"]["upcs"], ["001234567890"])
        self.assertEqual(result["scope"]["package_sizes"], ["12 oz"])
        self.assertEqual(result["scope"]["best_by_dates"], ["2023-01-07"])
        self.assertEqual(result["scope"]["evidence"], old["evidence"])

    async def test_complete_draft_that_omits_a_listed_lot_triggers_repair(self):
        notice = {**NOTICE, "text": NOTICE["text"] + " lot # A001 or A002"}
        first = copy.deepcopy(SCOPE)
        second = copy.deepcopy(SCOPE)
        second["lots"].append("A002")
        second["evidence"].append({"field": "lots", "quote": "lot # A001 or A002"})
        calls = FakeCalls([first, second])
        result = await FoundryMealShield(calls).extract_notice(notice)
        self.assertTrue(result["valid"])
        self.assertEqual(result["metrics"]["model_calls"], 2)
        self.assertIn("explicitly enumerated lot", calls.prompts[1][1])

    async def test_repair_budget_never_exceeds_two_calls(self):
        calls = FakeCalls(["broken JSON", "still broken JSON", SCOPE])
        result = await FoundryMealShield(calls).extract_notice(NOTICE)
        self.assertFalse(result["valid"])
        self.assertIsNone(result["scope"])
        self.assertEqual(len(calls.prompts), 2)
        self.assertEqual(len(calls.outputs), 1)

    async def test_transport_errors_are_not_retried_or_secret_logged(self):
        calls = FakeCalls([RuntimeError("Authorization: Bearer super-secret"), SCOPE])
        result = await FoundryMealShield(calls).extract_notice(NOTICE)
        self.assertFalse(result["valid"])
        self.assertEqual(len(calls.prompts), 1)
        self.assertEqual(result["metrics"]["failed_requests"], 1)
        self.assertNotIn("super-secret", json.dumps(result))
        self.assertEqual(result["error"]["type"], "RuntimeError")

    async def test_failed_extraction_skips_other_roles(self):
        calls = FakeCalls(["broken", "broken again"])
        result = await FoundryMealShield(calls).run_case_assistance(
            NOTICE, [], [], use_framework=False)
        self.assertTrue(result["investigation"]["skipped"])
        self.assertTrue(result["recovery"]["skipped"])
        self.assertFalse(result["operational_state_changed"])

    async def test_recipe_explanation_cannot_reference_unlisted_recipe(self):
        investigation = {"summary": "Needs lot inspection", "tasks": [], "uncertainties": []}
        wrong = {"summary": "Invented recipe", "recipe_explanations": [
            {"recipe_id": "invented", "reason": "Not an actual candidate"}], "limitations": []}
        calls = FakeCalls([SCOPE, investigation, wrong, wrong])
        result = await FoundryMealShield(calls).run_case_assistance(
            NOTICE, [], [{"recipe_id": "known"}], use_framework=False)
        self.assertFalse(result["recovery"]["valid"])
        self.assertFalse(result["operational_state_changed"])
        self.assertEqual(result["metrics"]["model_calls"], 4)

    async def test_inspection_task_must_target_an_actual_missing_field(self):
        wrong = {"summary": "Invented task", "tasks": [
            {"delivery_id": "D1", "requested_fields": ["upc"], "reason": "Incorrect request"}],
            "uncertainties": []}
        calls = FakeCalls([SCOPE, wrong, wrong])
        result = await FoundryMealShield(calls).run_case_assistance(
            NOTICE, [{"delivery_id": "D1", "status": "POSSIBLE", "missing_fields": ["lot"]}],
            [], use_framework=False)
        self.assertFalse(result["investigation"]["valid"])
        self.assertTrue(result["recovery"]["skipped"])
        self.assertEqual(result["metrics"]["model_calls"], 3)

    async def test_package_size_can_be_a_missing_evidence_task(self):
        calls = FakeCalls([
            SCOPE,
            {"summary": "Inspect package size", "tasks": [{"delivery_id": "D1",
              "requested_fields": ["package_size"], "reason": "Package size was not recorded."}],
             "uncertainties": []},
            {"summary": "No candidate supplied", "recipe_explanations": [], "limitations": []},
        ])
        result = await FoundryMealShield(calls).run_case_assistance(
            NOTICE, [{"delivery_id": "D1", "status": "POSSIBLE", "missing_fields": ["package_size"]}],
            [], use_framework=False)
        self.assertTrue(result["investigation"]["valid"])
        self.assertTrue(result["recovery"]["valid"])

    async def test_draft_scope_differences_are_explicit_not_recomputed(self):
        active = copy.deepcopy(SCOPE)
        active["lots"] = ["A002"]
        calls = FakeCalls([
            SCOPE,
            {"summary": "Draft lot differs; review before reassessment", "tasks": [], "uncertainties": []},
            {"summary": "Existing candidates remain unchanged", "recipe_explanations": [], "limitations": []},
        ])
        result = await FoundryMealShield(calls).run_case_assistance(
            NOTICE, [], [], use_framework=False, assessment_scope=active)
        provenance = result["assessment_provenance"]
        self.assertFalse(provenance["recomputed_from_draft_extraction"])
        self.assertTrue(provenance["original_scope_provided"])
        self.assertEqual(provenance["scope_differences"], [
            {"field": "lots", "assessed_value": ["A002"], "draft_value": ["A001"]}])
        investigator_payload = json.loads(calls.prompts[1][1].split("REQUEST_DATA_JSON\n", 1)[1])
        self.assertEqual(investigator_payload["assessment_provenance"], provenance)
        self.assertEqual(active["lots"], ["A002"])

    async def test_display_only_size_change_is_not_a_scope_difference(self):
        active = {**SCOPE, "package_sizes": ["12-ounce"]}
        client = FoundryMealShield(FakeCalls([
            SCOPE, {"summary": "Review scope", "tasks": [], "uncertainties": []},
            {"summary": "Review candidates", "recipe_explanations": [], "limitations": []},
        ]))
        result = await client.run_case_assistance(NOTICE, [], [], use_framework=False, assessment_scope=active)
        self.assertEqual(result["assessment_provenance"]["scope_differences"], [])

    @unittest.skipUnless(importlib.util.find_spec("agent_framework"), "Optional Agent Framework SDK is not installed")
    async def test_real_framework_graph_with_fake_provider(self):
        calls = FakeCalls([
            SCOPE,
            {"summary": "Inspection required", "tasks": [{"delivery_id": "D1",
              "requested_fields": ["lot"], "reason": "The record omits the lot."}], "uncertainties": []},
            {"summary": "Review the listed candidate", "recipe_explanations": [
                {"recipe_id": "R1", "reason": "The deterministic checks passed."}],
             "limitations": ["This is a fake provider test."]},
        ])
        assessment = [{"delivery_id": "D1", "status": "POSSIBLE", "missing_fields": ["lot"]}]
        before = copy.deepcopy(assessment)
        result = await FoundryMealShield(calls).run_case_assistance(
            NOTICE, assessment, [{"recipe_id": "R1", "feasible": True}])
        self.assertEqual([r for r, _ in calls.prompts], ["extractor", "investigator", "recovery"])
        self.assertEqual(result["runner"], "Microsoft Agent Framework WorkflowBuilder")
        self.assertEqual(result["provider"], "injected_test_callable")
        self.assertEqual(assessment, before)
        self.assertEqual(result["metrics"]["model_calls"], 3)
        self.assertTrue(result["recovery"]["valid"])
        self.assertFalse(result["assessment_provenance"]["original_scope_provided"])
        self.assertIsNone(result["assessment_provenance"]["scope_differences"])


if __name__ == "__main__":
    unittest.main()
