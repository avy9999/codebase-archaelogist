from typing import Any


class BaseModel:
    id: str

    def __init__(self, record_id: str) -> None:
        self.id = record_id

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id}
