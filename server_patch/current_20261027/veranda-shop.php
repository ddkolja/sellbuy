<?php
/**
 * Plugin Name: Veranda Shop
 * Description: Exact price-bot catalog and Telegram quote checkout for Veranda BY.
 * Version: 0.1.0
 */
defined('ABSPATH') || exit;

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

function veranda_fresh_price($product) {
    $at = (int) $product->get_meta('_veranda_price_at');
    return $at > time() - 25 * MINUTE_IN_SECONDS
        && $product->get_meta('_veranda_price_known') === 'yes';
}

add_filter('woocommerce_get_price_html', function ($html, $product) {
    if ($product->get_meta('_veranda_managed') !== 'yes') return $html;
    return veranda_fresh_price($product) ? '<span class="veranda-price">'.wc_price($product->get_regular_price()).'</span><small>Предварительная цена</small>' : '<span class="veranda-ask">Уточнить цену</span>';
}, 20, 2);

add_filter('woocommerce_product_get_price', function ($price, $product) {
    if ($product->get_meta('_veranda_managed') !== 'yes') return $price;
    return veranda_fresh_price($product) ? $price : '0';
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

add_filter('woocommerce_cart_subtotal', function ($html) {
    return veranda_cart_has_unpriced_item() ? 'После подтверждения' : $html;
});
add_filter('woocommerce_cart_totals_order_total_html', function ($html) {
    return veranda_cart_has_unpriced_item() ? 'После подтверждения' : $html;
});

add_shortcode('veranda_catalog', function () {
    $category = sanitize_text_field($_GET['cat'] ?? '');
    $brand = sanitize_text_field($_GET['brand'] ?? '');
    $search = sanitize_text_field($_GET['q'] ?? '');
    $posts = get_posts(['post_type'=>'product','post_status'=>'publish','numberposts'=>-1,
        'meta_key'=>'_veranda_managed','meta_value'=>'yes','orderby'=>'title','order'=>'ASC']);
    $groups = []; $categories = []; $brands = [];
    foreach ($posts as $post) {
        $cat = get_post_meta($post->ID, '_veranda_category', true);
        $b = get_post_meta($post->ID, '_veranda_brand', true);
        $model = get_post_meta($post->ID, '_veranda_model', true);
        $categories[$cat] = true; $brands[$b] = true;
        if ($category && $category !== $cat || $brand && $brand !== $b) continue;
        if ($search && mb_stripos($post->post_title.' '.$cat.' '.$b, $search) === false) continue;
        $groups[$cat][$b][$model][] = $post->ID;
    }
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
    ob_start(); ?>
    <form class="catalog-filters" method="get" action="<?php echo esc_url(get_permalink()); ?>">
      <label><span>Поиск устройства</span><input name="q" type="search" value="<?php echo esc_attr($search); ?>" placeholder="Например, iPhone 17 Pro Max" /></label>
      <label><span>Категория</span><select name="cat"><option value="">Все категории</option><?php foreach (array_keys($categories) as $c): ?><option value="<?php echo esc_attr($c); ?>" <?php selected($category,$c); ?>><?php echo esc_html($c); ?></option><?php endforeach; ?></select></label>
      <label><span>Бренд</span><select name="brand"><option value="">Все бренды</option><?php foreach (array_keys($brands) as $b): ?><option value="<?php echo esc_attr($b); ?>" <?php selected($brand,$b); ?>><?php echo esc_html($b); ?></option><?php endforeach; ?></select></label>
      <button class="button" type="submit">Показать</button>
    </form>
    <div class="catalog-groups">
    <?php foreach ($groups as $cat => $brand_groups): foreach ($brand_groups as $b => $models): foreach ($models as $model => $ids):
      $preview = '';
      $starting = [];
      foreach ($ids as $id) {
          if (!$preview && has_post_thumbnail($id)) $preview = get_the_post_thumbnail($id, 'thumbnail', ['class'=>'model-preview__image']);
          $item = wc_get_product($id);
          if ($item && veranda_fresh_price($item)) $starting[] = (int)$item->get_regular_price();
      }
    ?>
      <details class="model-card" <?php if ($search) echo 'open'; ?>>
        <summary class="model-card__summary">
          <span class="model-preview"><?php echo $preview ? wp_kses_post($preview) : '<span class="model-preview__brand">'.esc_html($b).'</span>'; ?></span>
          <?php $n=count($ids); $word=($n%10===1 && $n%100!==11) ? 'вариант' : ((in_array($n%10,[2,3,4],true) && ($n%100<12 || $n%100>14)) ? 'варианта' : 'вариантов'); ?>
          <span class="model-card__identity"><small><?php echo esc_html($b.' · '.$cat); ?></small><strong><?php echo esc_html($model); ?></strong><em><?php echo $n.' '.$word; ?></em></span>
          <span class="model-card__starting"><?php echo $starting ? 'от '.wp_kses_post(wc_price(min($starting))) : 'Уточнить цену'; ?></span>
          <span class="model-card__chevron" aria-hidden="true">⌄</span>
        </summary>
        <div class="model-variants">
      <?php foreach ($ids as $id): $product=wc_get_product($id); if (!$product) continue; ?>
       <div class="model-variant"><a class="model-variant__name" href="<?php echo esc_url(get_permalink($id)); ?>"><?php if (has_post_thumbnail($id)) echo get_the_post_thumbnail($id,'thumbnail',['class'=>'model-thumb']); ?><span><?php echo esc_html($product->get_name()); ?></span></a><div><?php echo wp_kses_post($product->get_price_html()); ?></div><a class="model-add" href="<?php echo esc_url(wc_get_cart_url().'?add-to-cart='.$id); ?>" aria-label="Добавить в корзину: <?php echo esc_attr($product->get_name()); ?>">В корзину ↗</a></div>
      <?php endforeach; ?></div></details>
    <?php endforeach; endforeach; endforeach; if (!$groups): ?><p>По этому запросу вариантов нет.</p><?php endif; ?>
    </div><?php return ob_get_clean();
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
            'phone'=>$order->get_billing_phone(),'telegram'=>str_replace('Telegram: ','',$order->get_customer_note()),'items'=>$items])]);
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
            if (mb_strlen($name) < 2 || !preg_match('/^[+0-9 ()-]{7,25}$/u', $phone)) {
                $notice = '<p class="woocommerce-error">Укажите имя и номер телефона.</p>';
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
                    $order->set_customer_note($tg ? 'Telegram: '.$tg : '');
                    $order->set_payment_method('');
                    $order->calculate_totals();
                    $order->set_status('on-hold', 'Ожидает ручного подтверждения цены и наличия.');
                    $order->save();
                    if (!veranda_notify_order($order)) {
                        $notice='<p class="woocommerce-error">Заявка сохранена, но уведомление не отправилось. Позвоните нам: +7 903 000 28 48.</p>';
                    } else {
                        WC()->cart->empty_cart();
                        return '<div class="quote-success"><span>✓</span><h2>Заявка №'.esc_html($order->get_id()).' отправлена</h2><p>Менеджер проверит цену и наличие каждой позиции и свяжется с вами. Оплата пока не требуется.</p><a class="button" href="'.esc_url(home_url('/catalog/')).'">Вернуться в каталог</a></div>';
                    }
                }
            }
        }
    }
    ob_start(); echo $notice; ?>
    <div class="quote-layout"><div><h2>Ваш выбор</h2><?php echo do_shortcode('[woocommerce_cart]'); ?></div>
    <?php if (!WC()->cart->is_empty()): ?><form class="quote-form" method="post"><h2>Проверить цену и наличие</h2><p>Указанные цены предварительные. Перед покупкой менеджер подтвердит каждую позицию и ответит вам лично.</p>
      <label>Ваше имя<input required name="customer_name" autocomplete="name" value="<?php echo esc_attr(sanitize_text_field(wp_unslash($_POST['customer_name'] ?? ''))); ?>"></label>
      <label>Телефон<input required type="tel" name="customer_phone" autocomplete="tel" placeholder="+7 999 123 45 67" value="<?php echo esc_attr(sanitize_text_field(wp_unslash($_POST['customer_phone'] ?? ''))); ?>"></label>
      <label>Telegram, если удобно<input name="customer_telegram" placeholder="@username" value="<?php echo esc_attr(sanitize_text_field(wp_unslash($_POST['customer_telegram'] ?? ''))); ?>"></label>
      <input class="website-trap" name="website" tabindex="-1" autocomplete="off">
      <?php wp_nonce_field('veranda_quote'); ?><button class="button" name="veranda_quote_submit" value="1">Отправить заявку ↗</button>
      <small>Отправляя заявку, вы соглашаетесь на обработку контактных данных для ответа по заказу.</small></form><?php endif; ?></div>
    <?php return ob_get_clean();
});

if (defined('WP_CLI') && WP_CLI) {
    WP_CLI::add_command('veranda sync', function ($args, $assoc) {
        $path=$assoc['file'] ?? '/var/www/veranda-wp/wp-content/uploads/veranda-catalog.json';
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
                $product->set_description('Точная конфигурация: '.esc_html($variant_name).'. Перед покупкой менеджер подтвердит цену и наличие.');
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
                if (!is_wp_error($term)) wp_set_post_terms($pid, [(int)(is_array($term)?$term['term_id']:$term)],'product_cat');
                $seen[]=$pid; $id ? $updated++ : $created++;
            }
        }
        $existing=get_posts(['post_type'=>'product','post_status'=>'any','numberposts'=>-1,'fields'=>'ids','meta_key'=>'_veranda_managed','meta_value'=>'yes']);
        foreach (array_diff($existing,$seen) as $id) wp_update_post(['ID'=>$id,'post_status'=>'draft']);
        WP_CLI::success("created=$created updated=$updated active=".count($seen));
    });
}
