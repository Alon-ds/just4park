from fastapi import FastAPI
from fastapi.responses import JSONResponse

from services.marketplace_service.routes import bookings, listings
from services.shared.config import check_production_settings
from services.shared.errors import register_error_handlers
from services.shared.middleware import register_middleware, service_health

check_production_settings()

app = FastAPI(title="marketplace-service")
register_error_handlers(app)
register_middleware(app)
app.include_router(listings.router)
app.include_router(bookings.quotes_router)
app.include_router(bookings.router)


@app.get("/health")
async def health() -> JSONResponse:
    """Health check of the marketplace service."""
    return await service_health("marketplace-service")
