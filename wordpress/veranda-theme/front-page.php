<?php
get_header();
$directory = function_exists('veranda_catalog_directory') ? veranda_catalog_directory() : [];
$catalog_url = home_url('/catalog/');
$product_count_label = static function ($count) {
    $count = (int) $count;
    $last_two = $count % 100;
    $last = $count % 10;
    $word = ($last_two >= 11 && $last_two <= 14) ? 'товаров' : ($last === 1 ? 'товар' : (($last >= 2 && $last <= 4) ? 'товара' : 'товаров'));
    return $count.' '.$word;
};
$featured = [
    ['iPhone Duo', 'Смартфоны', 'iphone-duo-night-sky.png'],
    ['iPhone 18 Pro', 'Смартфоны', 'iphone-18-pro-silver.png'],
    ['AirPods Pro 3', 'Наушники', ''],
];
$items = [];
foreach ($featured as [$model, $category, $fallback]) {
    $ids = get_posts(['post_type' => 'product', 'post_status' => 'publish', 'numberposts' => 60,
        'fields' => 'ids', 'meta_key' => '_veranda_model', 'meta_value' => $model]);
    if (!$ids) continue;
    $image = $fallback ? get_template_directory_uri().'/assets/'.$fallback : '';
    $prices = [];
    foreach ($ids as $id) {
        if (!$image && has_post_thumbnail($id)) $image = wp_get_attachment_url(get_post_thumbnail_id($id));
        $product = wc_get_product($id);
        if ($product && veranda_fresh_price($product)) $prices[] = (float)$product->get_regular_price();
    }
    $items[] = compact('model', 'category', 'image', 'prices');
}
$category_images = [];
foreach ($directory as $category => $details) {
    $id = $details['image_id'] ?? 0;
    $category_images[$category] = $id ? wp_get_attachment_url(get_post_thumbnail_id($id)) : '';
}
$category_images['Телефоны'] = get_template_directory_uri().'/assets/iphone-duo-night-sky.png';
?>
<main class="relaunch">
  <section class="relaunch-hero" aria-labelledby="hero-title">
    <div class="relaunch-hero__copy">
      <span class="relaunch-eyebrow">VERANDA BY / МОСКВА</span>
      <h1 id="hero-title">Техника<br>для вашей<br><em>жизни.</em></h1>
      <p>Точная модель. Нужная комплектация. Поможем выбрать и проверим цену перед покупкой.</p>
      <a class="relaunch-button relaunch-button--light" href="<?php echo esc_url($catalog_url); ?>">Открыть каталог <span aria-hidden="true">↗</span></a>
      <span class="relaunch-hero__index">01 / ВЫБОР VERANDA BY</span>
    </div>
    <a class="relaunch-hero__visual" href="<?php echo esc_url(add_query_arg('q', 'iPhone Duo', $catalog_url)); ?>" aria-label="Смотреть варианты iPhone Duo">
      <span class="relaunch-hero__halo" aria-hidden="true"></span>
      <img class="relaunch-hero__phone relaunch-hero__phone--back" src="<?php echo esc_url(get_template_directory_uri().'/assets/iphone-duo-star-white.png'); ?>" alt="" fetchpriority="high">
      <img class="relaunch-hero__phone relaunch-hero__phone--front" src="<?php echo esc_url(get_template_directory_uri().'/assets/iphone-duo-night-sky.png'); ?>" alt="iPhone Duo" fetchpriority="high">
      <span class="relaunch-hero__caption"><strong>iPhone Duo</strong><span>Выбрать конфигурацию ↗</span></span>
    </a>
  </section>
  <nav class="relaunch-shortcuts" aria-label="Быстрый выбор категории">
    <div class="container relaunch-shortcuts__inner">
      <span>НАЙТИ СВОЁ</span>
      <?php foreach (['Телефоны'=>'Смартфоны','Наушники'=>'Наушники','Ноутбуки'=>'Ноутбуки','Чехлы'=>'Чехлы'] as $key=>$label): ?>
        <a href="<?php echo esc_url(add_query_arg('cat', $key, $catalog_url)); ?>"><?php echo esc_html($label); ?><span aria-hidden="true">↗</span></a>
      <?php endforeach; ?>
    </div>
  </nav>
  <section class="relaunch-edit" id="selection">
    <div class="container">
      <div class="relaunch-section-title"><div><span class="relaunch-eyebrow">01 / АКТУАЛЬНЫЙ ВЫБОР</span><h2>В центре внимания</h2></div><a href="<?php echo esc_url($catalog_url); ?>">Весь каталог ↗</a></div>
      <div class="relaunch-edit__grid">
        <?php foreach ($items as $index=>$item): ?>
          <a class="relaunch-item relaunch-item--<?php echo (int)$index; ?>" href="<?php echo esc_url(add_query_arg('q', $item['model'], $catalog_url)); ?>">
            <span class="relaunch-item__top"><small><?php echo esc_html($item['category']); ?></small><span aria-hidden="true">↗</span></span>
            <span class="relaunch-item__image"><?php if ($item['image']): ?><img src="<?php echo esc_url($item['image']); ?>" alt="" loading="lazy"><?php endif; ?></span>
            <span class="relaunch-item__bottom"><strong><?php echo esc_html($item['model']); ?></strong><small><?php echo $item['prices'] ? 'В наличии · от '.wp_kses_post(wc_price(min($item['prices']))) : 'Узнать цену ↗'; ?></small></span>
          </a>
        <?php endforeach; ?>
      </div>
    </div>
  </section>
  <section class="relaunch-categories">
    <div class="container">
      <div class="relaunch-section-title"><div><span class="relaunch-eyebrow">02 / КАТАЛОГ</span><h2>Откройте своё</h2></div><p>Сначала модель, затем точная конфигурация.</p></div>
      <div class="relaunch-categories__grid">
        <?php $i=0; foreach ($directory as $category=>$details): if ($i++ >= 6) break; $image = $category_images[$category] ?? ''; ?>
          <a class="relaunch-category relaunch-category--<?php echo (int)$i; ?>" href="<?php echo esc_url(add_query_arg('cat', $category, $catalog_url)); ?>">
            <span class="relaunch-category__name"><?php echo esc_html($category === 'Телефоны' ? 'Смартфоны' : $category); ?></span>
            <?php if ($category === 'Наушники'): ?><img src="<?php echo esc_url(get_template_directory_uri().'/assets/category-headphones.png'); ?>" alt="" loading="lazy">
            <?php elseif ($category === 'Ноутбуки'): ?><span class="relaunch-category__art relaunch-category__art--laptop" aria-hidden="true"></span>
            <?php elseif ($category === 'Планшеты'): ?><span class="relaunch-category__art relaunch-category__art--tablet" aria-hidden="true"></span>
            <?php elseif ($category === 'Часы'): ?><span class="relaunch-category__art relaunch-category__art--watch" aria-hidden="true"></span>
            <?php elseif ($category === 'Чехлы'): ?><img src="<?php echo esc_url(get_template_directory_uri().'/assets/category-cases.png'); ?>" alt="" loading="lazy">
            <?php elseif ($image): ?><img src="<?php echo esc_url($image); ?>" alt="" loading="lazy"><?php endif; ?>
            <span class="relaunch-category__meta"><?php echo esc_html($product_count_label($details['count'] ?? 0)); ?> <span aria-hidden="true">↗</span></span>
          </a>
        <?php endforeach; ?>
      </div>
      <nav class="relaunch-categories__more" aria-label="Остальные категории">
        <?php $i=0; foreach ($directory as $category=>$details): if ($i++ < 6) continue; ?>
          <a href="<?php echo esc_url(add_query_arg('cat', $category, $catalog_url)); ?>"><?php echo esc_html($category); ?> <span aria-hidden="true">↗</span></a>
        <?php endforeach; ?>
      </nav>
    </div>
  </section>
  <section class="relaunch-service"><div class="container relaunch-service__inner"><span class="relaunch-eyebrow">03 / ПОКУПКА</span><h2>Выбирайте<br>с уверенностью.</h2><div><p>Добавьте точную комплектацию в корзину. Перед покупкой мы лично подтвердим цену и наличие.</p><a class="relaunch-button relaunch-button--dark" href="<?php echo esc_url($catalog_url); ?>">К покупкам <span aria-hidden="true">↗</span></a></div></div></section>
</main>
<?php get_footer(); ?>
