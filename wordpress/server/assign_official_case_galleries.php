<?php
/** Replace spreadsheet case images with exact-SKU galleries from manufacturer sites. */
$catalog = json_decode(file_get_contents('/root/pricebot/case_catalog.json'), true);
$manifest = json_decode(file_get_contents('/opt/veranda-shop/official-case-images/manifest.json'), true);
if (($catalog['source_chat_id'] ?? null) !== -1001751022775 ||
    ($manifest['schema_version'] ?? null) !== 1 || count($manifest['items'] ?? []) < 100) {
    WP_CLI::error('Missing approved catalog or official gallery manifest');
}
require_once ABSPATH . 'wp-admin/includes/image.php';
$upload = wp_upload_dir();
$folder = $upload['basedir'] . '/veranda-official-cases';
if (!is_dir($folder) && !wp_mkdir_p($folder)) WP_CLI::error('Cannot create official case upload directory');
@chown($folder, 'www-data'); @chgrp($folder, 'www-data'); @chmod($folder, 0755);
$root = '/opt/veranda-shop/official-case-images';
$byFile = [];
$assigned = 0; $galleries = 0; $removedWorkbook = 0; $missing = 0; $errors = [];

function official_case_attachment($image, $productId, $item, $folder, $root, &$byFile) {
    global $wpdb;
    $filename = $image['file'] ?? '';
    if (!preg_match('/^[a-f0-9]{24}\.(jpg|png|webp)$/', $filename)) return 0;
    if (isset($byFile[$filename])) return $byFile[$filename];
    $source = $root . '/' . $filename;
    if (!is_file($source)) return 0;
    $destination = $folder . '/' . $filename;
    if (!is_file($destination) && !copy($source, $destination)) return 0;
    @chown($destination, 'www-data'); @chgrp($destination, 'www-data'); @chmod($destination, 0644);
    $relative = 'veranda-official-cases/' . $filename;
    $existing = $wpdb->get_var($wpdb->prepare(
        "SELECT post_id FROM {$wpdb->postmeta} WHERE meta_key='_wp_attached_file' AND meta_value=%s LIMIT 1", $relative));
    if ($existing) { $id = (int)$existing; }
    else {
        $id = wp_insert_attachment([
            'post_mime_type' => wp_check_filetype($filename)['type'],
            'post_title' => $item['brand'] . ' ' . $item['sku'],
            'post_content' => 'Источник: ' . esc_url_raw($item['source_product_url']),
            'post_status' => 'inherit',
        ], $destination, $productId);
        if (is_wp_error($id) || !$id) return 0;
        $metadata = wp_generate_attachment_metadata($id, $destination);
        if ($metadata) wp_update_attachment_metadata($id, $metadata);
        update_post_meta($id, '_veranda_image_source', esc_url_raw($item['source_product_url']));
    }
    $byFile[$filename] = (int)$id;
    return (int)$id;
}

foreach ($catalog['groups'] as $group) {
    foreach ($group['variants'] as $variant) {
        $name = $variant['name'];
        $sku = 'VB-' . substr(hash('sha256', 'Чехлы|' . $group['brand'] . '|' . $group['model'] . '|' . $name), 0, 20);
        $id = wc_get_product_id_by_sku($sku);
        if (!$id) { $missing++; continue; }
        $product = wc_get_product($id);
        $item = $manifest['items'][$variant['supplier_sku']] ?? null;
        $brandDomains = ['Benks'=>'www.benks.com','Uniq'=>'www.uniqcreation.com',
                         'Vaja'=>'www.vajacases.com','UAG'=>'uagthailand.com',
                         'Pitaka'=>'ipitaka.ru'];
        if ($item && $item['brand'] === $group['brand'] && $item['name'] === $name &&
            isset($brandDomains[$group['brand']]) &&
            parse_url($item['source_product_url'], PHP_URL_HOST) === $brandDomains[$group['brand']]) {
            $ids = [];
            foreach (array_slice($item['images'], 0, 5) as $image) {
                $aid = official_case_attachment($image, $id, $item, $folder, $root, $byFile);
                if ($aid && !in_array($aid, $ids, true)) $ids[] = $aid;
            }
            if ($ids) {
                $galleryIds = array_slice($ids, 1);
                if ((int)$product->get_image_id() === $ids[0] &&
                    array_map('intval', $product->get_gallery_image_ids()) === $galleryIds &&
                    $product->get_meta('_veranda_case_image_source') === $item['source_product_url']) {
                    $assigned++;
                    if (count($ids) > 1) $galleries++;
                    continue;
                }
                $product->set_image_id($ids[0]);
                $product->set_gallery_image_ids($galleryIds);
                $product->update_meta_data('_veranda_case_image_source', $item['source_product_url']);
                $product->save();
                $assigned++;
                if (count($ids) > 1) $galleries++;
                continue;
            }
            $errors[] = 'No valid files for ' . $variant['supplier_sku'];
        }
        // Old Excel photos must never remain visible after this migration.
        $thumb = (int)$product->get_image_id();
        $attached = $thumb ? get_post_meta($thumb, '_wp_attached_file', true) : '';
        if (str_starts_with($attached, 'veranda-cases/')) {
            $product->set_image_id(0);
            $product->set_gallery_image_ids([]);
            $product->delete_meta_data('_veranda_case_image_source');
            $product->save();
            $removedWorkbook++;
        }
    }
}
WP_CLI::log("official_cases={$assigned} multi_photo={$galleries} workbook_photos_removed={$removedWorkbook} missing_products={$missing} errors=".count($errors));
foreach (array_slice($errors, 0, 10) as $error) WP_CLI::warning($error);
if ($missing || $errors) WP_CLI::error('Official case gallery assignment incomplete');
