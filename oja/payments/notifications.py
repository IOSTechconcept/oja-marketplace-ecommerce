from django.conf import settings
from django.core.mail import send_mail


STATUS_MESSAGES = {
    'pending': ('OJA order received', 'We have received your order and are waiting for payment.'),
    'paid': ('Payment received', 'Your payment has been confirmed.'),
    'processing': ('Your order is processing', 'We have started processing your order.'),
    'packed': ('Your order is packed', 'Your order has been packed and is ready for shipping.'),
    'shipped': ('Your order has shipped', 'Your order is on its way.'),
    'out_for_delivery': ('Out for delivery', 'Your order is with the delivery team.'),
    'delivered': ('Your order was delivered', 'Your order has been marked as delivered.'),
    'cancelled': ('Order cancelled', 'Your order has been cancelled.'),
    'refund_requested': ('Refund request received', 'We have received your refund request.'),
    'refunded': ('Refund completed', 'Your refund has been completed.'),
    'failed': ('Payment failed', 'Your payment could not be confirmed.'),
}


def send_order_notification(order):
    subject_suffix, message = STATUS_MESSAGES.get(
        order.status,
        ('OJA order update', 'Your order status has changed.'),
    )
    if not order.customer_email:
        return

    send_mail(
        f'OJA - {subject_suffix}',
        (
            f'{message}\n\n'
            f'Order reference: {order.reference}\n'
            f'Total: NGN {order.total}\n'
            f'Status: {order.status}\n'
        ),
        settings.DEFAULT_FROM_EMAIL,
        [order.customer_email],
        fail_silently=False,
    )
