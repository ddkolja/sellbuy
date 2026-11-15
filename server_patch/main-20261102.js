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
