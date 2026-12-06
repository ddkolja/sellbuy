<?php
// Run with WP-CLI after copying verified manufacturer assets to /opt/veranda-shop/images.
require_once ABSPATH.'wp-admin/includes/image.php';
$dir='/opt/veranda-shop/images';
$map=json_decode(file_get_contents($dir.'/mapping.json'),true);
if (!is_array($map)) { fwrite(STDERR,"Invalid mapping\n"); exit(1); }
$assigned=0;
foreach ($map as $model=>$colors) {
    $products=get_posts(['post_type'=>'product','post_status'=>'publish','numberposts'=>-1,
      'meta_key'=>'_veranda_model','meta_value'=>$model,'fields'=>'ids']);
    foreach ($colors as $color=>$item) {
        $filename=$item['file'];
        $existing=get_posts(['post_type'=>'attachment','post_status'=>'inherit','numberposts'=>1,
          'meta_key'=>'_veranda_image_filename','meta_value'=>$filename,'fields'=>'ids']);
        if ($existing) { $attachment_id=$existing[0]; }
        else {
            $source=$dir.'/'.$filename;
            $uploads=wp_upload_dir();
            $target=$uploads['path'].'/'.$filename;
            if (!copy($source,$target)) { fwrite(STDERR,"Copy failed: $filename\n"); continue; }
            $attachment_id=wp_insert_attachment(['post_mime_type'=>wp_check_filetype($filename)['type'],
              'post_title'=>$model.' '.ucwords(str_replace('-',' ',$color)),
              'post_content'=>'Изображение товара. Источник: '.$item['source'],
              'post_status'=>'inherit'], $target);
            wp_update_attachment_metadata($attachment_id, wp_generate_attachment_metadata($attachment_id,$target));
            update_post_meta($attachment_id,'_veranda_image_filename',$filename);
            update_post_meta($attachment_id,'_veranda_image_source',$item['source']);
            update_post_meta($attachment_id,'_wp_attachment_image_alt',$model.' '.ucwords(str_replace('-',' ',$color)));
        }
        $tokens=$item['match'] ?? [str_replace('-',' ',$color)];
        foreach ($products as $id) {
            $title=get_the_title($id);
            foreach ($tokens as $token) {
                if (stripos($title,$token)===false) continue 2;
            }
            set_post_thumbnail($id,$attachment_id);
            $assigned++;
        }
    }
}
echo "assigned=$assigned\n";
