from fastapi import FastAPI
from fastapi.responses import JSONResponse

from services.public_lots_service.routes import gate, lots, navigation, pricing
from services.shared.config import check_production_settings
from services.shared.errors import register_error_handlers
from services.shared.middleware import register_middleware, service_health

check_production_settings()

app = FastAPI(title="public-lots-service")
register_error_handlers(app)
register_middleware(app)
app.include_router(lots.router)
app.include_router(gate.router)
app.include_router(navigation.router)
app.include_router(pricing.router)


@app.get("/health")
async def health() -> JSONResponse:
    return await service_health("public-lots-service")
