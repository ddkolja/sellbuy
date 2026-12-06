<?php
/**
 * Plugin Name: Veranda Shop
 * Description: Exact price-bot catalog and Telegram quote checkout for Veranda BY.
 * Version: 0.1.0
 */
defined('ABSPATH') || exit;
require_once __DIR__.'/product_description.php';

add_action('template_redirect', function () {
    if (function_exists('is_checkout') && is_checkout() && !is_order_received_page()) {
        wp_safe_redirect(home_url('/request/'));
        exit;
    }
    if (is_page('cart')) {
        wp_safe_redirect(home_url('/request/'));
        exit;
    }
});
add_action('wp', function () {
    if (function_exists('is_page') && is_page('request')) {
        remove_action('woocommerce_proceed_to_checkout', 'woocommerce_button_proceed_to_checkout', 20);
    }
});
add_filter('woocommerce_return_to_shop_redirect', function () {
    return home_url('/catalog/');
});

add_action('template_redirect', function () {
    if (is_front_page() || is_page(['catalog', 'request']) || (function_exists('is_product') && is_product())) {
        header('Cache-Control: private, no-store, max-age=0');
    }
});

function veranda_sales_window_open($timestamp = null) {
    $now = (new DateTimeImmutable('@'.($timestamp ?? time())))->setTimezone(new DateTimeZone('Europe/Moscow'));
    $minutes = (int)$now->format('G') * 60 + (int)$now->format('i');
    return $minutes >= 10 * 60 + 30 && $minutes < 19 * 60 + 30;
}

function veranda_fresh_price($product, $timestamp = null) {
    $timestamp = $timestamp ?? time();
    $at = (int) $product->get_meta('_veranda_price_at');
    $moscow = new DateTimeZone('Europe/Moscow');
    $quote_day = $at > 0 ? (new DateTimeImmutable('@'.$at))->setTimezone($moscow)->format('Y-m-d') : '';
    $today = (new DateTimeImmutable('@'.$timestamp))->setTimezone($moscow)->format('Y-m-d');
    return veranda_sales_window_open($timestamp)
        && $at <= $timestamp
        && $quote_day === $today
        && $product->get_meta('_veranda_price_known') === 'yes';
}

add_filter('woocommerce_get_price_html', function ($html, $product) {
    if ($product->get_meta('_veranda_managed') !== 'yes') return $html;
    if (veranda_fresh_price($product)) return '<span class="veranda-price">'.wc_price($product->get_regular_price()).'</span>';
    $url = add_query_arg('add-to-cart', $product->get_id(), home_url('/request/'));
    return '<a class="veranda-ask-link" href="'.esc_url($url).'">Узнать цену ↗</a>';
}, 20, 2);

add_action('woocommerce_single_product_summary', function () {
    global $product;
    if (!$product || $product->get_meta('_veranda_managed') !== 'yes') return;
    if (veranda_fresh_price($product)) echo '<p class="veranda-stock-status">В наличии <small>Цена и наличие подтверждаются перед покупкой</small></p>';
}, 11);
add_filter('woocommerce_product_single_add_to_cart_text', function ($text) {
    global $product;
    return $product && $product->get_meta('_veranda_managed') === 'yes' && !veranda_fresh_price($product) ? 'Узнать цену' : $text;
});
add_filter('woocommerce_add_to_cart_redirect', function ($url) {
    if (empty($_REQUEST['add-to-cart'])) return $url;
    $product = wc_get_product(absint($_REQUEST['add-to-cart']));
    return $product && $product->get_meta('_veranda_managed') === 'yes' && !veranda_fresh_price($product) ? home_url('/request/') : $url;
});

add_filter('woocommerce_product_get_price', function ($price, $product) {
    if ($product->get_meta('_veranda_managed') !== 'yes') return $price;
    return veranda_fresh_price($product) ? $price : '0';
}, 20, 2);

foreach (['woocommerce_product_get_regular_price', 'woocommerce_product_get_sale_price'] as $hook) {
    add_filter($hook, function ($price, $product) {
        if ($product->get_meta('_veranda_managed') !== 'yes') return $price;
        return veranda_fresh_price($product) ? $price : '';
    }, 20, 2);
}

add_filter('woocommerce_structured_data_product', function ($markup, $product) {
    if ($product->get_meta('_veranda_managed') === 'yes' && !veranda_fresh_price($product)) {
        unset($markup['offers']);
    }
    return $markup;
}, 20, 2);

add_filter('woocommerce_cart_item_price', function ($html, $item) {
    if ($item['data']->get_meta('_veranda_managed') !== 'yes') return $html;
    return veranda_fresh_price($item['data']) ? $html : 'Уточняется';
}, 20, 2);

add_filter('woocommerce_cart_item_subtotal', function ($html, $item) {
    if ($item['data']->get_meta('_veranda_managed') !== 'yes') return $html;
    return veranda_fresh_price($item['data']) ? $html : 'Уточняется';
}, 20, 2);

function veranda_cart_has_unpriced_item() {
    if (!function_exists('WC') || !WC()->cart) return false;
    foreach (WC()->cart->get_cart() as $item) {
        if ($item['data']->get_meta('_veranda_managed') === 'yes' && !veranda_fresh_price($item['data'])) return true;
    }
    return false;
}

function veranda_catalog_rubric($category, $brand, $model) {
    if ($category === 'Телефоны') return ['Apple'=>'iPhone','Samsung'=>'Galaxy','Google'=>'Pixel'][$brand] ?? $brand;
    if ($category === 'Наушники') return str_contains($model, 'Max') ? 'Полноразмерные' : 'Беспроводные';
    if ($category === 'Ноутбуки') return str_contains($model, 'Pro') ? 'MacBook Pro' : 'MacBook Air';
    if ($category === 'Планшеты') return str_contains($model, 'Pro') ? 'iPad Pro' : 'iPad Air';
    if ($category === 'Часы') return str_contains($model, 'Ultra') ? 'Apple Watch Ultra' : 'Apple Watch Series';
    if ($category === 'Фототехника') {
        if ($brand === 'GoPro') return 'Экшн-камеры';
        return str_contains($model, 'Mic') ? 'Микрофоны' : 'Камеры DJI';
    }
    if ($category === 'Чехлы') {
        if (preg_match('/\biPhone\s*(\d{1,2})\b/i', $model, $match)) return 'Для iPhone '.$match[1];
        if (preg_match('/\bGalaxy\s*(S\d{2})\b/i', $model, $match)) return 'Для Galaxy '.strtoupper($match[1]);
        foreach (['iPhone'=>'Для iPhone','Galaxy'=>'Для Galaxy','iPad'=>'Для iPad','AirPods'=>'Для AirPods'] as $needle=>$rubric) {
            if (stripos($model, $needle) !== false) return $rubric;
        }
        return 'Другие чехлы';
    }
    if ($category === 'Красота') {
        foreach (['Airwrap'=>'Стайлеры','Supersonic'=>'Фены','Corrale'=>'Выпрямители'] as $needle=>$rubric) {
            if (stripos($model, $needle) !== false) return $rubric;
        }
    }
    return $brand;
}

function veranda_catalog_directory() {
    $cached = get_transient('veranda_catalog_directory');
    if (is_array($cached)) return $cached;
    $ids = get_posts(['post_type'=>'product','post_status'=>'publish','numberposts'=>-1,'fields'=>'ids',
        'meta_key'=>'_veranda_managed','meta_value'=>'yes']);
    $directory = [];
    foreach ($ids as $id) {
        $category = (string) get_post_meta($id, '_veranda_category', true);
        $brand = (string) get_post_meta($id, '_veranda_brand', true);
        $model = (string) get_post_meta($id, '_veranda_model', true);
        if (!$category || !$model) continue;
        $rubric = veranda_catalog_rubric($category, $brand, $model);
        $directory[$category]['count'] = ($directory[$category]['count'] ?? 0) + 1;
        $directory[$category]['rubrics'][$rubric] = ($directory[$category]['rubrics'][$rubric] ?? 0) + 1;
        if (empty($directory[$category]['image_id']) && has_post_thumbnail($id)) $directory[$category]['image_id'] = $id;
    }
    $order = ['Телефоны','Наушники','Ноутбуки','Компьютеры','Планшеты','Часы','Чехлы','Фототехника','Акустика','Умные колонки','Консоли','Красота','Пылесосы','Аксессуары'];
    uksort($directory, static function ($a, $b) use ($order) {
        $ai = array_search($a, $order, true); $bi = array_search($b, $order, true);
        return (($ai === false ? 99 : $ai) <=> ($bi === false ? 99 : $bi)) ?: strnatcasecmp($a, $b);
    });
    foreach ($directory as &$item) arsort($item['rubrics'], SORT_NUMERIC);
    unset($item);
    set_transient('veranda_catalog_directory', $directory, 15 * MINUTE_IN_SECONDS);
    return $directory;
}

add_filter('woocommerce_cart_subtotal', function ($html) {
    return veranda_cart_has_unpriced_item() ? 'После подтверждения' : $html;
});
add_filter('woocommerce_cart_totals_order_total_html', function ($html) {
    return veranda_cart_has_unpriced_item() ? 'После подтверждения' : $html;
});

function veranda_product_image_tag($product_id, $class = '') {
    $attachment_id = get_post_thumbnail_id($product_id);
    // Catalog cards only need the generated medium image, not the full-size original.
    $url = $attachment_id ? wp_get_attachment_image_url($attachment_id, 'medium') : '';
    return $url ? '<img class="'.esc_attr($class).'" src="'.esc_url($url).'" loading="lazy" decoding="async" fetchpriority="low" alt="">' : '';
}

// Send exact variants only when a customer opens a model card. The catalog
// itself stays small enough to render promptly on a mobile connection.
function veranda_ajax_model_variants() {
    $ids = array_values(array_unique(array_filter(array_map('absint', explode(',', (string) ($_GET['ids'] ?? ''))))));
    if (!$ids || count($ids) > 100) wp_send_json_error(['message' => 'Некорректная модель'], 400);
    $first = $ids[0];
    $category = get_post_meta($first, '_veranda_category', true);
    $brand = get_post_meta($first, '_veranda_brand', true);
    $model = get_post_meta($first, '_veranda_model', true);
    if (!$category || !$brand || !$model) wp_send_json_error(['message' => 'Модель не найдена'], 404);
    ob_start();
    foreach ($ids as $id) {
        if (get_post_status($id) !== 'publish'
            || get_post_meta($id, '_veranda_managed', true) !== 'yes'
            || get_post_meta($id, '_veranda_category', true) !== $category
            || get_post_meta($id, '_veranda_brand', true) !== $brand
            || get_post_meta($id, '_veranda_model', true) !== $model) continue;
        $product = wc_get_product($id);
        if (!$product) continue;
        $is_available = veranda_fresh_price($product);
        $target = add_query_arg('add-to-cart', $id, home_url('/request/'));
        ?>
        <div class="model-variant"><a class="model-variant__name" href="<?php echo esc_url(get_permalink($id)); ?>"><?php echo veranda_product_image_tag($id, 'model-thumb'); ?><span><?php echo esc_html($product->get_name()); ?></span></a><div class="model-variant__offer"><?php if ($is_available): ?><span class="catalog-stock">В наличии</span><?php echo wp_kses_post($product->get_price_html()); ?><?php else: ?><span>Цена по запросу</span><?php endif; ?></div><a class="model-add <?php echo $is_available ? '' : 'model-add--ask'; ?>" href="<?php echo esc_url($target); ?>" aria-label="<?php echo esc_attr(($is_available ? 'Добавить в корзину: ' : 'Узнать цену: ').$product->get_name()); ?>"><?php echo $is_available ? 'В корзину ↗' : 'Узнать цену ↗'; ?></a></div>
        <?php
    }
    $html = ob_get_clean();
    wp_send_json_success(['html' => $html]);
}
add_action('wp_ajax_veranda_model_variants', 'veranda_ajax_model_variants');
add_action('wp_ajax_nopriv_veranda_model_variants', 'veranda_ajax_model_variants');

add_shortcode('veranda_catalog', function () {
    $category = sanitize_text_field($_GET['cat'] ?? '');
    $brand = sanitize_text_field($_GET['brand'] ?? '');
    $rubric = sanitize_text_field($_GET['rubric'] ?? '');
    $search = sanitize_text_field($_GET['q'] ?? '');
    $available_only = isset($_GET['available']) && $_GET['available'] === '1';
    $catalog_page = max(1, min(1000, absint($_GET['catalog_page'] ?? 1)));
    $moscow = new DateTimeZone('Europe/Moscow');
    $cache_key = 'veranda_catalog_html_' . md5(wp_json_encode([
        get_option('veranda_catalog_cache_generation', '0'),
        wp_date('Y-m-d', null, $moscow),
        veranda_sales_window_open() ? 'open' : 'closed',
        $category, $brand, $rubric, $search, $available_only, $catalog_page,
    ]));
    if (!is_user_logged_in()) {
        $cached = get_transient($cache_key);
        if (is_string($cached) && $cached !== '') return $cached;
    }
    $posts = get_posts(['post_type'=>'product','post_status'=>'publish','numberposts'=>-1,
        'meta_key'=>'_veranda_managed','meta_value'=>'yes','orderby'=>'title','order'=>'ASC']);
    $groups = []; $categories = []; $brands = []; $category_counts = []; $brand_counts = []; $rubric_counts = []; $result_count = 0;
    foreach ($posts as $post) {
        $cat = get_post_meta($post->ID, '_veranda_category', true);
        $b = get_post_meta($post->ID, '_veranda_brand', true);
        $model = get_post_meta($post->ID, '_veranda_model', true);
        $item_rubric = veranda_catalog_rubric($cat, $b, $model);
        $categories[$cat] = true; $brands[$b] = true;
        $category_counts[$cat] = ($category_counts[$cat] ?? 0) + 1;
        if ((!$category || $category === $cat) && (!$rubric || $rubric === $item_rubric)
            && (!$search || mb_stripos($post->post_title.' '.$cat.' '.$b, $search) !== false)) $brand_counts[$b] = ($brand_counts[$b] ?? 0) + 1;
        if ($category && $category === $cat) $rubric_counts[$item_rubric] = ($rubric_counts[$item_rubric] ?? 0) + 1;
        if ($category && $category !== $cat || $brand && $brand !== $b || $rubric && $rubric !== $item_rubric) continue;
        if ($search && mb_stripos($post->post_title.' '.$cat.' '.$b, $search) === false) continue;
        if ($available_only) {
            $candidate = wc_get_product($post->ID);
            if (!$candidate || !veranda_fresh_price($candidate)) continue;
        }
        $groups[$cat][$b][$model][] = $post->ID;
        $result_count++;
    }
    $category_order = ['Телефоны','Наушники','Ноутбуки','Компьютеры','Планшеты','Часы','Чехлы','Фототехника','Акустика','Умные колонки','Консоли','Красота','Пылесосы','Аксессуары'];
    uksort($groups, function ($a, $b) use ($category_order) {
        $ai = array_search($a, $category_order, true); $bi = array_search($b, $category_order, true);
        return (($ai === false ? 99 : $ai) <=> ($bi === false ? 99 : $bi)) ?: strnatcasecmp($a, $b);
    });
    ksort($brand_counts, SORT_NATURAL | SORT_FLAG_CASE);
    arsort($rubric_counts, SORT_NUMERIC);
    foreach ($groups as &$brand_groups) {
        ksort($brand_groups, SORT_NATURAL | SORT_FLAG_CASE);
        foreach ($brand_groups as &$models) uksort($models, 'strnatcasecmp');
    }
    unset($brand_groups, $models);
    // A model's exact configurations should start with the smallest storage,
    // not the alphabetic title order (which puts 1TB before 256GB).
    foreach ($groups as &$brand_groups) foreach ($brand_groups as &$models) foreach ($models as &$ids) {
        usort($ids, function ($a, $b) {
            $size = function ($id) {
                if (!preg_match('/\\b(\\d+)\\s*(GB|TB)\\b/i', get_the_title($id), $m)) return PHP_INT_MAX;
                return (int)$m[1] * (strtoupper($m[2]) === 'TB' ? 1024 : 1);
            };
            return ($size($a) <=> $size($b)) ?: strcasecmp(get_the_title($a), get_the_title($b));
        });
    }
    unset($brand_groups, $models, $ids);
    // Send only the first page of model cards in the initial HTML. Prices and
    // category counts still describe the entire filtered catalog.
    $category_result_counts = [];
    $model_count = 0;
    foreach ($groups as $cat => $brand_groups) {
        foreach ($brand_groups as $models) {
            $category_result_counts[$cat] = ($category_result_counts[$cat] ?? 0)
                + array_sum(array_map('count', $models));
            $model_count += count($models);
        }
    }
    $page_size = 24;
    $offset = ($catalog_page - 1) * $page_size;
    $paged_groups = [];
    $model_index = 0;
    foreach ($groups as $cat => $brand_groups) foreach ($brand_groups as $b => $models) foreach ($models as $model => $ids) {
        if ($model_index >= $offset && $model_index < $offset + $page_size) {
            $paged_groups[$cat][$b][$model] = $ids;
        }
        $model_index++;
    }
    $groups = $paged_groups;
    $filtered = $category !== '' || $brand !== '' || $rubric !== '' || $search !== '' || $available_only;
    $directory = veranda_catalog_directory();
    ob_start(); ?>
    <div id="veranda-catalog" class="veranda-catalog <?php echo $filtered ? 'catalog-is-filtered' : ''; ?>">
    <div class="catalog-intro"><span class="eyebrow">VERANDA BY / КАТАЛОГ</span><h2><?php echo esc_html($search ?: ($rubric ?: ($category ?: 'Каталог'))); ?></h2><?php if (!$filtered): ?><p>Выберите категорию или найдите нужную модель.</p><?php endif; ?></div>
    <details class="catalog-directory" open><summary>Категории <span aria-hidden="true">⌄</span></summary>
    <nav class="catalog-category-nav<?php echo $category ? ' has-selection' : ''; ?>" aria-label="Категории товаров">
      <a class="catalog-category-link <?php echo $category === '' ? 'is-active' : ''; ?>" href="<?php echo esc_url(add_query_arg($search ? ['q'=>$search] : [], get_permalink())); ?>"><strong>Все товары</strong><span><?php echo array_sum($category_counts); ?></span></a>
      <?php foreach ($category_order as $c): if (empty($category_counts[$c])) continue; ?>
      <a class="catalog-category-link <?php echo $category === $c ? 'is-active' : ''; ?>" href="<?php echo esc_url(add_query_arg(array_filter(['cat'=>$c,'q'=>$search]), get_permalink())); ?>"><strong><?php echo esc_html($c === 'Телефоны' ? 'Смартфоны' : $c); ?></strong><span><?php echo (int)$category_counts[$c]; ?></span><?php if (!empty($directory[$c]['image_id'])) echo '<span class="catalog-category-art">'.veranda_product_image_tag($directory[$c]['image_id']).'</span>'; ?></a>
      <?php endforeach; ?>
    </nav></details>
    <?php if ($category && $rubric_counts): ?><nav class="catalog-rubric-nav" aria-label="Разделы каталога">
      <a class="catalog-rubric-link <?php echo $rubric === '' ? 'is-active' : ''; ?>" href="<?php echo esc_url(add_query_arg(array_filter(['cat'=>$category,'brand'=>$brand,'q'=>$search]), get_permalink())); ?>">Все разделы</a>
      <?php foreach ($rubric_counts as $name=>$count): ?>
      <a class="catalog-rubric-link <?php echo $rubric === $name ? 'is-active' : ''; ?>" href="<?php echo esc_url(add_query_arg(array_filter(['cat'=>$category,'rubric'=>$name,'q'=>$search]), get_permalink())); ?>"><?php echo esc_html($name); ?><small><?php echo (int)$count; ?></small></a>
      <?php endforeach; ?>
    </nav><?php endif; ?>
    <form class="catalog-filters" method="get" action="<?php echo esc_url(get_permalink()); ?>">
      <label><span>Поиск устройства</span><input name="q" type="search" value="<?php echo esc_attr($search); ?>" placeholder="Модель, цвет или память" /></label>
      <label><span>Категория</span><select name="cat"><option value="">Все категории</option><?php foreach (array_keys($categories) as $c): ?><option value="<?php echo esc_attr($c); ?>" <?php selected($category,$c); ?>><?php echo esc_html($c); ?></option><?php endforeach; ?></select></label>
      <label><span>Бренд</span><select name="brand"><option value="">Все бренды</option><?php foreach (array_keys($brand_counts) as $b): ?><option value="<?php echo esc_attr($b); ?>" <?php selected($brand,$b); ?>><?php echo esc_html($b); ?></option><?php endforeach; ?></select></label>
      <label class="catalog-available"><input type="checkbox" name="available" value="1" <?php checked($available_only); ?>><span>В наличии</span></label>
      <?php if ($rubric): ?><input type="hidden" name="rubric" value="<?php echo esc_attr($rubric); ?>"><?php endif; ?>
      <button class="button" type="submit">Показать</button>
    </form>
    <div class="catalog-brand-nav" aria-label="Бренды">
      <a class="catalog-brand-link <?php echo $brand === '' ? 'is-active' : ''; ?>" href="<?php echo esc_url(add_query_arg(array_filter(['cat'=>$category,'rubric'=>$rubric,'q'=>$search]), get_permalink())); ?>">Все бренды</a>
      <?php foreach ($brand_counts as $b => $count): ?>
      <a class="catalog-brand-link <?php echo $brand === $b ? 'is-active' : ''; ?>" href="<?php echo esc_url(add_query_arg(array_filter(['cat'=>$category,'brand'=>$b,'rubric'=>$rubric,'q'=>$search]), get_permalink())); ?>"><?php echo esc_html($b); ?> <small><?php echo (int)$count; ?></small></a>
      <?php endforeach; ?>
    </div>
    <p class="catalog-result-count"><?php echo $result_count ? 'Найдено '.(int)$result_count.' товаров' : 'По этому запросу товаров нет'; ?></p>
    <?php foreach ($groups as $cat => $brand_groups): ?>
    <section class="catalog-category-section" data-category="<?php echo esc_attr($cat); ?>"><div class="catalog-category-heading"><h2><?php echo esc_html($cat === 'Телефоны' ? 'Смартфоны' : $cat); ?></h2><span><?php echo (int)($category_result_counts[$cat] ?? 0); ?> товаров</span></div>
    <div class="catalog-groups">
    <?php foreach ($brand_groups as $b => $models): foreach ($models as $model => $ids):
      $preview = '';
      $starting = [];
      $now = time();
      $sales_open = veranda_sales_window_open($now);
      $today = wp_date('Y-m-d', $now, new DateTimeZone('Europe/Moscow'));
      foreach ($ids as $id) {
          if (!$preview && has_post_thumbnail($id)) $preview = veranda_product_image_tag($id, 'model-preview__image');
          if (!$sales_open) continue;
          $at = (int) get_post_meta($id, '_veranda_price_at', true);
          if ($at > 0 && $at <= $now
              && wp_date('Y-m-d', $at, new DateTimeZone('Europe/Moscow')) === $today
              && get_post_meta($id, '_veranda_price_known', true) === 'yes') {
              $price = (int) get_post_meta($id, '_regular_price', true);
              if ($price > 0) $starting[] = $price;
          }
      }
    ?>
      <details class="model-card" <?php if ($search) echo 'open'; ?>>
        <summary class="model-card__summary">
          <span class="model-preview"><?php echo $preview ? wp_kses_post($preview) : '<span class="model-preview__brand">'.esc_html($b).'</span>'; ?></span>
          <?php $n=count($ids); $word=($n%10===1 && $n%100!==11) ? 'вариант' : ((in_array($n%10,[2,3,4],true) && ($n%100<12 || $n%100>14)) ? 'варианта' : 'вариантов'); ?>
          <span class="model-card__identity"><small><?php echo esc_html($b.' · '.$cat); ?></small><strong><?php echo esc_html($model); ?></strong><em><?php echo $n.' '.$word; ?></em></span>
          <span class="model-card__starting"><?php echo $starting ? '<span class="catalog-stock">В наличии</span> от '.wp_kses_post(wc_price(min($starting))) : 'Узнать цену'; ?></span>
          <span class="model-card__chevron" aria-hidden="true">⌄</span>
        </summary>
        <div class="model-variants" data-ids="<?php echo esc_attr(implode(',', $ids)); ?>" data-url="<?php echo esc_url(admin_url('admin-ajax.php')); ?>" aria-live="polite"></div></details>
    <?php endforeach; endforeach; ?>
    </div></section>
    <?php endforeach; ?>
    <?php if ($offset + $page_size < $model_count): ?>
    <a class="catalog-load-more" href="<?php echo esc_url(add_query_arg(array_filter(['cat'=>$category,'brand'=>$brand,'rubric'=>$rubric,'q'=>$search,'available'=>$available_only ? '1' : '', 'catalog_page'=>$catalog_page + 1]), get_permalink())); ?>">Показать ещё товары</a>
    <?php endif; ?>
    </div>
    <?php
    $html = ob_get_clean();
    if (!is_user_logged_in()) set_transient($cache_key, $html, 15 * MINUTE_IN_SECONDS);
    return $html;
});

// Manual WooCommerce edits must invalidate the same cache as the scheduled sync.
add_action('woocommerce_update_product', function () {
    if (defined('WP_CLI') && WP_CLI) return;
    update_option('veranda_catalog_cache_generation', (string) microtime(true), false);
});
add_action('woocommerce_new_product', function () {
    if (defined('WP_CLI') && WP_CLI) return;
    update_option('veranda_catalog_cache_generation', (string) microtime(true), false);
});

function veranda_notify_order($order) {
    if ($order->get_meta('_veranda_telegram_sent') === 'yes') return true;
    $items=[];
    foreach ($order->get_items() as $line) {
        $product=$line->get_product();
        if (!$product) continue;
        $items[]=['name'=>$line->get_name(),'quantity'=>$line->get_quantity(),
            'category'=>$product->get_meta('_veranda_category'), 'brand'=>$product->get_meta('_veranda_brand'),
            'model'=>$product->get_meta('_veranda_model'),
            'price'=>veranda_fresh_price($product) ? (int)$product->get_regular_price() : null];
    }
    if (!$items) return false;
    $response=wp_remote_post('http://127.0.0.1:9501/order', [
        'timeout'=>12,'headers'=>['Content-Type'=>'application/json','X-Veranda-Key'=>trim((string)@file_get_contents('/etc/veranda-shop/bridge-key'))],
        'body'=>wp_json_encode(['order_id'=>$order->get_id(),'name'=>$order->get_billing_first_name(),
            'phone'=>$order->get_billing_phone(),'telegram'=>$order->get_meta('_veranda_customer_telegram'),
            'delivery_method'=>$order->get_meta('_veranda_delivery_method'),
            'delivery_address'=>$order->get_meta('_veranda_delivery_address'),
            'customer_comment'=>$order->get_meta('_veranda_customer_comment'), 'items'=>$items])]);
    if (!is_wp_error($response) && wp_remote_retrieve_response_code($response) === 200) {
        $order->update_meta_data('_veranda_telegram_sent','yes');
        $order->save();
        return true;
    }
    $order->add_order_note('Telegram недоступен; повторная отправка запланирована.');
    if (!wp_next_scheduled('veranda_retry_order_notification',[$order->get_id()])) {
        wp_schedule_single_event(time()+5*MINUTE_IN_SECONDS,'veranda_retry_order_notification',[$order->get_id()]);
    }
    return false;
}

add_action('veranda_retry_order_notification', function ($order_id) {
    $order=wc_get_order($order_id);
    if ($order && $order->get_status() === 'on-hold') veranda_notify_order($order);
});

function veranda_delivery_options() {
    return [
        'pickup' => 'Самовывоз — бесплатно, оплата наличными',
        'courier' => 'Курьер по Москве — от 1 500 ₽ в пределах МКАД, наличными',
        'taxi' => 'Яндекс Доставка / Достависта — за ваш счёт, перевод до отправки',
        'cdek' => 'СДЭК по России — за ваш счёт, полная предоплата',
    ];
}

add_shortcode('veranda_quote', function () {
    if (!function_exists('WC') || !WC()->cart) return '';
    $notice = '';
    if ($_SERVER['REQUEST_METHOD'] === 'POST' && isset($_POST['veranda_quote_submit'])) {
        if (!wp_verify_nonce(sanitize_text_field(wp_unslash($_POST['_wpnonce'] ?? '')), 'veranda_quote')) {
            $notice = '<p class="woocommerce-error">Обновите страницу и повторите отправку.</p>';
        } elseif (WC()->cart->is_empty()) {
            $notice = '<p class="woocommerce-error">Корзина пуста.</p>';
        } else {
            $name = sanitize_text_field(wp_unslash($_POST['customer_name'] ?? ''));
            $phone = sanitize_text_field(wp_unslash($_POST['customer_phone'] ?? ''));
            $tg = sanitize_text_field(wp_unslash($_POST['customer_telegram'] ?? ''));
            $delivery = sanitize_key(wp_unslash($_POST['delivery_method'] ?? 'pickup'));
            $address = sanitize_textarea_field(wp_unslash($_POST['delivery_address'] ?? ''));
            $comment = sanitize_textarea_field(wp_unslash($_POST['customer_comment'] ?? ''));
            if (mb_strlen($name) < 2 || !preg_match('/^[+0-9 ()-]{7,25}$/u', $phone)) {
                $notice = '<p class="woocommerce-error">Укажите имя и номер телефона.</p>';
            } elseif (!array_key_exists($delivery, veranda_delivery_options())) {
                $notice = '<p class="woocommerce-error">Выберите способ получения.</p>';
            } elseif ($delivery !== 'pickup' && mb_strlen($address) < 5) {
                $notice = '<p class="woocommerce-error">Укажите город и адрес доставки.</p>';
            } elseif (!empty($_POST['website'])) {
                $notice = '<p class="woocommerce-error">Заявка не отправлена.</p>';
            } else {
                $order = wc_create_order();
                foreach (WC()->cart->get_cart() as $item) {
                    $product = $item['data'];
                    if ($product->get_meta('_veranda_managed') !== 'yes') continue;
                    $order->add_product($product, (int)$item['quantity']);
                }
                if (count($order->get_items()) === 0) {
                    $order->delete(true);
                    $notice = '<p class="woocommerce-error">В корзине нет доступных товаров.</p>';
                } else {
                    $order->set_billing_first_name($name);
                    $order->set_billing_phone($phone);
                    $order->update_meta_data('_veranda_customer_telegram', $tg);
                    $order->update_meta_data('_veranda_delivery_method', veranda_delivery_options()[$delivery]);
                    $order->update_meta_data('_veranda_delivery_address', $address);
                    $order->update_meta_data('_veranda_customer_comment', $comment);
                    $order->set_payment_method('');
                    $order->calculate_totals();
                    $order->set_status('on-hold', 'Ожидает ручного подтверждения цены и наличия.');
                    $order->save();
                    if (!veranda_notify_order($order)) {
                        $notice='<p class="woocommerce-error">Заявка сохранена, но уведомление не отправилось. Позвоните нам: +7 903 000 28 48.</p>';
                    } else {
                        WC()->cart->empty_cart();
                        return '<div class="quote-success"><span>✓</span><h2>Заявка №'.esc_html($order->get_id()).' отправлена</h2><p>Менеджер подтвердит наличие, окончательную цену и условия доставки. Оплата на сайте не требуется.</p><a class="button" href="'.esc_url(home_url('/catalog/')).'">Вернуться в каталог</a></div>';
                    }
                }
            }
        }
    }
    ob_start(); echo $notice; ?>
    <div class="quote-layout"><div><h2>Ваш выбор</h2><?php echo do_shortcode('[woocommerce_cart]'); ?></div>
    <?php if (!WC()->cart->is_empty()): ?><form class="quote-form" method="post"><h2>Оформить заявку</h2><p>Перед покупкой менеджер подтвердит цену, наличие и доставку. Оплачивать на сайте ничего не нужно.</p>
      <fieldset class="quote-delivery"><legend>Как получить заказ</legend><?php foreach (veranda_delivery_options() as $key=>$label): ?><label><input type="radio" name="delivery_method" value="<?php echo esc_attr($key); ?>" <?php checked(sanitize_key(wp_unslash($_POST['delivery_method'] ?? 'pickup')), $key); ?>><span><?php echo esc_html($label); ?></span></label><?php endforeach; ?></fieldset>
      <label>Город и адрес доставки <span class="quote-form__hint">Для самовывоза не требуется</span><textarea name="delivery_address" rows="2" placeholder="Город, улица, дом, квартира или пункт СДЭК"><?php echo esc_textarea(sanitize_textarea_field(wp_unslash($_POST['delivery_address'] ?? ''))); ?></textarea></label>
      <label>Ваше имя<input required name="customer_name" autocomplete="name" value="<?php echo esc_attr(sanitize_text_field(wp_unslash($_POST['customer_name'] ?? ''))); ?>"></label>
      <label>Телефон<input required type="tel" name="customer_phone" autocomplete="tel" placeholder="+7 999 123 45 67" value="<?php echo esc_attr(sanitize_text_field(wp_unslash($_POST['customer_phone'] ?? ''))); ?>"></label>
      <label>Telegram, если удобно<input name="customer_telegram" placeholder="@username" value="<?php echo esc_attr(sanitize_text_field(wp_unslash($_POST['customer_telegram'] ?? ''))); ?>"></label>
      <label>Комментарий к заказу<textarea name="customer_comment" rows="2" placeholder="Например, удобное время или вопрос о товаре"><?php echo esc_textarea(sanitize_textarea_field(wp_unslash($_POST['customer_comment'] ?? ''))); ?></textarea></label>
      <input class="website-trap" name="website" tabindex="-1" autocomplete="off">
      <?php wp_nonce_field('veranda_quote'); ?><button class="button" name="veranda_quote_submit" value="1">Отправить заявку ↗</button>
      <small>Отправляя заявку, вы соглашаетесь на обработку контактных данных для ответа по заказу.</small></form><?php endif; ?></div>
    <?php return ob_get_clean();
});

if (defined('WP_CLI') && WP_CLI) {
    WP_CLI::add_command('veranda sync', function ($args, $assoc) {
        $path=$assoc['file'] ?? '/opt/veranda-shop/private/veranda-catalog.json';
        $data=json_decode(file_get_contents($path), true);
        if (!is_array($data) || !isset($data['models']) || count($data['models']) < 1) WP_CLI::error('Invalid catalog');
        $at=strtotime($data['generated_at'] ?? '');
        if (!$at || abs(time()-$at)>3600) WP_CLI::error('Catalog snapshot is stale');
        $seen=[]; $created=0; $updated=0;
        foreach ($data['models'] as $model) {
            $cat=sanitize_text_field($model['category']); $brand=sanitize_text_field($model['brand']); $name=sanitize_text_field($model['model']);
            foreach ($model['variants'] as $variant) {
                $variant_name=sanitize_text_field($variant['name']);
                $sku='VB-'.substr(hash('sha256', $cat.'|'.$brand.'|'.$name.'|'.$variant_name),0,20);
                $id=wc_get_product_id_by_sku($sku);
                $product=$id ? wc_get_product($id) : new WC_Product_Simple();
                if (!$product) continue;
                $product->set_name($variant_name);
                $product->set_sku($sku);
                $product->set_status('publish');
                $product->set_catalog_visibility('visible');
                $product->set_description(veranda_product_description($cat, $brand, $name, $variant_name));
                $price=is_numeric($variant['price']) && $variant['price']>0 ? (string)(int)$variant['price'] : '0';
                $product->set_regular_price($price);
                $product->set_price($price);
                $product->update_meta_data('_veranda_managed','yes');
                $product->update_meta_data('_veranda_category',$cat);
                $product->update_meta_data('_veranda_brand',$brand);
                $product->update_meta_data('_veranda_model',$name);
                $product->update_meta_data('_veranda_price_at',$at);
                $product->update_meta_data('_veranda_price_known',$price !== '0' ? 'yes':'no');
                $pid=$product->save();
                $term=term_exists($cat,'product_cat');
                if (!$term) $term=wp_insert_term($cat,'product_cat');
                if (!is_wp_error($term)) {
                    $parent_id = (int)(is_array($term) ? $term['term_id'] : $term);
                    $rubric = veranda_catalog_rubric($cat, $brand, $name);
                    $child = term_exists($rubric, 'product_cat', $parent_id);
                    if (!$child) $child = wp_insert_term($rubric, 'product_cat', ['parent'=>$parent_id]);
                    $terms = [$parent_id];
                    if (!is_wp_error($child)) $terms[] = (int)(is_array($child) ? $child['term_id'] : $child);
                    wp_set_post_terms($pid, $terms, 'product_cat');
                }
                $seen[]=$pid; $id ? $updated++ : $created++;
            }
        }
        $existing=get_posts(['post_type'=>'product','post_status'=>'any','numberposts'=>-1,'fields'=>'ids','meta_key'=>'_veranda_managed','meta_value'=>'yes']);
        foreach (array_diff($existing,$seen) as $id) {
            if (get_post_meta($id, '_veranda_manual', true) === 'yes') continue;
            wp_update_post(['ID'=>$id,'post_status'=>'draft']);
        }
        delete_transient('veranda_catalog_directory');
        update_option('veranda_catalog_cache_generation', (string) microtime(true), false);
        // Fill the public page cache before the next visitor arrives.
        $catalog_page = get_page_by_path('catalog');
        if ($catalog_page) {
            $previous_post = $GLOBALS['post'] ?? null;
            $previous_get = $_GET;
            $GLOBALS['post'] = $catalog_page;
            $_GET = [];
            setup_postdata($catalog_page);
            do_shortcode('[veranda_catalog]');
            // Navigation between departments should also hit a ready text page.
            foreach (array_keys(veranda_catalog_directory()) as $warm_category) {
                $_GET = ['cat' => $warm_category];
                do_shortcode('[veranda_catalog]');
            }
            wp_reset_postdata();
            $GLOBALS['post'] = $previous_post;
            $_GET = $previous_get;
        }
        WP_CLI::success("created=$created updated=$updated active=".count($seen));
    });
}
