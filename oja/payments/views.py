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

from products.models import Product
from .models import Order, OrderItem


def order_to_dict(order):
    """Serialize an order and its items for API responses."""
    return {
        'id': order.id,
        'reference': str(order.reference),
        'customer_name': order.customer_name,
        'customer_email': order.customer_email,
        'customer_phone': order.customer_phone,
        'delivery_address': order.delivery_address,
        'status': order.status,
        'total': str(order.total),
        'paystack_reference': order.paystack_reference,
        'paid_at': order.paid_at.isoformat() if order.paid_at else None,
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

    products = Product.objects.in_bulk(quantities)
    if len(products) != len(quantities):
        return JsonResponse({'error': 'One or more products are unavailable.'}, status=400)

    total = sum(
        (products[product_id].price * quantity for product_id, quantity in quantities.items()),
        Decimal('0.00'),
    )
    if total > Decimal('99999999.99'):
        return JsonResponse({'error': 'Order total exceeds the supported limit.'}, status=400)

    with transaction.atomic():
        order = Order.objects.create(
            user=request.user if request.user.is_authenticated else None,
            customer_name=customer_data['name'],
            customer_email=customer_data['email'],
            customer_phone=customer_data['phone'],
            delivery_address=customer_data['address'],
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
        return JsonResponse({
            'reference': str(order.reference),
            'total': str(order.total),
            'status': order.status,
            'error': 'Payment provider is temporarily unavailable. Retry payment for this order.',
        }, status=502)

    return JsonResponse({
        'reference': str(order.reference),
        'total': str(order.total),
        'status': order.status,
        'authorization_url': payment['authorization_url'],
        'access_code': payment['access_code'],
    }, status=201)

@require_GET
def order_list(request):
    """Return pending or recent orders for the admin or storefront."""
    status = request.GET.get('status')
    queryset = Order.objects.prefetch_related('items').order_by('-created_at')
    if status:
        queryset = queryset.filter(status=status)

    orders = [order_to_dict(order) for order in queryset]
    return JsonResponse({'count': len(orders), 'results': orders})


@require_GET
def my_orders(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)

    queryset = Order.objects.filter(user=request.user).prefetch_related('items').order_by('-created_at')
    return JsonResponse({'count': queryset.count(), 'results': [order_to_dict(order) for order in queryset]})


@require_GET
def order_detail(request, reference):
    """Return a single order with its items."""
    try:
        order = Order.objects.prefetch_related('items').get(reference=reference)
    except Order.DoesNotExist:
        return JsonResponse({'error': 'Order not found.'}, status=404)

    return JsonResponse(order_to_dict(order))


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
    expected_amount = int(order.total * Decimal('100'))
    if (payment.get('status') == 'success'
            and payment.get('currency') == 'NGN'
            and int(payment.get('amount', 0)) == expected_amount):
        order.status = Order.Status.PAID
        order.paid_at = timezone.now()
        order.save(update_fields=['status', 'paid_at'])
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

    frontend_url = 'http://127.0.0.1:8001/order-tracking.html'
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
