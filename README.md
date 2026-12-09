# ShopLite

A lightweight e-commerce store prototype: browse products, manage a cart,
check out with a payment simulation, and administer the catalogue from a
dashboard. Built as the capstone project for the UDE5007CM Web Development
module.

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, Flask 3 (blueprints, RESTful JSON API, Jinja2 pages) |
| Database | PostgreSQL (Neon, SSL required) |
| Frontend | Bootstrap 5, vanilla JavaScript (fetch), Jinja2 templates |
| Auth | JWT (Flask-JWT-Extended), Werkzeug password hashing |
| Deployment | Render (Gunicorn), environment variables for secrets |

## Project structure

```
shoplite/
├── app/                  Flask application package
│   ├── __init__.py       Application factory and health check
│   ├── auth.py           Authentication API (blueprint)
│   ├── config.py         Environment-driven configuration
│   ├── db.py             Connection pool and parameterised query helpers
│   ├── security.py       Security headers (CSP) and rate limiting
│   └── validation.py     Server-side input validation
├── db/
│   ├── schema.sql        Six related tables, constraints and indexes
│   ├── seed.sql          Demo accounts, categories and sample products
│   ├── migrate.py        Applies schema and seed data
│   └── set_password.py   Sets a new password for an account
├── tests/                pytest suite (validation, functional, security)
├── pytest.ini
├── render.yaml           Render Blueprint (deployment)
├── neon.ts               Neon project configuration (Postgres service)
├── .env.example          Template for the required environment variables
├── requirements.txt
└── README.md
```

## Getting started

Tested with Python 3.12. You need a PostgreSQL database; this project uses
Neon, but any PostgreSQL works.

1. Clone and install the dependencies:

   ```bash
   git clone https://github.com/Orzugul-Shukhratova/shoplite.git
   cd shoplite
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   ```

   (On macOS/Linux use `.venv/bin/` instead of `.venv\Scripts\`.)

2. Copy `.env.example` to `.env` and fill in the values. Secrets stay out of
   Git because `.env` is ignored. With the Neon CLI, `neon deploy` writes the
   two database URLs into `.env`.

3. Create the schema and load the demo data:

   ```bash
   .venv\Scripts\python db/migrate.py --seed
   ```

   `--reset` drops all tables first. Run with `--help` for all options.

4. Start the development server:

   ```bash
   .venv\Scripts\python -m flask --app "app:create_app()" run
   ```

## Running the tests

```bash
.venv\Scripts\python -m pytest
```

78 tests in four files:

| File | Covers |
|---|---|
| `tests/test_validation.py` | Server-side validators for registration, products and checkout (no database) |
| `tests/test_auth.py` | Registration, password hashing, login, token refresh, sign-out revocation |
| `tests/test_shop.py` | Catalogue filters, cart, checkout transaction, stock, price snapshots, payment and cancellation |
| `tests/test_security.py` | Admin-only routes (401/403), per-user record isolation, order state machine, SQL injection, XSS escaping, security headers and CSP nonce, request size limit, rate limiting, production secret checks |

Database tests run in a separate `shoplite_test` schema that is dropped and
rebuilt from `db/schema.sql` and `db/seed.sql` on every run, so the real
tables are never touched. They use `TEST_DATABASE_URL` if set, otherwise
`DATABASE_URL_UNPOOLED` from `.env`; with neither, only the validation tests
run.

## Demo accounts

| Email | Password | Role |
|---|---|---|
| admin@shoplite.test | Admin123! | admin |
| demo@shoplite.test | Demo123! | customer |

These are demo credentials and they are public. Change the admin password
before deploying (see below).

## Deployment (Render)

The live app runs on Render's free plan, reading the same Neon database.
`render.yaml` is a Render Blueprint describing the whole service: build and
start commands (Gunicorn), health check, region and environment variables.

1. Push the repository to GitHub.
2. Lock the admin account, because its seeded password is published here:

   ```bash
   .venv\Scripts\python db/set_password.py admin@shoplite.test
   ```

3. In the Render dashboard choose **New → Blueprint**, connect the GitHub
   repository and pick `main`. Render reads `render.yaml`.
4. When asked for `DATABASE_URL`, paste Neon's **pooled** connection string
   (the host contains `-pooler`, with `sslmode=require`). Render generates
   `SECRET_KEY` and `JWT_SECRET_KEY` itself; secrets never enter Git.
5. Click **Apply**. When the deploy finishes, open
   `https://<service>.onrender.com/api/health`; it should report
   `{"database": "ok", "status": "ok"}`.

Every later push to `main` redeploys automatically, and Render only switches
traffic once `/api/health` answers 200.

How production differs from development:

- `FLASK_ENV=production` turns off debug mode. The app refuses to start
  unless both signing keys are random strings of 32+ characters and
  `DATABASE_URL` is set, so it can never run with guessable keys.
- Render terminates HTTPS and forwards requests; `ProxyFix` trusts that one
  hop, so plain HTTP is redirected to HTTPS and HSTS is sent.
- Gunicorn runs one worker with four threads, so the in-memory rate-limit
  counters stay exact. More workers need a shared Redis
  `RATELIMIT_STORAGE_URI`.
- Database traffic goes through Neon's pooled endpoint over TLS; the schema
  is applied separately with `db/migrate.py` over the direct endpoint.

Free-plan services sleep after 15 minutes without traffic, and the first
request afterwards takes up to a minute. Open the site a minute before a
demo.

## API

All `/api/auth/me`, `/api/auth/refresh`, `/api/cart`, `/api/orders` and
`/api/admin` routes expect an `Authorization: Bearer <token>` header.

| Method | URI | Access | Success | Errors |
|---|---|---|---|---|
| GET | /api/health | public | 200 | 503 |
| POST | /api/auth/register | public | 201 | 400, 409, 429 |
| POST | /api/auth/login | public | 200 | 400, 401, 429 |
| POST | /api/auth/refresh | token | 200 | 401 |
| GET | /api/auth/me | token | 200 | 401, 404 |
| GET | /api/products | public | 200 | 400 |
| GET | /api/products/<id> | public | 200 | 404 |
| POST | /api/products | admin | 201 | 400, 403, 409 |
| PUT | /api/products/<id> | admin | 200 | 400, 403, 404, 409 |
| DELETE | /api/products/<id> | admin | 200 | 403, 404, 409 |
| GET | /api/cart | customer | 200 | 401 |
| POST | /api/cart | customer | 200, 201 | 400, 401, 404, 409 |
| PATCH | /api/cart/<id> | customer | 200 | 400, 401, 404, 409 |
| DELETE | /api/cart/<id> | customer | 200 | 401, 404 |
| DELETE | /api/cart | customer | 200 | 401 |
| POST | /api/orders | customer | 201 | 400, 401, 409 |
| GET | /api/orders | customer | 200 | 401 |
| GET | /api/orders/<id> | owner/admin | 200 | 401, 404 |
| POST | /api/orders/<id>/pay | owner | 200 | 401, 404, 409 |
| POST | /api/orders/<id>/cancel | owner | 200 | 401, 404, 409 |
| GET | /api/admin/orders | admin | 200 | 400, 403 |
| PATCH | /api/admin/orders/<id>/status | admin | 200 | 400, 403, 404, 409 |
| GET | /api/admin/stats | admin | 200 | 401, 403 |

Checkout is a single database transaction: it locks the product rows behind
the cart, re-checks stock, snapshots prices into `order_items`, decrements
stock and empties the cart atomically. Order statuses follow a state machine
(pending → paid → shipped → delivered, with cancellation allowed while active);
cancelling restores stock.

## Security hardening

- **Headers** (Flask-Talisman): a Content-Security-Policy that only runs
  scripts from this site or inline blocks carrying a per-request nonce,
  `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and a strict
  referrer policy. Outside debug mode, HTTP is redirected to HTTPS and HSTS
  is sent.
- **Rate limiting** (Flask-Limiter, per client IP): login 5 per minute and
  30 per hour, registration 10 per hour, everything else 300 per minute.
  Over the limit the API answers `429` with a JSON message; `X-RateLimit-*`
  headers show the remaining budget. `/api/health` is exempt.
- In production the app trusts one proxy hop (`ProxyFix`) so limits use the
  real client IP and HTTPS is detected behind the platform's load balancer.
  Counters live in memory; set `RATELIMIT_STORAGE_URI` to a Redis URL when
  running more than one worker.

## Status

Implemented: six-table PostgreSQL schema with seed data, connection pooling,
authentication API, product catalogue with search and filters, cart, checkout
transaction, order history with payment simulation, admin endpoints, and the
web interface: storefront, account, cart, checkout and order pages, plus an
admin area (dashboard with Chart.js charts at `/admin`, product management at
`/admin/products`, order status management at `/admin/orders`).

Security headers, rate limiting, an automated test suite and the Render
deployment configuration are in place. See the commit history for progress.
