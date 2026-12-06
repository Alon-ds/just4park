from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/just4park"
    ENV: str = "prod"  # fail closed: local development sets ENV=dev in .env
    JWT_SECRET: str = DEV_JWT_SECRET
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8001/auth/google/callback"
    ANTHROPIC_API_KEY: str = ""
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    INTERNAL_API_KEY: str = ""
    USER_SERVICE_URL: str = "http://localhost:8001"
    PUBLIC_LOTS_SERVICE_URL: str = "http://localhost:8002"
    MARKETPLACE_SERVICE_URL: str = "http://localhost:8003"
    # cv-edge-service (gate camera demo)
    CV_MODEL: str = "yolov8n.pt"  # ultralytics downloads it on first use if not on disk
    YOLO_CONFIDENCE: float = Field(default=0.45, ge=0.0, le=1.0, allow_inf_nan=False)
    CV_VIDEO_DIR: str = "data/cv_videos"
    CV_SAMPLE_VIDEO: str = "data/cv_sample/gate-demo.mp4"
    CV_MAX_UPLOAD_MB: int = 100
    LANGFUSE_HOST: str = "https://cloud.langfuse.com"
    VOYAGE_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-5-5"
    AWS_REGION: str = "us-east-1"
    BEDROCK_MODEL: str = "us.anthropic.claude-sonnet-5-5"
    # Fernet key (urlsafe base64, 32 bytes) for ticket files at rest. Required when ENV != 'dev'.
    # Generate with:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    APPEALS_EXTRACTION_PROVIDER: str = ""
    APPEALS_FILE_KEY: str = ""
    MUNICIPALITY_AUTOMATION_ENABLED: bool = False
    FINAL_SUBMISSION_ENABLED: bool = False
    APPEALS_SERVICE_URL: str = "http://localhost:8005"
    # Public URL of the demo appeal form (served by appeals-service), opened by the local autofill
    # script. Production: https://<domain>/api/appeals/v1/appeals/demo-form
    APPEALS_DEMO_FORM_URL: str = "http://localhost:5173/api/appeals/v1/appeals/demo-form"
    GIS_LAYER_970_URL: str = (
        "https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer/970/query"
    )


settings = Settings()


_DEV_HINT = " (ENV defaults to 'prod'; for local development set ENV=dev in .env)"


def check_production_settings(s: Settings | None = None) -> None:
    """Refuse to start with unsafe settings when ENV != 'dev'."""
    s = s or settings
    if s.ENV == "dev":
        return
    if s.MUNICIPALITY_AUTOMATION_ENABLED:
        raise RuntimeError(
            "MUNICIPALITY_AUTOMATION_ENABLED must remain false until an authorized release"
        )
    if s.FINAL_SUBMISSION_ENABLED:
        raise RuntimeError("FINAL_SUBMISSION_ENABLED must remain false")
    if s.JWT_SECRET in ("", DEV_JWT_SECRET):
        raise RuntimeError(
            "JWT_SECRET must be set to a non-default value when ENV != 'dev'" + _DEV_HINT
        )
    if not s.INTERNAL_API_KEY:
        raise RuntimeError("INTERNAL_API_KEY must be set when ENV != 'dev'" + _DEV_HINT)
