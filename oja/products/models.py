from django.db import models

class Product(models.Model):
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    image = models.URLField(max_length=500, blank=True)
    category = models.CharField(max_length=150, blank=True, default='')
    subcategory = models.CharField(max_length=150, blank=True, null=True)

    def __str__(self):
        return self.name
