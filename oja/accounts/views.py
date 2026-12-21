import json

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.core.mail import send_mail
from django.http import HttpResponseRedirect, JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode


def profile_to_dict(user):
    profile = user.profile
    return {
        'id': user.id,
        'name': user.get_full_name() or user.username,
        'email': user.email,
        'phone': profile.phone,
        'address': profile.delivery_address,
        'email_verified': profile.email_verified,
    }


@require_GET
@ensure_csrf_cookie
def csrf_token(request):
    return JsonResponse({'csrfToken': get_token(request)})


def send_verification_email(request, user):
    if not user.email:
        return
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    verification_url = request.build_absolute_uri(
        f'/accounts/verify-email/{uid}/{token}/'
    )
    send_mail(
        'Verify your OJA email address',
        f'Verify your OJA account by opening: {verification_url}',
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        fail_silently=False,
    )


@require_POST
def resend_verification(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)
    if not request.user.email:
        return JsonResponse({'error': 'No email address is configured.'}, status=400)
    try:
        send_verification_email(request, request.user)
    except Exception:
        return JsonResponse({'error': 'Unable to send verification email.'}, status=502)
    return JsonResponse({'success': True})


@require_GET
def verify_email(request, uid, token):
    try:
        user_id = force_str(urlsafe_base64_decode(uid))
        user = User.objects.get(pk=user_id)
    except (User.DoesNotExist, ValueError, TypeError, OverflowError):
        return HttpResponseRedirect(f'{settings.FRONTEND_ACCOUNT_URL}?email_verified=failed')

    if not default_token_generator.check_token(user, token):
        return HttpResponseRedirect(f'{settings.FRONTEND_ACCOUNT_URL}?email_verified=failed')

    user.profile.email_verified = True
    user.profile.save(update_fields=['email_verified'])
    return HttpResponseRedirect(f'{settings.FRONTEND_ACCOUNT_URL}?email_verified=success')


@require_POST
def request_password_reset(request):
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    email = str(payload.get('email', '')).strip()
    user = User.objects.filter(email__iexact=email).first() if email else None
    if user:
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        separator = '&' if '?' in settings.FRONTEND_RESET_PASSWORD_URL else '?'
        reset_url = (
            f'{settings.FRONTEND_RESET_PASSWORD_URL}{separator}'
            f'uid={uid}&token={token}'
        )
        try:
            send_mail(
                'Reset your OJA password',
                f'Reset your OJA password by opening: {reset_url}',
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
                fail_silently=False,
            )
        except Exception:
            pass

    return JsonResponse({'success': True})


@require_POST
def confirm_password_reset(request):
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    uid = str(payload.get('uid', ''))
    token = str(payload.get('token', ''))
    password = str(payload.get('password', ''))
    confirm_password = str(payload.get('confirm_password', ''))

    if password != confirm_password:
        return JsonResponse({'error': 'Passwords do not match.'}, status=400)

    try:
        user_id = force_str(urlsafe_base64_decode(uid))
        user = User.objects.get(pk=user_id)
    except (User.DoesNotExist, ValueError, TypeError, OverflowError):
        return JsonResponse({'error': 'Reset link is invalid or has expired.'}, status=400)

    if not default_token_generator.check_token(user, token):
        return JsonResponse({'error': 'Reset link is invalid or has expired.'}, status=400)

    try:
        validate_password(password, user)
    except ValidationError as error:
        return JsonResponse({'error': ' '.join(error.messages)}, status=400)

    user.set_password(password)
    user.save(update_fields=['password'])
    return JsonResponse({'success': True})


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

    if email:
        try:
            send_verification_email(request, user)
        except Exception:
            pass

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

    if email and email.lower() != user.email.lower():
        user.profile.email_verified = False
    user.profile.phone = phone
    user.profile.delivery_address = address
    user.profile.save()
    return JsonResponse({'user': profile_to_dict(user)})
