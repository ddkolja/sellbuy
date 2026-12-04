-- Парсер обновляет цену оффера при правке сообщения поставщика и ставит
-- карантин для выбросов цены. Минимум прав: UPDATE только по этим колонкам,
-- без DELETE и TRUNCATE.
GRANT UPDATE (state, supplier_price_rub, retail_price_rub, valid_until, updated_at, review_reason)
    ON catalog.offers TO sellbuy_parser;
