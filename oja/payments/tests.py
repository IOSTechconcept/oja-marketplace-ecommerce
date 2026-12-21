"""Payments tests."""

import hashlib
import hmac
import json
from unittest.mock import Mock, patch

from django.test import TestCase
from django.test import override_settings
from django.contrib.auth.models import User
from django.utils import timezone

from products.models import Product
from .models import DeliveryZone, Order, OrderItem


class PendingOrderApiTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name='Wireless Mouse',
            description='Ergonomic mouse',
            price='25.00',
            image='https://example.com/mouse.png',
            category='Accessories',
            subcategory='Peripherals',
            stock=5,
        )
        self.delivery_zone, _ = DeliveryZone.objects.update_or_create(
            code='lagos',
            defaults={
                'name': 'Lagos',
                'fee': '2500.00',
                'is_active': True,
            },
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

        unauthenticated = self.client.get('/payments/orders/?status=pending')
        self.assertEqual(unauthenticated.status_code, 403)

        staff = User.objects.create_superuser(
            username='staff@example.com',
            email='staff@example.com',
            password='StrongStaffPassword123!',
        )
        self.client.force_login(staff)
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
                'delivery_zone_id': self.delivery_zone.id,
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
        self.assertEqual(response.json()['subtotal'], '25.00')
        self.assertEqual(response.json()['delivery_fee'], '2500.00')
        self.assertEqual(response.json()['currency'], 'NGN')
        self.assertEqual(response.json()['total'], '2525.00')

        account_orders = self.client.get('/payments/my-orders/')
        self.assertEqual(account_orders.status_code, 200)
        self.assertEqual(account_orders.json()['count'], 1)

    def test_checkout_sends_order_received_notification(self):
        with patch('payments.views.initialize_paystack_payment') as initialize, patch('payments.notifications.send_mail') as send_mail:
            initialize.return_value = {
                'authorization_url': 'https://checkout.paystack.com/test',
                'access_code': 'test-access-code',
                'reference': 'test-reference',
            }
            response = self.client.post(
                '/payments/checkout/',
                data={
                    'delivery_zone_id': self.delivery_zone.id,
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
        send_mail.assert_called_once()

    def test_paid_verification_notifies_once_for_duplicate_callbacks(self):
        order = Order.objects.create(
            customer_name='Webhook Customer',
            customer_email='webhook@example.com',
            customer_phone='08012345678',
            delivery_address='Lagos',
            status=Order.Status.PENDING,
            subtotal='25.00',
            delivery_fee='2500.00',
            total='2525.00',
            paystack_reference='paystack-order-reference',
        )
        OrderItem.objects.create(
            order=order,
            product=self.product,
            product_name=self.product.name,
            unit_price=self.product.price,
            quantity=1,
        )
        provider_response = Mock()
        provider_response.raise_for_status = Mock()
        provider_response.json.return_value = {
            'status': True,
            'data': {
                'status': 'success',
                'currency': 'NGN',
                'amount': 252500,
            },
        }

        with patch('payments.views.requests.get', return_value=provider_response), patch('payments.notifications.send_mail') as send_mail:
            from .views import verify_paystack_order
            verify_paystack_order(order)
            verify_paystack_order(order)

        send_mail.assert_called_once()

    def test_checkout_rejects_quantity_above_available_stock(self):
        response = self.client.post(
            '/payments/checkout/',
            data={
                'delivery_zone_id': self.delivery_zone.id,
                'customer': {
                    'name': 'Ada Okafor',
                    'email': 'ada@example.com',
                    'phone': '08012345678',
                    'address': 'Lagos',
                },
                'items': [{'product_id': self.product.id, 'quantity': 6}],
            },
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 409)
        self.assertIn('Not enough stock', response.json()['error'])

    def test_checkout_requires_valid_delivery_zone(self):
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

        self.assertEqual(response.status_code, 400)
        self.assertIn('delivery zone', response.json()['error'])

    def test_delivery_zones_endpoint_returns_active_fees(self):
        response = self.client.get('/payments/delivery-zones/')

        self.assertEqual(response.status_code, 200)
        zone = next(
            zone for zone in response.json()['zones']
            if zone['code'] == 'lagos'
        )
        self.assertEqual(zone['code'], 'lagos')
        self.assertEqual(str(zone['fee']), '2500.00')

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

    def test_customer_can_cancel_owned_paid_order_and_restore_stock_once(self):
        customer = User.objects.create_user(
            username='cancel-customer',
            email='cancel-customer@example.com',
            password='StrongPassword123!',
        )
        order = Order.objects.create(
            user=customer,
            customer_name='Cancel Customer',
            customer_email='cancel-customer@example.com',
            customer_phone='08012345678',
            delivery_address='Lagos',
            status=Order.Status.PAID,
            paid_at=timezone.now(),
            total='25.00',
            delivery_fee='2500.00',
        )
        OrderItem.objects.create(
            order=order,
            product=self.product,
            product_name=self.product.name,
            unit_price=self.product.price,
            quantity=2,
        )
        self.product.stock = 3
        self.product.save(update_fields=['stock'])
        self.client.force_login(customer)

        response = self.client.post(
            f'/payments/orders/{order.reference}/cancel/',
            data={'reason': 'Changed my mind'},
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertEqual(order.cancellation_reason, 'Changed my mind')
        self.assertTrue(order.stock_restored)
        self.assertEqual(self.product.stock, 5)

    def test_refund_request_requires_delivery_and_owned_account(self):
        customer = User.objects.create_user(
            username='refund-customer',
            email='refund-customer@example.com',
            password='StrongPassword123!',
        )
        order = Order.objects.create(
            user=customer,
            customer_name='Refund Customer',
            customer_email='refund-customer@example.com',
            customer_phone='08012345678',
            delivery_address='Lagos',
            status=Order.Status.PAID,
            total='25.00',
        )
        self.client.force_login(customer)

        response = self.client.post(
            f'/payments/orders/{order.reference}/refund/',
            data={'reason': 'Product is damaged'},
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 409)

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
        self.assertNotIn('customer_name', payload)
        self.assertNotIn('customer_email', payload)
        self.assertNotIn('delivery_address', payload)
        self.assertEqual(payload['status'], Order.Status.PENDING)
        self.assertEqual(payload['items'][0]['quantity'], 3)
        self.assertEqual(payload['items'][0]['product_name'], 'Wireless Mouse')

    def test_staff_can_move_paid_order_through_fulfilment(self):
        order = Order.objects.create(
            customer_name='Fulfilment Customer',
            customer_email='fulfilment@example.com',
            customer_phone='08012345678',
            delivery_address='Lagos',
            status=Order.Status.PAID,
            total='25.00',
        )
        staff = User.objects.create_superuser(
            username='fulfilment-staff',
            email='fulfilment-staff@example.com',
            password='StrongStaffPassword123!',
        )
        self.client.force_login(staff)

        processing = self.client.post(
            f'/payments/orders/{order.reference}/status/',
            data={'status': Order.Status.PROCESSING},
            content_type='application/json',
        )
        self.assertEqual(processing.status_code, 200)

        invalid = self.client.post(
            f'/payments/orders/{order.reference}/status/',
            data={'status': Order.Status.DELIVERED},
            content_type='application/json',
        )
        self.assertEqual(invalid.status_code, 409)

        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PROCESSING)
        self.assertIsNotNone(order.processing_at)
