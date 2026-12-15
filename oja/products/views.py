from django.core.management import call_command
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .models import Product


@require_GET
def product_list(request):
	if not Product.objects.exists():
		call_command('import_products')

	products = [
		{
			'id': product.id,
			'name': product.name,
			'description': product.description,
			'price': float(product.price),
			'image': product.image,
			'category': product.category,
			'subcategory': product.subcategory,
		}
		for product in Product.objects.order_by('id')
	]
	return JsonResponse(products, safe=False)
