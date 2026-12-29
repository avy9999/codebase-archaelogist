from app.models.order import Order
from app.services import auth
from app.services.legacy_tax import compute_tax


def has_good_standing(user_id: str) -> bool:
    return bool(user_id)


def calculate_invoice_total(order: Order, tax_rate: float) -> float:
    auth.verify_session(order.customer)
    subtotal = order.total()
    tax = compute_tax(subtotal, tax_rate)
    return round(subtotal + tax, 2)
