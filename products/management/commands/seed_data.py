import random
from decimal import Decimal
from django.core.management.base import BaseCommand
from faker import Faker
from products.models import Category, Product
from stores.models import Store, Inventory

fake = Faker("en_IN")  # Indian locale for realistic store locations


class Command(BaseCommand):
    help = "Seed the database with categories, products, stores, and inventory"

    def add_arguments(self, parser):
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Clear existing data before seeding",
        )

    def handle(self, *args, **options):
        if options["clear"]:
            self.stdout.write("Clearing existing data...")
            Inventory.objects.all().delete()
            Product.objects.all().delete()
            Category.objects.all().delete()
            Store.objects.all().delete()
            self.stdout.write(self.style.WARNING("Existing data cleared."))

        self.stdout.write("Seeding categories...")
        categories = self._seed_categories()

        self.stdout.write("Seeding products...")
        products = self._seed_products(categories)

        self.stdout.write("Seeding stores...")
        stores = self._seed_stores()

        self.stdout.write("Seeding inventory...")
        self._seed_inventory(stores, products)

        self.stdout.write(self.style.SUCCESS(
            f"\nDone! Seeded: {len(categories)} categories, "
            f"{len(products)} products, "
            f"{len(stores)} stores."
        ))

    def _seed_categories(self):
        category_names = [
            "Electronics", "Mobile Phones", "Laptops & Computers",
            "Home Appliances", "Clothing", "Footwear", "Books",
            "Groceries", "Toys & Games", "Sports & Fitness",
            "Furniture", "Beauty & Personal Care", "Automotive",
            "Stationery", "Kitchen & Dining",
        ]
        categories = []
        for name in category_names:
            cat, _ = Category.objects.get_or_create(name=name)
            categories.append(cat)
        self.stdout.write(f"  {len(categories)} categories ready.")
        return categories

    def _seed_products(self, categories):
        # Price ranges per category for realism
        price_ranges = {
            "Electronics": (500, 50000),
            "Mobile Phones": (3000, 80000),
            "Laptops & Computers": (20000, 150000),
            "Home Appliances": (1000, 60000),
            "Clothing": (200, 5000),
            "Footwear": (300, 8000),
            "Books": (100, 2000),
            "Groceries": (20, 1000),
            "Toys & Games": (200, 5000),
            "Sports & Fitness": (500, 20000),
            "Furniture": (2000, 80000),
            "Beauty & Personal Care": (100, 3000),
            "Automotive": (500, 50000),
            "Stationery": (20, 500),
            "Kitchen & Dining": (200, 10000),
        }

        product_adjectives = [
            "Premium", "Ultra", "Pro", "Smart", "Eco", "Compact",
            "Deluxe", "Classic", "Advanced", "Lite", "Max", "Plus",
        ]

        products = []
        batch_size = 100
        batch = []

        target = 1000
        per_category = target // len(categories)

        for category in categories:
            low, high = price_ranges.get(category.name, (100, 10000))
            for _ in range(per_category):
                adj = random.choice(product_adjectives)
                noun = fake.word().capitalize()
                title = f"{adj} {noun} {category.name.split()[0]}"
                description = fake.sentence(nb_words=12) if random.random() > 0.2 else None
                price = Decimal(str(round(random.uniform(low, high), 2)))

                batch.append(Product(
                    title=title,
                    description=description,
                    price=price,
                    category=category,
                ))

                if len(batch) >= batch_size:
                    Product.objects.bulk_create(batch)
                    products.extend(batch)
                    batch = []
                    self.stdout.write(f"  {len(products)} products created...", ending="\r")

        # Insert remaining
        if batch:
            Product.objects.bulk_create(batch)
            products.extend(batch)

        # Fetch all from DB (to have real IDs)
        products = list(Product.objects.all())
        self.stdout.write(f"  {len(products)} products ready.         ")
        return products

    def _seed_stores(self):
        indian_cities = [
            "Mumbai", "Delhi", "Bengaluru", "Hyderabad", "Chennai",
            "Kolkata", "Pune", "Ahmedabad", "Jaipur", "Surat",
            "Lucknow", "Kanpur", "Nagpur", "Indore", "Bhopal",
            "Visakhapatnam", "Patna", "Vadodara", "Coimbatore", "Agra",
            "Kochi", "Chandigarh", "Guwahati", "Mysuru", "Dehradun",
        ]

        stores = []
        store_types = ["Mart", "Store", "Hub", "Point", "Center", "Outlet", "Bazaar"]

        for i, city in enumerate(indian_cities[:25]):
            store_type = random.choice(store_types)
            name = f"{city} {store_type} {i+1}"
            store, _ = Store.objects.get_or_create(
                name=name,
                defaults={"location": f"{city}, India"},
            )
            stores.append(store)

        self.stdout.write(f"  {len(stores)} stores ready.")
        return stores

    def _seed_inventory(self, stores, products):
        total_created = 0
        batch_size = 500

        for store in stores:
            # Each store gets at least 300 products, randomly up to 600
            store_products = random.sample(products, min(random.randint(300, 600), len(products)))
            batch = []

            # Get already existing inventory product IDs for this store
            existing_ids = set(
                Inventory.objects.filter(store=store).values_list("product_id", flat=True)
            )

            for product in store_products:
                if product.id in existing_ids:
                    continue
                batch.append(Inventory(
                    store=store,
                    product=product,
                    quantity=random.randint(0, 200),
                ))

                if len(batch) >= batch_size:
                    Inventory.objects.bulk_create(batch, ignore_conflicts=True)
                    total_created += len(batch)
                    batch = []

            if batch:
                Inventory.objects.bulk_create(batch, ignore_conflicts=True)
                total_created += len(batch)

            self.stdout.write(f"  Inventory seeded for: {store.name}", ending="\r")

        self.stdout.write(f"  {total_created} inventory rows created.          ")