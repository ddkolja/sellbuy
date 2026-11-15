"""Publication decision for an explicit, small site assortment."""
from datetime import datetime
from zoneinfo import ZoneInfo
from pricing import calculate_site


def publication(model_id, family, buy_price, confirmed_at, policy, now=None):
    selected = policy['selected_model_ids']
    if len(selected) > policy['max_models']:
        raise ValueError('Превышен лимит моделей')
    if model_id not in selected or family not in policy['families']:
        return {'visible': False, 'purchasable': False, 'reason': 'not_selected'}
    if policy['mode'] == 'catalog_without_prices':
        return {'visible': True, 'purchasable': False, 'price': None, 'reason': 'catalog_only'}
    if policy['mode'] != 'sales':
        raise ValueError('Неизвестный режим сайта')
    tz = ZoneInfo(policy['freshness']['timezone'])
    now = now or datetime.now(tz)
    if now.tzinfo is None:
        raise ValueError('Требуется часовой пояс текущего времени')
    try:
        stamp = datetime.fromisoformat(confirmed_at)
        fresh = (stamp.tzinfo is not None and stamp <= now and
                 stamp.astimezone(tz).date() == now.astimezone(tz).date())
    except (ValueError, TypeError):
        fresh = False
    if not fresh:
        return {'visible': False, 'purchasable': False, 'reason': 'no_fresh_price'}
    pricing = policy['pricing']
    markup = pricing['markup_rub'].get(family)
    if markup is None:
        return {'visible': False, 'purchasable': False, 'reason': 'markup_not_configured'}
    try:
        result = calculate_site(buy_price, markup, pricing['tax'], pricing['bank'], pricing['rounding_rub'])
    except (ValueError, ArithmeticError):
        return {'visible': False, 'purchasable': False, 'reason': 'invalid_price'}
    # Fresh supplier price is not a stock reservation; checkout must revalidate stock.
    return {'visible': True, 'purchasable': True, 'price': result['site_price'], 'calculation': result}
