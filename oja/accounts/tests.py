from unittest.mock import patch

from django.contrib.auth.models import User
from django.contrib.auth.tokens import default_token_generator
from django.test import TestCase
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode


class AccountApiTests(TestCase):
    def test_register_creates_profile_and_authenticated_session(self):
        with patch('accounts.views.send_mail'):
            response = self.client.post(
                '/accounts/register/',
            data={
                'name': 'Ada Okafor',
                'email': 'ada@example.com',
                'phone': '08012345678',
                'password': 'StrongPassword123!',
            },
                content_type='application/json',
            )

        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='ada@example.com')
        self.assertEqual(user.profile.phone, '08012345678')
        self.assertFalse(user.profile.email_verified)
        self.assertEqual(user.first_name, 'Ada')
        self.assertIn('_auth_user_id', self.client.session)

    def test_login_by_phone_returns_profile(self):
        with patch('accounts.views.send_mail'):
            register = self.client.post(
            '/accounts/register/',
            data={
                'name': 'Ada Okafor',
                'email': 'ada@example.com',
                'phone': '08012345678',
                'password': 'StrongPassword123!',
            },
                content_type='application/json',
            )
        self.assertEqual(register.status_code, 201)
        self.client.post('/accounts/logout/', content_type='application/json')

        response = self.client.post(
            '/accounts/login/',
            data={'identifier': '08012345678', 'password': 'StrongPassword123!'},
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['user']['email'], 'ada@example.com')

    def test_email_verification_link_marks_profile_verified(self):
        user = User.objects.create_user(
            username='verify@example.com',
            email='verify@example.com',
            password='StrongPassword123!',
        )
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)

        response = self.client.get(f'/accounts/verify-email/{uid}/{token}/')

        self.assertEqual(response.status_code, 302)
        user.profile.refresh_from_db()
        self.assertTrue(user.profile.email_verified)

    def test_password_reset_request_and_confirm(self):
        user = User.objects.create_user(
            username='reset@example.com',
            email='reset@example.com',
            password='OldPassword123!',
        )

        with patch('accounts.views.send_mail'):
            request_response = self.client.post(
                '/accounts/password-reset/request/',
                data={'email': 'reset@example.com'},
                content_type='application/json',
            )
        self.assertEqual(request_response.status_code, 200)

        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        confirm_response = self.client.post(
            '/accounts/password-reset/confirm/',
            data={
                'uid': uid,
                'token': token,
                'password': 'NewStrongPassword123!',
                'confirm_password': 'NewStrongPassword123!',
            },
            content_type='application/json',
        )

        self.assertEqual(confirm_response.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password('NewStrongPassword123!'))

    def test_password_reset_request_does_not_reveal_unknown_account(self):
        response = self.client.post(
            '/accounts/password-reset/request/',
            data={'email': 'unknown@example.com'},
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
