-- ShopLite database schema (PostgreSQL / Neon)
--
-- Six related tables describe the shop:
--   users, categories, products, cart_items, orders, order_items
-- One more (revoked_tokens) supports authentication; see below.
--
-- Relational design notes (report section 4 / viva):
--   * cart_items  = many-to-many junction between users and products (the live cart)
--   * order_items = many-to-many junction between orders and products, and it
--     snapshots unit_price so later price changes never rewrite history
--   * ON DELETE RESTRICT protects records that must survive (ordered products,
--     order history); ON DELETE CASCADE removes dependent rows that make no
--     sense on their own (cart rows when the user or product disappears)
--   * CHECK constraints stop bad data (price > 0, stock >= 0, quantity > 0)
--   * identity columns replace the legacy SERIAL type

CREATE TABLE IF NOT EXISTS users (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name          VARCHAR(100)  NOT NULL,
    email         VARCHAR(255)  NOT NULL UNIQUE,
    password_hash VARCHAR(255)  NOT NULL,
    role          VARCHAR(20)   NOT NULL DEFAULT 'customer'
                  CHECK (role IN ('customer', 'admin')),
    created_at    TIMESTAMPTZ   NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    description VARCHAR(500)
);

CREATE TABLE IF NOT EXISTS products (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    category_id INTEGER      NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    name        VARCHAR(150) NOT NULL UNIQUE,
    description TEXT,
    price       NUMERIC(10, 2) NOT NULL CHECK (price > 0),
    stock       INTEGER      NOT NULL DEFAULT 0 CHECK (stock >= 0),
    image_url   VARCHAR(500),
    is_active   BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS cart_items (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    BIGINT  NOT NULL REFERENCES users(id)    ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    quantity   INTEGER NOT NULL CHECK (quantity > 0),
    added_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, product_id)
);

CREATE TABLE IF NOT EXISTS orders (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id          BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    status           VARCHAR(20) NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending', 'paid', 'shipped', 'delivered', 'cancelled')),
    total            NUMERIC(12, 2) NOT NULL CHECK (total >= 0),
    shipping_address VARCHAR(255) NOT NULL,
    payment_ref      VARCHAR(50),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS order_items (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id   BIGINT  NOT NULL REFERENCES orders(id)    ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    quantity   INTEGER NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(10, 2) NOT NULL CHECK (unit_price > 0),
    UNIQUE (order_id, product_id)
);

-- Indexes on foreign-key columns used in joins and lookups
CREATE INDEX IF NOT EXISTS idx_products_category  ON products (category_id);
CREATE INDEX IF NOT EXISTS idx_cart_items_user    ON cart_items (user_id);
CREATE INDEX IF NOT EXISTS idx_orders_user        ON orders (user_id);
CREATE INDEX IF NOT EXISTS idx_order_items_order  ON order_items (order_id);

-- Operational table, not part of the shop's domain model: stores the IDs of
-- refresh tokens that were signed out, so they cannot be used again.
CREATE TABLE IF NOT EXISTS revoked_tokens (
    token_id   VARCHAR(36) PRIMARY KEY,
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_revoked_tokens_expires ON revoked_tokens (expires_at);
