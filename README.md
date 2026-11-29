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
│   └── validation.py     Server-side input validation
├── db/
│   ├── schema.sql        Six related tables, constraints and indexes
│   ├── seed.sql          Demo accounts, categories and sample products
│   └── migrate.py        Applies schema and seed data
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

## Demo accounts

| Email | Password | Role |
|---|---|---|
| admin@shoplite.test | Admin123! | admin |
| demo@shoplite.test | Demo123! | customer |

These are demo credentials. Change the admin password before any public
deployment.

## API

| Method | URI | Success | Errors |
|---|---|---|---|
| GET | /api/health | 200 | 503 |
| POST | /api/auth/register | 201 | 400, 409 |
| POST | /api/auth/login | 200 | 400, 401 |
| POST | /api/auth/refresh | 200 | 401 |
| GET | /api/auth/me | 200 | 401, 404 |

`/api/auth/me` and `/api/auth/refresh` expect an `Authorization: Bearer <token>`
header.

## Status

Implemented: six-table PostgreSQL schema with seed data, connection pooling,
and the authentication API listed above.

Not built yet: products, cart and orders, the web interface, rate limiting and
security headers, automated tests, and deployment. See the commit history for
progress.
