"""API gövdelerinin tek noktadan denetimi."""

import math
import re

SYMBOL = re.compile(r'[A-Z0-9]{1,20}')
MAX_ITEMS = 50
MAX_NUMBER = 1e12

NUMBERS = {
    'amount', 'size', 'leverage', 'entry_price', 'margin', 'total_balance', 'account_balance',
    'max_loss_percentage', 'stop_loss_price', 'take_profit_price', 'number_of_positions',
}
OPTIONAL_NUMBERS = {'price', 'current_price', 'stop_loss_percentage'}
CHOICES = {
    'side': {'Buy', 'Sell'},
    'risk_tolerance': {'conservative', 'moderate', 'aggressive'},
    'risk_profile': {'conservative', 'balanced', 'aggressive'},
}


def _number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and 0 <= value <= MAX_NUMBER and math.isfinite(value))


def check_body(body):
    """Geçersizse ValueError. Bilinmeyen alanlar kabul edilmez."""
    if not isinstance(body, dict):
        raise ValueError('İstek gövdesi JSON nesnesi olmalı.')
    for key, value in body.items():
        if key in NUMBERS or key in OPTIONAL_NUMBERS:
            ok = _number(value) or (value is None and key in OPTIONAL_NUMBERS)
        elif key == 'symbol':
            ok = isinstance(value, str) and SYMBOL.fullmatch(value.upper())
        elif key in CHOICES:
            ok = isinstance(value, str) and value in CHOICES[key]
        elif key in ('api_key', 'api_secret'):
            ok = isinstance(value, str) and len(value) <= 200
        elif key in ('portfolio', 'positions'):
            ok = isinstance(value, list) and len(value) <= MAX_ITEMS
            for item in value if ok else ():
                check_body(item)
                if 'symbol' not in item:
                    raise ValueError('Coin sembolü eksik.')
        elif key == 'position':
            ok = isinstance(value, dict)
            if ok:
                check_body(value)
        else:
            ok = False
        if not ok:
            raise ValueError(f'Geçersiz değer: {key}')
