-- Активация авто-черновиков каталога, накопленных парсером.
-- Телефоны не трогаем: без явного SIM/eSIM владелец запретил заводить товар.
-- Скрипт идемпотентен: повторный запуск ничего не ломает.
begin;

-- 1. Нормализуем названия моделей: снимаем дубль бренда
--    («Vivo / VIVO X300 FE» → «X300 FE»). Считаем ключ по всем моделям,
--    чтобы слить черновик с уже существующей активной моделью или с другим
--    черновиком, а не ловить конфликт уникальности.
create temp table nm on commit drop as
select id, category_id, lower(brand) b, status,
       lower(btrim(case
           when lower(name) like lower(brand) || ' %' then substr(name, length(brand) + 1)
           else name
       end)) norm
from catalog.models;

create temp table model_merge on commit drop as
select d.id src, k.id dst
from nm d
join lateral (
    select n2.id
    from nm n2
    where n2.category_id = d.category_id
      and n2.b = d.b
      and n2.norm = d.norm
    order by (n2.status = 'active') desc, n2.id
    limit 1
) k on true
where d.status = 'draft'
  and d.id <> k.id;

update catalog.variants v set model_id = mm.dst
from model_merge mm where v.model_id = mm.src;

delete from catalog.models m using model_merge mm where m.id = mm.src;

-- 2. Оставшимся черновикам снимаем дубль бренда в названии.
update catalog.models m
set name = btrim(substr(m.name, length(m.brand) + 1))
where m.status = 'draft'
  and lower(m.name) like lower(m.brand) || ' %';

-- 3. Имена вариантов не переписываем: в модели могут быть дубли с «44 mm» и
--    «44mm», и UPDATE упрётся в уникальность. Для выбора активируем один
--    вариант на нормализованный ключ, дубли остаются черновиками.

-- 4. По одному варианту на бренд+имя в категории: планшеты, часы, аксессуары.
--    Ключ нормализуем («44 mm» = «44mm», без /EU/PA), чтобы не завести дубль
--    уже активного товара. Телефоны не трогаем.
create temp table vkeys on commit drop as
select v.id, v.model_id, v.status, m.category_id, lower(m.brand) b, c.name category,
       lower(btrim(regexp_replace(
           regexp_replace(btrim(v.display_name), '\s+([0-9]{1,2})\s*mm', ' \1mm', 'gi'),
           '/(EU|PA)(/(EU|PA))*\b', '', 'gi'))) k
from catalog.variants v
join catalog.models m on m.id = v.model_id
join catalog.categories c on c.id = m.category_id;

create temp table act_variants on commit drop as
select id, model_id from (
    select d.id, d.model_id,
           row_number() over (
               partition by d.category_id, d.b, d.k
               order by (select count(*) from catalog.offers o where o.variant_id = d.id) desc, d.id
           ) rn
    from vkeys d
    where d.status = 'draft'
      and d.category in ('Планшеты', 'Часы', 'Аксессуары', 'Наушники', 'Акустика', 'Умные колонки')
      and exists (select 1 from catalog.offers o where o.variant_id = d.id)
      and not exists (
          select 1 from vkeys a
          where a.status = 'active'
            and a.category_id = d.category_id
            and a.b = d.b
            and a.k = d.k
      )
) s where rn = 1;

-- 5. Активируем выбранные варианты и их модели.
update catalog.variants v
set status = 'active',
    specs = case
        when v.specs <> '{}'::jsonb then v.specs
        else coalesce(
            nullif(jsonb_strip_nulls(jsonb_build_object(
                'memory', (regexp_match(v.display_name, '(\d+/\d+\s*(?:GB|TB))', 'i'))[1],
                'size', (regexp_match(v.display_name, '(\d+\s*mm)', 'i'))[1],
                'color', (regexp_match(v.display_name, '(Black|White|Silver|Grey|Gray|Blue|Green|Yellow|Cream|Graphite|Titanium|Purple|Orange|Gold|Midnight|Starlight)', 'i'))[1]
            )), '{}'::jsonb),
            '{"source":"prices"}'::jsonb)
    end,
    verification_ref = coalesce(nullif(v.verification_ref, ''), 'auto:prices ' || to_char(now(), 'YYYY-MM-DD'))
where v.id in (select id from act_variants);

update catalog.models m
set status = 'active'
where m.status = 'draft'
  and m.id in (select distinct model_id from act_variants);

select c.name category, count(v.id) activated
from catalog.variants v
join catalog.models m on m.id = v.model_id
join catalog.categories c on c.id = m.category_id
where v.id in (select id from act_variants)
group by 1 order by 1;

commit;
