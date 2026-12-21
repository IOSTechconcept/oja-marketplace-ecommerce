from django.urls import path

from . import views

urlpatterns = [
    path('csrf/', views.csrf_token, name='account_csrf'),
    path('register/', views.register, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('me/', views.me, name='me'),
    path('profile/', views.update_profile, name='profile'),
    path('verify-email/<str:uid>/<str:token>/', views.verify_email, name='verify_email'),
    path('verify-email/resend/', views.resend_verification, name='resend_verification'),
    path('password-reset/request/', views.request_password_reset, name='password_reset_request'),
    path('password-reset/confirm/', views.confirm_password_reset, name='password_reset_confirm'),
]
