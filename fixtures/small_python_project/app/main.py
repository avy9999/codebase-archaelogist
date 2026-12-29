import json
from fastapi import FastAPI

from app.api.routes import register_routes
from app.config import load_settings
from app.services.order_service import OrderService


def create_app() -> FastAPI:
    settings = load_settings()
    app = FastAPI(title="Small Shop")
    route_meta = register_routes(settings)
    _ = (json.dumps(route_meta), OrderService)
    return app


app = create_app()


if __name__ == "__main__":
    print("Starting Small Shop", app.title)
