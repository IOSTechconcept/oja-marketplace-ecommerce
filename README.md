# OJA - Your Mobile Market

This is a simple e-commerce website built with HTML, CSS, and JavaScript. It features a product catalog, a shopping cart, and a product details page.

## Features

- View a list of products
- **New:** Hero banner on the home page
- **New:** Styled category sidebar for easy navigation
- Search for products
- View product details
- Add products to the shopping cart
- View the shopping cart
- Update item quantities in the cart
- Remove items from the cart

## Technologies Used

- HTML
- CSS
- JavaScript

## How to run

1. Install the Python dependencies from `oja/requirements.txt`.
2. From the `oja` directory, run `python manage.py migrate`.
3. Import the starter catalog with `python manage.py import_products`.
4. Start Django with `python manage.py runserver`.
5. Serve the project-root frontend with a local static server. It requests products from `http://127.0.0.1:8000/api/products/`.

## How to Contribute

1. Fork the repository.
2. Create a new branch for your feature or bug fix.
3. Make your changes and commit them with descriptive messages.
4. Push your changes to your fork.
5. Create a pull request to the main repository.
"" product model can be analyzed via  name, description, price, and image fields.""