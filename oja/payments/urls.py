"""URL patterns for the payments app."""
from django.urls import path
from . import views

app_name = 'payments'

urlpatterns = [
    path('csrf/', views.csrf_token, name='csrf_token'),
    path('checkout/', views.create_checkout, name='create_checkout'),
    path('orders/', views.order_list, name='order_list'),
    path('my-orders/', views.my_orders, name='my_orders'),
    path('orders/<uuid:reference>/', views.order_detail, name='order_detail'),
    path('initiate/', views.initiate_payment, name='initiate_payment'),
    path('callback/', views.verify_callback, name='verify_callback'),
    path('webhook/', views.payment_webhook, name='payment_webhook'),
]
