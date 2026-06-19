from celery import shared_task
from celery.utils.log import get_task_logger

logger = get_task_logger(__name__)


@shared_task
def generate_inventory_summary():
    """
    Daily task: logs a summary of low-stock inventory across all stores.
    In production: email this report to store managers.
    """
    from stores.models import Store, Inventory

    stores = Store.objects.prefetch_related("inventory__product").all()
    report = []

    for store in stores:
        low_stock = store.inventory.filter(quantity__lt=10).select_related("product")
        if low_stock.exists():
            items = [f"{inv.product.title} ({inv.quantity})" for inv in low_stock]
            report.append(f"Store: {store.name} — Low stock: {', '.join(items)}")

    if report:
        logger.info("[INVENTORY SUMMARY]\n" + "\n".join(report))
    else:
        logger.info("[INVENTORY SUMMARY] All stores have healthy stock levels.")

    return {"stores_checked": stores.count(), "low_stock_stores": len(report)}