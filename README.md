# Aforro — Backend Developer Assignment (Round 2)

A Django REST API module for grocery/e-commerce inventory and order management, built with Django, DRF, PostgreSQL, Redis, and Celery — fully containerized with Docker.

## Tech Stack

- **Backend:** Django 4.2 + Django REST Framework
- **Database:** PostgreSQL 15
- **Cache / Broker:** Redis 7
- **Async Tasks:** Celery + Celery Beat
- **Containerization:** Docker & Docker Compose

---

## Project Structure

```
aforro/
├── aforro/              # Django project (settings, urls, celery config)
├── products/            # Category, Product models + seed_data command
├── stores/              # Store, Inventory models + inventory listing API
├── orders/              # Order, OrderItem models + order creation/listing
├── search/              # Product search + autocomplete APIs
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

---

## Setup Instructions

### Prerequisites
- Docker & Docker Compose installed
- Git

### 1. Clone and configure environment

```bash
git clone <repo-url>
cd aforro
```

Create a `.env` file in the project root:

```env
DEBUG=True
SECRET_KEY=your-secret-key-change-this-in-prod
DB_NAME=aforro_db
DB_USER=aforro_user
DB_PASSWORD=aforro_pass
DB_HOST=db
DB_PORT=5432
REDIS_URL=redis://redis:6379/0
```

### 2. Build and start all services

```bash
docker compose up --build
```

This starts 5 containers:
| Service       | Purpose                          |
|---------------|-----------------------------------|
| `web`         | Django API server (port 8000)     |
| `db`          | PostgreSQL database               |
| `redis`       | Cache + Celery message broker     |
| `celery`      | Async task worker                 |
| `celery-beat` | Scheduled task runner              |

### 3. Run migrations

```bash
docker compose exec web python manage.py migrate
```

### 4. Seed dummy data

```bash
docker compose exec web python manage.py seed_data
```

Generates 15 categories, ~1000 products, 25 stores, and inventory (300+ products per store).

To reset and reseed:
```bash
docker compose exec web python manage.py seed_data --clear
```

### 5. Run tests

```bash
docker compose exec web python manage.py test
```

---

## API Documentation (Swagger/OpenAPI)

Interactive API docs are available once the server is running:

- **Swagger UI:** http://localhost:8000/api/docs/
- **ReDoc:** http://localhost:8000/api/redoc/
- **Raw OpenAPI schema:** http://localhost:8000/api/schema/

All endpoints can be tested directly from Swagger UI — expand an endpoint, click "Try it out", fill in parameters/body, and click "Execute".

## API Reference & Sample Requests

### 1. Create Order
```bash
curl -X POST http://localhost:8000/orders/ \
  -H "Content-Type: application/json" \
  -d '{"store_id": 1, "items": [{"product_id": 5, "quantity_requested": 2}]}'
```
Atomic operation: validates stock for all items, deducts and confirms only if everything is available, otherwise rejects without touching stock. Wrapped in `transaction.atomic()` with `select_for_update()` to prevent race conditions under concurrent requests.

### 2. List Store Orders
```bash
curl http://localhost:8000/stores/1/orders/
```
Returns orders newest-first with item counts annotated via `Count()` to avoid N+1 queries.

### 3. List Store Inventory
```bash
curl http://localhost:8000/stores/1/inventory/
```
Sorted alphabetically by product title, uses `select_related` for product + category.

### 4. Product Search
```bash
curl "http://localhost:8000/api/search/products/?q=laptop&category=electronics&min_price=500&max_price=50000&store_id=1&in_stock=true&sort=price"
```
Supports keyword search (title/description/category), filters, pagination, and per-store inventory quantity when `store_id` is passed.

### 5. Autocomplete
```bash
curl "http://localhost:8000/api/search/suggest/?q=lap"
```
Minimum 3 characters. Prefix matches (`istartswith`) ranked before general matches (`icontains`). Capped at 10 results, cached in Redis for 5 minutes.

---

## Caching & Async Logic

### Redis Caching
- **Autocomplete** results are cached per query string (`autocomplete:<query>`) for 5 minutes, cutting repeated DB hits for popular prefixes.
- **Rate limiting** is applied to the autocomplete endpoint — 20 requests/minute per IP, implemented via a sliding-window counter stored in Redis (`throttle:autocomplete:<ip>`).

### Celery Tasks
1. **`send_order_confirmation`** — triggered asynchronously after every CONFIRMED order. Logs order details (in production: would send email/push notification). Includes retry logic (max 3 retries) for transient failures.
2. **`generate_inventory_summary`** — scheduled daily at 8 AM UTC via Celery Beat. Scans all stores for low-stock items (quantity < 10) and logs a summary report.

To trigger tasks manually:
```bash
docker compose exec web python manage.py shell
>>> from orders.tasks import send_order_confirmation
>>> send_order_confirmation.delay(order_id=1)
```

Worker logs:
```bash
docker compose logs celery --tail=30
```

---

## Scalability Considerations

- **Database indexing:** `Inventory` has a `unique_together` constraint on `(store, product)`, which also serves as a natural composite index for lookups. For production, additional indexes on `Product.title` and `Product.category` would speed up search queries further.
- **Concurrency safety:** Order creation uses `select_for_update()` to lock relevant inventory rows during the transaction, preventing overselling under concurrent order requests for the same product/store.
- **N+1 prevention:** All list endpoints use `select_related`/`prefetch_related` and query annotations instead of looping with per-object queries.
- **Caching strategy:** Autocomplete is the highest-traffic, lowest-mutation endpoint — ideal for caching. Product search is not cached by default since filters create too many cache-key permutations; this could be added with a more deliberate cache-key strategy (e.g., cache only the most common filter combinations).
- **Horizontal scaling:** Since state lives in Postgres/Redis and not in-process, the `web` and `celery` containers can be scaled independently (`docker compose up --scale celery=3`).
- **Search at scale:** Current implementation uses `icontains`/`istartswith`, fine for ~1000s of products. At larger scale, this would be replaced with Postgres full-text search (`SearchVector`) or a dedicated search engine (Elasticsearch/OpenSearch) for relevance ranking and performance.
- **Rate limiting:** Implemented via Redis sliding window rather than Django's default cache-based throttle for finer control and easier tuning of window/limit independently.

---

## Approach

I started by mapping the data model exactly as specified (Category, Product, Store, Inventory, Order, OrderItem), with the `Inventory` unique-together constraint on `(store, product)` enforced at the DB level rather than just in application logic.

For order creation, the core risk is overselling under concurrent requests, so I wrapped the entire flow in `transaction.atomic()` and used `select_for_update()` to lock the relevant inventory rows before checking stock. Stock validation happens for *all* items in the order first; if any item is short, the whole order is marked REJECTED with zero stock deducted — partial fulfillment was deliberately not implemented since the spec implies all-or-nothing.

For listing endpoints (orders, inventory), I prioritized avoiding N+1 queries from the start — using `select_related` for foreign keys and `annotate(Count(...))` for item counts rather than looping and querying per row.

Search and autocomplete were built as separate endpoints since they have different performance profiles: search needs filters/pagination/sorting and isn't called frequently enough to need caching, while autocomplete is high-frequency and benefits heavily from both caching (5 min TTL per query) and rate limiting (to prevent abuse from rapid keystroke-triggered requests).

For the Redis/Celery requirement, I implemented both caching and rate limiting (not just one), plus two Celery tasks instead of one — order confirmation (event-triggered) and a daily inventory summary (schedule-triggered via Celery Beat) — to demonstrate both async patterns the assignment mentions.

Docker Compose ties together five services (web, db, redis, celery worker, celery beat) so the whole stack runs with a single `docker compose up --build`.

## Assumptions

- **No authentication/authorization layer** was implemented, since the assignment scope focuses on data modeling, query optimization, caching, and async processing rather than auth.
- **Order creation is all-or-nothing** — if any single item in the order has insufficient stock, the entire order is rejected; partial fulfillment is not supported.
- **`in_stock=true` without a `store_id`** in the search API is interpreted as "in stock in *any* store," not a specific one.
- **Autocomplete matches only on product title** (not description or category), since the spec asks specifically for "product titles" as the return type.
- **Seed data prices** are randomly generated within realistic per-category ranges (e.g., Laptops ₹20,000–₹1,50,000) rather than reflecting real product prices.
- **Inventory "low stock" threshold** for the daily summary task is assumed to be quantity < 10, since the assignment doesn't specify a number.
- Project apps (`products`, `stores`, `orders`, `search`) are kept flat in the root rather than nested under `apps/`, per implementation preference — functionally equivalent.
- All monetary values use `DecimalField` to avoid floating-point rounding issues.
