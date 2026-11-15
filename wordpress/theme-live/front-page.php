<?php
get_header();
$hero_image = '';
$duo = get_posts(['post_type' => 'product', 'post_status' => 'publish', 'numberposts' => 20,
    'meta_key' => '_veranda_model', 'meta_value' => 'iPhone Duo']);
foreach ($duo as $item) {
    if (stripos($item->post_title, 'Night Sky') !== false && has_post_thumbnail($item->ID)) {
        $hero_image = get_the_post_thumbnail_url($item->ID, 'large');
        break;
    }
}
$featured = [
    ['iPhone 18 Pro', 'Смартфоны', 'Apple'],
    ['iPhone 18 Pro Max', 'Смартфоны', 'Apple'],
    ['iPhone Duo', 'Смартфоны', 'Apple'],
];
?>
<main>
  <section class="hero"><div class="container">
    <div class="hero-panel">
      <div class="hero-copy">
        <div class="eyebrow hero-eyebrow">VERANDA BY · ТЕХНИКА В МОСКВЕ</div>
        <h1>Техника, которую хочется выбрать.</h1>
        <p>Конкретная модель, память, цвет и комплектация. Смотрите актуальные предложения, а перед покупкой мы лично подтвердим цену и наличие.</p>
        <div class="hero-actions">
          <a class="button" href="<?php echo esc_url(home_url('/catalog/')); ?>">Выбрать устройство ↗</a>
          <a class="button secondary" href="<?php echo esc_url(home_url('/about/')); ?>">Как мы работаем</a>
        </div>
      </div>
      <div class="hero-art" aria-hidden="true">
        <?php if ($hero_image): ?>
          <img class="hero-product" src="<?php echo esc_url($hero_image); ?>" alt="">
        <?php else: ?><div class="device tablet"></div><div class="device phone"></div><div class="device ring"></div><?php endif; ?>
      </div>
    </div>
    <div class="trust-strip">
      <div><strong>Точные конфигурации</strong><span>Память, цвет, SIM и версия в каждой карточке.</span></div>
      <div><strong>Свежие предложения</strong><span>Цена появляется только после обновления прайса.</span></div>
      <div><strong>Помощь человека</strong><span>Менеджер подтвердит стоимость и наличие.</span></div>
    </div>
  </div></section>

  <section class="container home-featured">
    <div class="section-head"><div><span class="eyebrow">НА ЧТО ОБРАТИТЬ ВНИМАНИЕ</span><h2>Популярные устройства</h2></div>
      <a class="section-link" href="<?php echo esc_url(home_url('/catalog/')); ?>">Весь каталог ↗</a></div>
    <div class="featured-grid">
      <?php foreach ($featured as [$model, $group, $brand]):
        $ids = get_posts(['post_type' => 'product', 'post_status' => 'publish', 'numberposts' => 60,
            'fields' => 'ids', 'meta_key' => '_veranda_model', 'meta_value' => $model]);
        if (!$ids) continue;
        $image = '';
        $prices = [];
        foreach ($ids as $id) {
            if (!$image && has_post_thumbnail($id)) $image = get_the_post_thumbnail_url($id, 'medium');
            $product = wc_get_product($id);
            if ($product && veranda_fresh_price($product)) $prices[] = (int) $product->get_regular_price();
        }
        $url = add_query_arg('q', $model, home_url('/catalog/'));
      ?>
      <a class="featured-card" href="<?php echo esc_url($url); ?>">
        <div class="featured-card__media">
          <?php if ($image): ?><img src="<?php echo esc_url($image); ?>" alt="" loading="lazy">
          <?php else: ?><span class="featured-card__monogram"><?php echo esc_html(mb_substr($brand, 0, 1)); ?></span><?php endif; ?>
        </div>
        <div class="featured-card__body"><span><?php echo esc_html($group.' · '.$brand); ?></span>
          <h3><?php echo esc_html($model); ?></h3>
          <div class="featured-card__foot"><strong><?php echo $prices ? 'от '.wp_kses_post(wc_price(min($prices))) : 'Уточнить цену'; ?></strong><b>↗</b></div>
        </div>
      </a>
      <?php endforeach; ?>
    </div>
  </section>

  <section class="container home-categories">
    <div class="section-head"><div><span class="eyebrow">НАЙТИ СВОЁ</span><h2>По категориям</h2></div></div>
    <div class="category-grid">
      <a class="category-tile" data-symbol="01" href="<?php echo esc_url(home_url('/catalog/?cat='.rawurlencode('Телефоны'))); ?>"><strong>Смартфоны</strong><span>Выбрать модель ↗</span></a>
      <a class="category-tile" data-symbol="02" href="<?php echo esc_url(home_url('/catalog/?cat='.rawurlencode('Наушники'))); ?>"><strong>Наушники</strong><span>Выбрать модель ↗</span></a>
      <a class="category-tile" data-symbol="03" href="<?php echo esc_url(home_url('/catalog/?cat='.rawurlencode('Ноутбуки'))); ?>"><strong>Ноутбуки</strong><span>Выбрать модель ↗</span></a>
      <a class="category-tile" data-symbol="04" href="<?php echo esc_url(home_url('/catalog/')); ?>"><strong>Все товары</strong><span>Открыть каталог ↗</span></a>
    </div>
  </section>

  <section class="container home-service"><div class="info-band">
    <div><span class="eyebrow">ПОКУПКА БЕЗ СЮРПРИЗОВ</span><h2>Цена подтверждается перед покупкой</h2>
      <p>Добавьте выбранную комплектацию в корзину и отправьте заявку. Мы проверим свежий прайс и наличие, затем ответим лично.</p></div>
    <ul><li>Выберите память, цвет и тип SIM</li><li>Соберите нужные товары в корзине</li><li>Получите подтверждение менеджера</li></ul>
  </div></section>

  <section class="container home-story"><div class="home-story-panel">
    <div><span class="eyebrow">О VERANDA BY</span><h2>У магазина есть своя история</h2>
      <p>Вера пришла в мир электроники через ремонт телефонов в 2007 году. В октябре 2024-го она открыла Veranda BY в «Горбушкином дворе».</p></div>
    <a class="button" href="<?php echo esc_url(home_url('/about/')); ?>">История и люди ↗</a>
  </div></section>
</main>
<?php get_footer(); ?>
