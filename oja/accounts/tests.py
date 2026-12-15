from django.contrib.auth.models import User
from django.test import TestCase


class AccountApiTests(TestCase):
    def test_register_creates_profile_and_authenticated_session(self):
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
        self.assertEqual(user.first_name, 'Ada')
        self.assertIn('_auth_user_id', self.client.session)

    def test_login_by_phone_returns_profile(self):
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
