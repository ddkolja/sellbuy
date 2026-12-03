document.addEventListener('DOMContentLoaded', () => {
  const priceCloseAt = Number(window.verandaPriceCloseAt || 0) * 1000;
  if (priceCloseAt) {
    const refreshIfClosed = () => {
      if (Date.now() >= priceCloseAt) window.location.reload();
    };
    window.setTimeout(refreshIfClosed, Math.max(0, priceCloseAt - Date.now() + 500));
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) refreshIfClosed();
    });
  }
  const menuButton = document.querySelector('.menu-toggle');
  const menu = document.querySelector('.mobile-menu');
  if (menuButton && menu) menuButton.addEventListener('click', () => {
    menu.hidden = !menu.hidden;
    menuButton.setAttribute('aria-expanded', menu.hidden ? 'false' : 'true');
  });

  // Keep catalog navigation on the same page while preserving real links and URLs.
  const loadModelVariants = async card => {
    const box = card.querySelector('.model-variants[data-ids]');
    if (!box || box.dataset.loaded || box.dataset.loading) return;
    box.dataset.loading = '1';
    box.textContent = 'Загружаем варианты…';
    try {
      const url = new URL(box.dataset.url, location.origin);
      url.searchParams.set('action', 'veranda_model_variants');
      url.searchParams.set('ids', box.dataset.ids);
      const response = await fetch(url, {credentials:'same-origin', cache:'no-store'});
      const result = await response.json();
      if (!response.ok || !result.success) throw new Error('Variants unavailable');
      box.innerHTML = result.data.html || '<p>Варианты пока недоступны.</p>';
      box.dataset.loaded = '1';
    } catch (_) {
      box.textContent = 'Не удалось загрузить варианты. Закройте и откройте модель ещё раз.';
    } finally {
      delete box.dataset.loading;
    }
  };
  document.addEventListener('toggle', event => {
    if (event.target.matches?.('details.model-card') && event.target.open) loadModelVariants(event.target);
  }, true);
  document.querySelectorAll('details.model-card[open]').forEach(loadModelVariants);
  let moreObserver;
  let moreLoading = false;
  const loadMoreModels = async (link, automatic = false) => {
    if (moreLoading || !link?.isConnected) return;
    moreLoading = true;
    moreObserver?.disconnect();
    const url = link.href;
    link.textContent = 'Загружаем товары…';
    try {
      const response = await fetch(url, {credentials:'same-origin'});
      if (!response.ok) throw new Error('Catalog page unavailable');
      const html = new DOMParser().parseFromString(await response.text(), 'text/html');
      const next = html.querySelector('#veranda-catalog');
      if (!next) throw new Error('Catalog page missing');
      const current = link.closest('#veranda-catalog');
      next.querySelectorAll('.catalog-category-section').forEach(section => {
        const name = section.dataset.category;
        const existing = Array.from(current.querySelectorAll('.catalog-category-section'))
          .find(item => item.dataset.category === name);
        if (existing) {
          section.querySelectorAll('.model-card').forEach(card => existing.querySelector('.catalog-groups').append(card));
        } else {
          link.before(section);
        }
      });
      const nextLink = next.querySelector('.catalog-load-more');
      if (nextLink) {
        link.href = nextLink.href;
        link.textContent = 'Показать ещё товары';
        window.requestAnimationFrame(() => observeMore(link));
      } else {
        link.remove();
      }
    } catch (_) {
      link.textContent = 'Показать ещё товары';
      if (!automatic) window.location.assign(url);
    } finally {
      moreLoading = false;
    }
  };
  const observeMore = link => {
    moreObserver?.disconnect();
    if (!link || !('IntersectionObserver' in window)) return;
    moreObserver = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) loadMoreModels(link, true);
    }, {rootMargin:'600px 0px'});
    moreObserver.observe(link);
  };
  observeMore(document.querySelector('#veranda-catalog .catalog-load-more'));
  let catalogRequest;
  const loadCatalog = async (url, push = true, restoreSearch = false) => {
    const current = document.querySelector('#veranda-catalog');
    if (!current) { window.location.assign(url); return; }
    const search = restoreSearch ? current.querySelector('.catalog-filters input[name="q"]') : null;
    const selection = search ? [search.selectionStart, search.selectionEnd] : null;
    if (catalogRequest) catalogRequest.abort();
    catalogRequest = new AbortController();
    current.classList.add('is-loading');
    try {
      const response = await fetch(url, {credentials:'same-origin', cache:'no-store', signal:catalogRequest.signal});
      if (!response.ok) throw new Error('Catalog unavailable');
      const html = new DOMParser().parseFromString(await response.text(), 'text/html');
      const next = html.querySelector('#veranda-catalog');
      if (!next) throw new Error('Catalog missing');
      if (restoreSearch && current.querySelector('.catalog-filters input[name="q"]')?.value !== ((new URL(url)).searchParams.get('q') || '')) return;
      current.replaceWith(next);
      next.querySelectorAll('details.model-card[open]').forEach(loadModelVariants);
      observeMore(next.querySelector('.catalog-load-more'));
      if (push) history.pushState({catalog:true}, '', url);
      if (restoreSearch) {
        const nextSearch = next.querySelector('.catalog-filters input[name="q"]');
        if (nextSearch) {
          nextSearch.focus({preventScroll:true});
          if (selection && selection[0] !== null) nextSearch.setSelectionRange(...selection);
        }
      } else {
        next.scrollIntoView({block:'start', behavior:'instant'});
      }
    } catch (error) {
      if (error.name !== 'AbortError') window.location.assign(url);
    } finally {
      current.classList.remove('is-loading');
    }
  };
  document.addEventListener('click', event => {
    const more = event.target.closest('#veranda-catalog .catalog-load-more');
    if (more && !event.defaultPrevented && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey && event.button === 0) {
      event.preventDefault();
      loadMoreModels(more);
      return;
    }
    const link = event.target.closest('#veranda-catalog .catalog-category-nav a, #veranda-catalog .catalog-rubric-nav a, #veranda-catalog .catalog-brand-nav a');
    if (!link || event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
    event.preventDefault();
    loadCatalog(link.href);
  });
  document.addEventListener('submit', event => {
    if (!event.target.matches('#veranda-catalog .catalog-filters')) return;
    event.preventDefault();
    const form = event.target;
    const url = new URL(form.action);
    for (const [key, value] of new FormData(form)) if (String(value).trim()) url.searchParams.set(key, value);
    loadCatalog(url.toString(), true, document.activeElement === form.querySelector('input[name="q"]'));
  });
  let catalogSearchTimer;
  document.addEventListener('input', event => {
    if (!event.target.matches('#veranda-catalog .catalog-filters input[name="q"]')) return;
    window.clearTimeout(catalogSearchTimer);
    const form = event.target.form;
    catalogSearchTimer = window.setTimeout(() => form.requestSubmit(), 450);
  });
  document.addEventListener('change', event => {
    if (event.target.matches('#veranda-catalog .catalog-filters select, #veranda-catalog .catalog-filters input[name="available"]')) event.target.form.requestSubmit();
  });
  window.addEventListener('popstate', () => {
    if (document.querySelector('#veranda-catalog')) loadCatalog(location.href, false);
  });

  const widget = document.querySelector('#contact-widget');
  const toggle = widget?.querySelector('.contact-widget__toggle');
  const panel = widget?.querySelector('.contact-widget__panel');
  if (!widget || !toggle || !panel) return;
  const setOpen = open => {
    panel.hidden = !open;
    toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
  };
  toggle.addEventListener('click', () => setOpen(panel.hidden));
  document.addEventListener('click', event => {
    if (!widget.contains(event.target)) setOpen(false);
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !panel.hidden) {
      setOpen(false);
      toggle.focus();
    }
  });
});
