"""Synthetic replay scenario. No real school, child, inventory or current alert."""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_data(name: str):
    return json.loads((ROOT / 'data' / name).read_text(encoding='utf-8'))


def demo_inputs() -> tuple[dict, dict, dict]:
    notices = read_data('official_notices.json')
    notice = next(n for n in notices if 'spinach' in n['title'].lower())
    scope = deepcopy(next(s for s in read_data('reference_scopes.json') if s['notice_id'] == notice['id']))
    scope['reviewed'] = True  # Simulated review of a curated fixture, not qualified human sign-off.
    kitchens = [
        {'id': 'NORTH', 'name': 'Maple Grove', 'restricted_allergens': ['milk'], 'restricted_ingredients': [], 'constraint_version': 1},
        {'id': 'EAST', 'name': 'Riverside', 'restricted_allergens': ['soy'], 'restricted_ingredients': [], 'constraint_version': 1},
        {'id': 'WEST', 'name': 'Hillview', 'restricted_allergens': [], 'restricted_ingredients': [], 'constraint_version': 1},
    ]
    ingredient_allergens = {'pasta': ['wheat'], 'cheese': ['milk']}

    def recipe(id_: str, name: str, ingredients: dict[str, float]) -> dict:
        return {'id': id_, 'name': name, 'version': 1, 'metadata_complete': True,
                'allergens': sorted({a for key in ingredients for a in ingredient_allergens.get(key, [])}),
                'ingredients': [{'ingredient_id': key, 'quantity_per_serving': qty, 'unit': 'kg',
                                 'allergens': ingredient_allergens.get(key, []), 'metadata_complete': True}
                                for key, qty in ingredients.items()]}

    recipes = [
        recipe('SPINACH_RICE', 'Spinach and rice bowl', {'spinach': .03, 'rice': .06, 'oil': .003}),
        recipe('PEA_RICE', 'Pea and rice bowl', {'peas': .03, 'rice': .06, 'oil': .003}),
        recipe('CHICKPEA_RICE', 'Chickpea and tomato rice', {'chickpeas': .04, 'rice': .06, 'tomato': .025}),
        recipe('SPINACH_LENTILS', 'Spinach and lentil bowl', {'spinach': .03, 'lentils': .05, 'rice': .04}),
        recipe('CARROT_LENTILS', 'Carrot and lentil bowl', {'carrot': .03, 'lentils': .05, 'rice': .04}),
        recipe('CORN_PASTA', 'Corn and tomato pasta', {'corn': .03, 'pasta': .07, 'tomato': .03}),
        recipe('CHEESE_PASTA', 'Cheese and tomato pasta', {'cheese': .025, 'pasta': .07, 'tomato': .03}),
        recipe('VEGETABLE_RICE', 'Carrot and corn rice', {'carrot': .025, 'corn': .025, 'rice': .06}),
    ]
    quantities = {'rice': 18, 'oil': 1.2, 'peas': 5, 'chickpeas': 8, 'lentils': 8,
                  'tomato': 7, 'carrot': 6, 'corn': 5, 'pasta': 12, 'cheese': 3}
    deliveries = []
    for k_index, kitchen in enumerate(kitchens):
        k = kitchen['id']
        lot = [None, scope['lots'][0], 'R18000'][k_index]
        deliveries.append({'id': f'{k}-SPINACH', 'kitchen_id': k, 'ingredient_id': 'spinach',
                           'product_name': scope['product_name'], 'brand': scope['brand'],
                           'upc': scope['upcs'][0] if scope['upcs'] else None,
                           'lot': lot, 'best_by': scope['best_by_dates'][0] if scope['best_by_dates'] else None,
                           'package_size': scope.get('package_sizes', ['12 oz'])[0],
                           'quantity': [6, 5, 4][k_index], 'unit': 'kg', 'version': 1,
                           'allergens': [], 'metadata_complete': True})
        for i, (ingredient, quantity) in enumerate(quantities.items()):
            deliveries.append({'id': f'{k}-{ingredient.upper()}', 'kitchen_id': k,
                               'ingredient_id': ingredient, 'product_name': f'Demo {ingredient}',
                               'brand': 'Synthetic Pantry', 'upc': f'990{k_index:01d}{i:08d}',
                               'lot': f'DEMO-{k}-{i}', 'best_by': '2023-12-31',
                               'package_size': '1 kg', 'quantity': quantity, 'unit': 'kg', 'version': 1,
                               'allergens': ingredient_allergens.get(ingredient, []), 'metadata_complete': True})
    scenario = {'id': 'historical-school-replay-001', 'scenario_id': 'historical-school-replay-001',
                'synthetic': True, 'service_date': '2022-01-20',
                'description': 'Historical recall replay with synthetic kitchen records; not a current food alert.',
                'kitchens': kitchens, 'recipes': recipes, 'deliveries': deliveries,
                'menus': [{'kitchen_id': 'NORTH', 'recipe_id': 'SPINACH_RICE', 'servings': 120},
                          {'kitchen_id': 'EAST', 'recipe_id': 'SPINACH_LENTILS', 'servings': 100},
                          {'kitchen_id': 'WEST', 'recipe_id': 'SPINACH_RICE', 'servings': 80}]}
    return scenario, notice, scope


def new_demo_case():
    from mealshield.core import create_case, assess_case
    scenario, notice, scope = demo_inputs()
    case = create_case(scenario)
    assess_case(case, [scope], [notice])
    return case, notice, scope


def candidate_plans(case: dict, kitchen_id: str, servings: int) -> list[dict]:
    from mealshield.core import propose_plan
    candidates = []
    for recipe in case['recipes']:
        copy = deepcopy(case)
        plan = propose_plan(copy, kitchen_id, recipe['id'], servings)
        candidates.append({**plan, 'recipe_name': recipe['name']})
    return candidates


def review_packet(case: dict, notice: dict) -> str:
    from mealshield.core import STATUS_LABELS
    lines = ['# MealShield investigation and recovery packet', '',
             '**Historical replay. All kitchen records and staff entries are synthetic.**', '',
             f"Source: {notice['title']}", f"URL: {notice['url']}",
             f"Source publication: {notice['published_date']}", '',
             'A no-match finding concerns only the supplied recall criteria. It is not food-safety clearance.', '',
             '## Active recall criteria', '', '```json',
             json.dumps(case['scopes'], ensure_ascii=False, indent=2), '```', '',
             '## Receiving-record assessments', '']
    for record in case['deliveries']:
        assessment = case['assessments'].get(record['id'], {})
        if record['ingredient_id'] != 'spinach' and assessment.get('status') == 'NO_MATCH':
            continue
        status = assessment.get('status', 'UNABLE')
        lines.extend([f"### {record['id']}",
                      f"Status: {STATUS_LABELS.get(status, status)}",
                      f"Observed lot: {record.get('lot') or 'Not supplied'}",
                      f"Record version: {record['version']}"])
        lines.extend(f'- {reason}' for reason in assessment.get('reasons', []))
        lines.append('')
    lines.extend(['## Current meal plans', ''])
    for kitchen in case['kitchens']:
        plan = case['plans'].get(kitchen['id'], {})
        lines.extend([f"### {kitchen['name']}",
                      f"Recipe: {plan.get('recipe_id', 'None')}; servings: {plan.get('servings', 0)}",
                      f"Plan version: {plan.get('version', 0)}; status: {plan.get('status', 'No plan')}",
                      f"Approval: {json.dumps(plan.get('approval'), ensure_ascii=False)}"])
        lines.extend(f'- {issue}' for issue in plan.get('issues', []))
        lines.append('')
    lines.extend(['## Exact source excerpt', '', notice['text'], '',
                  '## Limits', '',
                  'Prototype checks cover recorded quantities, declared ingredients and configured restrictions. '
                  'They do not certify nutritional compliance, cross-contact control, product safety, or staff identity.', '',
                  '## Audit events', '', '```json', json.dumps(case['audit'], ensure_ascii=False, indent=2), '```'])
    return '\n'.join(lines)
