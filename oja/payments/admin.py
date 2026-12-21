"""Payments admin."""
from django.contrib import admin
from django.utils import timezone

from .models import DeliveryZone, Order, OrderItem
from .notifications import send_order_notification


@admin.register(DeliveryZone)
class DeliveryZoneAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'fee', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('name', 'code')


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('product_name', 'unit_price', 'quantity')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('reference', 'customer_name', 'status', 'total', 'paid_at', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('reference', 'customer_name', 'customer_email', 'customer_phone', 'paystack_reference')
    readonly_fields = (
        'reference', 'paystack_reference', 'paystack_access_code', 'paid_at',
        'processing_at', 'shipped_at', 'delivered_at', 'cancelled_at',
        'refund_requested_at', 'cancellation_reason', 'refund_reason',
        'stock_restored', 'created_at',
    )
    inlines = (OrderItemInline,)
    actions = ('mark_processing', 'mark_packed', 'mark_shipped', 'mark_out_for_delivery', 'mark_delivered', 'mark_cancelled', 'mark_refunded')

    def mark_processing(self, request, queryset):
        updated = 0
        for order in queryset:
            if order.status == Order.Status.PAID:
                order.status = Order.Status.PROCESSING
                order.processing_at = timezone.now()
                order.save(update_fields=['status', 'processing_at'])
                try:
                    send_order_notification(order)
                except Exception:
                    pass
                updated += 1
        self.message_user(request, f'{updated} order(s) moved to Processing.')

    def mark_packed(self, request, queryset):
        updated = 0
        for order in queryset:
            if order.status == Order.Status.PROCESSING:
                order.status = Order.Status.PACKED
                order.save(update_fields=['status'])
                try:
                    send_order_notification(order)
                except Exception:
                    pass
                updated += 1
        self.message_user(request, f'{updated} order(s) moved to Packed.')

    def mark_shipped(self, request, queryset):
        updated = 0
        for order in queryset:
            if order.status == Order.Status.PACKED:
                order.status = Order.Status.SHIPPED
                order.shipped_at = timezone.now()
                order.save(update_fields=['status', 'shipped_at'])
                try:
                    send_order_notification(order)
                except Exception:
                    pass
                updated += 1
        self.message_user(request, f'{updated} order(s) moved to Shipped.')

    def mark_out_for_delivery(self, request, queryset):
        updated = 0
        for order in queryset:
            if order.status == Order.Status.SHIPPED:
                order.status = Order.Status.OUT_FOR_DELIVERY
                order.save(update_fields=['status'])
                try:
                    send_order_notification(order)
                except Exception:
                    pass
                updated += 1
        self.message_user(request, f'{updated} order(s) moved to Out for delivery.')

    def mark_delivered(self, request, queryset):
        updated = 0
        for order in queryset:
            if order.status == Order.Status.OUT_FOR_DELIVERY:
                order.status = Order.Status.DELIVERED
                order.delivered_at = timezone.now()
                order.save(update_fields=['status', 'delivered_at'])
                try:
                    send_order_notification(order)
                except Exception:
                    pass
                updated += 1
        self.message_user(request, f'{updated} order(s) moved to Delivered.')

    def mark_refunded(self, request, queryset):
        updated = 0
        for order in queryset:
            if order.status == Order.Status.REFUND_REQUESTED:
                order.status = Order.Status.REFUNDED
                order.save(update_fields=['status'])
                from .views import restore_order_stock
                restore_order_stock(order)
                try:
                    send_order_notification(order)
                except Exception:
                    pass
                updated += 1
        self.message_user(request, f'{updated} order(s) refunded.')

    def mark_cancelled(self, request, queryset):
        updated = 0
        for order in queryset:
            if order.status not in (Order.Status.DELIVERED, Order.Status.REFUNDED, Order.Status.CANCELLED):
                order.status = Order.Status.CANCELLED
                order.cancelled_at = timezone.now()
                order.save(update_fields=['status', 'cancelled_at'])
                try:
                    send_order_notification(order)
                except Exception:
                    pass
                updated += 1
        self.message_user(request, f'{updated} order(s) cancelled.')
