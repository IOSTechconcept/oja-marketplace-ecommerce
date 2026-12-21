import json
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from products.models import Product


class Command(BaseCommand):
    help = 'Import products from the project-root products.json file.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--source',
            type=Path,
            default=settings.BASE_DIR.parent / 'products.json',
            help='Path to the source JSON catalog.',
        )

    def handle(self, *args, **options):
        source = options['source']
        try:
            with source.open(encoding='utf-8') as catalog_file:
                catalog = json.load(catalog_file)
        except (OSError, json.JSONDecodeError) as error:
            raise CommandError(f'Could not read catalog from {source}: {error}') from error

        if not isinstance(catalog, list):
            raise CommandError('The catalog must be a JSON array.')

        products = []
        for item in catalog:
            try:
                price = Decimal(str(item['price']))
                stock = int(item.get('stock', 0))
                image = str(item.get('image', '')).strip()
                sku = str(item.get('sku', '')).strip()

                if price <= 0:
                    raise InvalidOperation('Price must be greater than zero.')
                if stock < 0:
                    raise InvalidOperation('Stock cannot be negative.')
                if 'placeholder' in image.lower() or 'via.placeholder' in image.lower():
                    raise InvalidOperation('Placeholder images are not allowed.')
                if not image.startswith(('http://', 'https://')):
                    raise InvalidOperation('Each product image must be an HTTPS or HTTP URL.')

                products.append({
                    'id': int(item['id']),
                    'name': item['name'],
                    'description': item.get('description', ''),
                    'price': price,
                    'image': image,
                    'category': item.get('category', ''),
                    'subcategory': item.get('subcategory'),
                    'sku': sku,
                    'brand': str(item.get('brand', '')).strip(),
                    'variant': str(item.get('variant', '')).strip(),
                    'weight_kg': item.get('weight_kg'),
                    'stock': stock,
                    'is_active': bool(item.get('is_active', True)) and stock > 0,
                })
            except (KeyError, TypeError, ValueError, InvalidOperation) as error:
                raise CommandError(f'Invalid product record: {item!r}') from error

        with transaction.atomic():
            for product in products:
                product_id = product.pop('id')
                Product.objects.update_or_create(pk=product_id, defaults=product)

        self.stdout.write(self.style.SUCCESS(f'Imported {len(products)} products.'))