from fastapi import FastAPI
from fastapi.responses import JSONResponse

from services.ai_service.routes import assistant, voice
from services.shared.config import check_production_settings
from services.shared.errors import register_error_handlers
from services.shared.middleware import register_middleware, service_health

check_production_settings()

app = FastAPI(title="ai-service")
register_error_handlers(app)
register_middleware(app)
app.include_router(assistant.router)
app.include_router(voice.router)


@app.get("/health")
async def health() -> JSONResponse:
    """Health check of the AI service."""
    return await service_health("ai-service")
