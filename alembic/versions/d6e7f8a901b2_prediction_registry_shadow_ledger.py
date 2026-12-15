"""Persist experimental model metadata and immutable shadow forecasts."""

from alembic import op

revision = "d6e7f8a901b2"
down_revision = "c5d6e7f8a901"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE prediction.model_registry (
    model_id text NOT NULL,
    model_version text NOT NULL,
    model_family text NOT NULL,
    artifact_path text NOT NULL,
    artifact_sha256 char(64) NOT NULL,
    dataset_sha256 char(64) NOT NULL,
    feature_schema_version text NOT NULL,
    feature_schema_sha256 char(64) NOT NULL,
    configuration_sha256 char(64) NOT NULL,
    training_cutoff timestamptz,
    trained_at timestamptz NOT NULL,
    supported_horizons integer[] NOT NULL,
    supported_lots text[] NOT NULL DEFAULT '{}',
    validation_metrics jsonb NOT NULL DEFAULT '{}',
    calibration_metadata jsonb NOT NULL DEFAULT '{}',
    source_provenance_class text NOT NULL,
    lifecycle_state text NOT NULL CHECK (lifecycle_state IN
       ('experimental','validated_candidate','approved','retired','invalid')),
    limitations jsonb NOT NULL DEFAULT '[]',
    registered_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (model_id, model_version),
    CHECK (artifact_sha256 ~ '^[0-9a-f]{64}$'),
    CHECK (dataset_sha256 ~ '^[0-9a-f]{64}$'),
    CHECK (feature_schema_sha256 ~ '^[0-9a-f]{64}$'),
    CHECK (configuration_sha256 ~ '^[0-9a-f]{64}$')
)
    """)
    op.execute("""
CREATE TABLE prediction.shadow_forecasts (
    prediction_id uuid PRIMARY KEY,
    lot_id text NOT NULL,
    model_id text NOT NULL,
    model_version text NOT NULL,
    issued_at timestamptz NOT NULL,
    target_arrival_at timestamptz NOT NULL,
    horizon_minutes integer NOT NULL,
    experimental_probability double precision,
    production_probability double precision,
    serving_mode text NOT NULL CHECK (serving_mode IN ('experimental','validated','production')),
    feature_schema_version text NOT NULL,
    dataset_version text,
    feature_snapshot_reference text,
    current_occupancy text,
    event_active boolean,
    active_event_count integer,
    closure_active boolean,
    feature_coverage jsonb NOT NULL DEFAULT '{}',
    source_provenance text NOT NULL,
    forecast_status text NOT NULL CHECK (forecast_status IN
       ('issued','unsupported','unresolved','evaluated','invalid')),
    limitations jsonb NOT NULL DEFAULT '[]',
    evaluation_version integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (lot_id, model_id, model_version, issued_at, target_arrival_at),
    FOREIGN KEY (model_id, model_version)
      REFERENCES prediction.model_registry(model_id, model_version),
    CHECK (experimental_probability IS NULL OR experimental_probability BETWEEN 0 AND 1),
    CHECK (production_probability IS NULL OR production_probability BETWEEN 0 AND 1),
    CHECK (active_event_count IS NULL OR active_event_count >= 0),
    CHECK (target_arrival_at > issued_at),
    CHECK (horizon_minutes > 0)
)
    """)
    op.execute("CREATE INDEX shadow_forecasts_maturity ON prediction.shadow_forecasts(target_arrival_at, lot_id)")
    op.execute("""
CREATE TABLE prediction.shadow_evaluations (
    evaluation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    prediction_id uuid NOT NULL REFERENCES prediction.shadow_forecasts(prediction_id),
    evaluation_version integer NOT NULL,
    actual_status text NOT NULL,
    actual_binary_outcome boolean,
    actual_observed_at timestamptz NOT NULL,
    actual_fetched_at timestamptz NOT NULL,
    matching_quality text NOT NULL,
    matching_offset_seconds integer NOT NULL,
    evaluated_at timestamptz NOT NULL DEFAULT now(),
    brier_score double precision,
    log_loss double precision,
    source_provenance text NOT NULL,
    UNIQUE (prediction_id, evaluation_version)
)
    """)


def downgrade() -> None:
    op.execute("DROP TABLE prediction.shadow_evaluations")
    op.execute("DROP INDEX prediction.shadow_forecasts_maturity")
    op.execute("DROP TABLE prediction.shadow_forecasts")
    op.execute("DROP TABLE prediction.model_registry")
