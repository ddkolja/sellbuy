(() => {
  const key = 'veranda_cart_v1';
  const read = () => { try { const x = JSON.parse(localStorage.getItem(key) || '[]'); return Array.isArray(x) ? x : []; } catch { return []; } };
  const save = cart => { localStorage.setItem(key, JSON.stringify(cart)); update(); };
  const update = () => {
    const cart = read();
    const count = document.getElementById('cart-count');
    if (count) count.textContent = cart.reduce((n, item) => n + item.quantity, 0);
    const box = document.getElementById('request-items');
    if (!box) return;
    box.replaceChildren();
    if (!cart.length) { const p = document.createElement('p'); p.textContent = 'Корзина пока пуста.'; box.append(p); return; }
    for (const item of cart) {
      const row = document.createElement('div'); row.className = 'site-cart-row';
      const name = document.createElement('span'); name.textContent = item.name;
      const qty = document.createElement('input'); qty.type = 'number'; qty.min = '1'; qty.max = '99'; qty.value = item.quantity; qty.setAttribute('aria-label', 'Количество');
      qty.addEventListener('change', () => { item.quantity = Math.max(1, Math.min(99, Number(qty.value) || 1)); save(cart); });
      const del = document.createElement('button'); del.type = 'button'; del.textContent = 'Удалить';
      del.addEventListener('click', () => save(cart.filter(x => x.id !== item.id)));
      row.append(name, qty, del); box.append(row);
    }
  };
  document.addEventListener('click', event => {
    const add = event.target.closest('.site-add');
    if (add) {
      const id = Number(add.dataset.id); if (!id) return;
      const cart = read(); const existing = cart.find(x => x.id === id);
      if (existing) existing.quantity = Math.min(99, existing.quantity + 1);
      else cart.push({ id, name: add.dataset.name || '', quantity: 1 });
      save(cart); add.textContent = 'В корзине ✓'; setTimeout(() => add.textContent = 'В корзину', 1800);
    }
  });
  const toggle = document.querySelector('.menu-toggle');
  if (toggle) toggle.addEventListener('click', () => { const menu = document.getElementById('mobile-menu'); menu.hidden = !menu.hidden; toggle.setAttribute('aria-expanded', String(!menu.hidden)); });
  const widget = document.querySelector('.contact-widget__toggle');
  if (widget) widget.addEventListener('click', () => { const panel = document.getElementById('contact-widget-panel'); panel.hidden = !panel.hidden; widget.setAttribute('aria-expanded', String(!panel.hidden)); });
  const form = document.getElementById('site-order-form');
  if (form) form.addEventListener('submit', async event => {
    event.preventDefault();
    const cart = read(), result = document.getElementById('order-result');
    if (!cart.length) { result.textContent = 'Добавьте товары в корзину.'; return; }
    const data = new FormData(form), button = form.querySelector('button[type=submit]');
    button.disabled = true; result.textContent = 'Отправляем заявку…';
    const requestID = form.dataset.requestId || crypto.randomUUID(); form.dataset.requestId = requestID;
    try {
      const response = await fetch('/api/site/order', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ request_id: requestID, items: cart.map(x => ({ id: x.id, quantity: x.quantity })),
          name: data.get('customer_name'), phone: data.get('customer_phone'), telegram: data.get('customer_telegram'),
          delivery_method: data.get('delivery_method'), delivery_address: data.get('delivery_address'),
          comment: data.get('customer_comment'), website: data.get('website') }) });
      const body = await response.json();
      if (!response.ok || !body.ok) throw new Error(body.message || 'Не удалось отправить заявку.');
      result.textContent = `Заявка №${body.order_id} сохранена. Менеджер подтвердит цену и наличие.`;
      save([]); delete form.dataset.requestId; form.reset();
    } catch (error) { result.textContent = error.message || 'Не удалось отправить заявку.'; }
    finally { button.disabled = false; }
  });
  update();
})();
