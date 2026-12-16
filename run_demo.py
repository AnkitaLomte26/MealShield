"""Replay synthetic observations and versioned approvals without model calls."""
from __future__ import annotations
import json
from pathlib import Path
from mealshield.core import approve_plan, inspect_delivery, propose_plan
from mealshield.demo import new_demo_case, review_packet


def main() -> None:
    case, notice, _ = new_demo_case()
    steps = []

    def record(label):
        plan = case['plans']['NORTH']
        row = {'step': label, 'finding': case['assessments']['NORTH-SPINACH']['status'],
               'plan_version': plan['version'], 'plan_status': plan['status'],
               'approved': bool(plan['approval']), 'recipe': plan['recipe_id']}
        steps.append(row)
        print(f"{label}: {row['finding']} / {row['plan_status']} / v{row['plan_version']} / approved={row['approved']}")

    record('1. Missing lot')
    assert case['assessments']['NORTH-SPINACH']['status'] == 'POSSIBLE'
    assert case['plans']['NORTH']['status'] == 'BLOCKED'
    inspect_delivery(case, 'NORTH-SPINACH', {'lot': 'R18000'}, 'Synthetic staff observation')
    record('2. Lot outside this recall')
    approve_plan(case, 'NORTH', 'Synthetic manager review')
    record('3. Initial approval')
    old_version = case['plans']['NORTH']['version']
    inspect_delivery(case, 'NORTH-SPINACH', {'lot': 'R17742'}, 'Synthetic staff correction', correction=True)
    record('4. Corrected lot matches recall')
    assert not case['plans']['NORTH']['approval']
    assert case['plans']['NORTH']['version'] > old_version
    assert case['plans']['NORTH']['status'] == 'BLOCKED'
    assert case['plans']['NORTH']['approval_history'][-1]['status'] == 'INVALIDATED'
    propose_plan(case, 'NORTH', 'PEA_RICE', 120, actor='Synthetic manager choice')
    record('5. Checked replacement')
    approve_plan(case, 'NORTH', 'Synthetic manager review')
    record('6. Revised approval')
    destination = Path(__file__).resolve().parent / 'outputs'
    destination.mkdir(exist_ok=True)
    (destination / 'demo_run.json').write_text(json.dumps({'synthetic_replay': True, 'model_calls': 0,
                    'steps': steps, 'case': case}, ensure_ascii=False, indent=2), encoding='utf-8')
    (destination / 'MealShield_Review_Packet.md').write_text(review_packet(case, notice), encoding='utf-8')
    print('PASS: missing evidence, review, correction, invalidation and replacement workflow.')
    print('This replay made 0 model calls. It is a control-flow check, not an AI accuracy result.')


if __name__ == '__main__':
    main()
