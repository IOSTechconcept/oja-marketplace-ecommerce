# OJA Marketplace E-commerce

OJA is a Jumia-inspired Nigerian e-commerce marketplace prototype. It combines a responsive storefront with Django account management, product catalog APIs, shopping cart functionality, order tracking, Django admin, and Paystack checkout integration.

## Features

- 300-product starter catalog
- Category browsing and product search
- Product detail pages
- Persistent shopping cart
- Quantity and removal controls
- Django account registration and login
- Server-side profile and delivery details
- Account order history
- Order tracking by reference
- Django administration for products and orders
- Paystack payment initialization, callback verification, and signed webhooks

## Technologies

- HTML
- CSS
- JavaScript
- Django
- SQLite for local development
- Paystack API

## Local Setup

1. Install dependencies:

```powershell
cd "C:/Users/USER/Documents/html/oja project"
python.exe -m pip install -r oja/requirements.txt
```

2. Create `oja/.env` with local or test credentials:

```env
SECRET_KEY=your-local-django-secret
PAYSTACK_SECRET_KEY=sk_test_your_key
PAYSTACK_PUBLIC_KEY=pk_test_your_key
```

3. Apply migrations and import products:

```powershell
cd oja
python.exe manage.py migrate
python.exe manage.py import_products
```

4. Start the Django backend:

```powershell
python.exe manage.py runserver 127.0.0.1:8000
```

5. Start the storefront in another terminal:

```powershell
cd "C:/Users/USER/Documents/html/oja project"
python.exe -m http.server 8001
```

Open:

- Storefront: `http://127.0.0.1:8001/index.html`
- Django admin: `http://127.0.0.1:8000/admin/`
- Product API: `http://127.0.0.1:8000/api/products/`

## Testing

```powershell
cd oja
python.exe manage.py test
python.exe manage.py check --deploy
python.exe manage.py collectstatic --noinput
```

## Production Configuration

Copy `oja/.env.example` to `oja/.env` locally or configure the same variables in the hosting provider.

Production deployments require:

- `SECRET_KEY` set to a unique random value
- `DEBUG=False`
- `ALLOWED_HOSTS` set to the backend domain
- `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` set to HTTPS frontend/backend domains
- `DATABASE_URL` pointing to managed PostgreSQL
- Live Paystack public and secret keys
- `FRONTEND_TRACKING_URL` set to the deployed order-tracking page
- HTTPS termination with `SECURE_SSL_REDIRECT=True`

The repository includes a `Procfile` for Gunicorn and supports hosted PostgreSQL through `DATABASE_URL`. Serve the static HTML storefront from HTTPS-compatible static hosting, and configure it to call the deployed backend domain.

Never commit `.env`, `db.sqlite3`, Paystack secret keys, or local database files.

## Backend Reference

See [OJA_BACKEND_GUIDE.md](OJA_BACKEND_GUIDE.md) for account roles, backend administration, performance improvements, security, backups, and production readiness.
