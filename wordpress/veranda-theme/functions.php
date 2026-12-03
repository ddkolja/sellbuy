<?php
defined('ABSPATH') || exit;
add_action('after_setup_theme', function () {
    add_theme_support('woocommerce');
    add_theme_support('post-thumbnails');
    add_theme_support('title-tag');
});
add_action('wp_enqueue_scripts', function () {
    wp_enqueue_style('veranda-style', get_stylesheet_uri(), [], (string) filemtime(get_stylesheet_directory().'/style.css'));
    wp_enqueue_style('veranda-editorial', get_template_directory_uri().'/editorial.css', ['veranda-style'], (string) filemtime(get_template_directory().'/editorial.css'));
    wp_enqueue_style('veranda-v2', get_template_directory_uri().'/v2.css', ['veranda-editorial'], (string) filemtime(get_template_directory().'/v2.css'));
    wp_enqueue_style('veranda-relaunch', get_template_directory_uri().'/relaunch.css', ['veranda-v2'], (string) filemtime(get_template_directory().'/relaunch.css'));
    wp_enqueue_script('veranda-main', get_template_directory_uri().'/main.js', [], (string) filemtime(get_template_directory().'/main.js'), true);
    if (function_exists('veranda_sales_window_open') && veranda_sales_window_open()) {
        $close = (new DateTimeImmutable('today 19:00', new DateTimeZone('Europe/Moscow')))->getTimestamp();
        wp_add_inline_script('veranda-main', 'window.verandaPriceCloseAt='.wp_json_encode($close).';', 'before');
    }
});
add_filter('woocommerce_enable_order_notes_field', '__return_false');
add_filter('wc_product_sku_enabled', function ($enabled) {
    return is_admin() ? $enabled : false;
});

// Original vector illustrations for browsing categories. Product pages use their own real images.
function veranda_category_illustration($category) {
    $art = [
        'Телефоны' => '<rect x="63" y="16" width="86" height="152" rx="17" fill="#304841" transform="rotate(-13 106 92)"/><rect x="68" y="22" width="76" height="139" rx="12" fill="#8fa89c" transform="rotate(-13 106 92)"/><circle cx="91" cy="44" r="10" fill="#263c37"/><circle cx="113" cy="39" r="10" fill="#263c37"/><rect x="129" y="15" width="78" height="150" rx="16" fill="#1b2c29" transform="rotate(12 168 90)"/><rect x="135" y="23" width="66" height="132" rx="10" fill="#d3dccf" transform="rotate(12 168 90)"/><path d="M151 46c20 19 24 48 36 71" stroke="#8fa89c" stroke-width="3" fill="none"/>',
        'Наушники' => '<path d="M67 105V78a53 53 0 0 1 106 0v27" fill="none" stroke="#294138" stroke-width="20" stroke-linecap="round"/><rect x="47" y="92" width="31" height="59" rx="14" fill="#1f302b"/><rect x="162" y="92" width="31" height="59" rx="14" fill="#1f302b"/><rect x="54" y="101" width="18" height="41" rx="8" fill="#b9c9b9"/><rect x="168" y="101" width="18" height="41" rx="8" fill="#b9c9b9"/>',
        'Ноутбуки' => '<path d="M52 35h139a8 8 0 0 1 8 8v90H44V43a8 8 0 0 1 8-8Z" fill="#263b35"/><path d="M54 45h135v78H54z" fill="#aebfb0"/><path d="M87 45h102v78H54Z" fill="#dbe4d8" opacity=".55"/><path d="M29 134h186l-13 15H42Z" fill="#8c9d90"/><path d="M96 135h55l-4 6h-47Z" fill="#dbe5d7"/>',
        'Планшеты' => '<rect x="55" y="23" width="128" height="143" rx="12" fill="#243a33" transform="rotate(-8 119 94)"/><rect x="63" y="31" width="112" height="127" rx="5" fill="#c9d7c8" transform="rotate(-8 119 94)"/><path d="M71 134 155 51M87 158l88-85" stroke="#8baba0" stroke-width="5" opacity=".65"/><circle cx="119" cy="153" r="2.4" fill="#e9e5d7"/>',
        'Часы' => '<rect x="99" y="7" width="44" height="54" rx="15" fill="#6b8475"/><rect x="99" y="126" width="44" height="54" rx="15" fill="#6b8475"/><rect x="73" y="50" width="96" height="89" rx="29" fill="#293e37"/><rect x="81" y="58" width="80" height="73" rx="22" fill="#d5dfcf"/><circle cx="121" cy="95" r="21" fill="none" stroke="#6d9a80" stroke-width="7"/><path d="m121 95 12-15m-12 15-10-7" stroke="#223d33" stroke-width="5" stroke-linecap="round"/>',
        'Чехлы' => '<rect x="48" y="24" width="83" height="143" rx="20" fill="#304b3e" transform="rotate(-15 89 95)"/><rect x="56" y="30" width="68" height="129" rx="14" fill="#9fb99e" transform="rotate(-15 89 95)"/><circle cx="81" cy="54" r="15" fill="#355a48"/><rect x="122" y="22" width="83" height="143" rx="20" fill="#b0906d" transform="rotate(12 164 94)"/><rect x="131" y="31" width="65" height="126" rx="13" fill="#ead9bd" transform="rotate(12 164 94)"/><circle cx="150" cy="53" r="14" fill="#b0906d"/>',
        'Фототехника' => '<rect x="40" y="67" width="160" height="94" rx="17" fill="#304841"/><path d="M74 67 88 49h52l14 18" fill="#647f6e"/><circle cx="121" cy="112" r="36" fill="#172923"/><circle cx="121" cy="112" r="27" fill="#8fae9f"/><circle cx="121" cy="112" r="18" fill="#293d39"/><circle cx="176" cy="85" r="5" fill="#dce7d5"/>',
        'Акустика' => '<rect x="73" y="29" width="94" height="143" rx="23" fill="#2c4038"/><rect x="80" y="36" width="80" height="129" rx="18" fill="#607b68"/><circle cx="120" cy="86" r="26" fill="#23382f"/><circle cx="120" cy="86" r="12" fill="#b8cbb7"/><circle cx="120" cy="137" r="14" fill="#253b32"/><circle cx="120" cy="137" r="5" fill="#b8cbb7"/>',
        'Умные колонки' => '<path d="M86 48q34-18 68 0l8 91q-42 24-84 0Z" fill="#536c60"/><ellipse cx="120" cy="48" rx="34" ry="13" fill="#273e34"/><ellipse cx="120" cy="136" rx="42" ry="13" fill="#394f42"/><path d="M95 82c16 10 34 10 50 0" stroke="#a9c9b4" stroke-width="6" fill="none" stroke-linecap="round"/>',
        'Консоли' => '<rect x="57" y="62" width="126" height="78" rx="14" fill="#293d38"/><rect x="78" y="68" width="84" height="65" rx="5" fill="#b6cdbd"/><rect x="45" y="55" width="29" height="93" rx="14" fill="#9caf9f"/><rect x="167" y="55" width="29" height="93" rx="14" fill="#9caf9f"/><circle cx="59" cy="83" r="6" fill="#263e35"/><path d="M52 115h14m-7-7v14" stroke="#263e35" stroke-width="4"/><circle cx="181" cy="95" r="4" fill="#263e35"/>',
        'Красота' => '<path d="M66 73q-1-32 35-32h33q22 0 22 20v29H80q-14 0-14-17Z" fill="#536e5f"/><rect x="113" y="82" width="24" height="88" rx="10" fill="#b0c3af"/><path d="M155 53h40v24h-40Z" fill="#294137"/><path d="M76 57h60" stroke="#d8e5d4" stroke-width="5" stroke-linecap="round"/>',
        'Пылесосы' => '<path d="M76 22 165 133" stroke="#6f8975" stroke-width="11" stroke-linecap="round"/><circle cx="166" cy="133" r="23" fill="#2d463b"/><circle cx="166" cy="133" r="10" fill="#a5beac"/><path d="M59 19h30l20 23-20 23-30-14Z" fill="#294139"/><path d="M158 153v19H88" stroke="#294139" stroke-width="12" stroke-linecap="round" fill="none"/>',
    ];
    $content = $art[$category] ?? '<circle cx="120" cy="92" r="61" fill="#63816a"/>';
    return '<svg class="category-art" viewBox="0 0 240 185" aria-hidden="true" focusable="false" xmlns="http://www.w3.org/2000/svg"><ellipse cx="124" cy="155" rx="78" ry="12" fill="#334a3c" opacity=".09"/>'.$content.'</svg>';
}

// Customer-facing messenger links can be changed without editing the theme.
add_action('admin_init', function () {
    foreach (['veranda_contact_telegram', 'veranda_contact_whatsapp', 'veranda_contact_viber'] as $option) {
        register_setting('veranda_contacts', $option, [
            'type' => 'string',
            'sanitize_callback' => function ($value) {
                $value = esc_url_raw(trim((string)$value), ['https']);
                return wp_parse_url($value, PHP_URL_SCHEME) === 'https' ? $value : '';
            },
            'default' => $option === 'veranda_contact_telegram' ? 'https://t.me/veranda_by39' : '',
        ]);
    }
});
add_action('admin_menu', function () {
    add_options_page('Связь Veranda', 'Связь Veranda', 'manage_options', 'veranda-contacts', function () {
        $fields = [
            'veranda_contact_telegram' => 'Telegram',
            'veranda_contact_whatsapp' => 'WhatsApp',
            'veranda_contact_viber' => 'Viber',
        ]; ?>
        <div class="wrap"><h1>Кнопка связи Veranda</h1><p>Пустая ссылка скрывает мессенджер. Укажите прямую ссылку на чат с менеджером.</p>
        <form action="options.php" method="post"><?php settings_fields('veranda_contacts'); ?>
          <table class="form-table" role="presentation"><?php foreach ($fields as $option => $label): ?>
            <tr><th scope="row"><label for="<?php echo esc_attr($option); ?>"><?php echo esc_html($label); ?></label></th>
            <td><input id="<?php echo esc_attr($option); ?>" name="<?php echo esc_attr($option); ?>" type="url" class="regular-text" value="<?php echo esc_attr(get_option($option, $option === 'veranda_contact_telegram' ? 'https://t.me/veranda_by39' : '')); ?>" placeholder="https://"></td></tr>
          <?php endforeach; ?></table><?php submit_button('Сохранить'); ?></form></div>
    <?php });
});
