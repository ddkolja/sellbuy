<?php
if (!defined('ABSPATH') || !class_exists('WC_Product_Simple')) { exit(1); }
$category = term_exists('games', 'product_cat');
if (!$category) {
    $category = wp_insert_term('Игры', 'product_cat', ['slug' => 'games']);
}
if (is_wp_error($category)) { WP_CLI::error($category->get_error_message()); }
$category_id = is_array($category) ? (int)$category['term_id'] : (int)$category;
$official = 'https://support.rockstargames.com/articles/4QfG4FmZCf5W1gS8jy4UVT/grand-theft-auto-vi-platform-editions-and-versions';
$items = [
    [
        'sku' => 'VB-GTA6-PS5-EU-CODE',
        'name' => 'Grand Theft Auto VI — PS5 Standard Edition, Европа (код в коробке)',
        'platform' => 'PlayStation 5',
        'region' => 'Европа',
        'note' => 'Код активируется на совместимом европейском аккаунте PlayStation Network. Регион аккаунта нужно проверить перед покупкой.',
    ],
    [
        'sku' => 'VB-GTA6-PS5-UAE-CODE',
        'name' => 'Grand Theft Auto VI — PS5 Standard Edition, ОАЭ/Саудовская Аравия (код в коробке)',
        'platform' => 'PlayStation 5',
        'region' => 'ОАЭ и Саудовская Аравия',
        'note' => 'Для активации нужен аккаунт PlayStation Network соответствующего региона. Подбор или создание аккаунта не входит в цену игры.',
    ],
    [
        'sku' => 'VB-GTA6-XBOX-CODE',
        'name' => 'Grand Theft Auto VI — Xbox Series X|S Standard Edition (код в коробке)',
        'platform' => 'Xbox Series X|S',
        'region' => 'Без региональной привязки кода по данным Rockstar',
        'note' => 'Код предназначен для цифровой загрузки игры на Xbox Series X|S.',
    ],
];
foreach ($items as $item) {
    $id = wc_get_product_id_by_sku($item['sku']);
    $product = $id ? wc_get_product($id) : new WC_Product_Simple();
    if (!$product) { WP_CLI::error('Cannot load product '.$item['sku']); }
    $description = '<p>Grand Theft Auto VI, стандартное издание для '.esc_html($item['platform']).'. В коробке находится код для загрузки игры; диска нет.</p>'
        .'<ul><li><strong>Платформа:</strong> '.esc_html($item['platform']).'</li>'
        .'<li><strong>Издание:</strong> Standard Edition</li>'
        .'<li><strong>Регион:</strong> '.esc_html($item['region']).'</li>'
        .'<li><strong>Формат:</strong> код в коробке</li></ul>'
        .'<p>'.esc_html($item['note']).'</p>'
        .'<p>Актуальную цену и наличие подтвердит менеджер. <a href="'.esc_url($official).'">Данные об изданиях и кодах — Rockstar Games</a>.</p>';
    $product->set_name($item['name']);
    $product->set_sku($item['sku']);
    $product->set_status('publish');
    $product->set_catalog_visibility('visible');
    $product->set_description($description);
    $product->set_regular_price('0');
    $product->set_price('0');
    $product->set_manage_stock(false);
    $product->set_stock_status('instock');
    $product->update_meta_data('_veranda_managed', 'yes');
    $product->update_meta_data('_veranda_manual', 'yes');
    $product->update_meta_data('_veranda_category', 'Игры');
    $product->update_meta_data('_veranda_brand', 'Rockstar Games');
    $product->update_meta_data('_veranda_model', 'Grand Theft Auto VI');
    $product->update_meta_data('_veranda_price_known', 'no');
    $product->update_meta_data('_veranda_price_at', 0);
    $saved_id = $product->save();
    wp_set_object_terms($saved_id, [$category_id], 'product_cat', false);
    WP_CLI::log($saved_id.' '.$item['name']);
}
delete_transient('veranda_catalog_directory');
update_option('veranda_catalog_cache_generation', (string) microtime(true), false);
