from .throttles import AutocompleteRateThrottle
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from django.db.models import Q
from django.core.cache import cache

from products.models import Product
from stores.models import Inventory
from drf_spectacular.utils import extend_schema, OpenApiParameter
from .serializers import ProductSearchSerializer
from .filters import ProductFilter


class ProductSearchView(APIView):
    @extend_schema(
        parameters=[
            OpenApiParameter("q", str, description="Keyword search"),
            OpenApiParameter("category", str, description="Filter by category name"),
            OpenApiParameter("min_price", float, description="Minimum price"),
            OpenApiParameter("max_price", float, description="Maximum price"),
            OpenApiParameter("store_id", int, description="Filter by store and include inventory qty"),
            OpenApiParameter("in_stock", bool, description="Only show in-stock products"),
            OpenApiParameter("sort", str, description="price | newest | relevance"),
        ],
        responses=ProductSearchSerializer(many=True),
    )
    def get(self, request):
        query = request.query_params.get("q", "").strip()
        category = request.query_params.get("category", "").strip()
        min_price = request.query_params.get("min_price")
        max_price = request.query_params.get("max_price")
        store_id = request.query_params.get("store_id")
        in_stock = request.query_params.get("in_stock")
        sort = request.query_params.get("sort", "relevance")  # price | newest | relevance

        # Base queryset
        queryset = Product.objects.select_related("category").all()

        # Keyword search across title, description, category name
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query) |
                Q(description__icontains=query) |
                Q(category__name__icontains=query)
            )

        # Category filter
        if category:
            queryset = queryset.filter(category__name__icontains=category)

        # Price filters
        if min_price:
            try:
                queryset = queryset.filter(price__gte=float(min_price))
            except ValueError:
                return Response({"error": "Invalid min_price."}, status=status.HTTP_400_BAD_REQUEST)

        if max_price:
            try:
                queryset = queryset.filter(price__lte=float(max_price))
            except ValueError:
                return Response({"error": "Invalid max_price."}, status=status.HTTP_400_BAD_REQUEST)

        # Store + in_stock filter
        if store_id:
            try:
                store_id = int(store_id)
                inventory_qs = Inventory.objects.filter(store_id=store_id)
                if in_stock and in_stock.lower() == "true":
                    inventory_qs = inventory_qs.filter(quantity__gt=0)
                stocked_product_ids = inventory_qs.values_list("product_id", flat=True)
                queryset = queryset.filter(id__in=stocked_product_ids)
            except ValueError:
                return Response({"error": "Invalid store_id."}, status=status.HTTP_400_BAD_REQUEST)
        elif in_stock and in_stock.lower() == "true":
            # No store specified — filter products that have stock in ANY store
            stocked_ids = Inventory.objects.filter(quantity__gt=0).values_list("product_id", flat=True)
            queryset = queryset.filter(id__in=stocked_ids)

        # Sorting
        if sort == "price":
            queryset = queryset.order_by("price")
        elif sort == "newest":
            queryset = queryset.order_by("-created_at")
        else:
            # relevance — title matches first, then description, then category
            if query:
                from django.db.models import Case, When, IntegerField
                queryset = queryset.annotate(
                    relevance=Case(
                        When(title__icontains=query, then=1),
                        When(description__icontains=query, then=2),
                        When(category__name__icontains=query, then=3),
                        default=4,
                        output_field=IntegerField(),
                    )
                ).order_by("relevance", "title")
            else:
                queryset = queryset.order_by("title")

        # Build inventory map for the store if store_id provided
        inventory_map = {}
        if store_id:
            inv_rows = Inventory.objects.filter(
                store_id=store_id,
                product_id__in=queryset.values_list("id", flat=True)
            )
            inventory_map = {inv.product_id: inv.quantity for inv in inv_rows}

        # Pagination
        paginator = PageNumberPagination()
        paginator.page_size = 20
        paginated_qs = paginator.paginate_queryset(queryset, request)

        serializer = ProductSearchSerializer(
            paginated_qs,
            many=True,
            context={"inventory_map": inventory_map},
        )

        return paginator.get_paginated_response(serializer.data)


class AutocompleteView(APIView):
    throttle_classes = [AutocompleteRateThrottle]

    @extend_schema(
        parameters=[
            OpenApiParameter("q", str, description="Search query, min 3 characters", required=True),
        ],
    )
    def get(self, request):
        q = request.query_params.get("q", "").strip()

        if len(q) < 3:
            return Response(
                {"error": "Minimum 3 characters required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Cache key per query string
        cache_key = f"autocomplete:{q.lower()}"
        cached = cache.get(cache_key)
        if cached:
            return Response({"suggestions": cached})

        # Prefix matches first, then general contains matches
        prefix_matches = (
            Product.objects.filter(title__istartswith=q)
            .values_list("title", flat=True)
            .order_by("title")[:10]
        )

        results = list(prefix_matches)

        if len(results) < 10:
            # Fill remaining slots with general contains matches
            general_matches = (
                Product.objects.filter(title__icontains=q)
                .exclude(title__istartswith=q)  # avoid duplicates
                .values_list("title", flat=True)
                .order_by("title")[: 10 - len(results)]
            )
            results += list(general_matches)

        # Cache for 5 minutes
        cache.set(cache_key, results, timeout=60 * 5)

        return Response({"suggestions": results})