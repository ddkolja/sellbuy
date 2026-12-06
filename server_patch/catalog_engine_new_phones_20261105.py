"""Stable catalog plus automatically discovered models with validated SKUs.

The launch list keeps historical button indexes stable. A newly supported phone
appears as soon as its exact configuration rules exist in variant_catalog;
unrecognized supplier text can never publish a model or a price on its own.
"""

import json
from pathlib import Path
from case_catalog import case_groups

from variant_catalog import (
    APPLE_COLORS, APPLE_STORAGE, PHONE_COLORS, PHONE_CONFIGS, get_variants,
)


def validated_phone_models():
    for model in APPLE_STORAGE:
        if model in APPLE_COLORS:
            yield ('Телефоны', 'Apple', model)
    for model in PHONE_CONFIGS:
        if model in PHONE_COLORS:
            if model.startswith('Google Pixel'):
                brand = 'Google'
            elif model.startswith(('Poco ', 'Xiaomi ', 'Redmi ')):
                brand = 'Xiaomi'
            else:
                brand = 'Samsung'
            yield ('Телефоны', brand, model)


def catalog_positions(policy_path: str | Path):
    policy = json.loads(Path(policy_path).read_text(encoding='utf-8'))
    base = [tuple(row) for row in policy['positions']
            if isinstance(row, list) and len(row) == 3]
    positions = list(dict.fromkeys(base + case_groups()))
    known = set(positions)
    for position in validated_phone_models():
        if position not in known and get_variants(*position):
            positions.append(position)
            known.add(position)
    return positions
