-- ShopLite seed data (idempotent: re-running never duplicates rows).
--
-- Development accounts (scrypt hashes generated with Werkzeug's
-- generate_password_hash - plain-text passwords are never stored):
--   admin@shoplite.test / Admin123!   (role: admin)
--   demo@shoplite.test  / Demo123!    (role: customer)
--
-- These are demo credentials only, safe to document because the database
-- holds no real user data.

INSERT INTO users (name, email, password_hash, role) VALUES
    ('Store Admin',   'admin@shoplite.test', 'scrypt:32768:8:1$s2YOTKABgFNlZReS$115dc0592183935cf11148ca5d12d59abe2dd6d8c541bdbda30fbf32eb7798599c00f8e4ac48ee2350ba660f99e6d91ab0b68f2e3875a816858b3157bd517c9e', 'admin'),
    ('Demo Customer', 'demo@shoplite.test',  'scrypt:32768:8:1$gmFiWxZ0L2mQpUtc$1127f6a9f581ddbe0c511bf93e43d6f4cdeea1568ba8c1939fc1977f17ef788d2dcd30b52f740ba41601f1a6f520a8835498f8122012f806e4bfec1a6c032c6c', 'customer')
ON CONFLICT (email) DO NOTHING;

INSERT INTO categories (name, description) VALUES
    ('Electronics',     'Gadgets, audio and photography gear'),
    ('Books',           'Technical books and reference titles'),
    ('Home & Kitchen',  'Everyday tools for cooking and home'),
    ('Fashion',         'Clothing and accessories'),
    ('Sports',          'Fitness and outdoor equipment'),
    ('Beauty',          'Skincare and personal care')
ON CONFLICT (name) DO NOTHING;

INSERT INTO products (category_id, name, description, price, stock, image_url) VALUES
    ((SELECT id FROM categories WHERE name = 'Electronics'), 'Wireless Noise-Cancelling Headphones', 'Over-ear Bluetooth headphones with 30-hour battery life',      129.99,  45, '/static/img/products/electronics-01.svg'),
    ((SELECT id FROM categories WHERE name = 'Electronics'), 'Mechanical Keyboard RGB',              'Hot-swappable switches with per-key RGB backlighting',          89.50,  30, '/static/img/products/electronics-02.svg'),
    ((SELECT id FROM categories WHERE name = 'Electronics'), '4K Action Camera',                     'Waterproof 4K camera with image stabilisation',                199.00,  15, '/static/img/products/electronics-03.svg'),
    ((SELECT id FROM categories WHERE name = 'Books'),       'Clean Code',                           'A Handbook of Agile Software Craftsmanship by Robert C. Martin', 32.99, 60, '/static/img/products/books-01.svg'),
    ((SELECT id FROM categories WHERE name = 'Books'),       'Designing Data-Intensive Applications', 'The big ideas behind reliable, scalable systems',              44.90,  25, '/static/img/products/books-02.svg'),
    ((SELECT id FROM categories WHERE name = 'Home & Kitchen'), 'Stainless Steel Vacuum Flask 750ml', 'Keeps drinks hot for 12 hours, cold for 24',                    19.99, 120, '/static/img/products/home-kitchen-01.svg'),
    ((SELECT id FROM categories WHERE name = 'Home & Kitchen'), 'Ceramic Non-Stick Frying Pan 28cm',  'PFOA-free ceramic coating, induction ready',                    34.50,  55, '/static/img/products/home-kitchen-02.svg'),
    ((SELECT id FROM categories WHERE name = 'Fashion'),     'Classic Denim Jacket',                 'Mid-weight denim jacket with button front',                     59.99,  40, '/static/img/products/fashion-01.svg'),
    ((SELECT id FROM categories WHERE name = 'Fashion'),     'Merino Wool Beanie',                   'Soft 100% merino wool beanie in charcoal',                      24.00,  75, '/static/img/products/fashion-02.svg'),
    ((SELECT id FROM categories WHERE name = 'Sports'),      'Yoga Mat 6mm Non-Slip',                'Textured TPE mat with carry strap',                             21.99,  90, '/static/img/products/sports-01.svg'),
    ((SELECT id FROM categories WHERE name = 'Sports'),      'Adjustable Dumbbell Set 24kg',         'Space-saving dumbbells with quick-lock adjustment',            149.00,  10, '/static/img/products/sports-02.svg'),
    ((SELECT id FROM categories WHERE name = 'Beauty'),      'Vitamin C Brightening Serum 30ml',     'Antioxidant serum with 15% vitamin C',                          27.50,  65, '/static/img/products/beauty-01.svg')
ON CONFLICT (name) DO NOTHING;
