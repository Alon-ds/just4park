"""Add an isolated shadow forecast ledger."""

from alembic import op

revision = "c8d9e0f1a2b3"
down_revision = "b8d7e4f90123"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE prediction.shadow_forecasts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    lot_id text NOT NULL,
    model_horizon_minutes integer NOT NULL CHECK (model_horizon_minutes IN (15, 30, 60, 120)),
    model_version text NOT NULL,
    issued_at timestamptz NOT NULL,
    target_arrival_at timestamptz NOT NULL,
    probability_available double precision NOT NULL CHECK (probability_available BETWEEN 0 AND 1),
    source text NOT NULL,
    outcome_available boolean,
    outcome_observed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (target_arrival_at > issued_at),
    CHECK ((outcome_available IS NULL) = (outcome_observed_at IS NULL))
)
    """)
    op.execute(
        "CREATE INDEX shadow_forecasts_evaluation_lookup "
        "ON prediction.shadow_forecasts (model_horizon_minutes, target_arrival_at, lot_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX prediction.shadow_forecasts_evaluation_lookup")
    op.execute("DROP TABLE prediction.shadow_forecasts")
