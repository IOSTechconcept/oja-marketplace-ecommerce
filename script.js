
document.addEventListener('DOMContentLoaded', () => {
    let allProducts = [];
    let cart = JSON.parse(localStorage.getItem('cart')) || [];
    const apiBaseUrl = window.OJA_API_BASE_URL || 'http://127.0.0.1:8000';

    function fetchProducts() {
        return fetch(`${apiBaseUrl}/api/products/`).then(response => {
            if (!response.ok) {
                throw new Error(`Product request failed: ${response.status}`);
            }
            return response.json();
        });
    }

    function saveCart() {
        localStorage.setItem('cart', JSON.stringify(cart));
    }

    function updateCartCount() {
        const cartLink = document.querySelector('nav a[href="cart.html"]');
        if (cartLink) {
            const totalItems = cart.reduce((total, item) => total + item.quantity, 0);
            cartLink.textContent = `Cart (${totalItems})`;
        }
    }

    function addToCart(productId) {
        const product = allProducts.find(p => p.id == productId);
        if (product) {
            const cartItem = cart.find(item => item.id == productId);
            if (cartItem) {
                cartItem.quantity++;
            } else {
                cart.push({ id: productId, quantity: 1, name: product.name, price: product.price, image: product.image });
            }
            saveCart();
            updateCartCount();
        }
    }

    function removeFromCart(productId) {
        cart = cart.filter(item => item.id != productId);
        saveCart();
        updateCartCount();
        if (window.location.pathname.endsWith('cart.html')) {
            renderCartPage();
        }
    }

    function updateQuantity(productId, change) {
        const cartItem = cart.find(item => item.id == productId);
        if (cartItem) {
            cartItem.quantity += change;
            if (cartItem.quantity <= 0) {
                removeFromCart(productId);
            } else {
                saveCart();
                updateCartCount();
                if (window.location.pathname.endsWith('cart.html')) {
                    renderCartPage();
                }
            }
        }
    }
    
    function clearCart() {
        if (confirm('Are you sure you want to clear your cart?')) {
            cart = [];
            saveCart();
            updateCartCount();
            renderCartPage();
        }
    }

    async function getCsrfToken(path = '/payments/csrf/') {
        const response = await fetch(`${apiBaseUrl}${path}`, {
            method: 'GET',
            credentials: 'include'
        });

        if (!response.ok) {
            throw new Error('Unable to fetch CSRF token.');
        }

        const data = await response.json();
        return data.csrfToken;
    }

    async function checkoutCart(form) {
        if (!cart.length) {
            alert('Your cart is empty.');
            return;
        }

        const formData = new FormData(form);
        const name = String(formData.get('name') || '').trim();
        const email = String(formData.get('email') || '').trim();
        const phone = String(formData.get('phone') || '').trim();
        const address = String(formData.get('address') || '').trim();

        if (!name || !email || !phone || !address) {
            alert('Please fill in your name, email, phone number, and delivery address to continue.');
            return;
        }

        const payload = {
            customer: {
                name,
                email,
                phone,
                address,
            },
            items: cart.map(item => ({
                product_id: Number(item.id),
                quantity: Number(item.quantity)
            }))
        };

        try {
            const csrfToken = await getCsrfToken();
            const response = await fetch(`${apiBaseUrl}/payments/checkout/`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken
                },
                credentials: 'include',
                body: JSON.stringify(payload)
            });

            const result = await response.json();
            if (!response.ok) {
                throw new Error(result.error || 'Checkout failed.');
            }

            localStorage.setItem('lastOrder', JSON.stringify({
                reference: result.reference,
                status: result.status,
                total: result.total
            }));

            if (result.authorization_url) {
                window.location.assign(result.authorization_url);
                return;
            }

            throw new Error('Payment authorization was not created.');
        } catch (error) {
            console.error('Checkout error:', error);
            alert(error.message || 'Unable to complete checkout. Please try again.');
        }
    }

    const orderTrackingForm = document.getElementById('order-tracking-form');
    if (orderTrackingForm) {
        const referenceInput = orderTrackingForm.elements.reference;
        const orderResult = document.getElementById('order-tracking-result');
        const searchParams = new URLSearchParams(window.location.search);
        const referenceFromUrl = searchParams.get('reference');

        function showOrder(order) {
            const paymentParam = new URLSearchParams(window.location.search).get('payment');
            if (paymentParam === 'success' && order.status === 'paid') {
                cart = [];
                saveCart();
                updateCartCount();
            }

            orderResult.replaceChildren();

            const heading = document.createElement('h3');
            heading.textContent = `Order ${order.reference}`;
            const summary = document.createElement('p');
            summary.textContent = `Status: ${order.status} | Total: $${Number(order.total).toFixed(2)}`;
            const placedAt = document.createElement('p');
            placedAt.textContent = `Placed: ${new Date(order.created_at).toLocaleString()}`;
            const itemList = document.createElement('ul');

            order.items.forEach(item => {
                const listItem = document.createElement('li');
                listItem.textContent = `${item.product_name} x ${item.quantity} - $${(Number(item.unit_price) * item.quantity).toFixed(2)}`;
                itemList.appendChild(listItem);
            });

            orderResult.append(heading, summary, placedAt, itemList);
        }

        orderTrackingForm.addEventListener('submit', async event => {
            event.preventDefault();
            const reference = referenceInput.value.trim();
            orderResult.textContent = 'Looking up your order...';

            try {
                const response = await fetch(`${apiBaseUrl}/payments/orders/${encodeURIComponent(reference)}/`);
                const result = await response.json();
                if (!response.ok) {
                    throw new Error(result.error || 'We could not find that order. Check the reference and try again.');
                }
                showOrder(result);
            } catch (error) {
                orderResult.textContent = error.message || 'Unable to look up your order right now.';
            }
        });

        if (referenceFromUrl) {
            referenceInput.value = referenceFromUrl;
            orderTrackingForm.requestSubmit();
        }
    }

    // Product Listing Page
    if (window.location.pathname.endsWith('index.html') || window.location.pathname.endsWith('/')) {
        const productList = document.getElementById('product-list');
        const categoryList = document.getElementById('category-list');
        const searchForm = document.querySelector('.search-form');
        const catalogStatus = document.getElementById('catalog-status');

        productList.innerHTML = '<p class="empty-state">Loading products...</p>';
        catalogStatus.textContent = 'Loading catalog...';

        fetchProducts()
            .then(data => {
                allProducts = data;
                populateCategories(allProducts);
                renderProducts(allProducts);
            })
            .catch(error => {
                console.error('Error fetching products:', error);
                productList.innerHTML = '<p class="empty-state">The catalog could not be loaded. Please try again shortly.</p>';
                catalogStatus.textContent = '';
            });

        function populateCategories(products) {
            const categories = ['All', ...new Set(products.map(p => p.category))];
            const validCategories = categories.filter(c => c);
            const sortedCategories = validCategories.sort((a, b) => {
                if (a === 'All') return -1;
                if (b === 'All') return 1;
                return a.localeCompare(b);
            });

            sortedCategories.forEach(category => {
                const li = document.createElement('li');
                const link = document.createElement('a');
                link.href = '#';
                link.textContent = category;
                link.dataset.category = category;
                if (category === 'All') link.classList.add('active');
                li.appendChild(link);
                categoryList.appendChild(li);
            });
        }

        function renderProducts(products) {
            productList.innerHTML = '';

            catalogStatus.textContent = `${products.length} ${products.length === 1 ? 'product' : 'products'} found`;

            if (!products.length) {
                productList.innerHTML = '<p class="empty-state">No products match your search.</p>';
                return;
            }

            const groupedProducts = products.reduce((grouped, product) => {
                if (!grouped[product.category]) {
                    grouped[product.category] = [];
                }
                grouped[product.category].push(product);
                return grouped;
            }, {});

            const categories = Object.keys(groupedProducts).sort((a, b) => a.localeCompare(b));

            categories.forEach(category => {
                const categorySection = document.createElement('section');
                categorySection.className = 'product-category-section';

                const header = document.createElement('div');
                header.className = 'category-header';
                header.innerHTML = `<h3>${category}</h3>`;

                const grid = document.createElement('div');
                grid.className = 'category-product-grid';

                groupedProducts[category].forEach(product => {
                    const productCard = document.createElement('article');
                    productCard.className = 'product-card';
                    productCard.innerHTML = `
                        <a href="product.html?id=${product.id}">
                            <img src="${product.image}" alt="${product.name}" onerror="this.onerror=null;this.src='market.jpg'">
                            <div class="product-card-content">
                                <span class="product-category">${product.category}</span>
                                <h3>${product.name}</h3>
                                <p>$${product.price.toFixed(2)}</p>
                            </div>
                        </a>
                        <button data-product-id="${product.id}">Add to Cart</button>
                    `;
                    grid.appendChild(productCard);
                });

                categorySection.appendChild(header);
                categorySection.appendChild(grid);
                productList.appendChild(categorySection);
            });
        }

        categoryList.addEventListener('click', (e) => {
            if (e.target.tagName === 'A') {
                e.preventDefault();
                const category = e.target.dataset.category;
                categoryList.querySelectorAll('a').forEach(link => link.classList.toggle('active', link === e.target));
                const filteredProducts = category === 'All'
                    ? allProducts
                    : allProducts.filter(p => p.category === category);
                renderProducts(filteredProducts);
            }
        });

        if (searchForm) {
            searchForm.addEventListener('submit', (e) => {
                e.preventDefault();
                const searchTerm = e.target.search.value.toLowerCase().trim();
                categoryList.querySelectorAll('a').forEach(link => link.classList.remove('active'));
                const filteredProducts = searchTerm
                    ? allProducts.filter(product =>
                        [product.name, product.category, product.subcategory]
                            .some(value => String(value || '').toLowerCase().includes(searchTerm))
                    )
                    : allProducts;
                renderProducts(filteredProducts);
                document.getElementById('product-section').scrollIntoView({ behavior: 'smooth', block: 'start' });
            });
        }

        productList.addEventListener('click', (e) => {
            if (e.target.tagName === 'BUTTON') {
                const productId = e.target.dataset.productId;
                addToCart(productId);
                e.target.textContent = 'Added';
                e.target.classList.add('added');
                window.setTimeout(() => {
                    e.target.textContent = 'Add to Cart';
                    e.target.classList.remove('added');
                }, 900);
            }
        });
    }

    // Product Details Page
    if (window.location.pathname.endsWith('product.html')) {
        const productId = new URLSearchParams(window.location.search).get('id');
        const productDetailsContainer = document.getElementById('product-details-container');

        fetchProducts()
            .then(data => {
                allProducts = data;
                const product = allProducts.find(p => p.id == productId);
                if (product && productDetailsContainer) {
                    productDetailsContainer.innerHTML = `
                        <div class="product-details">
                            <img src="${product.image}" alt="${product.name}">
                            <div class="product-info">
                                <h2>${product.name}</h2>
                                <p>${product.description || ''}</p>
                                <p class="price">$${product.price.toFixed(2)}</p>
                                <button data-product-id="${product.id}">Add to Cart</button>
                            </div>
                        </div>
                    `;
                    const addToCartButton = productDetailsContainer.querySelector('button');
                    addToCartButton.addEventListener('click', () => {
                        addToCart(product.id);
                    });
                }
            });
    }

    // Cart Page
    if (window.location.pathname.endsWith('cart.html')) {
        const cartItemsContainer = document.getElementById('cart-items');
        const cartSummaryContainer = document.getElementById('cart-summary');

        function renderCartPage() {
            if (!cartItemsContainer || !cartSummaryContainer) return;

            cartItemsContainer.innerHTML = '';
            if (cart.length === 0) {
                cartItemsContainer.innerHTML = '<p>Your cart is empty.</p>';
                cartSummaryContainer.innerHTML = '';
                return;
            }

            let totalPrice = 0;
            cart.forEach(item => {
                const cartItem = document.createElement('div');
                cartItem.className = 'cart-item';
                cartItem.innerHTML = `
                    <img src="${item.image}" alt="${item.name}">
                    <div>
                        <h3>${item.name}</h3>
                        <p>$${item.price.toFixed(2)}</p>
                        <div class="quantity-controls">
                            <button class="quantity-btn minus-btn" data-id="${item.id}">-</button>
                            <span>${item.quantity}</span>
                            <button class="quantity-btn plus-btn" data-id="${item.id}">+</button>
                        </div>
                        <button class="remove-from-cart" data-id="${item.id}">Remove</button>
                    </div>
                `;
                cartItemsContainer.appendChild(cartItem);
                totalPrice += item.price * item.quantity;
            });

            const lastOrder = JSON.parse(localStorage.getItem('lastOrder') || 'null');
            const confirmationMarkup = lastOrder ? `
                <div class="order-confirmation">
                    <h4>Order placed</h4>
                    <p>Reference: ${lastOrder.reference}</p>
                    <p>Status: ${lastOrder.status}</p>
                    <p>Total: $${Number(lastOrder.total).toFixed(2)}</p>
                    <a href="order-tracking.html?reference=${encodeURIComponent(lastOrder.reference)}">Track this order</a>
                </div>
            ` : '';

            cartSummaryContainer.innerHTML = `
                <h3>Cart Summary</h3>
                <p>Total: $${totalPrice.toFixed(2)}</p>
                ${confirmationMarkup}
                <form id="checkout-form" class="checkout-form">
                    <h4>Delivery Details</h4>
                    <div class="checkout-grid">
                        <label>
                            Full name
                            <input type="text" name="name" value="" required>
                        </label>
                        <label>
                            Email
                            <input type="email" name="email" value="" required>
                        </label>
                        <label>
                            Phone number
                            <input type="tel" name="phone" value="" required>
                        </label>
                        <label class="full-width">
                            Delivery address
                            <textarea name="address" rows="3" required></textarea>
                        </label>
                    </div>
                    <div class="checkout-actions">
                        <button type="submit" class="checkout-submit">Place Order</button>
                        <button type="button" id="clear-cart" class="clear-cart">Clear Cart</button>
                    </div>
                </form>
            `;

            const checkoutForm = document.getElementById('checkout-form');
            if (checkoutForm) {
                fetch(`${apiBaseUrl}/accounts/me/`, { credentials: 'include' })
                    .then(response => response.ok ? response.json() : null)
                    .then(result => {
                        if (!result?.user) return;
                        checkoutForm.elements.name.value = result.user.name || '';
                        checkoutForm.elements.email.value = result.user.email || '';
                        checkoutForm.elements.phone.value = result.user.phone || '';
                        checkoutForm.elements.address.value = result.user.address || '';
                    })
                    .catch(() => {});

                checkoutForm.addEventListener('submit', (event) => {
                    event.preventDefault();
                    checkoutCart(checkoutForm);
                });
            }

            const removeButtons = document.querySelectorAll('.remove-from-cart');
            removeButtons.forEach(button => {
                button.addEventListener('click', (event) => {
                    const productId = event.target.dataset.id;
                    removeFromCart(productId);
                });
            });

            const plusButtons = document.querySelectorAll('.plus-btn');
            plusButtons.forEach(button => {
                button.addEventListener('click', (event) => {
                    const productId = event.target.dataset.id;
                    updateQuantity(productId, 1);
                });
            });

            const minusButtons = document.querySelectorAll('.minus-btn');
            minusButtons.forEach(button => {
                button.addEventListener('click', (event) => {
                    const productId = event.target.dataset.id;
                    updateQuantity(productId, -1);
                });
            });

            const clearCartButton = document.getElementById('clear-cart');
            if (clearCartButton) {
                clearCartButton.addEventListener('click', clearCart);
            }
        }
        renderCartPage();
    }


    updateCartCount();

    // Keep navigation and account pages connected to the Django session.
    fetch(`${apiBaseUrl}/accounts/me/`, { credentials: 'include' })
        .then(response => response.ok ? response.json() : null)
        .then(result => {
            if (!result?.user) {
                localStorage.removeItem('loggedInUser');
                return;
            }
            localStorage.setItem('loggedInUser', JSON.stringify(result.user));
            document.querySelectorAll('nav a[href="login.html"]').forEach(link => {
                link.textContent = 'Account';
                link.href = 'account.html';
            });
        })
        .catch(() => {});

    const accountProfile = document.getElementById('account-profile');
    if (accountProfile) {
        const accountStatus = document.getElementById('account-status');
        const ordersSection = document.getElementById('account-orders');
        const ordersList = document.getElementById('account-orders-list');
        const profileForm = document.getElementById('profile-form');

        fetch(`${apiBaseUrl}/accounts/me/`, { credentials: 'include' })
            .then(response => response.ok ? response.json() : null)
            .then(result => {
                if (!result?.user) {
                    window.location.href = 'login.html';
                    return;
                }

                const user = result.user;
                document.getElementById('profile-name').value = user.name || '';
                document.getElementById('profile-email').value = user.email || '';
                document.getElementById('profile-phone').value = user.phone || '';
                document.getElementById('profile-address').value = user.address || '';
                accountStatus.textContent = '';
                accountProfile.hidden = false;
                ordersSection.hidden = false;
                localStorage.setItem('loggedInUser', JSON.stringify(user));

                fetch(`${apiBaseUrl}/payments/my-orders/`, { credentials: 'include' })
                    .then(response => response.ok ? response.json() : null)
                    .then(orderData => {
                        ordersList.innerHTML = '';
                        if (!orderData || !orderData.results.length) {
                            ordersList.innerHTML = '<p>You have no orders yet.</p>';
                            return;
                        }
                        orderData.results.forEach(order => {
                            const article = document.createElement('article');
                            article.innerHTML = `
                                <h4>Order ${order.reference}</h4>
                                <p>Status: ${order.status}</p>
                                <p>Total: $${Number(order.total).toFixed(2)}</p>
                                <a href="order-tracking.html?reference=${encodeURIComponent(order.reference)}">Track order</a>
                            `;
                            ordersList.appendChild(article);
                        });
                    });
            });

        profileForm.addEventListener('submit', async (event) => {
            event.preventDefault();
            try {
                const csrfToken = await getCsrfToken('/accounts/csrf/');
                const response = await fetch(`${apiBaseUrl}/accounts/profile/`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken
                    },
                    credentials: 'include',
                    body: JSON.stringify(Object.fromEntries(new FormData(profileForm)))
                });
                const result = await response.json();
                if (!response.ok) throw new Error(result.error || 'Unable to save profile.');
                localStorage.setItem('loggedInUser', JSON.stringify(result.user));
                alert('Profile updated successfully!');
            } catch (error) {
                alert(error.message || 'Unable to save profile.');
            }
        });

        document.getElementById('logout-button').addEventListener('click', async () => {
            try {
                const csrfToken = await getCsrfToken('/accounts/csrf/');
                await fetch(`${apiBaseUrl}/accounts/logout/`, {
                    method: 'POST',
                    headers: { 'X-CSRFToken': csrfToken },
                    credentials: 'include'
                });
                localStorage.removeItem('loggedInUser');
                window.location.href = 'login.html';
            } catch (error) {
                alert(error.message || 'Unable to logout.');
            }
        });
    }

    // Signup and Login
    const signupForm = document.getElementById('signup-form');
    const loginForm = document.getElementById('login-form');

    if (signupForm) {
        signupForm.addEventListener('submit', async (event) => {
            event.preventDefault();
            const name = document.getElementById('name').value.trim();
            const email = document.getElementById('email').value.trim();
            const phone = document.getElementById('phone').value.trim();
            const password = document.getElementById('password').value;
            const confirmPassword = document.getElementById('confirm-password').value;

            if (!email && !phone) {
                alert('Please enter either an email or a phone number.');
                return;
            }
            if (password !== confirmPassword) {
                alert('Passwords do not match.');
                return;
            }

            try {
                const csrfToken = await getCsrfToken('/accounts/csrf/');
                const response = await fetch(`${apiBaseUrl}/accounts/register/`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken
                    },
                    credentials: 'include',
                    body: JSON.stringify({ name, email, phone, password })
                });
                const result = await response.json();
                if (!response.ok) throw new Error(result.error || 'Sign up failed.');

                localStorage.setItem('loggedInUser', JSON.stringify(result.user));
                alert('Sign up successful!');
                window.location.href = 'index.html';
            } catch (error) {
                alert(error.message || 'Unable to create account.');
            }
        });
    }

    if (loginForm) {
        loginForm.addEventListener('submit', async (event) => {
            event.preventDefault();
            const identifier = document.getElementById('login-identifier').value.trim();
            const password = document.getElementById('password').value;

            try {
                const csrfToken = await getCsrfToken('/accounts/csrf/');
                const response = await fetch(`${apiBaseUrl}/accounts/login/`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken
                    },
                    credentials: 'include',
                    body: JSON.stringify({ identifier, password })
                });
                const result = await response.json();
                if (!response.ok) throw new Error(result.error || 'Login failed.');

                localStorage.setItem('loggedInUser', JSON.stringify(result.user));
                alert('Login successful!');
                window.location.href = 'index.html';
            } catch (error) {
                alert(error.message || 'Unable to login.');
            }
        });
    }
});
