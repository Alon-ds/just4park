from fastapi import FastAPI
from fastapi.responses import JSONResponse

from services.appeals_service.routes import appeals
from services.appeals_service.services.storage import check_production_key
from services.shared.config import check_production_settings
from services.shared.errors import register_error_handlers
from services.shared.middleware import register_middleware, service_health

check_production_settings()
check_production_key()

app = FastAPI(title="appeals-service")
register_error_handlers(app)
register_middleware(app)
app.include_router(appeals.router)


@app.get("/health")
async def health() -> JSONResponse:
    """Health check of the appeals service."""
    return await service_health("appeals-service")


@app.get("/readiness")
async def readiness() -> JSONResponse:
    """Report extraction readiness without contacting Bedrock or reserving budget."""
    from services.shared.config import settings

    provider = (settings.APPEALS_EXTRACTION_PROVIDER or "disabled").strip().lower()
    credentials_available = False
    if provider == "bedrock":
        try:
            import boto3

            credentials_available = boto3.Session().get_credentials() is not None
        except Exception:  # noqa: BLE001 - readiness must remain diagnostic only
            credentials_available = False
    configured = provider == "bedrock"
    model = settings.APPEALS_EXTRACTION_MODEL or settings.BEDROCK_MODEL
    model_selected = model == "us.anthropic.claude-sonnet-5"
    budget_enabled = (
        settings.APPEALS_BEDROCK_MAX_REQUESTS > 0
        and settings.APPEALS_BEDROCK_MAX_ESTIMATED_COST_USD > 0
        and bool(settings.APPEALS_BEDROCK_BUDGET_LEDGER_PATH)
    )
    budget_blocker = None if budget_enabled else "owner_authorized_budget_required"
    return JSONResponse(
        {
            "status": "ready"
            if configured and credentials_available and budget_enabled and model_selected
            else "not_ready",
            "extraction": {
                "provider": provider,
                "model": model,
                "model_selected": model_selected,
                "configured": configured,
                "credentials_available": credentials_available,
                "budget_enabled": budget_enabled,
                "budget_blocker": budget_blocker,
            },
            "drafting": {
                "provider": settings.APPEALS_DRAFTING_PROVIDER,
                "enabled": settings.APPEALS_BEDROCK_DRAFTING_ENABLED,
            },
        }
    )
