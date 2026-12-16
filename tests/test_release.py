"""Release checks use a staged source amendment and a scripted provider."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from mealshield.core import assess_case, approve_plan, inspect_delivery, propose_plan
from mealshield.demo import new_demo_case
from mealshield.foundry_adapter import FoundryMealShield


class ReleaseChecks(unittest.TestCase):
    def test_missing_kitchen_restrictions_block(self):
        case, _, _ = new_demo_case()
        for field in ('restricted_allergens', 'restricted_ingredients'):
            with self.subTest(field=field):
                kitchen = case['kitchens'][0]
                previous = kitchen.pop(field)
                self.assertEqual(propose_plan(case, kitchen['id'], 'PEA_RICE', 120)['status'], 'BLOCKED')
                kitchen[field] = previous

    def test_malformed_manifest_blocks(self):
        case, _, _ = new_demo_case()
        recipe = next(r for r in case['recipes'] if r['id'] == 'PEA_RICE')
        for bad in (None, [None], [{}]):
            recipe['ingredients'] = bad
            self.assertEqual(propose_plan(case, 'NORTH', 'PEA_RICE', 120)['status'], 'BLOCKED')

    @unittest.skipUnless(importlib.util.find_spec('agent_framework') and importlib.util.find_spec('streamlit'),
                         'Requires the dashboard and framework dependencies')
    def test_all_roles_then_human_activation_changes_inventory_and_revokes_approval(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py'), default_timeout=30).run()
        case = app.session_state['case']
        source = deepcopy(app.session_state['notice'])
        source['text'] += '\nSynthetic test amendment. Additional affected lot # R18000.'
        app.session_state['notice'] = source
        assess_case(case, case['scopes'], [source])
        inspect_delivery(case, 'NORTH-SPINACH', {'lot': 'R18000'}, 'Test staff')
        approve_plan(case, 'NORTH', 'Test manager')
        version = case['plans']['NORTH']['version']
        draft = {k: deepcopy(v) for k, v in case['scopes'][0].items() if k != 'reviewed'}
        draft['lots'].append('R18000')
        draft['evidence'].append({'field': 'lots', 'quote': 'Additional affected lot # R18000.'})
        outputs = {'extractor': draft,
                   'investigator': {'summary': 'Review the changed lot list.', 'tasks': [], 'uncertainties': []},
                   'recovery': {'summary': 'Candidate checks use the prior scope.', 'recipe_explanations': [], 'limitations': []}}
        calls = []

        async def provider(role, prompt):
            calls.append(role)
            return json.dumps(outputs[role])

        with patch.object(FoundryMealShield, 'from_env', return_value=FoundryMealShield(provider)):
            app.radio(key='live_kind').set_value('Three-role assistance workflow').run()
            app.button(key='run_foundry').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(calls, ['extractor', 'investigator', 'recovery'])
        self.assertTrue(app.session_state['case']['plans']['NORTH']['approval'])
        self.assertEqual(app.session_state['case']['assessments']['NORTH-SPINACH']['status'], 'NO_MATCH')
        next(box for box in app.checkbox if box.label.startswith('I checked every criterion')).check()
        next(b for b in app.button if b.label == 'Apply reviewed extraction to the replay').click().run()
        self.assertFalse(app.exception)
        case = app.session_state['case']
        self.assertEqual(case['assessments']['NORTH-SPINACH']['status'], 'MATCH')
        plan = case['plans']['NORTH']
        self.assertGreater(plan['version'], version)
        self.assertEqual(plan['status'], 'BLOCKED')
        self.assertIsNone(plan['approval'])
        self.assertEqual(plan['approval_history'][-1]['plan_version'], version)
        self.assertFalse(any(a['delivery_id'] == 'NORTH-SPINACH' for a in plan['allocations']))
