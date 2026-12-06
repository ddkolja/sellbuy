const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const html = fs.readFileSync(__dirname + '/parser_dashboard.html', 'utf8');
const start = html.indexOf('/* ───────── Итог для бота');
const end = html.indexOf('async function finSave(', start);
assert(start > 0 && end > start);
const script = html.slice(start, end);
const ids = new Map();
const document = {
  getElementById(id) {
    if (!ids.has(id)) ids.set(id, { innerHTML: '', textContent: '', value: '' });
    return ids.get(id);
  },
};
const fixture = {
  catalog: [
    { category: 'Наушники', brand: 'Apple', product: 'AirPods Pro 3', variants: [
      { full_name: 'AirPods Pro 3', supplier_price: 17000, our_price: 18000, supplier: 'Прайс', price_time: '12:00' },
    ] },
    { category: 'Наушники', brand: 'Samsung', product: 'Galaxy Buds', variants: [
      { full_name: 'Galaxy Buds', supplier_price: 9000, our_price: 10000, supplier: 'Smart Opt', price_time: '12:00' },
    ] },
    { category: 'Ноутбуки', brand: 'Apple', product: 'MacBook Air', variants: [
      { full_name: 'MacBook Air 13', supplier_price: 70000, our_price: 74000, supplier: 'Прайс', price_time: '12:00' },
    ] },
  ],
};
const context = vm.createContext({
  document, window: {}, console, setTimeout, clearTimeout,
  SB: {
    api: async () => fixture,
    esc: value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])),
    fmt: value => String(value),
  },
});
vm.runInContext(script, context);

(async () => {
  await context.loadFinal();
  assert.match(document.getElementById('fin-meta').textContent, /Моделей: 3/);
  assert.match(document.getElementById('fin-body').innerHTML, /AirPods Pro 3/);
  assert.match(document.getElementById('fin-body').innerHTML, /Galaxy Buds/);
  assert.match(document.getElementById('fin-body').innerHTML, /MacBook Air/);

  context.finFilterToggle({ target: { dataset: { group: 'category', value: 'Наушники' }, checked: true } });
  assert.doesNotMatch(document.getElementById('fin-body').innerHTML, /MacBook Air/);
  context.finFilterToggle({ target: { dataset: { group: 'brand', value: 'Apple' }, checked: true } });
  assert.doesNotMatch(document.getElementById('fin-body').innerHTML, /Galaxy Buds/);
  context.finFilterToggle({ target: { dataset: { group: 'source', value: 'Прайс' }, checked: true } });
  assert.match(document.getElementById('fin-meta').textContent, /вариантов: 1/);
  context.finFilterToggle({ target: { dataset: { group: 'source', value: 'Smart Opt' }, checked: true } });
  assert.match(document.getElementById('fin-meta').textContent, /вариантов: 1/);
  context.finClearGroup('brand');
  assert.match(document.getElementById('fin-meta').textContent, /вариантов: 2/);
  document.getElementById('fin-q').value = 'Buds';
  context.finRender();
  assert.match(document.getElementById('fin-meta').textContent, /вариантов: 1/);

  context.finClearGroup('category');
  context.finClearGroup('source');
  document.getElementById('fin-q').value = '';
  for (let i = 0; i < 30; i++) fixture.catalog.push({
    category: 'Телефоны', brand: 'Apple', product: `Model ${i}`,
    variants: [{ full_name: `Model ${i} Black`, supplier_price: 10000, our_price: 11000, supplier: 'Прайс' }],
  });
  await context.loadFinal();
  assert.equal((document.getElementById('fin-body').innerHTML.match(/class="fin-group"/g) || []).length, 33);
  console.log('dashboard filters: OK');
})().catch(error => { console.error(error); process.exitCode = 1; });
