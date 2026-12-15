"""Accounts admin."""
from django.contrib import admin

from .models import Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone', 'delivery_address')
    search_fields = ('user__username', 'user__email', 'phone', 'delivery_address')
