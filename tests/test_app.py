"""End-to-end UI checks. Optional when Streamlit is not installed."""
from __future__ import annotations
import importlib.util
from pathlib import Path
import unittest

HAS_STREAMLIT = importlib.util.find_spec('streamlit') is not None
ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(HAS_STREAMLIT, 'Install requirements.txt for UI checks')
class AppWorkflowTests(unittest.TestCase):
    def setUp(self):
        from streamlit.testing.v1 import AppTest
        self.app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=30).run()
        self.assertEqual(len(self.app.exception), 0)

    def click(self, label):
        next(b for b in self.app.button if b.label == label).click().run()
        self.assertEqual(len(self.app.exception), 0)

    def test_full_inspection_approval_and_replacement_flow(self):
        app = self.app
        app.text_input(key='lot_NORTH-SPINACH').set_value('R18000')
        self.click('Save observation and reassess')
        plan = app.session_state['case']['plans']['NORTH']
        self.assertEqual(plan['status'], 'READY_FOR_REVIEW')
        app.checkbox(key=f"approval_checked_NORTH_{plan['version']}").check()
        self.click('Approve current plan')
        self.assertIsNotNone(app.session_state['case']['plans']['NORTH']['approval'])
        app.text_input(key='lot_NORTH-SPINACH').set_value('R17742')
        app.checkbox(key='is_correction').check()
        self.click('Save observation and reassess')
        plan = app.session_state['case']['plans']['NORTH']
        self.assertEqual(plan['status'], 'BLOCKED')
        self.assertIsNone(plan['approval'])
        self.assertEqual(plan['approval_history'][-1]['status'], 'INVALIDATED')
        app.selectbox(key='replacement_recipe').set_value('PEA_RICE')
        self.click('Create revised draft')
        plan = app.session_state['case']['plans']['NORTH']
        self.assertEqual(plan['status'], 'READY_FOR_REVIEW')
        self.assertFalse(app.checkbox(key=f"approval_checked_NORTH_{plan['version']}").value)
        app.checkbox(key=f"approval_checked_NORTH_{plan['version']}").check()
        self.click('Approve current plan')
        self.assertIsNotNone(app.session_state['case']['plans']['NORTH']['approval'])

    def test_blank_observation_cannot_resolve_task(self):
        self.click('Save observation and reassess')
        self.assertTrue(any('Enter the observed batch' in e.value for e in self.app.error))
        self.assertEqual(self.app.session_state['case']['assessments']['NORTH-SPINACH']['status'], 'POSSIBLE')

    def test_reviewed_foundry_draft_is_applied_only_after_acknowledgement(self):
        from copy import deepcopy
        from unittest.mock import AsyncMock, patch

        from mealshield.foundry_adapter import FoundryMealShield

        app = self.app
        case = app.session_state['case']
        draft = {f: deepcopy(v) for f, v in case['scopes'][0].items() if f != 'reviewed'}
        result = {'scope': draft, 'valid': True,
                  'metrics': {'model_calls': 1, 'provider_call_seconds': 0}}
        client = FoundryMealShield(AsyncMock())
        with patch.object(FoundryMealShield, 'from_env', return_value=client), \
             patch.object(client, 'extract_notice', AsyncMock(return_value=result)):
            self.click('Run with Microsoft Foundry')
        self.click('Apply reviewed extraction to the replay')
        self.assertTrue(any('Confirm the source review' in error.value for error in app.error))
        self.assertNotIn('review', app.session_state['case']['scopes'][0])
        next(box for box in app.checkbox if box.label.startswith('I checked every criterion')).check()
        self.click('Apply reviewed extraction to the replay')
        updated = app.session_state['case']
        self.assertEqual(updated['scopes'][0]['review']['actor'], 'Demo manager')
        self.assertGreater(updated['plans']['NORTH']['version'], 1)
        self.assertTrue(any(event['event'] == 'scope_reviewed' for event in updated['audit']))


if __name__ == '__main__':
    unittest.main()
