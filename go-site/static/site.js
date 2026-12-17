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
      save(cart);
      add.dataset.original ||= add.textContent;
      add.textContent = 'В корзине ✓';
      setTimeout(() => add.textContent = add.dataset.original, 1800);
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

(() => {
  const menu = document.getElementById('mobile-menu');
  const contact = document.getElementById('contact-widget-panel');
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    for (const panel of [menu, contact]) if (panel && !panel.hidden) {
      panel.hidden = true;
      const button = document.querySelector('[aria-controls="'+panel.id+'"]');
      button.setAttribute('aria-expanded', 'false');
      button.focus();
    }
  });
  const focusSearch = () => {
    if (location.hash === '#search') document.getElementById('search')?.focus();
  };
  window.addEventListener('hashchange', focusSearch);
  focusSearch();
  const zoom = document.querySelector('#zoom');
  document.querySelectorAll('.thumbs a').forEach((a,i) => {
    a.setAttribute('aria-label','Показать фото '+(i+1));
    a.onclick = e => {
      e.preventDefault();
      document.querySelector('.thumbs [aria-current]')?.removeAttribute('aria-current');
      a.setAttribute('aria-current','true');
      zoom.href = a.href;
      zoom.querySelector('img').src = a.href;
    };
  });
  if (zoom && window.HTMLDialogElement) zoom.onclick = e => {
    e.preventDefault();
    const modal = document.createElement('dialog'),close = document.createElement('button');
    modal.className = 'lightbox';
    close.textContent = 'Закрыть ×';
    modal.append(close,zoom.querySelector('img').cloneNode());
    modal.onclick = () => modal.close();
    modal.onclose = () => modal.remove();
    document.body.append(modal);
    modal.showModal();
  };
  for (const list of document.querySelectorAll('.model-variants')) {
    if (list.children.length < 7) continue;
    const search = document.createElement('input');
    search.type = 'search';
    search.placeholder = 'Цвет, память или SIM';
    search.setAttribute('aria-label', 'Найти комплектацию');
    const items = Array.from(list.children);
    search.oninput = () => {
      const words = search.value.toLowerCase().trim().split(/\s+/);
      for (const item of items) item.hidden = !words.every(w => item.textContent.toLowerCase().includes(w));
      empty.hidden = items.some(item => !item.hidden);
    };
    const empty = document.createElement('p');
    empty.hidden = true;
    empty.textContent = 'Таких вариантов нет';
    list.prepend(search,empty);
  }
  const form = document.querySelector('#site-order-form');
  if (form) {
    const address = form.elements.delivery_address;
    const sync = () => { address.required = form.elements.delivery_method.value !== 'pickup'; address.minLength = address.required ? 5 : 0; };
    form.addEventListener('change',sync);
    form.addEventListener('reset',()=>queueMicrotask(sync));
    sync();
  }
})();
