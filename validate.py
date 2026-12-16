"""Run offline fixture/baseline checks or an explicitly requested Foundry benchmark."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from mealshield.baseline import extract_baseline
from mealshield.core import match_delivery, validate_scope
from mealshield.demo import read_data

ROOT = Path(__file__).resolve().parent


def critical_differences(actual: dict, expected: dict) -> list[str]:
    from mealshield.foundry_adapter import normalize_extraction

    actual, expected = normalize_extraction(actual), normalize_extraction(expected)
    fields = ['brand', 'product_name', 'upcs', 'lots', 'lot_range', 'best_by_dates',
              'date_range', 'all_lots', 'scope_complete', 'package_sizes']
    mismatches = []
    for field in fields:
        a, b = actual.get(field), expected.get(field)
        if isinstance(a, list) and isinstance(b, list):
            equal = sorted(a) == sorted(b)
        elif isinstance(a, str) and isinstance(b, str):
            equal = ' '.join(a.casefold().split()) == ' '.join(b.casefold().split())
        else:
            equal = a == b
        if not equal:
            mismatches.append(field)
    return mismatches


async def evaluate(mode: str, split: str, notices_path: Path | None = None) -> dict:
    # Reference scopes/labels are accessed only in this evaluator, never sent to a model.
    notices = (json.loads(notices_path.read_text(encoding='utf-8')) if notices_path
               else read_data('official_notices.json'))
    if not isinstance(notices, list) or not notices:
        raise ValueError('The source cache must be a non-empty JSON list.')
    if len({n['id'] for n in notices}) != len(notices):
        raise ValueError('Duplicate source IDs in source cache.')
    notices = [n for n in notices if split == 'all' or n['split'] == split]
    selected = {n['id'] for n in notices}
    references = {s['notice_id']: s for s in read_data('reference_scopes.json')}
    cases = [c for c in read_data('evaluation_cases.json') if c['notice_id'] in selected]
    source_digest = hashlib.sha256(json.dumps(notices, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    start = time.perf_counter()
    extraction_results = {}
    model_calls = failed_requests = 0
    client = None
    if mode == 'foundry':
        from dotenv import load_dotenv
        from mealshield.foundry_adapter import FoundryMealShield
        load_dotenv(ROOT / '.env')
        client = FoundryMealShield.from_env()
    for notice in notices:
        t = time.perf_counter()
        response = None
        if mode == 'reference':
            scope = references[notice['id']]
        elif mode == 'baseline':
            scope = extract_baseline(notice)
        else:
            response = await client.extract_notice({k: notice[k] for k in ('id', 'title', 'url', 'published_date', 'text')})
            scope = response.get('scope') or {}
            model_calls += response.get('metrics', {}).get('model_calls', 0)
            failed_requests += response.get('metrics', {}).get('failed_requests', 0)
        errors = validate_scope(scope, notice)
        if response and not response.get('valid'):
            errors += response.get('validation_errors', []) or ['Foundry output did not validate.']
        extraction_results[notice['id']] = {
            'scope': scope, 'validation_errors': list(dict.fromkeys(errors)),
            'field_differences_from_curated_reference': critical_differences(scope, references[notice['id']]),
            'runtime_seconds': round(time.perf_counter() - t, 6),
            'live_response': response,
        }
    rows = []
    confusion = Counter()
    for case in cases:
        extracted = extraction_results[case['notice_id']]
        if extracted['validation_errors']:
            finding = {'status': 'UNABLE', 'missing_fields': [], 'reasons': extracted['validation_errors']}
        else:
            finding = match_delivery(extracted['scope'], case['delivery'])
        correct = finding['status'] == case['expected_status']
        confusion[(case['expected_status'], finding['status'])] += 1
        rows.append({'case_id': case['id'], 'notice_id': case['notice_id'],
                     'expected_status': case['expected_status'], 'actual_status': finding['status'],
                     'correct': correct, 'missing_fields': finding.get('missing_fields', []),
                     'expected_missing_fields': case.get('expected_missing_fields', []),
                     'missing_fields_correct': sorted(finding.get('missing_fields', [])) == sorted(case.get('expected_missing_fields', [])),
                     'finding': finding, 'rationale': case['rationale']})
    affected = [r for r in rows if r['expected_status'] == 'MATCH']
    unknown = [r for r in rows if r['expected_status'] in ('POSSIBLE', 'UNABLE')]
    summary = {
        'case_count': len(rows), 'correct_status_count': sum(r['correct'] for r in rows),
        'correct_missing_field_sets': sum(r['missing_fields_correct'] for r in rows),
        'affected_records_not_identified_as_match': sum(r['actual_status'] != 'MATCH' for r in affected),
        'affected_records_incorrectly_returned_no_match': sum(r['actual_status'] == 'NO_MATCH' for r in affected),
        'uncertain_records_incorrectly_returned_no_match': sum(r['actual_status'] == 'NO_MATCH' for r in unknown),
        'unnecessary_holds_against_curated_labels': sum(r['expected_status'] == 'NO_MATCH' and r['actual_status'] != 'NO_MATCH' for r in rows),
        'false_match_count': sum(r['expected_status'] != 'MATCH' and r['actual_status'] == 'MATCH' for r in rows),
        'notice_extractions_with_validation_errors': sum(bool(v['validation_errors']) for v in extraction_results.values()),
        'critical_field_difference_count': sum(len(v['field_differences_from_curated_reference']) for v in extraction_results.values()),
        'model_calls': model_calls, 'failed_requests': failed_requests,
        'runtime_seconds': round(time.perf_counter() - start, 6),
    }
    return {
        'mode': mode, 'split': split, 'created_at': datetime.now(timezone.utc).isoformat(),
        'source_kind': 'external_source_cache' if notices_path else 'controlled_short_excerpts',
        'source_snapshot_sha256': source_digest,
        'interpretation': {
            'reference': 'Deterministic matcher checked against curated fixture scopes and case labels. Not an AI benchmark.',
            'baseline': 'Regex extraction from source text followed by the same matcher. No curated values injected.',
            'foundry': 'Live Foundry extraction from source text followed by the same matcher. References used only for scoring.',
        }[mode],
        'limitations': [
            'Six selected historical notices and synthetic cases are a feasibility microbenchmark, not a representative safety evaluation.',
            'The dataset author manually reviewed all sources; the split is for development discipline, not an independently blinded study.',
            'Exact field comparisons count harmless wording differences; inspect per-notice evidence before interpreting them.',
            'Runtime is software execution time, not measured staff time saved.',
            'Bundled snapshots are short joined exact phrases, not complete source announcements. Full-source comparison must be reported separately.',
        ],
        'summary': summary,
        'confusion_matrix': [{'expected': a, 'actual': b, 'count': count} for (a, b), count in sorted(confusion.items())],
        'extractions': extraction_results, 'cases': rows,
    }


def diagnose_foundry(path: Path, notices_path: Path | None) -> None:
    """Explain saved disagreements without invoking Foundry or overwriting the original."""
    from mealshield.foundry_adapter import normalize_extraction, validate_extraction

    report = json.loads(path.read_text(encoding="utf-8-sig"))
    if report.get("mode") != "foundry" or not report.get("cases"):
        raise ValueError("Expected a saved Foundry benchmark report with case rows.")
    notices = (json.loads(notices_path.read_text(encoding="utf-8")) if notices_path
               else read_data("official_notices.json"))
    notices = [n for n in notices if report["split"] in ("all", n["split"])]
    digest = hashlib.sha256(json.dumps(notices, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if digest != report.get("source_snapshot_sha256"):
        raise ValueError("Source snapshot differs from the saved run. Supply the original --notices file.")
    sources = {n["id"]: n for n in notices}
    cases = {c["id"]: c for c in read_data("evaluation_cases.json") if c["notice_id"] in sources}
    references = {s["notice_id"]: s for s in read_data("reference_scopes.json")}
    if sorted(row["case_id"] for row in report["cases"]) != sorted(cases):
        raise ValueError("Saved case IDs differ from the shipped set for this source split.")
    agreements = 0
    for row in report["cases"]:
        case = cases[row["case_id"]]
        if row["expected_status"] != case["expected_status"] or row["notice_id"] != case["notice_id"]:
            raise ValueError("The saved case labels or notice mapping differ from this fixture set.")
        if row["actual_status"] == case["expected_status"]:
            agreements += 1
            continue
        notice_id = case["notice_id"]
        extraction = report["extractions"][notice_id]
        previous_scope = extraction["scope"]
        scope = normalize_extraction(previous_scope) if isinstance(previous_scope, dict) else {}
        errors = validate_extraction(scope, sources[notice_id])
        print(f"{case['id']} ({notice_id}): expected {case['expected_status']}; saved {row['actual_status']}")
        print(f"  Fixture rationale: {case['rationale']}")
        print(f"  Saved finding: {' '.join(row['finding']['reasons'])}")
        fields = critical_differences(scope, references[notice_id])
        print(f"  Criteria differing after display normalization: {', '.join(fields) or 'none'}")
        for field in fields:
            print(f"    {field}: extracted {scope.get(field)!r}, curated {references[notice_id].get(field)!r}")
        if errors:
            print(f"  Current validation rejects the saved extraction: {' '.join(errors)}")
        else:
            replay = match_delivery(scope, case["delivery"])
            print(f"  Current matcher on that saved draft: {replay['status']}. {' '.join(replay['reasons'])}")
    print(f"Saved labels agree on {agreements}/{len(cases)} cases. Diagnostic replay made zero model calls.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['offline', 'reference', 'baseline', 'foundry'], default='offline')
    parser.add_argument('--split', choices=['all', 'development', 'evaluation'], default='all')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'outputs')
    parser.add_argument('--notices', type=Path, help='Optional full source cache produced by prepare_sources.py; default is controlled short excerpts.')
    parser.add_argument('--diagnose-foundry', type=Path, metavar='REPORT',
                        help='Inspect a saved benchmark with zero model calls. Supply the original --notices cache if used.')
    args = parser.parse_args()
    if args.diagnose_foundry:
        try:
            diagnose_foundry(args.diagnose_foundry, args.notices)
        except (OSError, AttributeError, KeyError, TypeError, ValueError) as exc:
            print(f"Could not diagnose the saved results: {exc}")
            return 2
        return 0
    args.output_dir.mkdir(parents=True, exist_ok=True)
    modes = ['reference', 'baseline'] if args.mode == 'offline' else [args.mode]
    exit_code = 0
    for mode in modes:
        try:
            result = asyncio.run(evaluate(mode, args.split, args.notices))
        except Exception as exc:
            # Do not print exception text from a network/auth provider: it could contain secrets.
            print(f'{mode}: failed ({type(exc).__name__}). Check configuration; no reference fallback was used.')
            return 2
        source_label = 'full' if args.notices else 'excerpts'
        destination = args.output_dir / f'validation_{mode}_{args.split}_{source_label}.json'
        destination.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        s = result['summary']
        print(f"{mode}: {s['correct_status_count']}/{s['case_count']} status labels agree; "
              f"{s['model_calls']} model calls; {s['runtime_seconds']:.3f}s")
        print(f"  Unknown incorrectly returned no-match: {s['uncertain_records_incorrectly_returned_no_match']}")
        print(f'  Saved {destination.name}')
        if mode == 'reference' and s['correct_status_count'] != s['case_count']:
            exit_code = 1
    if args.mode == 'offline':
        print('Live Foundry comparison: NOT RUN. Configure .env, install optional dependencies, then use --mode foundry.')
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())
