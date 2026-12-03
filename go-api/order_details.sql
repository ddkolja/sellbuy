-- Дополнительные поля заявки для общей таблицы заказов сайта и Telegram.
ALTER TABLE sales.orders ADD COLUMN IF NOT EXISTS source text NOT NULL DEFAULT '';
ALTER TABLE sales.orders ADD COLUMN IF NOT EXISTS contact_telegram text NOT NULL DEFAULT '';
ALTER TABLE sales.orders ADD COLUMN IF NOT EXISTS delivery_method text NOT NULL DEFAULT '';
ALTER TABLE sales.orders ADD COLUMN IF NOT EXISTS delivery_address text NOT NULL DEFAULT '';
ALTER TABLE sales.orders ADD COLUMN IF NOT EXISTS customer_comment text NOT NULL DEFAULT '';
ALTER TABLE sales.orders ADD COLUMN IF NOT EXISTS payment_method text NOT NULL DEFAULT 'cash_on_delivery';
ALTER TABLE sales.orders ADD COLUMN IF NOT EXISTS client_request_id text;
CREATE UNIQUE INDEX IF NOT EXISTS sales_orders_client_request_id_idx
    ON sales.orders (client_request_id) WHERE client_request_id IS NOT NULL;
