<?php
// Одноразовый экспорт WordPress/WooCommerce для переноса в PostgreSQL.
// Запуск на сервере: wp --path=/var/www/veranda-wp --allow-root eval-file export_wp.php > export.json
$out = ['pages' => [], 'products' => [], 'orders' => [], 'media' => []];
foreach (get_posts(['post_type' => 'page', 'post_status' => 'publish', 'posts_per_page' => -1]) as $post) {
    $out['pages'][] = [
        'wp_id' => (int) $post->ID,
        'slug' => $post->post_name,
        'title' => $post->post_title,
        'html' => apply_filters('the_content', $post->post_content),
        'raw_content' => $post->post_content,
    ];
}
foreach (get_posts(['post_type' => 'product', 'post_status' => 'publish', 'posts_per_page' => -1, 'fields' => 'ids']) as $id) {
    $post = get_post($id);
    $product = wc_get_product($id);
    if (!$post || !$product) continue;
    $photos = [];
    foreach (array_merge([$product->get_image_id()], $product->get_gallery_image_ids()) as $attachment_id) {
        if ($attachment_id && ($url = wp_get_attachment_url($attachment_id))) $photos[] = $url;
    }
    $out['products'][] = [
        'wp_id' => (int) $id,
        'slug' => $post->post_name,
        'title' => $post->post_title,
        'description_html' => apply_filters('the_content', $post->post_content),
        'short_description' => $post->post_excerpt,
        'sku' => $product->get_sku('edit'),
        'category' => (string) get_post_meta($id, '_veranda_category', true),
        'brand' => (string) get_post_meta($id, '_veranda_brand', true),
        'model' => (string) get_post_meta($id, '_veranda_model', true),
        'regular_price' => (float) $product->get_regular_price('edit'),
        'price_known' => get_post_meta($id, '_veranda_price_known', true) === 'yes',
        'price_at' => (int) get_post_meta($id, '_veranda_price_at', true),
        'manual' => get_post_meta($id, '_veranda_manual', true) === 'yes',
        'photos' => array_values(array_unique($photos)),
    ];
}
foreach (wc_get_orders(['limit' => -1, 'return' => 'objects']) as $order) {
    $items = [];
    foreach ($order->get_items() as $item) {
        $items[] = ['product_id' => $item->get_product_id(), 'name' => $item->get_name(),
            'quantity' => $item->get_quantity(), 'total' => $item->get_total()];
    }
    $out['orders'][] = [
        'wp_id' => $order->get_id(), 'status' => $order->get_status(),
        'created_at' => $order->get_date_created() ? $order->get_date_created()->date('c') : null,
        'total' => $order->get_total(), 'name' => trim($order->get_billing_first_name().' '.$order->get_billing_last_name()),
        'phone' => $order->get_billing_phone(), 'items' => $items,
    ];
}
foreach (get_posts(['post_type' => 'attachment', 'post_status' => 'inherit', 'posts_per_page' => -1, 'fields' => 'ids']) as $id) {
    $out['media'][] = ['wp_id' => (int) $id, 'url' => wp_get_attachment_url($id),
        'relative_path' => get_post_meta($id, '_wp_attached_file', true)];
}
echo wp_json_encode($out, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
