import json

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST


def profile_to_dict(user):
    profile = user.profile
    return {
        'id': user.id,
        'name': user.get_full_name() or user.username,
        'email': user.email,
        'phone': profile.phone,
        'address': profile.delivery_address,
    }


@require_GET
@ensure_csrf_cookie
def csrf_token(request):
    return JsonResponse({'csrfToken': get_token(request)})


@require_POST
def register(request):
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    name = str(payload.get('name', '')).strip()
    email = str(payload.get('email', '')).strip()
    phone = str(payload.get('phone', '')).strip()
    password = str(payload.get('password', ''))

    if not name:
        return JsonResponse({'error': 'Full name is required.'}, status=400)
    if not email and not phone:
        return JsonResponse({'error': 'Email or phone number is required.'}, status=400)
    if email:
        try:
            validate_email(email)
        except ValidationError:
            return JsonResponse({'error': 'Enter a valid email address.'}, status=400)
        if User.objects.filter(email__iexact=email).exists():
            return JsonResponse({'error': 'An account already uses this email.'}, status=409)
    if phone:
        from .models import Profile
        if Profile.objects.filter(phone=phone).exists():
            return JsonResponse({'error': 'An account already uses this phone number.'}, status=409)

    try:
        validate_password(password)
    except ValidationError as error:
        return JsonResponse({'error': ' '.join(error.messages)}, status=400)

    base_username = email or phone
    username = base_username
    suffix = 1
    while User.objects.filter(username=username).exists():
        username = f'{base_username}-{suffix}'
        suffix += 1

    name_parts = name.split(maxsplit=1)
    user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        first_name=name_parts[0],
        last_name=name_parts[1] if len(name_parts) > 1 else '',
    )
    user.profile.phone = phone
    user.profile.save()
    login(request, user)

    return JsonResponse({'user': profile_to_dict(user)}, status=201)


@require_POST
def login_view(request):
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    identifier = str(payload.get('identifier', '')).strip()
    password = str(payload.get('password', ''))
    if not identifier or not password:
        return JsonResponse({'error': 'Email or phone number and password are required.'}, status=400)

    user = None
    email_user = User.objects.filter(email__iexact=identifier).first()
    if email_user:
        user = authenticate(request, username=email_user.username, password=password)
    else:
        from .models import Profile
        profile = Profile.objects.select_related('user').filter(phone=identifier).first()
        if profile:
            user = authenticate(request, username=profile.user.username, password=password)

    if user is None:
        return JsonResponse({'error': 'Invalid credentials.'}, status=401)

    login(request, user)
    return JsonResponse({'user': profile_to_dict(user)})


@require_POST
def logout_view(request):
    logout(request)
    return JsonResponse({'success': True})


@require_GET
def me(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)
    return JsonResponse({'user': profile_to_dict(request.user)})


@require_POST
def update_profile(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)

    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    user = request.user
    name = str(payload.get('name', '')).strip()
    email = str(payload.get('email', '')).strip()
    phone = str(payload.get('phone', '')).strip()
    address = str(payload.get('address', '')).strip()

    if email:
        try:
            validate_email(email)
        except ValidationError:
            return JsonResponse({'error': 'Enter a valid email address.'}, status=400)
        if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
            return JsonResponse({'error': 'An account already uses this email.'}, status=409)

    if name:
        name_parts = name.split(maxsplit=1)
        user.first_name = name_parts[0]
        user.last_name = name_parts[1] if len(name_parts) > 1 else ''
    if email:
        user.email = email
    user.save()

    user.profile.phone = phone
    user.profile.delivery_address = address
    user.profile.save()
    return JsonResponse({'user': profile_to_dict(user)})
