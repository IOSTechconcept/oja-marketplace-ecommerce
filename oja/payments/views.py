"""Payment views."""
import hashlib
import hmac
import json
from decimal import Decimal

import requests
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from decouple import config

from products.models import Product
from .models import DeliveryZone, Order, OrderItem
from .notifications import send_order_notification


def order_to_dict(order):
    """Serialize an order and its items for API responses."""
    return {
        'id': order.id,
        'reference': str(order.reference),
        'customer_name': order.customer_name,
        'customer_email': order.customer_email,
        'customer_phone': order.customer_phone,
        'delivery_address': order.delivery_address,
        'delivery_zone': order.delivery_zone.name if order.delivery_zone else None,
        'status': order.status,
        'cancellation_reason': order.cancellation_reason,
        'refund_reason': order.refund_reason,
        'currency': 'NGN',
        'subtotal': f'{order.subtotal:.2f}',
        'delivery_fee': f'{order.delivery_fee:.2f}',
        'total': f'{order.total:.2f}',
        'paystack_reference': order.paystack_reference,
        'paid_at': order.paid_at.isoformat() if order.paid_at else None,
        'processing_at': order.processing_at.isoformat() if order.processing_at else None,
        'shipped_at': order.shipped_at.isoformat() if order.shipped_at else None,
        'delivered_at': order.delivered_at.isoformat() if order.delivered_at else None,
        'cancelled_at': order.cancelled_at.isoformat() if order.cancelled_at else None,
        'refund_requested_at': order.refund_requested_at.isoformat() if order.refund_requested_at else None,
        'created_at': order.created_at.isoformat(),
        'items': [
            {
                'id': item.id,
                'product_id': item.product_id,
                'product_name': item.product_name,
                'unit_price': str(item.unit_price),
                'quantity': item.quantity,
            }
            for item in order.items.all()
        ],
    }


@require_GET
@ensure_csrf_cookie
def csrf_token(request):
    return JsonResponse({'csrfToken': get_token(request)})


@require_GET
def delivery_zones(request):
    zones = [
        {
            'id': zone.id,
            'name': zone.name,
            'code': zone.code,
            'fee': f'{zone.fee:.2f}',
        }
        for zone in DeliveryZone.objects.filter(is_active=True)
    ]
    return JsonResponse({'zones': zones})


@require_POST
def create_checkout(request):
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    if not isinstance(payload, dict):
        return JsonResponse({'error': 'Request body must be a JSON object.'}, status=400)

    customer = payload.get('customer')
    items = payload.get('items')
    zone_id = payload.get('delivery_zone_id')
    if not isinstance(customer, dict) or not isinstance(items, list) or not items:
        return JsonResponse({'error': 'Customer details and at least one item are required.'}, status=400)

    customer_fields = ('name', 'email', 'phone', 'address')
    if any(not isinstance(customer.get(field), str) or not customer[field].strip() for field in customer_fields):
        return JsonResponse({'error': 'Name, email, phone, and delivery address are required.'}, status=400)

    customer_data = {field: customer[field].strip() for field in customer_fields}
    if len(customer_data['name']) > 200 or len(customer_data['phone']) > 30:
        return JsonResponse({'error': 'Name or phone number is too long.'}, status=400)
    try:
        validate_email(customer_data['email'])
    except ValidationError:
        return JsonResponse({'error': 'Enter a valid email address.'}, status=400)

    if not isinstance(zone_id, int) or isinstance(zone_id, bool):
        return JsonResponse({'error': 'A valid delivery zone is required.'}, status=400)

    if len(items) > 50:
        return JsonResponse({'error': 'A checkout can contain at most 50 products.'}, status=400)

    quantities = {}
    for item in items:
        if not isinstance(item, dict):
            return JsonResponse({'error': 'Each item must include a product ID and quantity.'}, status=400)
        product_id = item.get('product_id')
        quantity = item.get('quantity')
        if (not isinstance(product_id, int) or isinstance(product_id, bool)
                or not isinstance(quantity, int) or isinstance(quantity, bool)
                or quantity < 1 or quantity > 99):
            return JsonResponse({'error': 'Product IDs must be integers and quantities must be 1 to 99.'}, status=400)
        quantities[product_id] = quantities.get(product_id, 0) + quantity
        if quantities[product_id] > 99:
            return JsonResponse({'error': 'Each product quantity must be 99 or less.'}, status=400)

    with transaction.atomic():
        products = {
            product.id: product
            for product in Product.objects.select_for_update().filter(
                id__in=quantities,
                is_active=True,
            )
        }
        if len(products) != len(quantities):
            return JsonResponse({'error': 'One or more products are unavailable.'}, status=400)

        insufficient = [
            products[product_id].name
            for product_id, quantity in quantities.items()
            if products[product_id].stock < quantity
        ]
        if insufficient:
            return JsonResponse({
                'error': f"Not enough stock for: {', '.join(insufficient)}.",
            }, status=409)

        try:
            delivery_zone = DeliveryZone.objects.select_for_update().get(
                id=zone_id,
                is_active=True,
            )
        except DeliveryZone.DoesNotExist:
            return JsonResponse({'error': 'A valid delivery zone is required.'}, status=400)

        subtotal = sum(
            (products[product_id].price * quantity for product_id, quantity in quantities.items()),
            Decimal('0.00'),
        )
        delivery_fee = delivery_zone.fee
        total = subtotal + delivery_fee
        if total > Decimal('99999999.99'):
            return JsonResponse({'error': 'Order total exceeds the supported limit.'}, status=400)

        order = Order.objects.create(
            user=request.user if request.user.is_authenticated else None,
            customer_name=customer_data['name'],
            customer_email=customer_data['email'],
            customer_phone=customer_data['phone'],
            delivery_address=customer_data['address'],
            delivery_zone=delivery_zone,
            subtotal=subtotal,
            delivery_fee=delivery_fee,
            total=total,
        )
        OrderItem.objects.bulk_create([
            OrderItem(
                order=order,
                product=product,
                product_name=product.name,
                unit_price=product.price,
                quantity=quantities[product_id],
            )
            for product_id, product in products.items()
        ])

    try:
        payment = initialize_paystack_payment(request, order)
    except requests.RequestException as error:
        order.status = Order.Status.FAILED
        order.save(update_fields=['status'])
        try:
            send_order_notification(order)
        except Exception:
            pass
        return JsonResponse({
            'reference': str(order.reference),
            'total': str(order.total),
            'status': order.status,
            'error': 'Payment provider is temporarily unavailable. Retry payment for this order.',
        }, status=502)

    try:
        send_order_notification(order)
    except Exception:
        pass

    return JsonResponse({
        'reference': str(order.reference),
        'subtotal': f'{order.subtotal:.2f}',
        'delivery_fee': f'{order.delivery_fee:.2f}',
        'currency': 'NGN',
        'total': f'{order.total:.2f}',
        'status': order.status,
        'authorization_url': payment['authorization_url'],
        'access_code': payment['access_code'],
    }, status=201)

@require_GET
def order_list(request):
    """Return orders only to authenticated staff."""
    if not request.user.is_authenticated or not request.user.is_staff:
        return JsonResponse({'error': 'Staff authentication required.'}, status=403)

    status = request.GET.get('status')
    queryset = Order.objects.prefetch_related('items').order_by('-created_at')
    if status:
        queryset = queryset.filter(status=status)

    orders = [order_to_dict(order) for order in queryset]
    return JsonResponse({'count': len(orders), 'results': orders})


FULFILMENT_TRANSITIONS = {
    Order.Status.PENDING: {Order.Status.CANCELLED, Order.Status.FAILED},
    Order.Status.PAID: {Order.Status.PROCESSING, Order.Status.CANCELLED, Order.Status.REFUND_REQUESTED},
    Order.Status.PROCESSING: {Order.Status.PACKED, Order.Status.CANCELLED},
    Order.Status.PACKED: {Order.Status.SHIPPED, Order.Status.CANCELLED},
    Order.Status.SHIPPED: {Order.Status.OUT_FOR_DELIVERY, Order.Status.CANCELLED},
    Order.Status.OUT_FOR_DELIVERY: {Order.Status.DELIVERED, Order.Status.CANCELLED},
    Order.Status.DELIVERED: {Order.Status.REFUND_REQUESTED},
    Order.Status.REFUND_REQUESTED: {Order.Status.REFUND_REQUESTED, Order.Status.REFUNDED, Order.Status.CANCELLED},
}


def set_order_status(order, status):
    if status not in FULFILMENT_TRANSITIONS.get(order.status, set()) and status != order.status:
        return False

    now = timezone.now()
    order.status = status
    update_fields = ['status']
    if status == Order.Status.PROCESSING:
        order.processing_at = now
        update_fields.append('processing_at')
    elif status == Order.Status.SHIPPED:
        order.shipped_at = now
        update_fields.append('shipped_at')
    elif status == Order.Status.DELIVERED:
        order.delivered_at = now
        update_fields.append('delivered_at')
    elif status == Order.Status.CANCELLED:
        order.cancelled_at = now
        update_fields.append('cancelled_at')
    elif status == Order.Status.REFUND_REQUESTED:
        order.refund_requested_at = now
        update_fields.append('refund_requested_at')
    elif status == Order.Status.REFUNDED:
        order.cancelled_at = now
        update_fields.append('cancelled_at')
    order.save(update_fields=update_fields)
    return True


@require_POST
def update_order_status(request, reference):
    if not request.user.is_authenticated or not request.user.is_staff:
        return JsonResponse({'error': 'Staff authentication required.'}, status=403)

    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    status = payload.get('status')
    try:
        order = Order.objects.get(reference=reference)
    except (Order.DoesNotExist, TypeError, ValueError):
        return JsonResponse({'error': 'Order not found.'}, status=404)

    if not set_order_status(order, status):
        return JsonResponse({'error': 'Invalid status transition.'}, status=409)

    if status == Order.Status.REFUNDED:
        restore_order_stock(order)

    try:
        send_order_notification(order)
    except Exception:
        pass

    return JsonResponse(order_to_dict(order))


def restore_order_stock(order):
    if order.status not in (Order.Status.CANCELLED, Order.Status.REFUNDED):
        return
    if order.stock_restored:
        return

    with transaction.atomic():
        locked_order = Order.objects.select_for_update().get(pk=order.pk)
        if locked_order.stock_restored:
            return
        if locked_order.status not in (Order.Status.CANCELLED, Order.Status.REFUND_REQUESTED, Order.Status.REFUNDED):
            return
        if locked_order.status == Order.Status.CANCELLED and locked_order.paid_at is None:
            locked_order.stock_restored = True
            locked_order.save(update_fields=['stock_restored'])
            return

        for item in locked_order.items.select_related('product'):
            item.product.stock += item.quantity
            item.product.save(update_fields=['stock'])
        locked_order.stock_restored = True
        locked_order.save(update_fields=['stock_restored'])


@require_POST
def cancel_order(request, reference):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)

    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    try:
        order = Order.objects.get(reference=reference)
    except (Order.DoesNotExist, TypeError, ValueError):
        return JsonResponse({'error': 'Order not found.'}, status=404)

    if order.user_id != request.user.id:
        return JsonResponse({'error': 'You do not have permission to cancel this order.'}, status=403)
    if order.status not in (Order.Status.PENDING, Order.Status.PAID, Order.Status.PROCESSING):
        return JsonResponse({'error': 'This order can no longer be cancelled.'}, status=409)

    reason = str(payload.get('reason', '')).strip()
    order.status = Order.Status.CANCELLED
    order.cancelled_at = timezone.now()
    order.cancellation_reason = reason
    order.save(update_fields=['status', 'cancelled_at', 'cancellation_reason'])
    restore_order_stock(order)
    try:
        send_order_notification(order)
    except Exception:
        pass
    return JsonResponse(order_to_dict(order))


@require_POST
def request_refund(request, reference):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)

    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    try:
        order = Order.objects.get(reference=reference)
    except (Order.DoesNotExist, TypeError, ValueError):
        return JsonResponse({'error': 'Order not found.'}, status=404)

    if order.user_id != request.user.id:
        return JsonResponse({'error': 'You do not have permission to request a refund.'}, status=403)
    if order.status != Order.Status.DELIVERED:
        return JsonResponse({'error': 'Refunds can only be requested after delivery.'}, status=409)

    reason = str(payload.get('reason', '')).strip()
    if not reason:
        return JsonResponse({'error': 'A refund reason is required.'}, status=400)

    order.status = Order.Status.REFUND_REQUESTED
    order.refund_requested_at = timezone.now()
    order.refund_reason = reason
    order.save(update_fields=['status', 'refund_requested_at', 'refund_reason'])
    try:
        send_order_notification(order)
    except Exception:
        pass
    return JsonResponse(order_to_dict(order))


@require_GET
def my_orders(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)

    queryset = Order.objects.filter(user=request.user).prefetch_related('items').order_by('-created_at')
    return JsonResponse({'count': queryset.count(), 'results': [order_to_dict(order) for order in queryset]})


@require_GET
def order_detail(request, reference):
    """Return safe tracking details for a reference."""
    try:
        order = Order.objects.prefetch_related('items').get(reference=reference)
    except Order.DoesNotExist:
        return JsonResponse({'error': 'Order not found.'}, status=404)

    if request.user.is_authenticated and (request.user.is_staff or order.user_id == request.user.id):
        return JsonResponse(order_to_dict(order))

    safe_items = [
        {
            'product_name': item.product_name,
            'quantity': item.quantity,
            'unit_price': str(item.unit_price),
        }
        for item in order.items.all()
    ]
    return JsonResponse({
        'reference': str(order.reference),
        'status': order.status,
        'currency': 'NGN',
        'total': str(order.total),
        'created_at': order.created_at.isoformat(),
        'paid_at': order.paid_at.isoformat() if order.paid_at else None,
        'items': safe_items,
    })


def initialize_paystack_payment(request, order):
    secret_key = getattr(settings, 'PAYSTACK_SECRET_KEY', '')
    if not secret_key:
        raise requests.RequestException('Paystack secret key is not configured.')

    callback_url = request.build_absolute_uri(reverse('payments:verify_callback'))
    amount_in_kobo = int(order.total * Decimal('100'))
    response = requests.post(
        'https://api.paystack.co/transaction/initialize',
        headers={
            'Authorization': f'Bearer {secret_key}',
            'Content-Type': 'application/json',
        },
        json={
            'email': order.customer_email,
            'amount': amount_in_kobo,
            'currency': 'NGN',
            'reference': str(order.reference),
            'callback_url': callback_url,
            'metadata': {
                'order_reference': str(order.reference),
                'customer_name': order.customer_name,
                'phone': order.customer_phone,
            },
        },
        timeout=20,
    )
    response.raise_for_status()
    data = response.json()

    if not data.get('status'):
        raise requests.RequestException(data.get('message', 'Paystack initialization failed.'))

    payment_data = data['data']
    order.paystack_reference = payment_data['reference']
    order.paystack_access_code = payment_data['access_code']
    order.save(update_fields=['paystack_reference', 'paystack_access_code'])
    return payment_data


@require_POST
def initiate_payment(request):
    """Initialize Paystack for an existing pending order."""
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    reference = payload.get('reference')
    try:
        order = Order.objects.get(reference=reference)
    except (Order.DoesNotExist, TypeError, ValueError):
        return JsonResponse({'error': 'Order not found.'}, status=404)

    if order.user_id and (not request.user.is_authenticated or order.user_id != request.user.id):
        return JsonResponse({'error': 'You do not have permission to retry this payment.'}, status=403)

    if order.status == Order.Status.PAID:
        return JsonResponse({'error': 'This order is already paid.'}, status=409)

    try:
        payment = initialize_paystack_payment(request, order)
    except (requests.RequestException, KeyError) as error:
        return JsonResponse({'error': 'Unable to initialize payment. Please try again.'}, status=502)

    return JsonResponse({
        'reference': str(order.reference),
        'authorization_url': payment['authorization_url'],
        'access_code': payment['access_code'],
    })


def verify_paystack_order(order):
    secret_key = getattr(settings, 'PAYSTACK_SECRET_KEY', '')
    if not secret_key or not order.paystack_reference:
        return None

    response = requests.get(
        f'https://api.paystack.co/transaction/verify/{order.paystack_reference}',
        headers={'Authorization': f'Bearer {secret_key}'},
        timeout=20,
    )
    response.raise_for_status()
    data = response.json()
    if not data.get('status'):
        return None

    payment = data['data']
    expected_amount = int(Decimal(str(order.total)) * Decimal('100'))
    if (payment.get('status') == 'success'
            and payment.get('currency') == 'NGN'
            and int(payment.get('amount', 0)) == expected_amount):
        with transaction.atomic():
            locked_order = Order.objects.select_for_update().get(pk=order.pk)
            if locked_order.status == Order.Status.PAID:
                return payment

            items = list(
                locked_order.items.select_related('product').select_for_update()
            )
            insufficient = [
                item.product_name
                for item in items
                if not item.product.is_active or item.product.stock < item.quantity
            ]
            if insufficient:
                return None

            for item in items:
                item.product.stock -= item.quantity
                item.product.save(update_fields=['stock'])

            locked_order.status = Order.Status.PAID
            locked_order.paid_at = timezone.now()
            locked_order.save(update_fields=['status', 'paid_at'])

        try:
            send_order_notification(locked_order)
        except Exception:
            pass
        return payment
    return None


@require_GET
def verify_callback(request):
    reference = request.GET.get('reference') or request.GET.get('trxref')
    try:
        order = Order.objects.get(reference=reference)
    except (Order.DoesNotExist, TypeError, ValueError):
        return HttpResponse('Order not found.', status=404)

    try:
        verify_paystack_order(order)
    except requests.RequestException:
        pass

    frontend_url = config(
        'FRONTEND_TRACKING_URL',
        default='http://127.0.0.1:8001/order-tracking.html',
    )
    return HttpResponseRedirect(
        f'{frontend_url}?reference={order.reference}&payment=success'
        if order.status == Order.Status.PAID
        else f'{frontend_url}?reference={order.reference}&payment=pending'
    )


@require_POST
@csrf_exempt
def payment_webhook(request):
    """Verify and handle signed Paystack webhook events."""
    signature = request.headers.get('x-paystack-signature', '')
    secret_key = getattr(settings, 'PAYSTACK_SECRET_KEY', '')
    expected_signature = hmac.new(
        secret_key.encode('utf-8'),
        request.body,
        hashlib.sha512,
    ).hexdigest()

    if not hmac.compare_digest(signature, expected_signature):
        return HttpResponse(status=401)

    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return HttpResponse(status=400)

    if payload.get('event') != 'charge.success':
        return HttpResponse(status=200)

    data = payload.get('data', {})
    reference = data.get('reference')
    try:
        order = Order.objects.get(paystack_reference=reference)
    except Order.DoesNotExist:
        return HttpResponse(status=404)

    try:
        verify_paystack_order(order)
    except requests.RequestException:
        return HttpResponse(status=502)
    return HttpResponse(status=200)
