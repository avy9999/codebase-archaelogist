from app.config import Settings
from app.services.order_service import OrderService


def get_order_handler(service: OrderService, order_id: str) -> dict | None:
    order = service.get_order(order_id)
    return order.to_dict() if order else None


def register_routes(settings: Settings) -> dict[str, str]:
    service = OrderService(settings)
    return {
        "service": type(service).__name__,
        "currency": settings.currency,
    }
