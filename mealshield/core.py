"""Deterministic evidence checks, recall comparison, and draft meal planning.

All inputs and outputs are JSON-serializable dictionaries. Workflow functions
mutate the supplied case, so a UI can keep one case in session state. Nothing in
this module sends messages, changes physical stock, or certifies food safety.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
import hashlib
import json
import re
import unicodedata
from typing import Any


STATUS_LABELS = {
    "MATCH": "Matches the supplied recall criteria",
    "POSSIBLE": "Possible match — additional evidence needed",
    "NO_MATCH": "No match to the supplied recall criteria",
    "UNABLE": "Unable to assess",
}
SCOPE_FIELDS = {
    "product_name", "brand", "upcs", "lots", "lot_range", "best_by_dates",
    "date_range", "all_lots", "scope_complete", "package_sizes",
}
INSPECTION_FIELDS = {
    "upc", "lot", "best_by", "brand", "product_name", "quantity", "unit",
    "allergens", "metadata_complete", "package_size",
}


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _name(value: Any) -> str:
    return " ".join(unicodedata.normalize("NFC", _text(value)).casefold().split())


def _upc(value: Any) -> str:
    """Remove display separators, retain every digit including leading zeroes."""
    raw = _text(value)
    normalized = re.sub(r"[ \t\u00a0\u202f-]", "", raw)
    return normalized if re.fullmatch(r"[0-9]{8}|[0-9]{12,14}", normalized) else ""


def _iso(value: Any) -> str:
    raw = _text(value)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return ""
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError:
        return ""


def _size(value: Any) -> str:
    raw = re.sub(r"[-‐‑–]", " ", _name(value))
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(oz|ounces?|lb|lbs|pounds?|g|grams?|kg|kilograms?)", raw)
    if not match:
        return ""
    units = {"ounce": "oz", "ounces": "oz", "lb": "lb", "lbs": "lb", "pound": "lb", "pounds": "lb",
             "gram": "g", "grams": "g", "kilogram": "kg", "kilograms": "kg"}
    return f"{Decimal(match.group(1)).normalize():f} {units.get(match.group(2), match.group(2))}"


def _size_in_quote(value: str, quote: str) -> bool:
    pattern = r"(?<![\w.])[0-9]+(?:\.[0-9]+)?[\s‐‑–-]*(?:ounces?|oz|pounds?|lbs?|kilograms?|kg|grams?|g)\b"
    for match in re.finditer(pattern, quote, flags=re.I):
        if _size(value) and _size(value) == _size(match.group()):
            return True
    return False


def _decimal(value: Any) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("A boolean is not a quantity.")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Quantity must be a finite non-negative number.") from exc
    if not result.is_finite() or result < 0 or result.adjusted() > 100:
        raise ValueError("Quantity must be a finite non-negative number.")
    return result


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _event(case: dict, event: str, actor: str, **details: Any) -> None:
    case["audit"].append({"sequence": len(case["audit"]) + 1, "at": _now(),
                          "event": event, "actor": actor, **details})


def _contains_identifier(value: str, quote: str, *, upc: bool = False) -> bool:
    if upc:
        digits = _upc(value)
        # Scan full printed digit groups so a suffix of a longer UPC cannot
        # support a shorter one. Separate adjacent fields with source punctuation.
        groups = re.findall(r"(?<![0-9])[0-9](?:[ 	  -]*[0-9])*(?![0-9])", quote)
        return bool(digits and any(_upc(group) == digits for group in groups))
    return bool(re.search(r"(?<![A-Za-z0-9])" + re.escape(value) + r"(?![A-Za-z0-9])", quote))


def _date_variants(value: str) -> set[str]:
    if not _iso(value):
        return set()
    d = date.fromisoformat(value)
    numeric = {separator.join((month, day, year))
               for separator in ("/", "-", ".")
               for month in (str(d.month), f"{d.month:02d}")
               for day in (str(d.day), f"{d.day:02d}")
               for year in (str(d.year), f"{d.year % 100:02d}")}
    return numeric | {value,
                f"{d.day} {d.strftime('%B')} {d.year}",
                f"{d.strftime('%B')} {d.day}, {d.year}",
                f"{d.strftime('%b')} {d.day}, {d.year}",
                f"{d.strftime('%B')} {d.day} {d.year}",
                f"{d.strftime('%b')} {d.day} {d.year}"}


def _date_in_quote(value: str, quote: str) -> bool:
    q = " ".join(quote.casefold().split())
    return any(re.search(r"(?<![\w/.-])" + re.escape(v.casefold()) +
                         r"(?![\w/-]|\.[0-9])", q) for v in _date_variants(value))


def _range_in_quote(bounds: dict, quote: str, *, dates: bool = False) -> bool:
    """Two mentioned endpoints do not, by themselves, establish an interval."""
    starts = _date_variants(bounds.get("start")) if dates else {_text(bounds.get("start"))}
    ends = _date_variants(bounds.get("end")) if dates else {_text(bounds.get("end"))}
    if not starts or not ends or "" in starts or "" in ends:
        return False
    start = "(?:" + "|".join(re.escape(v.casefold()) for v in sorted(starts, key=len, reverse=True)) + ")"
    end = "(?:" + "|".join(re.escape(v.casefold()) for v in sorted(ends, key=len, reverse=True)) + ")"
    q = " ".join(quote.casefold().split())
    interval = r"(?<![a-z0-9])" + start + r"\s*(?:through|thru|to|[-–—]|\.\.)\s*" + end + r"(?![a-z0-9])"
    between = r"\bbetween\s+" + start + r"\s+and\s+" + end + r"(?![a-z0-9])"
    return bool(re.search(interval, q) or re.search(between, q))


def _lot_parts(value: str) -> tuple[str, str] | None:
    match = re.fullmatch(r"(.*?)(\d+)", value)
    return (match.group(1), match.group(2)) if match else None


def _valid_lot_range(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    a, b = _lot_parts(_text(value.get("start"))), _lot_parts(_text(value.get("end")))
    return bool(a and b and a[0] == b[0] and len(a[1]) == len(b[1]) and int(a[1]) <= int(b[1]))


def _lot_in_range(value: str, bounds: dict) -> bool:
    x, a, b = _lot_parts(value), _lot_parts(bounds["start"]), _lot_parts(bounds["end"])
    return bool(x and a and b and x[0] == a[0] and len(x[1]) == len(a[1])
                and int(a[1]) <= int(x[1]) <= int(b[1]))


def _shape_errors(scope: dict) -> list[str]:
    errors = []
    normalize = {"upcs": _upc, "package_sizes": _size}
    for field in ("notice_id", "product_name", "brand"):
        if not isinstance(scope.get(field), str):
            errors.append(f"{field} must be a string.")
    for field in ("upcs", "lots", "best_by_dates", "package_sizes"):
        values = scope.get(field, [])
        if not isinstance(values, list) or any(not isinstance(x, str) or not x.strip() for x in values):
            errors.append(f"{field} must be a list of non-empty strings.")
        elif len(values) != len({normalize.get(field, _text)(v) for v in values}):
            errors.append(f"{field} contains duplicate values.")
    if not isinstance(scope.get("scope_complete"), bool) or not isinstance(scope.get("all_lots"), bool):
        errors.append("scope_complete and all_lots must be booleans.")
    if isinstance(scope.get("upcs"), list) and any(not _upc(v) for v in scope["upcs"]):
        errors.append("A supplied UPC has an unsupported length or characters.")
    if isinstance(scope.get("best_by_dates"), list) and any(not _iso(v) for v in scope["best_by_dates"]):
        errors.append("best_by_dates must contain ISO YYYY-MM-DD dates.")
    if isinstance(scope.get("package_sizes"), list) and any(not _size(v) for v in scope["package_sizes"]):
        errors.append("package_sizes needs explicit supported mass quantities, such as '12 oz'.")
    if scope.get("lot_range") is not None and not _valid_lot_range(scope["lot_range"]):
        errors.append("lot_range needs ordered endpoints with the same prefix and numeric width.")
    bounds = scope.get("date_range")
    if bounds is not None and (not isinstance(bounds, dict) or not _iso(bounds.get("start"))
                               or not _iso(bounds.get("end")) or bounds["start"] > bounds["end"]):
        errors.append("date_range needs ordered ISO-date endpoints.")
    if scope.get("lots") and scope.get("lot_range"):
        errors.append("Use either enumerated lots or one lot range; a mixed union needs explicit review.")
    if scope.get("best_by_dates") and scope.get("date_range"):
        errors.append("Use either enumerated dates or one date range.")
    if scope.get("all_lots") and (scope.get("lots") or scope.get("lot_range")):
        errors.append("all_lots contradicts a restricted lot list or range.")
    return errors


def validate_scope(scope: dict, notice: dict) -> list[str]:
    """Reject malformed conditions and unsupported quotations.

    Passing these mechanical checks does not establish that extraction is
    complete or semantically correct. A manager reviews the scope separately.
    """
    if not isinstance(scope, dict) or not isinstance(notice, dict):
        return ["Scope and notice must be objects."]
    errors = _shape_errors(scope)
    if scope.get("notice_id") != notice.get("id"):
        errors.append("The scope does not refer to this notice.")
    source = notice.get("text", "")
    if not isinstance(source, str) or not source.strip():
        return errors + ["The original notice text is missing."]
    quotes: dict[str, list[str]] = {}
    evidence = scope.get("evidence", [])
    if not isinstance(evidence, list):
        return errors + ["evidence must be a list."]
    for item in evidence:
        if not isinstance(item, dict):
            errors.append("Each evidence item must be an object.")
            continue
        field, quote = item.get("field"), item.get("quote")
        if not isinstance(field, str) or field not in SCOPE_FIELDS:
            errors.append(f"Unknown evidence field: {field}.")
        if not isinstance(quote, str) or not quote.strip() or quote not in source:
            errors.append(f"Evidence for {field} is not a character-exact source quotation.")
        elif isinstance(field, str) and field in SCOPE_FIELDS:
            quotes.setdefault(field, []).append(quote)
    for field in ("product_name", "brand"):
        value = scope.get(field)
        if isinstance(value, str) and value and not any(re.search(r"(?<!\w)" + re.escape(_name(value)) + r"(?!\w)", _name(q))
                                                       for q in quotes.get(field, [])):
            errors.append(f"{field} is not supported by its evidence.")
    for field in ("upcs", "lots"):
        values = scope.get(field, [])
        if isinstance(values, list):
            for value in values:
                if isinstance(value, str) and not any(_contains_identifier(value, q, upc=field == "upcs") for q in quotes.get(field, [])):
                    errors.append(f"{field} value {value!r} lacks exact identifier evidence.")
    for value in scope.get("package_sizes", []) if isinstance(scope.get("package_sizes", []), list) else []:
        if not any(_size_in_quote(value, q) for q in quotes.get("package_sizes", [])):
            errors.append(f"Package size {value!r} lacks supported size evidence.")
    if _valid_lot_range(scope.get("lot_range")):
        for endpoint in ("start", "end"):
            value = scope["lot_range"][endpoint]
            if not any(_contains_identifier(value, q) for q in quotes.get("lot_range", [])):
                errors.append(f"lot_range {endpoint} lacks source evidence.")
        if not any(_range_in_quote(scope["lot_range"], q) for q in quotes.get("lot_range", [])):
            errors.append("lot_range needs an explicitly stated interval, not merely two enumerated lot codes.")
    dates = scope.get("best_by_dates", [])
    if isinstance(dates, list):
        for value in dates:
            if not any(_date_in_quote(value, q) for q in quotes.get("best_by_dates", [])):
                errors.append(f"Date {value!r} lacks supported date evidence.")
    if isinstance(scope.get("date_range"), dict):
        for endpoint in ("start", "end"):
            if not any(_date_in_quote(scope["date_range"].get(endpoint, ""), q) for q in quotes.get("date_range", [])):
                errors.append(f"date_range {endpoint} lacks source evidence.")
        if not any(_range_in_quote(scope["date_range"], q, dates=True) for q in quotes.get("date_range", [])):
            errors.append("date_range needs an explicitly stated interval, not merely two enumerated dates.")
    if scope.get("all_lots") and not quotes.get("all_lots"):
        errors.append("all_lots needs an explicit source quotation.")
    elif scope.get("all_lots") and not any(re.search(r"\ball\s+(?:production\s+)?(?:lots?|lot\s+codes?|batches?|date\s+codes?|dates?)\b", q, re.I)
                                            for q in quotes.get("all_lots", [])):
        errors.append("all_lots needs explicit all-lots/all-batches/date-codes wording.")
    return list(dict.fromkeys(errors))


def match_delivery(scope: dict, delivery: dict) -> dict:
    """Compare one delivery with one supplied scope; never infer physical safety."""
    if not isinstance(scope, dict) or not isinstance(delivery, dict):
        return {"status": "UNABLE", "label": STATUS_LABELS["UNABLE"],
                "reasons": ["Scope and delivery must be objects."], "missing_fields": ["recall_scope"],
                "evidence": [], "notice_id": None, "delivery_id": None}
    def result(status: str, reasons: list[str], missing: list[str] | None = None) -> dict:
        return {"status": status, "label": STATUS_LABELS[status], "reasons": reasons,
                "missing_fields": sorted(set(missing or [])),
                "evidence": deepcopy(scope.get("evidence", [])),
                "notice_id": scope.get("notice_id"), "delivery_id": delivery.get("id")}

    errors = _shape_errors(scope)
    if errors:
        return result("UNABLE", errors, ["recall_scope"])
    if delivery.get("conflicts"):
        return result("UNABLE", ["The receiving record contains unresolved conflicting observations."], ["identity"])
    has_applicability = any(scope.get(k) for k in (
        "all_lots", "lots", "lot_range", "best_by_dates", "date_range"))
    complete = scope["scope_complete"] and has_applicability
    required_upcs = [_upc(x) for x in scope.get("upcs", [])]
    raw_upc, observed_upc = _text(delivery.get("upc")), _upc(delivery.get("upc"))
    if raw_upc and not observed_upc:
        return result("UNABLE", ["The recorded UPC format cannot be interpreted reliably."], ["upc"])
    exact_brand = bool(_name(scope.get("brand")) and _name(scope.get("brand")) == _name(delivery.get("brand")))
    exact_name = bool(_name(scope.get("product_name")) and _name(scope.get("product_name")) == _name(delivery.get("product_name")))
    different_brand = bool(_name(scope.get("brand")) and _name(delivery.get("brand")) and not exact_brand)
    if required_upcs and observed_upc:
        if observed_upc not in required_upcs:
            if complete:
                return result("NO_MATCH", ["The recorded UPC is outside the complete supplied UPC list. This is scoped to this notice."])
            return result("UNABLE", ["The UPC differs, but an incomplete scope cannot establish exclusion."], ["recall_scope"])
        if different_brand:
            return result("UNABLE", ["The UPC matches but the recorded brand conflicts with the notice; inspect the label."], ["brand", "upc"])
        identity = True
    elif not required_upcs and exact_brand and exact_name:
        identity = True
    else:
        identity = False
        if different_brand and complete:
            return result("NO_MATCH", ["The explicitly recorded brand differs from the complete supplied single-brand scope."])
    missing = []
    if not identity:
        if required_upcs:
            missing.append("upc")
        else:
            missing.extend([field for field in ("brand", "product_name")
                            if _name(delivery.get(field)) != _name(scope.get(field)) or not _name(delivery.get(field))])
    reasons = []
    exclusions = []
    if scope.get("package_sizes"):
        size = _size(delivery.get("package_size"))
        sizes = [_size(value) for value in scope["package_sizes"]]
        if not size and not (required_upcs and observed_upc in required_upcs):
            missing.append("package_size")
        elif size and size not in sizes:
            if required_upcs and observed_upc in required_upcs:
                return result("UNABLE", ["The UPC matches but the observed package size contradicts the notice."], ["package_size", "upc"])
            exclusions.append("The observed package size is outside the complete supplied size list.")
    if scope.get("lots") or scope.get("lot_range"):
        lot = _text(delivery.get("lot"))
        if not lot:
            missing.append("lot")
        elif scope.get("lots") and lot not in scope["lots"]:
            exclusions.append("The observed lot is outside the complete enumerated lot list.")
        elif scope.get("lot_range") and not _lot_in_range(lot, scope["lot_range"]):
            exclusions.append("The observed lot is outside the explicitly supported lot range.")
    if scope.get("best_by_dates") or scope.get("date_range"):
        best_by = _iso(delivery.get("best_by"))
        if not best_by:
            missing.append("best_by")
        elif scope.get("best_by_dates") and best_by not in scope["best_by_dates"]:
            exclusions.append("The observed best-by date is outside the complete supplied date list.")
        elif scope.get("date_range") and not (scope["date_range"]["start"] <= best_by <= scope["date_range"]["end"]):
            exclusions.append("The observed best-by date is outside the supplied inclusive date range.")
    if exclusions and complete and identity:
        return result("NO_MATCH", exclusions)
    if not complete:
        missing.append("recall_scope")
        reasons.append("The supplied scope is incomplete; it cannot establish a final match or exclusion.")
    if not has_applicability:
        missing.append("recall_scope")
        reasons.append("The notice has no supported lot/date scope or explicit all-lots condition.")
    if missing:
        candidate = identity or exact_brand or exact_name or SequenceMatcher(None, _name(delivery.get("product_name")), _name(scope.get("product_name"))).ratio() >= 0.60
        reasons.append("Additional evidence is needed: " + ", ".join(sorted(set(missing))) + ".")
        return result("POSSIBLE" if candidate else "UNABLE", reasons, missing)
    if identity and complete:
        return result("MATCH", ["Observed product identity and every supplied lot/date condition match."])
    return result("UNABLE", ["Product identity cannot be established from the supplied records."], ["identity"])


def create_case(scenario: dict) -> dict:
    """Copy a synthetic scenario into mutable investigation state."""
    case = deepcopy(scenario)
    for key in ("kitchens", "recipes", "deliveries"):
        if not isinstance(case.get(key), list):
            raise ValueError(f"scenario.{key} must be a list.")
        ids = [x.get("id") for x in case[key]]
        if any(not x for x in ids) or len(set(ids)) != len(ids):
            raise ValueError(f"scenario.{key} needs unique non-empty identifiers.")
    for delivery in case["deliveries"]:
        delivery.setdefault("version", 1)
    case.update({"schema_version": 1, "revision": 1, "plans": {}, "tasks": [],
                 "assessments": {}, "audit": [], "scopes": [], "notices": [],
                 "scope_errors": {}, "scope_review_required": True, "source_versions": {}})
    _event(case, "case_created", "system", scenario_id=case.get("scenario_id", "demo"))
    return case


def assess_case(case: dict, scopes: list[dict], notices: list[dict]) -> dict:
    """Validate evidence, refresh assessments/tasks, and recompute dependent plans."""
    if not isinstance(scopes, list) or any(not isinstance(s, dict) or not _text(s.get("notice_id")) for s in scopes):
        raise ValueError("Scopes must be a list of objects with non-empty notice_id strings.")
    if not isinstance(notices, list) or any(not isinstance(n, dict) or not _text(n.get("id")) for n in notices):
        raise ValueError("Notices must be a list of objects with non-empty id strings.")
    if len({s["notice_id"] for s in scopes}) != len(scopes) or len({n["id"] for n in notices}) != len(notices):
        raise ValueError("Duplicate notice identifiers cannot be assessed unambiguously.")
    case["scopes"], case["notices"] = deepcopy(scopes), deepcopy(notices)
    lookup = {x["id"]: x for x in notices}
    case["scope_errors"] = {s["notice_id"]: validate_scope(s, lookup.get(s.get("notice_id"), {})) for s in scopes}
    case["scope_review_required"] = not scopes or any(s.get("reviewed") is not True for s in scopes)
    case["source_versions"] = {s["notice_id"]: _hash({"scope": s, "notice": lookup.get(s["notice_id"], {})})[:16] for s in scopes}
    prior_tasks = {t["id"]: t for t in case.get("tasks", [])}
    tasks, assessments = [], {}
    for delivery in case["deliveries"]:
        comparisons = []
        for scope in scopes:
            errors = case["scope_errors"].get(scope["notice_id"], [])
            if errors:
                comparison = {"status": "UNABLE", "label": STATUS_LABELS["UNABLE"], "reasons": errors,
                              "missing_fields": ["recall_scope"], "evidence": [],
                              "notice_id": scope["notice_id"], "delivery_id": delivery["id"]}
            else:
                comparison = match_delivery(scope, delivery)
            comparisons.append(comparison)
        rank = {"MATCH": 4, "POSSIBLE": 3, "UNABLE": 2, "NO_MATCH": 1}
        status = max((x["status"] for x in comparisons), key=lambda x: rank[x], default="UNABLE")
        missing = sorted({f for x in comparisons if x["status"] in {"POSSIBLE", "UNABLE"} for f in x["missing_fields"]})
        assessment = {"status": status, "label": STATUS_LABELS[status], "delivery_id": delivery["id"],
                      "missing_fields": missing, "comparisons": comparisons,
                      "reasons": list(dict.fromkeys(r for x in comparisons for r in x["reasons"]))}
        assessments[delivery["id"]] = assessment
        stock_fields = []
        if status == "NO_MATCH":
            try:
                _decimal(delivery.get("quantity"))
            except ValueError:
                stock_fields.append("quantity")
            if _conversion(delivery.get("unit"), delivery.get("unit")) is None:
                stock_fields.append("unit")
            if not _declared_names(delivery.get("allergens")):
                stock_fields.append("allergens")
            if delivery.get("metadata_complete") is not True:
                stock_fields.append("metadata_complete")
        if status in {"POSSIBLE", "UNABLE"} or stock_fields:
            labels = {"lot": "batch / lot number", "upc": "UPC on the package", "best_by": "best-by date (YYYY-MM-DD)",
                      "brand": "brand on the package", "product_name": "exact product name",
                      "package_size": "package size on the label",
                      "identity": "conflicting product identifiers", "recall_scope": "complete recall conditions"}
            fields = stock_fields or missing
            tasks.append({"id": "inspection-" + delivery["id"], "type": "INSPECTION", "status": "OPEN",
                          "delivery_id": delivery["id"], "kitchen_id": delivery["kitchen_id"],
                          "fields": fields, "instruction": "Inspect delivery " + delivery["id"] + ": record " +
                          ", ".join(labels.get(f, f) for f in (fields or ["identity"])) + ". Preserve the observed value exactly."})
    for scope in scopes:
        if scope.get("reviewed") is not True or case["scope_errors"].get(scope["notice_id"]):
            tasks.append({"id": "scope-" + scope["notice_id"], "type": "SCOPE_REVIEW", "status": "OPEN",
                          "notice_id": scope["notice_id"], "fields": ["recall_scope"],
                          "instruction": "Review extracted conditions against the original notice before operational approval."})
    current_ids = {t["id"] for t in tasks}
    for task_id, old in prior_tasks.items():
        if task_id not in current_ids:
            closed = deepcopy(old)
            closed.update({"status": "RESOLVED", "resolved_at": old.get("resolved_at") or _now()})
            tasks.append(closed)
    case["assessments"], case["tasks"] = assessments, tasks
    fingerprint = _hash({"sources": case["source_versions"], "deliveries": case["deliveries"]})
    if fingerprint != case.get("assessment_fingerprint"):
        case["revision"] += 1
        case["assessment_fingerprint"] = fingerprint
        _event(case, "assessments_updated", "system", revision=case["revision"])
    pending = list(case["plans"].values())
    if not pending:
        pending = case.get("menus", [])
    for plan in pending:
        propose_plan(case, plan["kitchen_id"], plan["recipe_id"], plan["servings"], actor="system")
    return case


def apply_reviewed_scope(case: dict, draft: dict, notice: dict, actor: str) -> dict:
    """Activate an explicitly reviewed extraction and reassess in one operation."""
    from .foundry_adapter import validate_extraction

    actor = _text(actor)
    if not actor:
        raise ValueError("Enter the manager who reviewed the recall criteria.")
    errors = validate_extraction(draft, notice)
    if errors:
        raise ValueError("The draft must pass evidence validation before application.")
    if draft["scope_complete"] is not True:
        raise ValueError("The extraction is incomplete. Resolve the recall criteria before applying it.")
    notice_id = notice["id"]
    active_notice = next((n for n in case["notices"] if n["id"] == notice_id), None)
    if active_notice != notice:
        raise ValueError("The source snapshot changed. Review a fresh extraction.")
    active = next((s for s in case["scopes"] if s["notice_id"] == notice_id), None)
    draft_digest = _hash(draft)
    if active and active.get("review", {}).get("draft_sha256") == draft_digest:
        return case
    reviewed = {**deepcopy(draft), "reviewed": True, "review": {
        "actor": actor, "at": _now(), "draft_sha256": draft_digest,
        "source_sha256": _hash(notice), "origin": "foundry_extraction",
    }}
    scopes = [s for s in case["scopes"] if s["notice_id"] != notice_id] + [reviewed]
    updated = deepcopy(case)
    _event(updated, "scope_reviewed", actor, notice_id=notice_id,
           draft_sha256=draft_digest, source_sha256=_hash(notice))
    assess_case(updated, scopes, updated["notices"])
    case.update(updated)
    return case


def inspect_delivery(case: dict, delivery_id: str, fields: dict, actor: str, *, correction: bool = False) -> dict:
    """Add observations. Replacing a known value requires correction=True."""
    if not _text(actor):
        raise ValueError("An actor name is required for an inspection.")
    if not fields or set(fields) - INSPECTION_FIELDS:
        raise ValueError("Supply supported inspection fields only.")
    record = next((d for d in case["deliveries"] if d["id"] == delivery_id), None)
    if record is None:
        raise ValueError("Unknown delivery.")
    replacement = deepcopy(record)
    changes = {}
    for field, value in fields.items():
        if field in {"upc", "lot", "brand", "product_name", "unit", "best_by", "package_size"}:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} must be an observed non-empty string.")
            value = value.strip()
        if field == "upc" and not _upc(value):
            raise ValueError("UPC must contain 8, 12, 13 or 14 digits; leading zeroes are significant.")
        if field == "best_by" and not _iso(value):
            raise ValueError("best_by must be a valid YYYY-MM-DD date.")
        if field == "package_size" and not _size(value):
            raise ValueError("package_size needs an explicit supported mass quantity, such as '12 oz'.")
        if field == "quantity":
            # Retain decimal precision and avoid overflow through a float cast.
            value = str(_decimal(value))
        if field == "unit" and _conversion(value, value) is None:
            raise ValueError("Use a supported stock unit: g, kg, ml, l, unit or each.")
        if field == "allergens" and not _declared_names(value):
            raise ValueError("allergens must be a list of declared ingredient/allergen names.")
        if field == "metadata_complete" and not isinstance(value, bool):
            raise ValueError("metadata_complete must be a boolean.")
        old = record.get(field)
        if field == "quantity" and isinstance(old, (int, float, str)) and not isinstance(old, bool):
            try:
                if _decimal(old) == _decimal(value):
                    continue
            except ValueError:
                pass
        if old not in (None, "") and old != value and not correction:
            raise ValueError(f"{field} already has an observation. Confirm an explicit correction instead of silently overwriting it.")
        if old != value:
            changes[field] = {"before": old, "after": value}
            replacement[field] = value
    if not changes:
        return case
    replacement["version"] = int(record.get("version", 1)) + 1
    record.clear()
    record.update(replacement)
    _event(case, "inspection_recorded", actor, delivery_id=delivery_id, correction=correction, changes=changes)
    return assess_case(case, case["scopes"], case["notices"])


def _conversion(from_unit: str, to_unit: str) -> Decimal | None:
    units = {"g": ("mass", Decimal(1)), "kg": ("mass", Decimal(1000)),
             "ml": ("volume", Decimal(1)), "l": ("volume", Decimal(1000)),
             "unit": ("count", Decimal(1)), "each": ("count", Decimal(1))}
    from_unit, to_unit = _name(from_unit), _name(to_unit)
    a, b = units.get(from_unit), units.get(to_unit)
    return a[1] / b[1] if a and b and a[0] == b[0] else None


def _declared_names(value: Any) -> bool:
    return isinstance(value, list) and all(_text(name) for name in value)


def _plan_inputs(case: dict, kitchen: dict, recipe: dict, servings: int) -> dict:
    ingredients = recipe.get("ingredients")
    ingredient_ids = {i.get("ingredient_id") for i in ingredients if isinstance(i, dict) and isinstance(i.get("ingredient_id"), str)} if isinstance(ingredients, list) else set()
    stocks = [d for d in case["deliveries"] if d["kitchen_id"] == kitchen["id"] and d["ingredient_id"] in ingredient_ids]
    return {"recipe": recipe, "kitchen": kitchen, "servings": servings,
            "relevant_inventory": stocks, "sources": case.get("source_versions", {}),
            "assessments": {d["id"]: case["assessments"].get(d["id"], {}) for d in stocks},
            "scope_review_required": case.get("scope_review_required", True)}


def propose_plan(case: dict, kitchen_id: str, recipe_id: str, servings: int, actor: str = "system") -> dict:
    """Store a checked draft without reserving or decrementing physical stock."""
    if isinstance(servings, bool) or not isinstance(servings, int) or servings <= 0:
        raise ValueError("servings must be a positive integer.")
    kitchen = next((x for x in case["kitchens"] if x["id"] == kitchen_id), None)
    recipe = next((x for x in case["recipes"] if x["id"] == recipe_id), None)
    if kitchen is None or recipe is None:
        raise ValueError("Unknown kitchen or recipe.")
    issues, requirements, allocations = [], [], []
    declared_allergens = kitchen.get("restricted_allergens")
    declared_ingredients = kitchen.get("restricted_ingredients")
    if not _declared_names(declared_allergens) or not _declared_names(declared_ingredients):
        issues.append("The kitchen's declared restrictions are missing or malformed.")
    restricted_allergens = {_name(x) for x in declared_allergens} if _declared_names(declared_allergens) else set()
    restricted_ingredients = {_name(x) for x in declared_ingredients} if _declared_names(declared_ingredients) else set()
    ingredients = recipe.get("ingredients")
    if recipe.get("metadata_complete") is not True or not isinstance(ingredients, list) or not ingredients:
        issues.append("The recipe ingredient manifest is incomplete.")
    if not _declared_names(recipe.get("allergens")):
        issues.append("The recipe declared-allergen list is missing.")
    elif restricted_allergens & {_name(a) for a in recipe["allergens"]}:
        issues.append("The recipe contains an explicitly restricted declared allergen.")
    if case.get("scope_review_required", True):
        issues.append("A manager must review the recall scope before approving this plan.")
    if any(case.get("scope_errors", {}).values()):
        issues.append("Recall evidence validation has unresolved problems.")
    # Aggregate duplicate ingredient lines so the same stock cannot be spent twice.
    demands: dict[tuple[str, str], Decimal] = {}
    for ingredient in ingredients if isinstance(ingredients, list) else []:
        if not isinstance(ingredient, dict):
            issues.append("A recipe ingredient record is malformed.")
            continue
        ingredient_id, unit = ingredient.get("ingredient_id"), ingredient.get("unit", "")
        if not _text(ingredient_id) or _conversion(unit, unit) is None:
            issues.append("A recipe ingredient lacks its identifier or a supported unit.")
            continue
        if ingredient.get("metadata_complete") is not True or not _declared_names(ingredient.get("allergens")):
            issues.append(f"Ingredient metadata is incomplete for {ingredient_id}.")
        elif restricted_allergens & {_name(x) for x in ingredient["allergens"]}:
            issues.append(f"Ingredient {ingredient_id} declares a restricted allergen.")
        if _name(ingredient_id) in restricted_ingredients:
            issues.append(f"Ingredient {ingredient_id} is explicitly restricted for this kitchen.")
        try:
            amount = _decimal(ingredient.get("quantity_per_serving")) * servings
            if amount <= 0:
                raise ValueError("Zero quantity")
        except ValueError:
            issues.append(f"Invalid per-serving quantity for {ingredient_id}.")
            continue
        # Use a common unit if the same ingredient is expressed in g and kg.
        same = next((key for key in demands if key[0] == ingredient_id and _conversion(unit, key[1]) is not None), None)
        if same:
            demands[same] += amount * _conversion(unit, same[1])
        else:
            demands[(ingredient_id, unit)] = amount
    for (ingredient_id, unit), required in demands.items():
        available = Decimal(0)
        eligible = []
        stock_rows = [d for d in case["deliveries"] if d["kitchen_id"] == kitchen_id and d["ingredient_id"] == ingredient_id]
        for record in stock_rows:
            if case["assessments"].get(record["id"], {}).get("status") != "NO_MATCH":
                continue
            if record.get("metadata_complete") is not True or not _declared_names(record.get("allergens")):
                issues.append(f"Delivery {record['id']} has incomplete ingredient metadata.")
                continue
            if restricted_allergens & {_name(a) for a in record["allergens"]}:
                continue
            multiplier = _conversion(record.get("unit", ""), unit)
            if multiplier is None:
                issues.append(f"Delivery {record['id']} has an incompatible quantity unit.")
                continue
            try:
                amount = _decimal(record.get("quantity")) * multiplier
            except ValueError:
                issues.append(f"Delivery {record['id']} has an invalid quantity.")
                continue
            available += amount
            eligible.append((record, amount, multiplier))
        shortage = max(required - available, Decimal(0))
        requirements.append({"ingredient_id": ingredient_id, "unit": unit, "required": float(required),
                             "available": float(available), "shortage": float(shortage)})
        if shortage:
            issues.append(f"Shortage: {ingredient_id} needs {required} {unit}; only {available} {unit} passes the recorded checks.")
        remaining = required
        for record, amount, multiplier in sorted(eligible, key=lambda row: row[0]["id"]):
            used = min(remaining, amount)
            if used > 0:
                allocations.append({"delivery_id": record["id"], "ingredient_id": ingredient_id,
                                    "quantity": float(used / multiplier), "unit": record["unit"],
                                    "delivery_version": record.get("version", 1)})
                remaining -= used
    fingerprint = _hash(_plan_inputs(case, kitchen, recipe, servings))
    old = case["plans"].get(kitchen_id)
    unchanged = old and old.get("input_fingerprint") == fingerprint
    plan = {"kitchen_id": kitchen_id, "recipe_id": recipe_id, "recipe_name": recipe["name"],
            "servings": servings, "status": "BLOCKED" if issues else "READY_FOR_REVIEW",
            "issues": list(dict.fromkeys(issues)), "requirements": requirements, "allocations": allocations,
            "version": old["version"] if unchanged else (old["version"] + 1 if old else 1),
            "input_fingerprint": fingerprint, "source_versions": deepcopy(case.get("source_versions", {})),
            "approval": deepcopy(old.get("approval")) if unchanged else None,
            "approval_history": deepcopy(old.get("approval_history", [])) if old else [],
            "limitations": "Checks cover recorded quantities and declared ingredient constraints only; no physical-food or full nutrition certification."}
    if old and old.get("approval") and not unchanged:
        invalidated = deepcopy(old["approval"])
        invalidated.update({"status": "INVALIDATED", "invalidated_at": _now(),
                            "reason": "Relevant inputs or the plan changed."})
        plan["approval_history"].append(invalidated)
        _event(case, "approval_invalidated", "system", kitchen_id=kitchen_id,
               previous_version=old["version"], new_version=plan["version"])
    case["plans"][kitchen_id] = plan
    if not unchanged:
        _event(case, "plan_proposed", actor, kitchen_id=kitchen_id, recipe_id=recipe_id,
               version=plan["version"], status=plan["status"])
    return plan


def candidate_plans(case: dict, kitchen_id: str, servings: int) -> list[dict]:
    """Check predefined alternatives without changing the case or approvals."""
    return [propose_plan(deepcopy(case), kitchen_id, recipe["id"], servings)
            for recipe in case["recipes"]]


def approve_plan(case: dict, kitchen_id: str, actor: str, *,
                 expected_fingerprint: str | None = None) -> dict:
    if not _text(actor):
        raise ValueError("A manager name is required for approval.")
    # Reassess first so an altered observation cannot reuse a cached NO_MATCH.
    assess_case(case, case["scopes"], case["notices"])
    prior = case["plans"].get(kitchen_id)
    if not prior:
        raise ValueError("No draft plan exists for this kitchen.")
    plan = propose_plan(case, kitchen_id, prior["recipe_id"], prior["servings"], actor="system")
    if expected_fingerprint is not None and plan["input_fingerprint"] != expected_fingerprint:
        raise ValueError("The draft changed. Review the latest plan before approving.")
    if plan["status"] != "READY_FOR_REVIEW":
        raise ValueError("The draft is blocked: " + "; ".join(plan["issues"]))
    if plan["approval"]:
        return deepcopy(plan["approval"])
    approval = {"status": "APPROVED", "actor": actor.strip(), "at": _now(),
                "plan_version": plan["version"], "input_fingerprint": plan["input_fingerprint"],
                "source_versions": deepcopy(plan["source_versions"]),
                "recipe_version": next(r for r in case["recipes"] if r["id"] == plan["recipe_id"]).get("version", 1),
                "constraint_version": next(k for k in case["kitchens"] if k["id"] == kitchen_id).get("constraint_version", 1),
                "inventory_versions": {a["delivery_id"]: a["delivery_version"] for a in plan["allocations"]}}
    plan["approval"] = approval
    _event(case, "plan_approved", actor, kitchen_id=kitchen_id, plan_version=plan["version"])
    return approval
