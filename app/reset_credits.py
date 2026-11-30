"""Read-only reset credits from the account rate-limits response."""

from collections import Counter
from datetime import datetime
import time


def format_local_time(stamp, include_year=False):
    pattern = '%Y/%m/%d %H:%M' if include_year else '%m/%d %H:%M'
    return datetime.fromtimestamp(stamp).strftime(pattern)


def parse_reset_credits(result):
    summary = result.get('rateLimitResetCredits') if isinstance(result, dict) else None
    count = summary.get('availableCount') if isinstance(summary, dict) else None
    if type(count) is not int or count < 0:
        return None

    seen = set()
    deadlines = []
    non_expiring = 0
    rows = summary.get('credits')
    for item in rows if isinstance(rows, list) else ():
        if not isinstance(item, dict) or item.get('status') != 'available':
            continue
        identifier = item.get('id')
        if not isinstance(identifier, str) or not identifier or identifier in seen:
            continue
        seen.add(identifier)
        stamp = item.get('expiresAt')
        if 'expiresAt' in item and stamp is None:
            non_expiring += 1
            continue
        if type(stamp) not in (int, float) or stamp <= 0:
            continue
        try:
            format_local_time(stamp)
        except (OSError, OverflowError, ValueError):
            continue
        deadlines.append(stamp)

    dated = tuple(sorted(deadlines)[:count])
    return {
        'count': count,
        'deadlines': dated,
        'non_expiring': min(non_expiring, count - len(dated)),
    }


def credit_view(credits, now=None):
    """Keep the reported total when expiry details are incomplete."""
    if credits is None:
        return {'count': None, 'groups': (), 'non_expiring': 0, 'without_expiry': 0, 'next_change': None}
    now = time.time() if now is None else now
    deadlines = credits['deadlines']
    future = tuple(stamp for stamp in deadlines if stamp > now)
    non_expiring = credits['non_expiring']
    without_expiry = credits['count'] - len(deadlines) - non_expiring
    return {
        'count': len(future) + non_expiring + without_expiry,
        'groups': tuple(Counter(future).items()),
        'non_expiring': non_expiring,
        'without_expiry': without_expiry,
        'next_change': future[0] if future else None,
    }


def expiry_lines(balance, *, include_year=False):
    lines = []
    for stamp, amount in balance['groups']:
        line = f'{format_local_time(stamp, include_year)} 到期'
        lines.append(f'{line} ×{amount}' if amount > 1 else line)
    if balance['non_expiring']:
        lines.append(f"无到期限制 ×{balance['non_expiring']}")
    if balance['without_expiry']:
        lines.append(f"到期时间未返回 ×{balance['without_expiry']}")
    return lines
