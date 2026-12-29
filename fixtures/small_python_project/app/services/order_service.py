from pydantic import BaseModel as PydanticBase

from app.config import Settings
from app.models.order import Order
from app.models.user import User
from app.services.auth import verify_session
from app.services.billing import calculate_invoice_total


class OrderReceipt(PydanticBase):
    order_id: str
    total: float


def validate_order(order: Order) -> None:
    if not order.items:
        raise ValueError("Order must contain at least one item")


class OrderService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._orders: dict[str, Order] = {}

    def place_order(self, order: Order) -> OrderReceipt:
        validate_order(order)
        verify_session(order.customer)
        amount = calculate_invoice_total(order, self.settings.tax_rate)
        self._orders[order.id] = order
        return OrderReceipt(order_id=order.id, total=amount)

    def get_order(self, order_id: str) -> Order | None:
        return self._orders.get(order_id)

    def list_orders(self, customer: User | None = None) -> list[Order]:
        orders = list(self._orders.values())
        if customer is None:
            return orders
        return [o for o in orders if o.customer.id == customer.id]
