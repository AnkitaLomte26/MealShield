"""Conservative regex extraction baseline; never loads reference scopes or labels.

This is a deliberately inspectable starting baseline, not a food-recall parser
for unrestricted production use. Unrecognized structures remain incomplete.
"""
from __future__ import annotations

import re
from datetime import datetime


def _date(value: str) -> str | None:
    value = value.strip().replace('.', '/')
    for fmt in ('%m/%d/%Y', '%m/%d/%y', '%Y-%m-%d'):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def extract_baseline(notice: dict) -> dict:
    text = notice['text']
    result = dict(notice_id=notice['id'], product_name='', brand='', upcs=[],
                  lots=[], lot_range=None, best_by_dates=[], date_range=None,
                  package_sizes=[], all_lots=False, scope_complete=False,
                  evidence=[], notes=['Regex baseline; no reference scope or expected label used.'])

    def add(field: str, quote: str) -> None:
        entry = {'field': field, 'quote': quote}
        if entry not in result['evidence']:
            result['evidence'].append(entry)

    brand_patterns = [
        r'\b(?P<value>[A-Z][A-Za-z0-9&\'-]*)[ -]branded\b',
        r'\b(?P<value>[A-Z][A-Za-z0-9&\'-]*(?: [A-Z][A-Za-z0-9&\'-]*){0,3}) brand\b',
        r'\b[Bb]rand(?: [Nn]ame)?\s*[:|]\s*(?P<value>[^\n|,]{2,50})',
    ]
    for pattern in brand_patterns:
        match = re.search(pattern, text)
        if match:
            result['brand'] = match.group('value').strip()
            add('brand', match.group(0))
            break

    name_patterns = [
        r'\b(?:packages|bags|boxes) of (?P<value>[^\n.]{3,90})',
        r'\brecalling all lots of (?:their |the )?(?P<value>[^\n.]{3,90}?)(?=\s+\d)',
        r'\b[Pp]roduct(?: [Nn]ame| [Dd]escription)?\s*[:|]\s*(?P<value>[^\n|]{3,100})',
        r'\b(?:recalling|recall of)\s+(?:its |the )?(?P<value>[^\n.]{3,100}?)(?=\s+(?:because|due|with)|[,.])',
        r'\b(?P<value>[A-Z][A-Za-z -]{2,65})\s+with\s+(?:a )?(?:best|lot|UPC)',
    ]
    for pattern in name_patterns:
        match = re.search(pattern, text)
        if match:
            result['product_name'] = match.group('value').strip(' "\'')
            add('product_name', match.group(0))
            break

    # A UPC is recognized only in a labelled context; zeros are retained.
    for match in re.finditer(r'\bUPC(?:\s+(?:code|number))?\s*[:#]?\s*([0-9][0-9 \-]{6,24}[0-9])', text, re.I):
        value = re.sub(r'[^0-9]', '', match.group(1))
        if len(value) in (8, 12, 13, 14):
            result['upcs'].append(value)
            add('upcs', match.group(0))
    result['upcs'] = list(dict.fromkeys(result['upcs']))

    lot_pattern = r'\b(?:lot(?:\s*(?:codes?|numbers?))?|batch(?:\s*numbers?)?)(?:\s*[:#]\s*|\s+)([^\n.;]{1,160})'
    for match in re.finditer(lot_pattern, text, re.I):
        fragment = match.group(1)
        range_match = re.search(r'\b(\d{4,12})\s*(?:through|to|[–—])\s*(\d{4,12})\b', fragment, re.I)
        if range_match and len(range_match[1]) == len(range_match[2]):
            result['lot_range'] = {'start': range_match[1], 'end': range_match[2]}
            add('lot_range', match.group(0))
            continue
        # Stop before a different criterion starts; do not consume a date as a lot.
        fragment = re.split(r'\b(?:best|expir|use.by|UPC|sold|distributed)\b', fragment, flags=re.I)[0]
        values = re.findall(r'\b(?=[A-Z0-9-]*\d)[A-Z][A-Z0-9-]{2,18}\b|\b\d{5,12}\b', fragment)
        if values:
            result['lots'].extend(values)
            add('lots', match.group(0))
    result['lots'] = list(dict.fromkeys(result['lots']))

    date_token = r'(?:\d{1,2}[/.]\d{1,2}[/.]\d{2,4}|\d{4}-\d{2}-\d{2})'
    for match in re.finditer(r'\b(?:best[ -]?(?:if used )?by|use[ -]?by|expir(?:ation|y|es)?)(?:\s+dates?)?\s*[:]?\s*([^\n.;]{1,140})', text, re.I):
        fragment = match.group(1)
        range_match = re.search('(' + date_token + r')\s*(?:through|to|[–—])\s*(' + date_token + ')', fragment, re.I)
        if range_match:
            start, end = _date(range_match[1]), _date(range_match[2])
            if start and end:
                result['date_range'] = {'start': start, 'end': end}
                add('date_range', match.group(0))
        else:
            dates = [_date(v) for v in re.findall(date_token, fragment)]
            result['best_by_dates'].extend(v for v in dates if v)
            if any(dates):
                add('best_by_dates', match.group(0))
    result['best_by_dates'] = list(dict.fromkeys(result['best_by_dates']))
    all_lots = re.search(r'\ball (?:lots|lot numbers|production codes)\b', text, re.I)
    if all_lots:
        result['all_lots'] = True
        add('all_lots', all_lots.group(0))
    for match in re.finditer(r'\b\d+(?:\.\d+)?[ -]*(?:oz\.?|ounce|lb\.?|pound)(?:s)?\b', text, re.I):
        value = match.group(0)
        if value not in result['package_sizes']:
            result['package_sizes'].append(value)
            add('package_sizes', value)

    # This is a proposed completeness flag, not verified semantics. The model
    # comparator receives the same contract, and both require operational review.
    identity = bool(result['upcs'] or (result['brand'] and result['product_name']))
    boundary = any(result[key] for key in ('lots', 'lot_range', 'best_by_dates', 'date_range', 'all_lots'))
    result['scope_complete'] = bool(identity and boundary)
    result['notes'].append('Completeness is a parser proposal. Review all applicability conditions before operational use.')
    return result
