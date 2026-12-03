<?php
/** Read-only audit of published case gallery provenance and file health. */
$ids = get_posts(['post_type'=>'product','post_status'=>'publish','numberposts'=>-1,
                  'meta_key'=>'_veranda_category','meta_value'=>'Чехлы','fields'=>'ids']);
$stats = ['cases'=>count($ids),'official'=>0,'multi_photo'=>0,'excel_visible'=>0,
          'unpictured'=>0,'missing_files'=>0,'samples'=>[]];
foreach ($ids as $id) {
    $product = wc_get_product($id);
    $imageIds = array_merge([(int)$product->get_image_id()],
                            array_map('intval', $product->get_gallery_image_ids()));
    $imageIds = array_values(array_filter(array_unique($imageIds)));
    if (!$imageIds) { $stats['unpictured']++; continue; }
    $path = get_post_meta($imageIds[0], '_wp_attached_file', true);
    if (str_starts_with($path, 'veranda-cases/')) $stats['excel_visible']++;
    if (str_starts_with($path, 'veranda-official-cases/')) {
        $stats['official']++;
        if (count($imageIds) > 1) $stats['multi_photo']++;
        if (count($stats['samples']) < 5) $stats['samples'][] = [
            'url'=>get_permalink($id),'photos'=>count($imageIds),
            'source'=>$product->get_meta('_veranda_case_image_source')];
    }
    foreach ($imageIds as $imageId) {
        if (!is_file(get_attached_file($imageId))) $stats['missing_files']++;
    }
}
WP_CLI::log(json_encode($stats, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES));
if ($stats['excel_visible'] || $stats['missing_files']) WP_CLI::error('Published case images need repair');
