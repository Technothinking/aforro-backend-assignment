from celery import shared_task
from celery.utils.log import get_task_logger

logger = get_task_logger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=10)
def send_order_confirmation(self, order_id):
    """
    Async task triggered after a CONFIRMED order is created.
    Logs confirmation details. In production: send email/push notification.
    """
    try:
        from orders.models import Order

        order = Order.objects.select_related("store").prefetch_related("items__product").get(id=order_id)

        items_summary = ", ".join(
            f"{item.product.title} x{item.quantity_requested}"
            for item in order.items.all()
        )

        logger.info(
            f"[ORDER CONFIRMED] "
            f"Order #{order.id} | "
            f"Store: {order.store.name} | "
            f"Items: {items_summary} | "
            f"Status: {order.status}"
        )

        # Simulate sending a notification
        # In production replace this with:
        # send_mail(...) or requests.post(notification_service_url, ...)

        return {
            "order_id": order.id,
            "store": order.store.name,
            "status": order.status,
            "items": items_summary,
        }

    except Exception as exc:
        logger.error(f"[CELERY ERROR] Failed to process order #{order_id}: {exc}")
        raise self.retry(exc=exc)