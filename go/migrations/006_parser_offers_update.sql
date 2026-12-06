-- Перепарсинг правленого сообщения гасит прежние офферы и обновляет цены.
-- Только эти колонки: парсер не может менять ссылки на вариант и сообщение.
GRANT UPDATE (state, supplier_price_rub, retail_price_rub, valid_until, updated_at, review_reason)
    ON catalog.offers TO sellbuy_parser;
