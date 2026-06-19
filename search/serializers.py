from rest_framework import serializers
from products.models import Product


class ProductSearchSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name")
    inventory_quantity = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ["id", "title", "description", "price", "category_name", "created_at", "inventory_quantity"]

    def get_inventory_quantity(self, obj):
        # Only populated when store_id is passed in context
        inventory_map = self.context.get("inventory_map", {})
        return inventory_map.get(obj.id, None)