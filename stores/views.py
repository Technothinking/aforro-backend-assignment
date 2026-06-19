from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .models import Store, Inventory
from drf_spectacular.utils import extend_schema
from .serializers import InventorySerializer


class StoreInventoryView(APIView):
    @extend_schema(responses=InventorySerializer(many=True))
    def get(self, request, store_id):
        try:
            store = Store.objects.get(id=store_id)
        except Store.DoesNotExist:
            return Response({"error": "Store not found."}, status=status.HTTP_404_NOT_FOUND)

        inventory = (
            Inventory.objects.filter(store=store)
            .select_related("product", "product__category")  # avoids N+1
            .order_by("product__title")
        )

        serializer = InventorySerializer(inventory, many=True)
        return Response(serializer.data)