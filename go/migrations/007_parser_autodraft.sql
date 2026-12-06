-- Автосоздание черновиков каталога из прайсов (решение владельца).
-- Только INSERT: парсер ничего не правит и не удаляет в каталоге. Черновики
-- (status='draft') не видны на сайте и в API; активация требует specs и
-- verification_ref и делается вручную.
GRANT INSERT ON catalog.models, catalog.variants TO sellbuy_parser;
