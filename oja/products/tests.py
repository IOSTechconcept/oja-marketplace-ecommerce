from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import Product


class ProductListTests(TestCase):
	def test_import_command_loads_the_starter_catalog(self):
		call_command('import_products', stdout=StringIO())
		call_command('import_products', stdout=StringIO())

		self.assertEqual(Product.objects.count(), 300)
		self.assertTrue(Product.objects.filter(name='Fresh Tomatoes').exists())

	def test_product_list_autofills_the_catalog_when_database_is_empty(self):
		self.assertEqual(Product.objects.count(), 0)

		response = self.client.get(reverse('products:list'))

		self.assertEqual(response.status_code, 200)
		self.assertEqual(Product.objects.count(), 300)
		self.assertEqual(response.json()[0]['name'], 'Fresh Tomatoes')

	def test_returns_catalog_fields_in_id_order(self):
		Product.objects.create(
			id=2,
			name='Bread',
			price=Decimal('3.49'),
		)
		Product.objects.create(
			id=1,
			name='Blender',
			price=Decimal('89.99'),
			image='https://example.com/blender.jpg',
			category='Home Appliances',
			subcategory='Kitchen',
		)

		response = self.client.get(reverse('products:list'))

		self.assertEqual(response.status_code, 200)
		self.assertEqual(
			[product['id'] for product in response.json()],
			[1, 2],
		)
		self.assertEqual(response.json()[0], {
			'id': 1,
			'name': 'Blender',
			'description': '',
			'price': 89.99,
			'image': 'https://example.com/blender.jpg',
			'category': 'Home Appliances',
			'subcategory': 'Kitchen',
		})

	def test_rejects_non_get_requests(self):
		response = self.client.post(reverse('products:list'))

		self.assertEqual(response.status_code, 405)
