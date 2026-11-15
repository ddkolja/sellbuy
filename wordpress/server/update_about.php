<?php
// Run with: wp --path=/var/www/veranda-wp eval-file update_about.php
$content = file_get_contents(__DIR__ . '/about-content.html');
if ($content === false || trim($content) === '') {
    throw new RuntimeException('About content missing');
}
$page = get_page_by_path('about');
if (!$page) {
    throw new RuntimeException('About page missing');
}
$result = wp_update_post([
    'ID' => $page->ID,
    'post_title' => 'О магазине Veranda BY',
    'post_content' => $content,
    'post_status' => 'publish',
], true);
if (is_wp_error($result)) {
    throw new RuntimeException($result->get_error_message());
}
echo "Updated about page $result\n";
