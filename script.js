
document.addEventListener('DOMContentLoaded', () => {
    function addFooterBrand() {
        let footer = document.querySelector('footer');
        if (!footer) {
            footer = document.createElement('footer');
            document.body.appendChild(footer);
        }

        if (footer.querySelector('.footer-brand')) return;

        const brand = document.createElement('div');
        brand.className = 'footer-brand';
        brand.textContent = `© OJA ${new Date().getFullYear()}`;
        footer.appendChild(brand);
    }

    addFooterBrand();

    let allProducts = [];
    let cart = JSON.parse(localStorage.getItem('cart')) || [];
    cart = cart
        .filter(item => item && item.id != null)
        .map(item => ({
            id: item.id,
            quantity: Math.min(99, Math.max(1, Number(item.quantity) || 1)),
            name: String(item.name || 'Product'),
            price: Math.max(0, Number(item.price) || 0),
            image: item.image || 'market.jpg',
            stock: item.stock == null ? 99 : Math.max(0, Number(item.stock) || 0)
        }));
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
            if (product.is_active === false || Number(product.stock) <= 0) {
                alert('This product is currently out of stock.');
                return;
            }
            const cartItem = cart.find(item => item.id == productId);
            if (cartItem) {
                if (cartItem.quantity >= 99) {
                    alert('You can add at most 99 units of each product.');
                    return;
                }
                cartItem.quantity++;
            } else {
                cart.push({ id: productId, quantity: 1, name: product.name, price: product.price, image: product.image, stock: product.stock });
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
            const stockLimit = Math.min(99, cartItem.stock || 99);
            if (change > 0 && cartItem.quantity >= stockLimit) {
                alert(stockLimit === 0 ? 'This product is currently out of stock.' : `You can add at most ${stockLimit} units of this product.`);
                return;
            }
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

        const submitButton = form.querySelector('[type="submit"]');
        if (submitButton?.disabled) return;

        const formData = new FormData(form);
        const name = String(formData.get('name') || '').trim();
        const email = String(formData.get('email') || '').trim();
        const phone = String(formData.get('phone') || '').trim();
        const address = String(formData.get('address') || '').trim();

        if (!name || !email || !phone || !address) {
            alert('Please fill in your name, email, phone number, and delivery address to continue.');
            return;
        }

        const zoneId = Number(form.elements.delivery_zone?.value);
        if (!zoneId) {
            alert('Please select a delivery zone.');
            return;
        }

        const payload = {
            delivery_zone_id: zoneId,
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
            if (submitButton) {
                submitButton.disabled = true;
                submitButton.textContent = 'Processing...';
            }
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
                if (result.reference) {
                    localStorage.setItem('lastOrder', JSON.stringify({
                        reference: result.reference,
                        status: result.status || 'failed',
                        total: result.total
                    }));
                }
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
        } finally {
            if (submitButton) {
                submitButton.disabled = false;
                submitButton.textContent = 'Place Order';
            }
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

            const statusLabels = {
                pending: 'Pending payment', paid: 'Paid', processing: 'Processing', packed: 'Packed',
                shipped: 'Shipped', out_for_delivery: 'Out for delivery', delivered: 'Delivered',
                failed: 'Payment failed', cancelled: 'Cancelled', refund_requested: 'Refund requested', refunded: 'Refunded'
            };
            const stages = [
                ['pending', 'Order placed'], ['paid', 'Payment confirmed'], ['processing', 'Processing'],
                ['packed', 'Packed'], ['shipped', 'Shipped'], ['out_for_delivery', 'Out for delivery'], ['delivered', 'Delivered']
            ];
            const statusOrder = stages.map(stage => stage[0]);
            const currentIndex = statusOrder.indexOf(order.status);

            const heading = document.createElement('h3');
            heading.textContent = `Order ${order.reference}`;

            const summary = document.createElement('div');
            summary.className = 'order-summary-row';
            summary.innerHTML = `<span class="order-status-badge status-${order.status}">${statusLabels[order.status] || order.status}</span><strong>₦${Number(order.total).toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong>`;

            const placedAt = document.createElement('p');
            placedAt.className = 'order-placed-at';
            placedAt.textContent = `Placed ${new Date(order.created_at).toLocaleString()}`;

            const timeline = document.createElement('ol');
            timeline.className = 'fulfilment-timeline';
            if (['cancelled', 'failed', 'refund_requested', 'refunded'].includes(order.status)) {
                const step = document.createElement('li');
                step.className = 'timeline-step is-current';
                step.innerHTML = `<span></span><div><strong>${statusLabels[order.status]}</strong></div>`;
                timeline.appendChild(step);
            } else {
                stages.forEach(([key, label], index) => {
                    const step = document.createElement('li');
                    step.className = `timeline-step ${index < currentIndex ? 'is-complete' : ''} ${index === currentIndex ? 'is-current' : ''}`;
                    step.innerHTML = `<span></span><div><strong>${label}</strong></div>`;
                    timeline.appendChild(step);
                });
            }

            const itemHeading = document.createElement('h4');
            itemHeading.textContent = 'Items';
            const itemList = document.createElement('ul');
            itemList.className = 'order-item-list';

            (order.items || []).forEach(item => {
                const listItem = document.createElement('li');
                listItem.textContent = `${item.product_name} x ${item.quantity} - ₦${(Number(item.unit_price) * item.quantity).toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
                itemList.appendChild(listItem);
            });

            orderResult.append(heading, summary, placedAt, timeline, itemHeading, itemList);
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
        const brandFilter = document.getElementById('brand-filter');
        const minPrice = document.getElementById('min-price');
        const maxPrice = document.getElementById('max-price');
        const inStockOnly = document.getElementById('in-stock-only');
        const clearFilters = document.getElementById('clear-filters');
        const sortProducts = document.getElementById('sort-products');
        let selectedCategory = 'All';
        let searchTerm = '';

        productList.innerHTML = '<p class="empty-state">Loading products...</p>';
        catalogStatus.textContent = 'Loading catalog...';

        fetchProducts()
            .then(data => {
                allProducts = data;
                populateCategories(allProducts);
                populateBrands(allProducts);
                applyCatalogFilters();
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

            if (sortProducts && sortProducts.value !== 'featured') {
                const grid = document.createElement('div');
                grid.className = 'category-product-grid catalog-flat-grid';

                products.forEach(product => {
                    const productCard = document.createElement('article');
                    productCard.className = 'product-card';
                    productCard.innerHTML = `
                        <a href="product.html?id=${product.id}">
                            <img src="${product.image}" alt="${product.name}" onerror="this.onerror=null;this.src='market.jpg'">
                            <div class="product-card-content">
                                <span class="product-category">${product.category}</span>
                                <h3>${product.name}</h3>
                                <p>₦${product.price.toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</p>
                            </div>
                        </a>
                        <button data-product-id="${product.id}" ${(product.is_active === false || product.stock <= 0) ? 'disabled' : ''}>${(product.is_active === false || product.stock <= 0) ? 'Out of Stock' : 'Add to Cart'}</button>
                    `;
                    grid.appendChild(productCard);
                });

                productList.appendChild(grid);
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
                                <p>₦${product.price.toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</p>
                            </div>
                        </a>
                        <button data-product-id="${product.id}" ${(product.is_active === false || product.stock <= 0) ? 'disabled' : ''}>${(product.is_active === false || product.stock <= 0) ? 'Out of Stock' : 'Add to Cart'}</button>
                    `;
                    grid.appendChild(productCard);
                });

                categorySection.appendChild(header);
                categorySection.appendChild(grid);
                productList.appendChild(categorySection);
            });
        }

        function populateBrands(products) {
            const brands = [...new Set(products.map(product => product.brand).filter(Boolean))]
                .sort((a, b) => a.localeCompare(b));

            brands.forEach(brand => {
                const option = document.createElement('option');
                option.value = brand;
                option.textContent = brand;
                brandFilter.appendChild(option);
            });
        }

        function applyCatalogFilters() {
            const minimum = Number(minPrice.value);
            const maximum = Number(maxPrice.value);
            const brand = brandFilter.value;

            let filteredProducts = allProducts.filter(product => {
                const searchable = [product.name, product.category, product.subcategory, product.brand]
                    .some(value => String(value || '').toLowerCase().includes(searchTerm));
                const matchesCategory = selectedCategory === 'All' || product.category === selectedCategory;
                const matchesBrand = brand === 'All' || product.brand === brand;
                const matchesMinimum = minPrice.value === '' || product.price >= minimum;
                const matchesMaximum = maxPrice.value === '' || product.price <= maximum;
                const matchesStock = !inStockOnly.checked || (product.is_active !== false && product.stock > 0);

                return searchable && matchesCategory && matchesBrand && matchesMinimum && matchesMaximum && matchesStock;
            });

            const sortValue = sortProducts.value;
            filteredProducts = [...filteredProducts].sort((a, b) => {
                if (sortValue === 'price-low') return a.price - b.price;
                if (sortValue === 'price-high') return b.price - a.price;
                if (sortValue === 'name') return a.name.localeCompare(b.name);
                return a.id - b.id;
            });

            renderProducts(filteredProducts);
        }

        categoryList.addEventListener('click', (e) => {
            if (e.target.tagName === 'A') {
                e.preventDefault();
                selectedCategory = e.target.dataset.category;
                categoryList.querySelectorAll('a').forEach(link => link.classList.toggle('active', link === e.target));
                applyCatalogFilters();
            }
        });

        if (searchForm) {
            searchForm.addEventListener('submit', (e) => {
                e.preventDefault();
                searchTerm = e.target.search.value.toLowerCase().trim();
                applyCatalogFilters();
                document.getElementById('product-section').scrollIntoView({ behavior: 'smooth', block: 'start' });
            });
        }

        [brandFilter, minPrice, maxPrice, inStockOnly, sortProducts].forEach(control => {
            control.addEventListener(control === minPrice || control === maxPrice ? 'input' : 'change', applyCatalogFilters);
        });

        clearFilters.addEventListener('click', () => {
            selectedCategory = 'All';
            searchTerm = '';
            searchForm?.reset();
            brandFilter.value = 'All';
            minPrice.value = '';
            maxPrice.value = '';
            inStockOnly.checked = false;
            sortProducts.value = 'featured';
            categoryList.querySelectorAll('a').forEach(link => link.classList.toggle('active', link.dataset.category === 'All'));
            applyCatalogFilters();
        });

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
                                <p class="price">₦${product.price.toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</p>
                                <button data-product-id="${product.id}" ${(product.is_active === false || product.stock <= 0) ? 'disabled' : ''}>${(product.is_active === false || product.stock <= 0) ? 'Out of Stock' : 'Add to Cart'}</button>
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
                        <p>₦${item.price.toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</p>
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
                    <h4>${lastOrder.status === 'failed' ? 'Payment needs attention' : 'Order placed'}</h4>
                    <p>Reference: ${lastOrder.reference}</p>
                    <p>Status: ${lastOrder.status}</p>
                    <p>Total: ₦${Number(lastOrder.total).toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</p>
                    ${lastOrder.status === 'failed' ? '<button type="button" id="retry-payment" class="retry-payment">Retry payment</button>' : ''}
                    <a href="order-tracking.html?reference=${encodeURIComponent(lastOrder.reference)}">Track this order</a>
                </div>
            ` : '';

            cartSummaryContainer.innerHTML = `
                <h3>Cart Summary</h3>
                <div class="checkout-summary" id="checkout-summary">
                    <div><span>Subtotal</span><strong>₦${totalPrice.toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong></div>
                    <div><span>Delivery</span><strong id="checkout-delivery-fee">Select zone</strong></div>
                    <div class="checkout-total"><span>Total</span><strong id="checkout-total">₦${totalPrice.toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong></div>
                </div>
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
                        <label>
                            Delivery zone
                            <select name="delivery_zone" id="delivery-zone" required>
                                <option value="">Loading zones...</option>
                            </select>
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
                const deliveryZoneSelect = checkoutForm.elements.delivery_zone;
                fetch(`${apiBaseUrl}/payments/delivery-zones/`)
                    .then(response => response.ok ? response.json() : null)
                    .then(result => {
                        if (!result?.zones) return;
                        deliveryZoneSelect.innerHTML = '<option value="">Select a delivery zone</option>';
                        result.zones.forEach(zone => {
                            const option = document.createElement('option');
                            option.value = zone.id;
                            option.textContent = `${zone.name} - ₦${Number(zone.fee).toLocaleString('en-NG', { maximumFractionDigits: 2 })}`;
                            deliveryZoneSelect.appendChild(option);
                        });
                    })
                    .catch(() => {
                        deliveryZoneSelect.innerHTML = '<option value="">Unable to load delivery zones</option>';
                    });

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

                checkoutForm.addEventListener('change', (event) => {
                    if (event.target !== deliveryZoneSelect) return;
                    const selected = deliveryZoneSelect.options[deliveryZoneSelect.selectedIndex];
                    const feeText = selected?.textContent.split(' - ₦')[1];
                    const fee = feeText ? Number(String(feeText).replace(/,/g, '')) : 0;
                    const deliveryFee = document.getElementById('checkout-delivery-fee');
                    const checkoutTotal = document.getElementById('checkout-total');
                    if (deliveryFee) deliveryFee.textContent = feeText ? `₦${fee.toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : 'Select zone';
                    if (checkoutTotal) checkoutTotal.textContent = `₦${(totalPrice + fee).toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
                });

                checkoutForm.addEventListener('submit', (event) => {
                    event.preventDefault();
                    checkoutCart(checkoutForm);
                });

                const retryPaymentButton = document.getElementById('retry-payment');
                if (retryPaymentButton) {
                    retryPaymentButton.addEventListener('click', async () => {
                        retryPaymentButton.disabled = true;
                        retryPaymentButton.textContent = 'Retrying...';
                        try {
                            const csrfToken = await getCsrfToken('/payments/csrf/');
                            const retryResponse = await fetch(`${apiBaseUrl}/payments/initiate/`, {
                                method: 'POST',
                                headers: {
                                    'Content-Type': 'application/json',
                                    'X-CSRFToken': csrfToken
                                },
                                credentials: 'include',
                                body: JSON.stringify({ reference: lastOrder.reference })
                            });
                            const retryResult = await retryResponse.json();
                            if (!retryResponse.ok) throw new Error(retryResult.error || 'Unable to retry payment.');
                            window.location.assign(retryResult.authorization_url);
                        } catch (error) {
                            retryPaymentButton.disabled = false;
                            retryPaymentButton.textContent = 'Retry payment';
                            alert(error.message || 'Unable to retry payment. Please try again.');
                        }
                    });
                }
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
                            const canCancel = ['pending', 'paid', 'processing'].includes(order.status);
                            const canRefund = order.status === 'delivered';
                            const statusLabels = {
                                pending: 'Pending payment', paid: 'Paid', processing: 'Processing', packed: 'Packed',
                                shipped: 'Shipped', out_for_delivery: 'Out for delivery', delivered: 'Delivered',
                                failed: 'Payment failed', cancelled: 'Cancelled', refund_requested: 'Refund requested', refunded: 'Refunded'
                            };
                            const itemCount = (order.items || []).reduce((total, item) => total + Number(item.quantity), 0);
                            article.className = 'account-order-card';
                            article.innerHTML = `
                                <div class="account-order-header">
                                    <div>
                                        <span class="order-date">${new Date(order.created_at).toLocaleDateString()}</span>
                                        <h4>Order ${order.reference.slice(0, 8).toUpper()}</h4>
                                    </div>
                                    <span class="order-status-badge status-${order.status}">${statusLabels[order.status] || order.status}</span>
                                </div>
                                <div class="account-order-summary">
                                    <div><span>Items</span><strong>${itemCount}</strong></div>
                                    <div><span>Total</span><strong>₦${Number(order.total).toLocaleString('en-NG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong></div>
                                </div>
                                <div class="account-order-actions">
                                    <a href="order-tracking.html?reference=${encodeURIComponent(order.reference)}">Track order</a>
                                    ${canCancel ? `<button type="button" class="order-action" data-action="cancel" data-reference="${order.reference}">Cancel order</button>` : ''}
                                    ${canRefund ? `<button type="button" class="order-action" data-action="refund" data-reference="${order.reference}">Request refund</button>` : ''}
                                </div>
                            `;
                            ordersList.appendChild(article);
                        });

                        ordersList.addEventListener('click', async (event) => {
                            const button = event.target.closest('[data-action]');
                            if (!button) return;
                            const action = button.dataset.action;
                            const reference = button.dataset.reference;
                            const reason = window.prompt(action === 'cancel' ? 'Reason for cancellation:' : 'Reason for refund:');
                            if (action === 'refund' && !reason?.trim()) return;

                            try {
                                const csrfToken = await getCsrfToken('/accounts/csrf/');
                                const endpoint = action === 'cancel' ? 'cancel' : 'refund';
                                const response = await fetch(`${apiBaseUrl}/payments/orders/${encodeURIComponent(reference)}/${endpoint}/`, {
                                    method: 'POST',
                                    headers: {
                                        'Content-Type': 'application/json',
                                        'X-CSRFToken': csrfToken
                                    },
                                    credentials: 'include',
                                    body: JSON.stringify({ reason: reason?.trim() || '' })
                                });
                                const result = await response.json();
                                if (!response.ok) throw new Error(result.error || 'Unable to update this order.');
                                window.location.reload();
                            } catch (error) {
                                alert(error.message || 'Unable to update this order.');
                            }
                        });
                    });
            });

        const resendVerificationButton = document.getElementById('resend-verification-button');
        const verificationStatus = document.getElementById('email-verification-status');
        const verificationParam = new URLSearchParams(window.location.search).get('email_verified');
        if (verificationParam === 'success') verificationStatus.textContent = 'Email verified successfully.';
        if (verificationParam === 'failed') verificationStatus.textContent = 'This verification link is invalid or has expired.';

        if (resendVerificationButton) {
            resendVerificationButton.addEventListener('click', async () => {
                try {
                    const csrfToken = await getCsrfToken('/accounts/csrf/');
                    const response = await fetch(`${apiBaseUrl}/accounts/verify-email/resend/`, {
                        method: 'POST',
                        headers: { 'X-CSRFToken': csrfToken },
                        credentials: 'include'
                    });
                    const result = await response.json();
                    if (!response.ok) throw new Error(result.error || 'Unable to resend verification email.');
                    verificationStatus.textContent = 'Verification email sent.';
                } catch (error) {
                    verificationStatus.textContent = error.message || 'Unable to resend verification email.';
                }
            });
        }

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

    const forgotToggle = document.getElementById('forgot-password-toggle');
    const forgotForm = document.getElementById('forgot-password-form');
    if (forgotToggle && forgotForm) {
        forgotToggle.addEventListener('click', () => {
            forgotForm.hidden = !forgotForm.hidden;
        });
    }

    const resetPasswordForm = document.getElementById('reset-password-form');
    if (resetPasswordForm) {
        resetPasswordForm.addEventListener('submit', async (event) => {
            event.preventDefault();
            const params = new URLSearchParams(window.location.search);
            const password = document.getElementById('reset-password').value;
            const confirmPassword = document.getElementById('reset-confirm-password').value;
            const status = document.getElementById('reset-password-status');
            if (password !== confirmPassword) {
                status.textContent = 'Passwords do not match.';
                return;
            }

            try {
                const csrfToken = await getCsrfToken('/accounts/csrf/');
                const response = await fetch(`${apiBaseUrl}/accounts/password-reset/confirm/`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken
                    },
                    credentials: 'include',
                    body: JSON.stringify({
                        uid: params.get('uid'),
                        token: params.get('token'),
                        password,
                        confirm_password: confirmPassword
                    })
                });
                const result = await response.json();
                if (!response.ok) throw new Error(result.error || 'Unable to reset password.');
                status.textContent = 'Password reset successful. You can now log in.';
            } catch (error) {
                status.textContent = error.message || 'Unable to reset password.';
            }
        });
    }

    // Signup and Login
    const signupForm = document.getElementById('signup-form');
    const loginForm = document.getElementById('login-form');

    if (forgotForm) {
        forgotForm.addEventListener('submit', async (event) => {
            event.preventDefault();
            const email = document.getElementById('forgot-password-email').value.trim();
            try {
                const csrfToken = await getCsrfToken('/accounts/csrf/');
                await fetch(`${apiBaseUrl}/accounts/password-reset/request/`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken
                    },
                    credentials: 'include',
                    body: JSON.stringify({ email })
                });
                alert('If that account exists, a password reset link has been sent.');
            } catch (error) {
                alert(error.message || 'Unable to request a password reset.');
            }
        });
    }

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
