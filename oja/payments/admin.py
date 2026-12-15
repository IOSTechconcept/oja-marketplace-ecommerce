"""Payments admin."""
from django.contrib import admin

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('product_name', 'unit_price', 'quantity')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('reference', 'customer_name', 'status', 'total', 'paid_at', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('reference', 'customer_name', 'customer_email', 'customer_phone', 'paystack_reference')
    readonly_fields = ('reference', 'paystack_reference', 'paystack_access_code', 'paid_at', 'created_at')
    inlines = (OrderItemInline,)
