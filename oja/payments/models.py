"""Payments models."""
import uuid

from django.conf import settings
from django.db import models

from products.models import Product


class DeliveryZone(models.Model):
	name = models.CharField(max_length=100, unique=True)
	code = models.CharField(max_length=30, unique=True)
	fee = models.DecimalField(max_digits=10, decimal_places=2)
	is_active = models.BooleanField(default=True)

	class Meta:
		ordering = ('name',)

	def __str__(self):
		return f'{self.name} - NGN {self.fee}'


class Order(models.Model):
	user = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		related_name='orders',
		on_delete=models.SET_NULL,
		null=True,
		blank=True,
	)

	class Status(models.TextChoices):
		PENDING = 'pending', 'Pending payment'
		PAID = 'paid', 'Paid'
		PROCESSING = 'processing', 'Processing'
		PACKED = 'packed', 'Packed'
		SHIPPED = 'shipped', 'Shipped'
		OUT_FOR_DELIVERY = 'out_for_delivery', 'Out for delivery'
		DELIVERED = 'delivered', 'Delivered'
		FAILED = 'failed', 'Failed'
		CANCELLED = 'cancelled', 'Cancelled'
		REFUND_REQUESTED = 'refund_requested', 'Refund requested'
		REFUNDED = 'refunded', 'Refunded'

	reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
	customer_name = models.CharField(max_length=200)
	customer_email = models.EmailField()
	customer_phone = models.CharField(max_length=30)
	delivery_address = models.TextField()
	delivery_zone = models.ForeignKey(
		DeliveryZone,
		on_delete=models.PROTECT,
		null=True,
		blank=True,
		related_name='orders',
	)
	status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
	subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
	delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
	total = models.DecimalField(max_digits=10, decimal_places=2)
	paystack_reference = models.CharField(max_length=255, blank=True)
	paystack_access_code = models.CharField(max_length=255, blank=True)
	paid_at = models.DateTimeField(null=True, blank=True)
	processing_at = models.DateTimeField(null=True, blank=True)
	shipped_at = models.DateTimeField(null=True, blank=True)
	delivered_at = models.DateTimeField(null=True, blank=True)
	cancelled_at = models.DateTimeField(null=True, blank=True)
	refund_requested_at = models.DateTimeField(null=True, blank=True)
	refund_reason = models.TextField(blank=True)
	cancellation_reason = models.TextField(blank=True)
	stock_restored = models.BooleanField(default=False)
	created_at = models.DateTimeField(auto_now_add=True)

	def __str__(self):
		return str(self.reference)


class OrderItem(models.Model):
	order = models.ForeignKey(Order, related_name='items', on_delete=models.CASCADE)
	product = models.ForeignKey(Product, on_delete=models.PROTECT)
	product_name = models.CharField(max_length=255)
	unit_price = models.DecimalField(max_digits=10, decimal_places=2)
	quantity = models.PositiveSmallIntegerField()
