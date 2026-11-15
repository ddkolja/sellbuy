"""Summarize shadow parser discrepancies without exposing supplier post text."""

import json
import sys
from collections import Counter
from pathlib import Path


def summarize(path: Path):
    latest = {}
    if path.exists():
        with path.open(encoding='utf-8') as stream:
            for line in stream:
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                latest[item['event_id']] = item
    counts = Counter()
    mismatches = []
    for item in latest.values():
        counts['messages'] += 1
        counts['python_candidates'] += item['python_price_count']
        counts['go_candidates'] += item['go_price_count']
        counts['matched_variants'] += item.get('matched_variant_count', 0)
        if item['same_price_multiset']:
            counts['price_match'] += 1
        if item.get('same_variant_multiset'):
            counts['variant_match'] += 1
        if not item.get('same_variant_multiset'):
            mismatches.append({
                'chat_id': item['chat_id'],
                'message_id': item['message_id'],
                'event_id': item['event_id'],
                'python_candidates': item['python_price_count'],
                'go_candidates': item['go_price_count'],
            })
    return {'counts': dict(counts), 'mismatches': mismatches[:20]}


if __name__ == '__main__':
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/var/lib/sellbuy-go-shadow/results.jsonl')
    print(json.dumps(summarize(path), ensure_ascii=False, indent=2))
