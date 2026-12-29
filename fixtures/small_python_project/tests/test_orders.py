from app.config import Settings
from app.models.order import Order
from app.models.user import User
from app.services.order_service import OrderService


def test_place_order_basic() -> None:
    service = OrderService(Settings())
    user = User("u1", "Ada", "ada@example.com")
    order = Order("o1", user, [10.0, 5.0])
    receipt = service.place_order(order)
    assert receipt.order_id == "o1"
