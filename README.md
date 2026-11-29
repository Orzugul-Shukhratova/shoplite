# ShopLite

A lightweight e-commerce store prototype: browse products, manage a cart,
check out with a payment simulation, and administer the catalogue from a
dashboard. Built as the capstone project for the UDE5007CM Web Development
module.

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, Flask 3 (blueprints, RESTful JSON API, Jinja2 pages) |
| Database | PostgreSQL (Neon, SSL enabled) |
| Frontend | Bootstrap 5, vanilla JavaScript (fetch), Jinja2 templates |
| Auth | JWT (Flask-JWT-Extended), Werkzeug password hashing |
| Deployment | Render (Gunicorn), environment variables for secrets |

## Project structure

```
shoplite/
├── app/            Flask application package
│   ├── __init__.py Application factory
│   └── config.py   Environment-driven configuration
├── requirements.txt
└── README.md
```

## Getting started

Detailed installation steps will be added here as the project grows
(this file becomes the installation guide deliverable).

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt   # Windows
cp .env.example .env                            # then fill in real values
```

## Status

Day 0 scaffold - see the commit history for progress.
