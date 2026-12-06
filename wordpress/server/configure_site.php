<?php
// Run with: wp --path=/var/www/veranda-wp eval-file configure_site.php
function veranda_page($slug, $title, $content) {
    $existing = get_page_by_path($slug);
    $data = ['post_type'=>'page','post_status'=>'publish','post_name'=>$slug,'post_title'=>$title,'post_content'=>$content];
    if ($existing) $data['ID']=$existing->ID;
    return wp_insert_post($data);
}
$home=veranda_page('home','Главная','');
$catalog=veranda_page('catalog','Каталог','[veranda_catalog]');
$request=veranda_page('request','Корзина и заявка','[veranda_quote]');
$about=veranda_page('about','О магазине Veranda BY',file_get_contents(__DIR__.'/about-content.html'));
$contacts=veranda_page('contacts','Контакты','<p><strong>Адрес:</strong> Москва, Багратионовский проезд, 7к3, ТЦ «Горбушкин двор», 1 этаж, павильон B1-039.</p><p><strong>Телефон:</strong> <a href="tel:+79030002848">+7 903 000 28 48</a></p>');
update_option('show_on_front','page');
update_option('page_on_front',$home);
update_option('woocommerce_cart_page_id',$request);
update_option('woocommerce_shop_page_id',$catalog);
update_option('blog_public',0);
update_option('admin_email','ddkolja@gmail.com');
$admins=get_users(['role'=>'administrator']);
foreach ($admins as $admin) {
    if ($admin->user_login === 'veranda_admin') wp_update_user(['ID'=>$admin->ID,'user_email'=>'ddkolja@gmail.com']);
}
wp_trash_post(2); // WordPress sample page.
echo "home=$home catalog=$catalog request=$request about=$about contacts=$contacts\n";
