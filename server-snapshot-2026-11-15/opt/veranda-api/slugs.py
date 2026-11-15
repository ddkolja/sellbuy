"""Латинские адреса каталога. Кириллицы в ссылках не бывает.

Разделы и бренды переводятся по рукописной таблице, а не автотранслитом:
ссылка должна быть вечной, поэтому правка названия раздела не должна её менять.
"""
import re

SECTION_SLUGS = {
    'Телефоны': 'smartfony',
    'Планшеты': 'planshety',
    'Ноутбуки': 'noutbuki',
    'Наушники': 'naushniki',
    'Часы': 'smart_chasy',
    'Чехлы': 'chekhly',
    'Фототехника': 'foto_i_video',
    'Красота': 'krasota',
    'Акустика': 'akustika',
    'Умные колонки': 'umnye_kolonki',
    'Умные очки': 'umnye_ochki',
    'Консоли': 'konsoli',
    'Пылесосы': 'pylesosy',
    'LEGO': 'lego',
}

BRAND_SLUGS = {
    'Яндекс': 'yandex',
    'Сбер': 'sber',
    'ВК': 'vk',
}

_TRANSLIT = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'e',
    'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm',
    'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u',
    'ф': 'f', 'х': 'kh', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'shch',
    'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya',
}


def slugify(value: str) -> str:
    """Любое название → латинский адрес: нижний регистр, подчёркивания."""
    text = ''.join(_TRANSLIT.get(char, char) for char in (value or '').casefold())
    text = re.sub(r'[^a-z0-9]+', '_', text)
    return text.strip('_')


def section_slug(name: str) -> str:
    return SECTION_SLUGS.get(name) or slugify(name)


def brand_slug(name: str) -> str:
    return BRAND_SLUGS.get(name) or slugify(name)


def model_slug(name: str) -> str:
    return slugify(name)


def variant_slug(name: str) -> str:
    return slugify(name)
