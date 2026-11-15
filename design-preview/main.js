const menu = document.querySelector('.menu');
const mobileNav = document.querySelector('.mobile-nav');
menu.addEventListener('click', () => {
  const open = menu.getAttribute('aria-expanded') !== 'true';
  menu.setAttribute('aria-expanded', String(open));
  mobileNav.hidden = !open;
});
mobileNav.querySelectorAll('a').forEach(link => link.addEventListener('click', () => {
  mobileNav.hidden = true;
  menu.setAttribute('aria-expanded', 'false');
}));
const search = document.querySelector('.search-overlay');
document.querySelector('.search-trigger').addEventListener('click', () => {
  search.hidden = false;
  document.querySelector('#site-search').focus();
});
document.querySelector('.search-close').addEventListener('click', () => { search.hidden = true; });
search.addEventListener('click', event => { if (event.target === search) search.hidden = true; });
document.addEventListener('keydown', event => { if (event.key === 'Escape') search.hidden = true; });
