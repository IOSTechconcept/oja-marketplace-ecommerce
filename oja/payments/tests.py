"""Payments tests."""

import hashlib
import hmac
import json
from unittest.mock import patch

from django.test import TestCase
from django.test import override_settings
from django.utils import timezone

from products.models import Product
from .models import Order, OrderItem


class PendingOrderApiTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name='Wireless Mouse',
            description='Ergonomic mouse',
            price='25.00',
            image='https://example.com/mouse.png',
            category='Accessories',
            subcategory='Peripherals',
        )

    def test_list_pending_orders_returns_only_pending_orders(self):
        pending_order = Order.objects.create(
            customer_name='Jane Doe',
            customer_email='jane@example.com',
            customer_phone='08012345678',
            delivery_address='Lagos',
            status=Order.Status.PENDING,
            total='25.00',
        )
        OrderItem.objects.create(
            order=pending_order,
            product=self.product,
            product_name=self.product.name,
            unit_price=self.product.price,
            quantity=1,
        )

        paid_order = Order.objects.create(
            customer_name='John Doe',
            customer_email='john@example.com',
            customer_phone='08000000000',
            delivery_address='Abuja',
            status=Order.Status.PAID,
            total='50.00',
        )

        response = self.client.get('/payments/orders/?status=pending')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['count'], 1)
        self.assertEqual(response.json()['results'][0]['customer_email'], 'jane@example.com')
        self.assertEqual(response.json()['results'][0]['status'], Order.Status.PENDING)
        self.assertEqual(response.json()['results'][0]['items'][0]['product_name'], 'Wireless Mouse')
        self.assertNotIn(str(paid_order.reference), str(response.content))

    def test_my_orders_requires_login_and_returns_only_account_orders(self):
        unauthenticated = self.client.get('/payments/my-orders/')
        self.assertEqual(unauthenticated.status_code, 401)

        register = self.client.post(
            '/accounts/register/',
            data={
                'name': 'Ada Okafor',
                'email': 'ada@example.com',
                'phone': '08012345678',
                'password': 'StrongPassword123!',
            },
            content_type='application/json',
        )
        self.assertEqual(register.status_code, 201)

        with patch('payments.views.initialize_paystack_payment') as initialize:
            initialize.return_value = {
                'authorization_url': 'https://checkout.paystack.com/test',
                'access_code': 'test-access-code',
                'reference': 'test-reference',
            }
            response = self.client.post(
                '/payments/checkout/',
            data={
                'customer': {
                    'name': 'Ada Okafor',
                    'email': 'ada@example.com',
                    'phone': '08012345678',
                    'address': 'Lagos',
                },
                'items': [{'product_id': self.product.id, 'quantity': 1}],
            },
            content_type='application/json',
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['authorization_url'], 'https://checkout.paystack.com/test')

        account_orders = self.client.get('/payments/my-orders/')
        self.assertEqual(account_orders.status_code, 200)
        self.assertEqual(account_orders.json()['count'], 1)

    @override_settings(PAYSTACK_SECRET_KEY='test-secret')
    def test_signed_success_webhook_marks_matching_order_paid(self):
        order = Order.objects.create(
            customer_name='Webhook Customer',
            customer_email='webhook@example.com',
            customer_phone='08012345678',
            delivery_address='Lagos',
            status=Order.Status.PENDING,
            total='25.00',
            paystack_reference='paystack-order-reference',
        )
        payload = {
            'event': 'charge.success',
            'data': {'reference': order.paystack_reference},
        }
        body = json.dumps(payload).encode('utf-8')
        signature = hmac.new(b'test-secret', body, hashlib.sha512).hexdigest()

        with patch('payments.views.verify_paystack_order') as verify:
            def mark_paid(verified_order):
                verified_order.status = Order.Status.PAID
                verified_order.paid_at = timezone.now()
                verified_order.save(update_fields=['status', 'paid_at'])

            verify.side_effect = mark_paid
            response = self.client.post(
                '/payments/webhook/',
                data=body,
                content_type='application/json',
                HTTP_X_PAYSTACK_SIGNATURE=signature,
            )

        self.assertEqual(response.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PAID)
        self.assertIsNotNone(order.paid_at)

    def test_order_detail_returns_order_and_items(self):
        order = Order.objects.create(
            customer_name='Mary Jane',
            customer_email='mary@example.com',
            customer_phone='09012345678',
            delivery_address='Port Harcourt',
            status=Order.Status.PENDING,
            total='75.00',
        )
        OrderItem.objects.create(
            order=order,
            product=self.product,
            product_name=self.product.name,
            unit_price=self.product.price,
            quantity=3,
        )

        response = self.client.get(f'/payments/orders/{order.reference}/')

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['customer_name'], 'Mary Jane')
        self.assertEqual(payload['status'], Order.Status.PENDING)
        self.assertEqual(payload['items'][0]['quantity'], 3)
        self.assertEqual(payload['items'][0]['product_name'], 'Wireless Mouse')
