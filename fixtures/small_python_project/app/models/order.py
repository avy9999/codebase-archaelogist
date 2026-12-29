from .base import BaseModel
from .user import User


class Order(BaseModel):
    def __init__(self, record_id: str, customer: User, items: list[float]) -> None:
        super().__init__(record_id)
        self.customer = customer
        self.items = items

    def total(self) -> float:
        return round(sum(self.items), 2)
