<?php
// Read-only audit: wp --path=/var/www/veranda-wp eval-file audit_media.php
$groups = [];
foreach (get_posts(['post_type'=>'product','post_status'=>'publish','numberposts'=>-1,'fields'=>'ids']) as $id) {
    $model = (string) get_post_meta($id, '_veranda_model', true);
    $category = (string) get_post_meta($id, '_veranda_category', true);
    $brand = (string) get_post_meta($id, '_veranda_brand', true);
    $key = "$category | $brand | $model";
    if (!isset($groups[$key])) $groups[$key] = ['count'=>0,'images'=>0,'generic'=>0,'sample'=>''];
    $groups[$key]['count']++;
    if (has_post_thumbnail($id)) $groups[$key]['images']++;
    $description = (string) get_post_field('post_content', $id);
    if (str_starts_with($description, 'Точная конфигурация:')) $groups[$key]['generic']++;
    if (!$groups[$key]['sample']) $groups[$key]['sample'] = get_the_title($id);
}
ksort($groups);
foreach ($groups as $key=>$stats) {
    printf("%s | %d products | %d photos | %d generic | %s\n",
        $key,$stats['count'],$stats['images'],$stats['generic'],$stats['sample']);
}
