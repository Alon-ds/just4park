from fastapi import FastAPI
from fastapi.responses import JSONResponse

from services.shared.config import check_production_settings
from services.shared.errors import register_error_handlers
from services.shared.middleware import register_middleware, service_health
from services.user_service.routes import auth, routines, saved_locations, saved_lots

check_production_settings()

app = FastAPI(title="user-service")
register_error_handlers(app)
register_middleware(app)
app.include_router(auth.router)
app.include_router(routines.router)
app.include_router(saved_locations.router)
app.include_router(saved_lots.router)


@app.get("/health")
async def health() -> JSONResponse:
    return await service_health("user-service")
