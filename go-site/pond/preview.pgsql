CREATE SCHEMA catalog;
CREATE TABLE catalog.variants(id bigint, display_name text);
CREATE TABLE catalog.current_offers(variant_id bigint, retail_price_rub bigint);
CREATE SCHEMA sales;
CREATE TABLE sales.customers(id bigserial PRIMARY KEY,phone text,name text);
CREATE TABLE sales.orders(id bigserial PRIMARY KEY, customer_id bigint, status text, total_rub numeric,source text,contact_telegram text,delivery_method text,delivery_address text,customer_comment text,payment_method text,client_request_id text UNIQUE);
CREATE TABLE sales.order_items(order_id bigint,wp_product_id bigint,display_name text,price_rub numeric,qty int);
