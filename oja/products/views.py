from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .models import Product


@require_GET
def product_list(request):
	products = [
		{
			'id': product.id,
			'name': product.name,
			'description': product.description,
			'price': float(product.price),
			'image': product.image,
			'category': product.category,
			'subcategory': product.subcategory,
			'sku': product.sku,
			'brand': product.brand,
			'variant': product.variant,
			'weight_kg': float(product.weight_kg) if product.weight_kg is not None else None,
			'stock': product.stock,
			'is_active': product.is_active,
		}
		for product in Product.objects.filter(is_active=True).order_by('id')
	]
	return JsonResponse(products, safe=False)
