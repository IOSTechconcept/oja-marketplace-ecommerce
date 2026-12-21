import json
import tempfile
from decimal import Decimal
from io import StringIO
from pathlib import Path

from django.core.management import call_command, CommandError
from django.test import TestCase
from django.urls import reverse

from .models import Product


class ProductListTests(TestCase):
	def test_placeholder_catalog_is_rejected(self):
		with tempfile.TemporaryDirectory() as directory:
			source = Path(directory) / 'catalog.json'
			source.write_text(json.dumps([{
				'id': 1,
				'name': 'Placeholder Item',
				'price': 2500,
				'image': 'https://via.placeholder.com/150',
				'stock': 10,
			}]), encoding='utf-8')

			with self.assertRaises(CommandError):
				call_command('import_products', source=source, stdout=StringIO())

		self.assertEqual(Product.objects.count(), 0)

	def test_empty_catalog_is_not_autofilled_with_demo_products(self):
		self.assertEqual(Product.objects.count(), 0)

		response = self.client.get(reverse('products:list'))

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.json(), [])
		self.assertEqual(Product.objects.count(), 0)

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
			'sku': '',
			'brand': '',
			'variant': '',
			'weight_kg': None,
			'stock': 100,
			'is_active': True,
		})

	def test_rejects_non_get_requests(self):
		response = self.client.post(reverse('products:list'))

		self.assertEqual(response.status_code, 405)
