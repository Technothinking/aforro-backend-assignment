from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from decimal import Decimal

from products.models import Category, Product
from stores.models import Store, Inventory


class StoreInventoryTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.category = Category.objects.create(name="Books")
        self.store = Store.objects.create(name="Test Store", location="Pune")

        self.product_a = Product.objects.create(
            title="Zebra Book", price=Decimal("200"), category=self.category
        )
        self.product_b = Product.objects.create(
            title="Apple Book", price=Decimal("150"), category=self.category
        )

        Inventory.objects.create(store=self.store, product=self.product_a, quantity=10)
        Inventory.objects.create(store=self.store, product=self.product_b, quantity=5)

    def test_inventory_listing_sorted_alphabetically(self):
        response = self.client.get(f"/stores/{self.store.id}/inventory/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)

        # Should be sorted: "Apple Book" before "Zebra Book"
        titles = [item["product_title"] for item in response.data]
        self.assertEqual(titles, ["Apple Book", "Zebra Book"])

    def test_inventory_listing_for_nonexistent_store(self):
        response = self.client.get("/stores/9999/inventory/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)