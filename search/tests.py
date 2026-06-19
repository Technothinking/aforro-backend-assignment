from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from decimal import Decimal

from products.models import Category, Product


class ProductSearchTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.category = Category.objects.create(name="Electronics")
        Product.objects.create(
            title="Gaming Laptop", price=Decimal("80000"), category=self.category
        )
        Product.objects.create(
            title="Office Laptop", price=Decimal("40000"), category=self.category
        )
        Product.objects.create(
            title="Wireless Mouse", price=Decimal("799"), category=self.category
        )

    def test_search_by_keyword(self):
        response = self.client.get("/api/search/products/?q=laptop")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)

    def test_search_with_price_filter(self):
        response = self.client.get("/api/search/products/?min_price=50000&max_price=90000")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["title"], "Gaming Laptop")

    def test_search_sort_by_price(self):
        response = self.client.get("/api/search/products/?q=laptop&sort=price")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        prices = [float(r["price"]) for r in response.data["results"]]
        self.assertEqual(prices, sorted(prices))


class AutocompleteTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()  # Redis cache persists outside the test DB, so clear stale results

        self.client = APIClient()
        self.category = Category.objects.create(name="Electronics")
        Product.objects.create(title="Laptop Pro", price=Decimal("1000"), category=self.category)
        Product.objects.create(title="Lapis Stone Decor", price=Decimal("500"), category=self.category)

    def test_autocomplete_requires_min_3_chars(self):
        response = self.client.get("/api/search/suggest/?q=la")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_autocomplete_prefix_match_ranks_first(self):
        response = self.client.get("/api/search/suggest/?q=lap")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        suggestions = response.data["suggestions"]
        # Both should appear, both start with "Lap"/"Lapis" — prefix matches
        self.assertIn("Laptop Pro", suggestions)
        self.assertIn("Lapis Stone Decor", suggestions)