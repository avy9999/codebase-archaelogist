import os
from dataclasses import dataclass


@dataclass
class Settings:
    env: str = "development"
    currency: str = "USD"
    tax_rate: float = 0.08

    def is_production(self) -> bool:
        return self.env == "production"


def load_settings() -> Settings:
    env = os.getenv("SHOP_ENV", "development")
    currency = os.getenv("SHOP_CURRENCY", "USD")
    return Settings(env=env, currency=currency)
