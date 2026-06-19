from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from decimal import Decimal

from products.models import Category, Product
from stores.models import Store, Inventory
from orders.models import Order


class OrderCreationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.category = Category.objects.create(name="Electronics")
        self.product = Product.objects.create(
            title="Test Laptop", price=Decimal("999.99"), category=self.category
        )
        self.product2 = Product.objects.create(
            title="Test Mouse", price=Decimal("29.99"), category=self.category
        )
        self.store = Store.objects.create(name="Test Store", location="Bengaluru")
        self.inventory = Inventory.objects.create(
            store=self.store, product=self.product, quantity=10
        )
        self.inventory2 = Inventory.objects.create(
            store=self.store, product=self.product2, quantity=5
        )

    def test_order_confirmed_when_stock_sufficient(self):
        payload = {
            "store_id": self.store.id,
            "items": [
                {"product_id": self.product.id, "quantity_requested": 2},
                {"product_id": self.product2.id, "quantity_requested": 1},
            ],
        }
        response = self.client.post("/orders/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], "CONFIRMED")

        # Stock should be deducted
        self.inventory.refresh_from_db()
        self.inventory2.refresh_from_db()
        self.assertEqual(self.inventory.quantity, 8)   # 10 - 2
        self.assertEqual(self.inventory2.quantity, 4)  # 5 - 1

        # Order should exist in DB with correct status
        order = Order.objects.get(id=response.data["order"]["id"])
        self.assertEqual(order.status, Order.Status.CONFIRMED)
        self.assertEqual(order.items.count(), 2)

    def test_order_rejected_when_stock_insufficient(self):
        payload = {
            "store_id": self.store.id,
            "items": [
                {"product_id": self.product.id, "quantity_requested": 999},  # way more than available
            ],
        }
        response = self.client.post("/orders/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "REJECTED")

        # Stock must remain unchanged
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.quantity, 10)

        # Order should still be saved, with REJECTED status
        order = Order.objects.get(id=response.data["order"]["id"])
        self.assertEqual(order.status, Order.Status.REJECTED)

    def test_order_rejected_for_nonexistent_store(self):
        payload = {
            "store_id": 9999,
            "items": [{"product_id": self.product.id, "quantity_requested": 1}],
        }
        response = self.client.post("/orders/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_store_order_listing_returns_correct_data(self):
        # Create one confirmed order first
        self.client.post(
            "/orders/",
            {
                "store_id": self.store.id,
                "items": [{"product_id": self.product.id, "quantity_requested": 1}],
            },
            format="json",
        )

        response = self.client.get(f"/stores/{self.store.id}/orders/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["total_items"], 1)
        self.assertEqual(response.data[0]["status"], "CONFIRMED")