<?php
defined('ABSPATH') || exit;
add_action('after_setup_theme', function () {
    add_theme_support('woocommerce');
    add_theme_support('post-thumbnails');
    add_theme_support('title-tag');
});
add_action('wp_enqueue_scripts', function () {
    wp_enqueue_style('veranda-style', get_stylesheet_uri(), [], (string) filemtime(get_stylesheet_directory().'/style.css'));
    wp_enqueue_script('veranda-main', get_template_directory_uri().'/main.js', [], '0.1.0', true);
});
add_filter('woocommerce_enable_order_notes_field', '__return_false');
// WooCommerce needs its internal SKU to match products during catalogue sync,
// but the generated identifier should never be shown to shoppers.
add_filter('wc_product_sku_enabled', '__return_false');
