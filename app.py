"""Single-user validation prototype. Start with: python -m streamlit run app.py"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from mealshield.core import (
    SCOPE_FIELDS, STATUS_LABELS, apply_reviewed_scope, approve_plan, candidate_plans,
    inspect_delivery, propose_plan, validate_scope,
)
from mealshield.demo import new_demo_case, review_packet

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / '.env')
st.set_page_config(page_title='MealShield | Recall response', page_icon='🌿', layout='wide')
st.html("""
<style>
.stMainBlockContainer {max-width: 76rem; padding-top: 2.2rem;}
.ms-header {background: #133a36; color: #f3fcf8; border-radius: 1rem;
            padding: 1.45rem 1.8rem; margin-bottom: 1.25rem;}
.ms-header h1 {color: #fff; padding: 0; margin: 0 0 .25rem; font-size: 2.6rem;}
.ms-header p {margin: 0; color: #d6eee7; font-size: 1rem;}
[data-testid="stMetric"] {border: 1px solid #cedfda; border-top: 3px solid #137368;
    border-radius: .65rem; padding: .75rem 1rem; min-height: 5.4rem;}
[data-testid="stTabs"] {margin-top: .8rem;}
@media (max-width: 640px) {
    .ms-header {padding: 1.1rem 1.25rem; margin-bottom: .55rem;}
    .st-key-case_metrics [data-testid="stHorizontalBlock"] {
        display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .55rem;
    }
    .st-key-case_metrics [data-testid="stColumn"] {width: 100%; min-width: 0;}
    [data-testid="stMetric"] {padding: .55rem .65rem; min-height: 4.75rem;}
}
</style>
<header class="ms-header">
    <h1>MealShield</h1>
    <p>School kitchen recall investigation and next-meal recovery</p>
</header>
""")

INSPECTION_LABELS = {
    'lot': 'Observed batch / lot', 'upc': 'Observed UPC', 'best_by': 'Observed best-by date (YYYY-MM-DD)',
    'brand': 'Printed brand', 'product_name': 'Printed product name', 'package_size': 'Observed package size',
    'quantity': 'Measured stock quantity', 'unit': 'Stock unit (g, kg, ml, l, unit or each)',
    'allergens': 'Declared allergens', 'metadata_complete': 'Label and ingredient metadata checked',
}


def initialize():
    if 'case' in st.session_state:
        for key in list(st.session_state.keys()):
            if key.startswith(('approval_checked_', 'fields_', *[f'{field}_' for field in INSPECTION_LABELS])):
                del st.session_state[key]
    case, notice, _ = new_demo_case()
    st.session_state['case'] = case
    st.session_state['notice'] = notice
    st.session_state.pop('foundry_result', None)
    st.session_state.pop('foundry_run_number', None)
    st.session_state['demo_generation'] = st.session_state.get('demo_generation', 0) + 1


if 'case' not in st.session_state:
    initialize()

case = st.session_state['case']
notice = st.session_state['notice']
names = {k['id']: k['name'] for k in case['kitchens']}
recipe_names = {r['id']: r['name'] for r in case['recipes']}
active_scope = next(s for s in case['scopes'] if s['notice_id'] == notice['id'])

with st.sidebar:
    st.markdown('## Historical replay')
    st.write('3 simulated kitchens · 8 predefined recipes')
    st.caption('January 2022. Kitchen, stock and staff records are synthetic.')
    if st.button('Reset demo', key='reset_demo', width='stretch'):
        initialize()
        st.rerun()
    st.download_button('Download case JSON', json.dumps(case, ensure_ascii=False, indent=2),
                       file_name='mealshield_case.json', mime='application/json', width='stretch')
    st.caption('Single-user prototype. Session state lasts for this browser session; export the case to retain the audit.')

review = active_scope.get('review')
criteria_source = f"Foundry criteria reviewed by {review['actor']}" if review else 'Curated demo criteria'
st.caption(f"{notice['title']} · Meal service {case['service_date']} · {criteria_source}")

if st.session_state.get('flash'):
    st.success(st.session_state.pop('flash'))

counts = {status: sum(a['status'] == status for a in case['assessments'].values()) for status in STATUS_LABELS}
with st.container(key='case_metrics'):
    cols = st.columns(4)
    cols[0].metric('Matching deliveries', counts['MATCH'])
    cols[1].metric('Need more evidence', counts['POSSIBLE'] + counts['UNABLE'])
    cols[2].metric('Blocked meal plans', sum(p['status'] == 'BLOCKED' for p in case['plans'].values()))
    cols[3].metric('Current approvals', sum(bool(p.get('approval')) for p in case['plans'].values()))

investigation, inspections, recovery, evidence, live = st.tabs([
    'Investigation', 'Inspection tasks', 'Meal recovery', 'Evidence & audit', 'Foundry lab'])

with investigation:
    st.subheader('Which deliveries are affected?')
    st.write('The recorded batch and product details are compared with the selected historical notice.')
    st.link_button('Read the historical FDA notice', notice['url'])
    show_all = st.checkbox('Show all inventory records', key='show_all')
    records = case['deliveries'] if show_all else [d for d in case['deliveries'] if d['ingredient_id'] == 'spinach']
    table = []
    for d in records:
        a = case['assessments'][d['id']]
        table.append({'Kitchen': names[d['kitchen_id']], 'Delivery': d['id'], 'Product': d['product_name'],
                      'Batch': d.get('lot') or 'Missing', 'Quantity': f"{d['quantity']} {d['unit']}",
                      'Finding': STATUS_LABELS[a['status']], 'Evidence needed': ', '.join(a.get('missing_fields', [])) or '—'})
    st.dataframe(table, hide_index=True, width='stretch')
    st.caption('“No match” refers only to the supplied recall criteria. It is not a general food-safety clearance.')
    with st.expander('Inspect the reasons for a delivery'):
        delivery_id = st.selectbox('Delivery record', [d['id'] for d in records], key='detail_delivery')
        detail = case['assessments'][delivery_id]
        st.write(detail['label'])
        for reason in detail['reasons']:
            st.write(f'• {reason}')

with inspections:
    st.subheader('Resolve the missing evidence')
    open_tasks = [task for task in case['tasks'] if task['status'] == 'OPEN']
    if open_tasks:
        st.dataframe([{'Delivery or source': t.get('delivery_id', t.get('notice_id')),
                       'Action': t['instruction']} for t in open_tasks], hide_index=True, width='stretch')
    else:
        st.success('No open evidence tasks for this replay.')
    resolved = [task for task in case['tasks'] if task['status'] == 'RESOLVED']
    if resolved:
        with st.expander(f'Completed tasks ({len(resolved)})'):
            st.dataframe(resolved, hide_index=True, width='stretch')
    st.markdown('#### Record a staff observation')
    st.caption('You can also correct a previous observation. A relevant correction invalidates an outdated plan approval.')
    inspect_options = list(dict.fromkeys(
        [t['delivery_id'] for t in open_tasks if 'delivery_id' in t]
        + [d['id'] for d in case['deliveries']]))
    selected = st.selectbox('Delivery to inspect', inspect_options, key='inspect_delivery_id')
    record = next(d for d in case['deliveries'] if d['id'] == selected)
    task = next((t for t in open_tasks if t.get('delivery_id') == selected), {})
    requested = [f for f in task.get('fields', []) if f in INSPECTION_LABELS]
    chosen = st.multiselect('Fields to record', list(INSPECTION_LABELS), default=requested or ['lot'],
                            format_func=INSPECTION_LABELS.__getitem__,
                            key=f"fields_{selected}_{','.join(requested)}")
    with st.form('inspection_form', clear_on_submit=False):
        observations = {}
        for field in chosen:
            value = record.get(field)
            key = f'{field}_{selected}'
            if field == 'metadata_complete':
                metadata = st.selectbox(INSPECTION_LABELS[field], ['Leave unchanged', 'Confirmed', 'Incomplete'], key=key)
                if metadata != 'Leave unchanged':
                    observations[field] = metadata == 'Confirmed'
            else:
                default = ', '.join(value) if isinstance(value, list) else str(value) if value is not None else ''
                label = INSPECTION_LABELS[field]
                if field == 'allergens':
                    label += ' (comma-separated, or enter None declared)'
                entered = st.text_input(label, value=default, key=key).strip()
                if entered:
                    observations[field] = entered
        if 'allergens' in observations:
            declared = observations['allergens']
            observations['allergens'] = [] if declared.casefold() == 'none declared' else [v.strip() for v in declared.split(',')]
        reviewer = st.text_input('Staff name or identifier', value='Demo staff', key='inspection_actor')
        correction = st.checkbox('This corrects an existing observation', key='is_correction')
        submit = st.form_submit_button('Save observation and reassess', type='primary')
    if submit:
        try:
            if not observations:
                raise ValueError('Enter the observed batch.' if chosen == ['lot'] else 'Enter at least one observed value.')
            previous = case['revision']
            inspect_delivery(case, selected, observations, reviewer.strip(), correction=correction)
            st.session_state['flash'] = ('Observation saved. Dependent plans and approvals were checked.'
                                         if case['revision'] != previous else 'The recorded observation already matches.')
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
    with st.expander('Suggested synthetic demo interaction'):
        st.write('1. For NORTH-SPINACH enter R18000, a synthetic lot outside the historical notice’s listed lots.')
        st.write('2. Review and approve Maple Grove’s current plan in Meal recovery.')
        st.write('3. Return here, enter R17742, and mark it as a correction. The original plan and approval must change.')
        st.write('4. Select a feasible replacement recipe, inspect the quantities, and review the new plan.')
        st.caption('These values are staged test observations, not evidence about any real delivery.')

with recovery:
    st.subheader('Prepare the next meal')
    selected_kitchen = st.selectbox('Kitchen', list(names), format_func=lambda key: names[key], key='plan_kitchen')
    current = case['plans'][selected_kitchen]
    st.write(f"**Current draft:** {recipe_names[current['recipe_id']]} · {current['servings']} servings · version {current['version']}")
    if current['status'] == 'BLOCKED':
        st.warning('This draft cannot be approved under the implemented checks.')
        for issue in current.get('issues', []):
            st.write(f'• {issue}')
    elif current.get('approval'):
        st.success(f"Approval recorded for this version by {current['approval'].get('actor', 'reviewer')}.")
    else:
        st.info('Recorded checks pass. This draft is awaiting manager approval.')
    if current['approval_history'] and not current['approval']:
        last = current['approval_history'][-1]
        st.warning(f"Approval for version {last['plan_version']} was invalidated after relevant inputs changed.")
    if current['requirements']:
        st.dataframe(current['requirements'], hide_index=True, width='stretch', column_config={
            'ingredient_id': 'Ingredient', 'unit': 'Unit', 'required': 'Needed',
            'available': 'Eligible stock', 'shortage': 'Shortage',
        })
    options = candidate_plans(case, selected_kitchen, current['servings'])
    with st.expander('Compare all eight recipes'):
        st.dataframe([{'Recipe': p['recipe_name'], 'Result': p['status'].replace('_', ' ').title(),
                       'Issues': '; '.join(p['issues']) or 'Checks pass'}
                      for p in options], hide_index=True, width='stretch')
    with st.form('recipe_form'):
        selected_recipe = st.selectbox('Replacement recipe', list(recipe_names), format_func=lambda key: recipe_names[key], key='replacement_recipe')
        servings = st.number_input('Required servings', min_value=1, max_value=10000, value=current['servings'], step=1, key=f'servings_{selected_kitchen}')
        draft = st.form_submit_button('Create revised draft')
    if draft:
        try:
            propose_plan(case, selected_kitchen, selected_recipe, int(servings), actor='Demo planner')
            st.session_state['flash'] = 'A revised draft is ready to inspect.'
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
    with st.expander('Quantities, allocations and version evidence'):
        st.json(current)
    with st.form('approval_form'):
        approver = st.text_input('Manager name or identifier', value='Demo manager', key='approval_actor')
        checked = st.checkbox('I reviewed the source, recipe, quantities and recorded restrictions for this draft.',
                              key=f"approval_checked_{selected_kitchen}_{current['version']}")
        approved = st.form_submit_button('Approve current plan',
                                         disabled=current['status'] != 'READY_FOR_REVIEW' or bool(current['approval']))
    if approved:
        try:
            if not checked:
                raise ValueError('Review the draft and tick the acknowledgement first.')
            approve_plan(case, selected_kitchen, approver.strip(), expected_fingerprint=current['input_fingerprint'])
            st.session_state['flash'] = 'Approval saved against the current plan and evidence versions.'
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
    st.caption('This records a prototype review acknowledgement, not a verified identity or a production authorization.')

with evidence:
    st.subheader('Evidence and change history')
    st.write(f"**Historical source date:** {notice['published_date']}")
    st.text(notice['text'])
    st.caption('A bounded source excerpt is preserved exactly. The linked announcement provides the full context.')
    with st.expander('Structured criteria and evidence validation', expanded=False):
        for scope in case['scopes']:
            st.json(scope)
            errors = validate_scope(scope, notice)
            if errors:
                st.error('; '.join(errors))
            else:
                st.success('Schema and source-quotation checks passed. Completeness remains a separate review responsibility.')
    st.dataframe(case['audit'], hide_index=True, width='stretch')
    st.download_button('Download review packet', review_packet(case, notice), file_name='MealShield_Review_Packet.md', mime='text/markdown')
    st.caption('Checks cover recorded quantities and explicit ingredient restrictions. Full nutrition, cross-contact and physical food safety are outside this prototype.')

with live:
    st.subheader('Microsoft Foundry validation')
    st.write('The offline replay works immediately. This panel runs your configured Foundry deployment and retains the actual outputs for review.')
    st.caption('Configure .env and install requirements-foundry.txt first. Every live run uses your Azure deployment; no agents or cloud resources are provisioned by this app.')
    live_kind = st.radio('Live run', ['Recall extraction only', 'Three-role assistance workflow'], key='live_kind')
    if st.button('Run with Microsoft Foundry', key='run_foundry', type='primary'):
        st.session_state.pop('foundry_result', None)
        try:
            from mealshield.foundry_adapter import FoundryMealShield
            client = FoundryMealShield.from_env()
            with st.spinner('Running the configured Foundry workflow…'):
                if live_kind == 'Recall extraction only':
                    result = asyncio.run(client.extract_notice(notice))
                else:
                    plan = case['plans'][selected_kitchen]
                    result = asyncio.run(client.run_case_assistance(notice, case['assessments'],
                                        candidate_plans(case, selected_kitchen, plan['servings']),
                                        assessment_scope=active_scope))
            st.session_state['foundry_result'] = result
            st.session_state['foundry_run_number'] = st.session_state.get('foundry_run_number', 0) + 1
        except Exception as exc:
            st.error(f'Foundry run did not complete ({type(exc).__name__}). Check the setup guide and your local Azure session. No offline result was substituted.')
    result = st.session_state.get('foundry_result')
    if result:
        from mealshield.foundry_adapter import validate_extraction

        metrics = result['metrics']
        st.caption(f"{metrics['model_calls']} model calls · {metrics.get('workflow_seconds', metrics['provider_call_seconds']):.2f} seconds")
        if 'investigation' in result:
            for label, role in (('Recall extraction', 'extraction'), ('Missing evidence', 'investigation'),
                                ('Meal recovery explanation', 'recovery')):
                step = result[role]
                if step.get('valid'):
                    st.write(f'**{label}** · Validated draft')
                    if role != 'extraction':
                        st.text(step['output']['summary'])
                else:
                    st.warning(f"{label} · {'Skipped' if step.get('skipped') else 'Failed validation'}")
        with st.expander('Run trace and role outputs'):
            st.json(result)
        extracted = result.get('extraction', result)
        candidate = extracted.get('scope')
        errors = validate_extraction(candidate, notice) if isinstance(candidate, dict) else extracted.get('validation_errors', [])
        if isinstance(candidate, dict) and extracted.get('valid') and not errors:
            st.subheader('Review extracted criteria')
            st.caption('The investigation and recovery explanations refer to the criteria active when this run started.')
            def display(value):
                return json.dumps(value, ensure_ascii=False) if value not in (None, '', []) else '—'

            st.dataframe([{'Criterion': field.replace('_', ' ').title(),
                           'Active': display(active_scope.get(field)), 'Extracted': display(candidate[field])}
                          for field in sorted(SCOPE_FIELDS)], hide_index=True, width='stretch')
            with st.expander('Compare exact evidence with the source', expanded=True):
                st.text(notice['text'])
                st.link_button('Read the full historical FDA notice', notice['url'])
                st.dataframe(candidate['evidence'], hide_index=True, width='stretch')
            if not candidate['scope_complete']:
                st.warning('The extraction is incomplete. Review the original notice before using these criteria.')
            else:
                review_key = f"{st.session_state['demo_generation']}_{st.session_state.get('foundry_run_number', 0)}"
                with st.form(f'scope_review_{review_key}'):
                    reviewer = st.text_input('Scope reviewer name or identifier', value='Demo manager')
                    reviewed = st.checkbox('I checked every criterion and its completeness against the original notice.')
                    apply_scope = st.form_submit_button('Apply reviewed extraction to the replay', type='primary')
                if apply_scope:
                    try:
                        if not reviewed:
                            raise ValueError('Confirm the source review before applying these criteria.')
                        before = {key: finding['status'] for key, finding in case['assessments'].items()}
                        approved_kitchens = {key for key, plan in case['plans'].items() if plan['approval']}
                        apply_reviewed_scope(case, candidate, notice, reviewer)
                        changed = sum(before.get(key) != finding['status'] for key, finding in case['assessments'].items())
                        invalidated = sum(not case['plans'][key]['approval'] for key in approved_kitchens)
                        st.session_state['flash'] = (f"Reviewed criteria applied to {len(before)} deliveries. "
                                                     f"Changed findings: {changed}. Invalidated approvals: {invalidated}.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
        else:
            st.warning('This extraction cannot be applied until its validation issues are resolved.')
            for error in errors:
                st.write(f'• {error}')
        st.download_button('Download actual Foundry outputs', json.dumps(result, ensure_ascii=False, indent=2),
                           file_name='mealshield_foundry_outputs.json', mime='application/json')
    else:
        st.info('No live Foundry run has been performed in this session.')
