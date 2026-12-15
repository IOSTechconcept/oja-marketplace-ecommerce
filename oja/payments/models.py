"""Payments models."""
import uuid

from django.conf import settings
from django.db import models

from products.models import Product


class Order(models.Model):
	user = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		related_name='orders',
		on_delete=models.SET_NULL,
		null=True,
		blank=True,
	)

	class Status(models.TextChoices):
		PENDING = 'pending', 'Pending'
		PAID = 'paid', 'Paid'
		FAILED = 'failed', 'Failed'
		CANCELLED = 'cancelled', 'Cancelled'

	reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
	customer_name = models.CharField(max_length=200)
	customer_email = models.EmailField()
	customer_phone = models.CharField(max_length=30)
	delivery_address = models.TextField()
	status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
	total = models.DecimalField(max_digits=10, decimal_places=2)
	paystack_reference = models.CharField(max_length=255, blank=True)
	paystack_access_code = models.CharField(max_length=255, blank=True)
	paid_at = models.DateTimeField(null=True, blank=True)
	created_at = models.DateTimeField(auto_now_add=True)

	def __str__(self):
		return str(self.reference)


class OrderItem(models.Model):
	order = models.ForeignKey(Order, related_name='items', on_delete=models.CASCADE)
	product = models.ForeignKey(Product, on_delete=models.PROTECT)
	product_name = models.CharField(max_length=255)
	unit_price = models.DecimalField(max_digits=10, decimal_places=2)
	quantity = models.PositiveSmallIntegerField()
