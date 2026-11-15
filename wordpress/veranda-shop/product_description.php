<?php
/** Product copy built only from the exact catalogue variant and verified model facts. */
defined('ABSPATH') || exit;

function veranda_product_description($category, $brand, $model, $variant_name) {
    $details = [];
    $details['Модель'] = $model;
    $variant = str_starts_with($variant_name, $model)
        ? trim(substr($variant_name, strlen($model))) : $variant_name;
    if ($variant !== '') $details[$category === 'Чехлы' ? 'Наименование поставщика' : 'Исполнение'] = $variant;

    if ($category === 'Телефоны' || $category === 'Планшеты') {
        if (preg_match('/\b(?:\d+\/)?(?:128|256|512|1024|2048)\s?(?:GB|ГБ)|\b[12]\s?(?:TB|ТБ)/iu', $variant, $m)) {
            $details['Память'] = $m[0];
        }
        if (preg_match('/\b(?:SIM\s*\+\s*eSIM|eSIM|Dual SIM|nano-SIM|Cellular|Wi-Fi)\b/iu', $variant, $m)) {
            $details[$category === 'Планшеты' ? 'Подключение' : 'SIM'] = $m[0];
        }
    } elseif ($category === 'Ноутбуки') {
        if (preg_match('/\b\d+\s?GB\s?RAM\b/iu', $variant, $m)) $details['Оперативная память'] = $m[0];
        if (preg_match('/\b(?:\d+\s?TB|\d+\s?GB)(?!\s?RAM)\b/iu', $variant, $m)) $details['Накопитель'] = $m[0];
    }

    $facts = [
        'iPhone 17' => 'Дисплей Super Retina XDR 6,3″ с ProMotion до 120 Гц; чип A19.',
        'iPhone 17 Pro' => 'Чип A19 Pro и система из трёх камер по 48 Мп.',
        'iPhone 17 Pro Max' => 'Чип A19 Pro и система из трёх камер по 48 Мп.',
        'MacBook Air 13 M5' => 'Ноутбук с чипом M5, экраном 13″, разъёмом MagSafe и двумя портами Thunderbolt 4.',
        'MacBook Air 15 M5' => 'Ноутбук с чипом M5, экраном 15″, разъёмом MagSafe и двумя портами Thunderbolt 4.',
        'iPad Air 11 M4' => 'Планшет с чипом M4 и экраном 11″.',
        'iPad Air 13 M4' => 'Планшет с чипом M4 и экраном 13″.',
        'Galaxy S26 FE' => 'Экран Dynamic AMOLED 2X 6,7″ с частотой до 120 Гц; основная камера 50 Мп.',
        'Яндекс Станция Стрит' => 'Портативная умная колонка с Алисой: мощность 30 Вт, защита от воды и пыли IP67, подключение по Wi‑Fi и Bluetooth.',
        'Nintendo Switch 2' => 'Игровая консоль с портативным, настольным и ТВ-режимами. В комплекте два контроллера Joy‑Con 2.',
        'Marshall Emberton III' => 'Портативная колонка с защитой IP67 и автономной работой более 32 часов.',
        'DJI Mic 3' => 'Беспроводная микрофонная система с записью 32-bit float и адаптивной регулировкой усиления. Состав комплекта зависит от выбранного варианта.',
        'JBL PartyBox 330' => 'Портативная акустика мощностью 280 Вт со световыми эффектами, защитой IPX4 и автономной работой до 18 часов.',
    ];
    $lead = $category === 'Чехлы'
        ? 'Чехол '. $brand.'. Точный вариант и совместимость указаны ниже.'
        : $brand.' '.$model.'. '.($facts[$model] ?? 'Комплектация указана для конкретного варианта ниже.');
    $html = '<p>'.esc_html($lead).'</p><ul>';
    foreach ($details as $label => $value) {
        $html .= '<li><strong>'.esc_html($label).':</strong> '.esc_html($value).'</li>';
    }
    $html .= '</ul><p>Перед покупкой менеджер подтвердит актуальную цену и наличие.</p>';
    return $html;
}
