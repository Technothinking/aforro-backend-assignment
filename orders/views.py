from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.db import transaction
from django.db.models import Count

from stores.models import Store, Inventory
from products.models import Product
from .models import Order, OrderItem
from drf_spectacular.utils import extend_schema
from .serializers import OrderCreateSerializer, OrderOutputSerializer


class OrderCreateView(APIView):
    @extend_schema(
        request=OrderCreateSerializer,
        responses=OrderOutputSerializer,
    )
    def post(self, request):
        serializer = OrderCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        store_id = data["store_id"]
        items = data["items"]

        # Validate store exists
        try:
            store = Store.objects.get(id=store_id)
        except Store.DoesNotExist:
            return Response({"error": "Store not found."}, status=status.HTTP_404_NOT_FOUND)

        # Validate all products exist
        product_ids = [item["product_id"] for item in items]
        products = Product.objects.filter(id__in=product_ids)
        if products.count() != len(product_ids):
            return Response({"error": "One or more products not found."}, status=status.HTTP_404_NOT_FOUND)

        with transaction.atomic():
            # Lock inventory rows for this store + products to prevent race conditions
            inventory_map = {
                inv.product_id: inv
                for inv in Inventory.objects.select_for_update().filter(
                    store=store, product_id__in=product_ids
                )
            }

            # Check availability
            insufficient = []
            for item in items:
                pid = item["product_id"]
                qty = item["quantity_requested"]
                inv = inventory_map.get(pid)
                if inv is None or inv.quantity < qty:
                    insufficient.append(pid)

            if insufficient:
                # Create order as REJECTED — no stock deducted
                order = Order.objects.create(store=store, status=Order.Status.REJECTED)
                for item in items:
                    OrderItem.objects.create(
                        order=order,
                        product_id=item["product_id"],
                        quantity_requested=item["quantity_requested"],
                    )
                order.total_items = len(items)
                return Response(
                    {
                        "status": "REJECTED",
                        "reason": f"Insufficient stock for product IDs: {insufficient}",
                        "order": OrderOutputSerializer(order).data,
                    },
                    status=status.HTTP_200_OK,
                )

            # All stock available — deduct and confirm
            order = Order.objects.create(store=store, status=Order.Status.CONFIRMED)
            for item in items:
                pid = item["product_id"]
                qty = item["quantity_requested"]
                inv = inventory_map[pid]
                inv.quantity -= qty
                inv.save()
                OrderItem.objects.create(
                    order=order,
                    product_id=pid,
                    quantity_requested=qty,
                )

            order.total_items = len(items)

            # Trigger async confirmation task
            from orders.tasks import send_order_confirmation
            send_order_confirmation.delay(order.id)

            return Response(
                {
                    "status": "CONFIRMED",
                    "order": OrderOutputSerializer(order).data,
                },
                status=status.HTTP_201_CREATED,
            )


class StoreOrderListView(APIView):
    @extend_schema(responses=OrderOutputSerializer(many=True))
    def get(self, request, store_id):
        try:
            store = Store.objects.get(id=store_id)
        except Store.DoesNotExist:
            return Response({"error": "Store not found."}, status=status.HTTP_404_NOT_FOUND)

        orders = (
            Order.objects.filter(store=store)
            .annotate(total_items=Count("items"))
            .order_by("-created_at")
        )

        data = [
            {
                "id": order.id,
                "status": order.status,
                "created_at": order.created_at,
                "total_items": order.total_items,
            }
            for order in orders
        ]

        return Response(data)