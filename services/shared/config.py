from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-change-me"
MIN_JWT_SECRET_BYTES = 32


class Settings(BaseSettings):
    """All the settings of the backend, read from environment variables and the .env file
    (database, JWT, Google sign-in, AWS and Bedrock, S3, routing, prediction and feature flags).
    Unknown variables are ignored.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/just4park"
    DATABASE_PASSWORD_FILE: str = ""
    DATABASE_SSL_CA: str = ""
    DATABASE_POOL_SIZE: int = Field(default=5, ge=1, le=20)
    DATABASE_MAX_OVERFLOW: int = Field(default=10, ge=0, le=20)
    ENV: str = "prod"  # fail closed: local development sets ENV=dev in .env
    JWT_SECRET: str = DEV_JWT_SECRET
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8001/auth/google/callback"
    ANTHROPIC_API_KEY: str = ""
    ASSISTANT_PROVIDER: str = "disabled"
    # Voice transcription kill switch and limits. Off by default; no paid provider is wired in.
    VOICE_TRANSCRIPTION_ENABLED: bool = False
    VOICE_PROVIDER: str = "disabled"
    # Bedrock-backed interpretation of transcripts. Off by default (paid).
    VOICE_INTERPRET_ENABLED: bool = False
    # Small, cheap model by design: it only maps a sentence to JSON. Independent of BEDROCK_MODEL.
    VOICE_INTERPRET_MODEL: str = "us.anthropic.claude-haiku-5-5"
    VOICE_MAX_AUDIO_BYTES: int = Field(default=2_000_000, gt=0, le=10_000_000)
    VOICE_TIMEOUT_SECONDS: float = Field(default=15, gt=0, le=60)
    # Destination resolution (Amazon Location). Off by default (paid).
    VOICE_RESOLVE_ENABLED: bool = False
    VOICE_SNAP_RADIUS_M: int = Field(default=500, gt=0)
    VOICE_SERVICE_CENTER_LAT: float = 32.0780
    VOICE_SERVICE_CENTER_LON: float = 34.7740
    VOICE_SERVICE_RADIUS_M: int = Field(default=25000, gt=0)
    VOICE_RESOLVE_CACHE_TTL_S: int = Field(default=86400, gt=0)
    VOICE_RESOLVE_CACHE_MAX: int = Field(default=1000, gt=0)
    ASSISTANT_TURN_TIMEOUT_SECONDS: float = Field(default=60, gt=0, le=120)
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    INTERNAL_API_KEY: str = ""
    USER_SERVICE_URL: str = "http://localhost:8001"
    PUBLIC_LOTS_SERVICE_URL: str = "http://localhost:8002"
    MARKETPLACE_SERVICE_URL: str = "http://localhost:8003"
    MARKETPLACE_REQUEST_BOOKING_ENABLED: bool = False
    # cv-edge-service (gate camera demo)
    CV_MODEL: str = "yolov8n.pt"  # ultralytics downloads it on first use if not on disk
    YOLO_CONFIDENCE: float = Field(default=0.45, ge=0.0, le=1.0, allow_inf_nan=False)
    CV_VIDEO_DIR: str = "data/cv_videos"
    CV_SAMPLE_VIDEO: str = "data/cv_sample/gate-demo.mp4"
    CV_MAX_UPLOAD_MB: int = 100
    CV_EDGE_SERVICE_URL: str = "http://localhost:8006"
    # Simulated neighbourhood lot at Dizengoff 95 (public-lots-service). Refused when ENV != 'dev'.
    DEMO_LOT_ENABLED: bool = False
    # Per-spot occupancy (whole-lot camera): model.p + one dir per lot (video.mp4, mask.png)
    CV_SPOTS_DIR: str = "data/parking_spots"
    CV_SPOTS_INTERVAL_S: float = Field(default=2.0, gt=0.1, le=60, allow_inf_nan=False)
    LANGFUSE_HOST: str = "https://cloud.langfuse.com"
    VOYAGE_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-5-5"
    AWS_REGION: str = "us-east-1"
    # Optional S3 archive and model storage. Both remain disabled by default.
    S3_DATA_BUCKET: str = ""
    S3_BACKUP_BUCKET: str = ""
    S3_ARCHIVE_ENABLED: bool = False
    GIS_S3_LATEST_ENABLED: bool = False
    GIS_S3_LATEST_MANIFEST_KEY: str = "manifests/gis/latest.json"
    GIS_S3_LATEST_CACHE_SECONDS: int = Field(default=30, ge=0, le=300)
    HISTORICAL_S3_AGGREGATE_ENABLED: bool = False
    HISTORICAL_S3_AGGREGATE_MANIFEST_KEY: str = (
        "manifests/prediction/historical-availability-aggregate.json"
    )
    HISTORICAL_S3_AGGREGATE_CACHE_SECONDS: int = Field(default=300, ge=0, le=3600)
    # Development-only synthetic Friday-Sunday estimates (local file). Refused when ENV != 'dev'.
    SYNTHETIC_WEEKEND_AGGREGATE_PATH: str = ""
    GIS_LOCAL_INGEST_ENABLED: bool = True
    S3_MODEL_STORAGE_ENABLED: bool = False
    S3_MODEL_KEY: str = ""
    S3_MODEL_VERSION_ID: str = ""
    S3_MODEL_CACHE_DIR: str = "/var/cache/just4park/models"
    AWS_S3_CREDENTIAL_PROFILE: str = "default"
    AWS_S3_CONFIG_FILE: str = "/run/j4p-aws/routing-config"
    AWS_S3_CREDENTIALS_FILE: str = "/dev/null"
    AWS_S3_EXPECTED_ROLE_NAME: str = ""
    # Path to a file containing an Amazon Location API key.  When set the routing
    # provider uses key-based auth (unsigned requests) instead of IAM/STS credentials.
    # The key is never logged, committed or exposed to the frontend.
    AWS_LOCATION_API_KEY_FILE: str = ""
    # Provider calls are fail-closed until explicitly enabled by server policy.
    SEARCH_V2_ROUTING_ENABLED: bool = False
    SEARCH_V2_CANONICAL_ALIASES_ENABLED: bool = False
    SEARCH_V2_REPLAY_TTL_SECONDS: float = Field(default=8.0, gt=0, le=30)
    SEARCH_V2_REPLAY_MAX_ENTRIES: int = Field(default=512, ge=1, le=10000)
    SEARCH_V2_ROUTE_CONCURRENCY: int = Field(default=4, ge=1, le=16)
    SEARCH_V2_ROUTE_TIMEOUT_SECONDS: float = Field(default=8.0, gt=0, le=30)
    # Per process, not shared between replicas. One search uses up to 20 calls.
    SEARCH_V2_ROUTE_CALLS_PER_USER_PER_MINUTE: int = Field(default=100, ge=1)
    SEARCH_V2_ROUTE_CALLS_PER_DAY: int = Field(default=2000, ge=0)
    BEDROCK_MODEL: str = "us.anthropic.claude-sonnet-5-5"
    APPEALS_EXTRACTION_MODEL: str = ""
    APPEALS_DRAFTING_MODEL: str = ""
    APPEALS_REVISION_MODEL: str = ""
    APPEALS_EXTRACTION_PROVIDER: str = "disabled"
    # Drafting has an independent explicit opt-in. Extraction provider settings do not enable it.
    APPEALS_DRAFTING_PROVIDER: str = "deterministic"
    APPEALS_BEDROCK_DRAFTING_ENABLED: bool = False
    # Disabled by default. The absolute ledger path must be on persistent shared storage.
    APPEALS_BEDROCK_BUDGET_LEDGER_PATH: str = ""
    APPEALS_BEDROCK_MAX_REQUESTS: int = Field(default=0, ge=0, le=1000)
    APPEALS_BEDROCK_MAX_REQUESTS_PER_DAY: int = Field(default=0, ge=0, le=1000)
    APPEALS_BEDROCK_MAX_ESTIMATED_COST_USD: float = Field(default=0.0, ge=0.0, le=100.0)
    APPEALS_BEDROCK_MAX_INPUT_TOKENS: int = Field(default=20000, ge=1, le=100000)
    APPEALS_BEDROCK_MAX_OUTPUT_TOKENS: int = Field(default=2500, ge=1, le=10000)
    APPEALS_BEDROCK_INPUT_PRICE_PER_MILLION: float = Field(default=2.2, ge=0.0, le=1000.0)
    APPEALS_BEDROCK_OUTPUT_PRICE_PER_MILLION: float = Field(default=11.0, ge=0.0, le=1000.0)
    # Fernet key (urlsafe base64, 32 bytes) for ticket files at rest. Required when ENV != 'dev'.
    # Generate with:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    APPEALS_FILE_KEY: str = ""
    APPEALS_SERVICE_URL: str = "http://localhost:8005"
    # Public URL of the demo appeal form (served by appeals-service), opened by the local autofill
    # script. Production: https://<domain>/api/appeals/v1/appeals/demo-form
    APPEALS_DEMO_FORM_URL: str = "http://localhost:5173/api/appeals/v1/appeals/demo-form"
    PUBLIC_LOT_FORECASTS_ENABLED: bool = False
    PREDICTION_MODE: str = "disabled"
    PREDICTION_RELEASE_GATE_PASSED: bool = False
    PREDICTION_SHADOW_LEDGER_ENABLED: bool = False
    PREDICTION_MODEL_VERSION: str = ""
    # Experimental V1 is opt-in and guarded by ENV=dev in serving.py.
    PREDICTION_V1_PREVIEW_ENABLED: bool = False
    PREDICTION_V1_ARTIFACT_PATH: str = ""
    PREDICTION_V1_ARTIFACT_ROOT: str = ""
    PREDICTION_V1_ARTIFACT_SHA256: str = ""
    GIS_LAYER_970_URL: str = (
        "https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer/970/query"
    )


settings = Settings()


_DEV_HINT = " (ENV defaults to 'prod'; for local development set ENV=dev in .env)"


def check_jwt_secret(s: Settings) -> None:
    """Raise an error when outside the dev environment the JWT secret is the development default or
    is too short.
    """
    if s.ENV != "dev" and (
        s.JWT_SECRET == DEV_JWT_SECRET or len(s.JWT_SECRET.strip().encode()) < MIN_JWT_SECRET_BYTES
    ):
        raise RuntimeError(
            f"JWT_SECRET must contain at least {MIN_JWT_SECRET_BYTES} bytes when ENV != 'dev'"
            + _DEV_HINT
        )


def check_production_settings(s: Settings | None = None) -> None:
    """Refuse to start with unsafe settings when ENV != 'dev'."""
    s = s or settings
    if s.ENV == "dev":
        return
    check_jwt_secret(s)
    if s.INTERNAL_API_KEY.strip().lower() in {"", "change_me", "change-me"}:
        raise RuntimeError(
            "INTERNAL_API_KEY must be set to a non-default value when ENV != 'dev'" + _DEV_HINT
        )
    if s.SYNTHETIC_WEEKEND_AGGREGATE_PATH.strip():
        raise RuntimeError(
            "SYNTHETIC_WEEKEND_AGGREGATE_PATH must be empty when ENV != 'dev': it shows "
            "invented availability estimates in real searches" + _DEV_HINT
        )
    if s.DEMO_LOT_ENABLED:
        raise RuntimeError(
            "DEMO_LOT_ENABLED must be false when ENV != 'dev': it puts a simulated lot in real "
            "searches" + _DEV_HINT
        )
