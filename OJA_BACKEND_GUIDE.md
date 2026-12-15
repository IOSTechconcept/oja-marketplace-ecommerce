# OJA Backend Management and Optimization Guide

## What the Backend Is

The OJA backend is the Django application running at `http://127.0.0.1:8000`. The Django administration dashboard is available at `http://127.0.0.1:8000/admin/`.

The storefront is a separate static frontend running at `http://127.0.0.1:8001`.

- **Django superusers** can manage everything.
- **Staff users** need explicit model permissions.
- **Normal frontend customers** cannot access Django admin.
- The frontend account was connected to the Django authentication system, but backend and storefront privileges are controlled separately with `is_staff` and `is_superuser`.

## Backend Account Roles

### Customer

A customer is a normal registered account.

Customers can:

- Use the storefront account page.
- Update their profile.
- Pre-fill delivery details.
- Place orders.
- View linked order history.
- Track an order by reference.

Customers cannot:

- Access Django admin.
- Change products.
- Change order statuses.
- Manage other users or orders.

### Staff

A staff account can access Django admin if `is_staff` is enabled, but it still needs permissions for individual models.

Staff roles may be granted permissions to:

- View products.
- Add or change products.
- View and update orders.
- View customer profiles.
- View users.

### Superuser

A superuser can manage everything and bypass normal permission checks.

Use a superuser only for:

- Initial setup.
- User permission administration.
- Emergency database management.
- Senior developer access.

Do not promote frontend users to superusers.

## Managing the Django Backend

Open PowerShell and run:

```powershell
cd "c:\Users\USER\Documents\html\oja project\oja"
python.exe manage.py migrate
python.exe manage.py runserver 127.0.0.1:8000
```

Open:

- Backend: `http://127.0.0.1:8000/admin/`
- Frontend: `http://127.0.0.1:8001/index.html`

Before administration models appear, register them in their Django app admin files.

## Registering OJA Models in Admin

The `Product`, `Order`, `OrderItem`, `Profile`, and `User` records should be easy to find and filter in the backend.

Typical admin setup includes:

- Product name, category, subcategory, price, and image.
- Order reference, customer, status, total, and creation date.
- Order items and quantities.
- Profile phone number and delivery address.
- User name and email.

Example management tasks:

1. Open Products.
2. Search or filter by category.
3. Change price or description.
4. Add a new product.
5. Open Orders.
6. Change an order status.
7. Open Users.
8. Grant staff permissions only where needed.

## Recommended Order States

The current order model has pending, paid, failed, and cancelled states. Jumia-like fulfilment can also use:

- Pending payment
- Paid
- Processing
- Packed
- Shipped
- Out for delivery
- Delivered
- Cancelled
- Refund requested
- Refunded

Status changes should be accompanied by timestamps and order history whenever that is implemented.

## Daily Backend Workflow

### 1. Product management

- Add new products.
- Verify category and subcategory values.
- Confirm image URLs load.
- Correct price and description data.
- Review discontinued or unavailable products.

### 2. Order management

- Review newly placed pending orders.
- Confirm payment before marking an order paid.
- Move paid orders through fulfilment states.
- Avoid changing an order directly to delivered without a fulfilment process.
- Check linked order items and quantities.

### 3. Customer management

- Use the user list for account support.
- Never expose password values.
- Reset passwords when necessary.
- Use staff permissions instead of superuser access.
- Review profiles for invalid or duplicate contact details.

### 4. Regular maintenance

- Apply Django migrations after model changes.
- Back up the database.
- Review test results.
- Inspect server logs.
- Check that images and API requests remain reachable.

## Database Backups

For the current SQLite development database, create a dated backup before major changes:

```powershell
cd "c:\Users\USER\Documents\html\oja project\oja"
Copy-Item "db.sqlite3" "db-backup-2026-12-15.sqlite3"
```

Create another backup before migrations:

```powershell
python.exe manage.py makemigrations
Copy-Item "db.sqlite3" "db-backup-before-migration.sqlite3"
python.exe manage.py migrate
```

Backups should be stored outside the project directory in a real backup location. Do not keep backups as the only copy of customer data.

## Running Django Migrations

After changing a Django model:

```powershell
python.exe manage.py makemigrations
python.exe manage.py migrate
python.exe manage.py check
```

Only run migrations after reviewing the generated migration files and backing up the database.

## Running Tests

Run tests from the Django project directory:

```powershell
cd "c:\Users\USER\Documents\html\oja project\oja"
python.exe manage.py test
```

Tests should cover:

- Product listing.
- Registration and login.
- Checkout calculations.
- Account order isolation.
- Order detail lookup.
- Invalid payloads.
- Permissions and unauthorized access.

## Security Best Practices

1. Keep superuser accounts rare.
2. Use strong unique passwords.
3. Enable staff access only for trusted operations personnel.
4. Never store passwords in browser storage or source code.
5. Use Django password hashing and session authentication.
6. Keep `DEBUG = False` in production.
7. Set `ALLOWED_HOSTS` to real deployed domains.
8. Set `CORS_ALLOWED_ORIGINS` to trusted frontend origins.
9. Use HTTPS in production.
10. Keep the Django secret key outside source control.
11. Revoke unused staff accounts promptly.
12. Review third-party package updates.

For local development:

```python
DEBUG = True
ALLOWED_HOSTS = ['127.0.0.1', 'localhost']
```

For deployment, replace this with:

```python
DEBUG = False
ALLOWED_HOSTS = ['your-domain.com', 'www.your-domain.com']
CSRF_TRUSTED_ORIGINS = ['https://your-domain.com']
CORS_ALLOWED_ORIGINS = ['https://your-domain.com']
CORS_ALLOW_ALL_ORIGINS = False
```

The production secret key, Paystack keys, and database credentials should be environment variables, not committed into `settings.py`.

## Performance Improvements

### 1. Paginate product API responses

Do not load hundreds of products at once forever. Return a page using parameters such as:

```text
/api/products/?page=1&page_size=20
```

The frontend can request each page when the user scrolls or changes pages.

### 2. Add server-side filtering

Move filtering and sorting from browser JavaScript to Django query parameters:

```text
/api/products/?category=Phones&sort=price_asc
/api/products/?search=mouse
/api/products/?min_price=1000&max_price=50000
```

Advantages:

- Smaller browser responses.
- Faster searches at scale.
- Easier caching.
- Better URLs and browser history.

### 3. Add database indexes

Indexes are useful for fields used in filters and searches.

Potential indexed fields:

- Product category.
- Product subcategory.
- Product name.
- Order reference.
- Order status.
- Order creation date.
- Order user relationship.

Do not add every field as an index. Add only fields used heavily in queries.

### 4. Use Django query optimization

Use:

```python
select_related('user')
```

for one-to-one or foreign-key relationships.

Use:

```python
prefetch_related('items')
```

for reverse relationships and order item collections.

Example:

```python
orders = Order.objects.select_related('user').prefetch_related('items')
```

This reduces repeated database queries.

### 5. Cache common requests

Cache data that changes infrequently:

- Category lists.
- Featured products.
- Popular products.
- Campaign banners.
- Public storefront configuration.

Local development can use Django's dummy or local-memory cache. Production should use Redis.

### 6. Optimize product images

- Resize images before upload.
- Compress large images.
- Use modern formats such as WebP where supported.
- Add image dimensions to reduce layout shift.
- Use a CDN for production delivery.
- Do not store large images inside SQLite.

### 7. Use cloud media storage

Development can use local files or image URLs, but public production should use:

- Cloudinary.
- AWS S3.
- DigitalOcean Spaces.
- Azure Blob Storage.

Cloud storage keeps media out of the application server and avoids a full server disk fill.

### 8. Move from SQLite to PostgreSQL

SQLite is useful for development and very small applications.

PostgreSQL is better for production because it handles:

- Concurrent users.
- Concurrent checkout operations.
- Transactions.
- Larger datasets.
- Backups and replication.

Do not deploy the public storefront using SQLite alone as a database-first architecture.

### 9. Add payment-provider data handling

The Paystack placeholders must become server-side operations.

Required behavior:

- Create a payment transaction from the server.
- Recalculate the order total server-side.
- Send the customer to Paystack securely.
- Verify the transaction server-side.
- Validate the webhook signature.
- Change order status only after verified payment.
- Keep payment provider references in the database.

Never determine payment success only from frontend JavaScript.

### 10. Improve order security

When allowing account order history:

- Filter orders by `request.user`.
- Require authentication.
- Never expose every order through public APIs.
- Keep guest tracking limited to the order reference.
- Do not expose customer email or address through public tracking responses.

## Production Deployment Checklist

Before the public launch:

- Set `DEBUG = False`.
- Set environment variables.
- Remove development credentials.
- Use PostgreSQL.
- Configure HTTPS.
- Configure Redis cache.
- Configure media storage.
- Configure backups.
- Configure log collection.
- Apply migrations.
- Create a separate superuser account.
- Run the test suite.
- Test registration and login.
- Test checkout and account order history.
- Test payment initialization and webhook handling.
- Add monitoring and uptime checks.

## Common Django Commands

```powershell
# Start backend
python.exe manage.py runserver 127.0.0.1:8000

# Check configuration
python.exe manage.py check

# Create migrations
python.exe manage.py makemigrations

# Apply migrations
python.exe manage.py migrate

# Run tests
python.exe manage.py test

# Open Django shell
python.exe manage.py shell

# Create an administrator account
python.exe manage.py createsuperuser
```

## Beginner-Safe Backend Roadmap

### Phase 1: Backend administration

- Register all OJA models in admin.
- Add product stock fields.
- Add category and campaign administration.
- Manage order statuses.

### Phase 2: Security

- Separate staff and superuser roles.
- Remove broad CORS settings in production.
- Use environment variables.
- Enable payment webhook verification.

### Phase 3: Performance

- Paginate products.
- Move filtering server-side.
- Add database indexes.
- Optimize order queries.
- Compress images.

### Phase 4: Production database

- Configure PostgreSQL.
- Test migrations.
- Automate database backups.
- Enable monitoring.

### Phase 5: Operations

- Fulfilment states.
- Order status history.
- Refund workflow.
- Staff activity audit logs.
- Low-stock alerts.

## Important Notes

- `127.0.0.1:8000` is a local Django development server.
- `127.0.0.1:8001` is the local storefront server.
- Django admin is not generated separately for every frontend user.
- Frontend users have normal user accounts unless manually promoted.
- SQLite and Django's development server are suitable for practice, but not the final public deployment architecture.
