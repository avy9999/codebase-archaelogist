from .base import BaseModel


class User(BaseModel):
    def __init__(self, record_id: str, name: str, email: str) -> None:
        super().__init__(record_id)
        self.name = name
        self.email = email

    def display_name(self) -> str:
        return f"{self.name} <{self.email}>"
