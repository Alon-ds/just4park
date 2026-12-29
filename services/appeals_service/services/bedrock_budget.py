"""Restart-safe budget reservations for controlled Bedrock evaluations.

The SQLite ledger must live outside Git on storage shared by every evaluator.
Reservations remain charged after provider errors because an ambiguous retry may be billed.
"""

from __future__ import annotations

import math
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class BedrockBudgetExceeded(RuntimeError):
    """A paid model call was refused because a budget limit or a safety check failed."""

    pass


# USD per million tokens, US geographic inference, standard tier.
# Keep the model and price coupled so an unreviewed alternative fails closed.
VERIFIED_GEO_PRICES = {
    "us.anthropic.claude-sonnet-5-5": (2.2, 11.0),
    "us.anthropic.claude-sonnet-5": (2.2, 11.0),
}


@dataclass(frozen=True)
class Reservation:
    """A reservation of cost in the ledger: its id and the maximum cost in dollars."""

    id: str
    cost_usd: float


class BedrockBudget:
    """A durable budget for paid model calls, kept in a SQLite file outside the repository. It
    limits the number of requests, the daily requests, the tokens and the estimated cost, and
    reserves the maximum cost before each call.
    """

    def __init__(self, path: str | Path | None = None) -> None:
        """Create the budget with an optional ledger path (the setting is used otherwise)."""
        self._path = Path(path) if path else None

    def _connect(self, settings: Any) -> sqlite3.Connection:
        """Open the ledger. The path must be absolute, outside the repository and in an existing
        folder, and the table is created if needed.
        """
        configured = self._path or Path(getattr(settings, "APPEALS_BEDROCK_BUDGET_LEDGER_PATH", ""))
        if str(configured) == "." or not configured.is_absolute():
            raise BedrockBudgetExceeded("durable_budget_ledger_required")
        if configured.resolve().is_relative_to(Path(__file__).resolve().parents[3]):
            raise BedrockBudgetExceeded("budget_ledger_must_be_outside_repository")
        if not configured.parent.is_dir():
            raise BedrockBudgetExceeded("budget_ledger_parent_missing")
        try:
            connection = sqlite3.connect(str(configured), timeout=10, isolation_level=None)
            connection.execute("PRAGMA busy_timeout = 10000")
            connection.execute(
                """CREATE TABLE IF NOT EXISTS reservations (
                    id TEXT PRIMARY KEY,
                    reserved_microusd INTEGER NOT NULL,
                    input_tokens INTEGER NOT NULL,
                    max_output_tokens INTEGER NOT NULL,
                    actual_input_tokens INTEGER,
                    actual_output_tokens INTEGER,
                    actual_microusd INTEGER,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            return connection
        except sqlite3.Error as exc:
            raise BedrockBudgetExceeded("budget_ledger_unavailable") from exc

    @staticmethod
    def _limits(settings: Any, model_id: str | None = None) -> None:
        """Check that the budget is switched on (positive limits) and that the configured token
        prices equal the verified prices of the model.
        """
        if settings.APPEALS_BEDROCK_MAX_REQUESTS <= 0:
            raise BedrockBudgetExceeded("request_budget_disabled")
        if settings.APPEALS_BEDROCK_MAX_ESTIMATED_COST_USD <= 0:
            raise BedrockBudgetExceeded("cost_budget_disabled")
        expected = VERIFIED_GEO_PRICES.get(model_id or settings.BEDROCK_MODEL)
        if (
            expected is None
            or (
                settings.APPEALS_BEDROCK_INPUT_PRICE_PER_MILLION,
                settings.APPEALS_BEDROCK_OUTPUT_PRICE_PER_MILLION,
            )
            != expected
        ):
            raise BedrockBudgetExceeded("unverified_model_or_pricing")

    def snapshot_for(self, settings: Any) -> tuple[int, float]:
        """The number of reservations and the total reserved cost in dollars."""
        connection = self._connect(settings)
        try:
            count, micro = connection.execute(
                "SELECT COUNT(*), COALESCE(SUM(reserved_microusd), 0) FROM reservations"
            ).fetchone()
            return int(count), int(micro) / 1_000_000
        finally:
            connection.close()

    def assert_enabled(self, *, settings: Any, model_id: str | None = None) -> None:
        """Raise an error unless the budget is on and neither the total nor the daily request limit
        has been reached.
        """
        self._limits(settings, model_id)
        connection = self._connect(settings)
        try:
            requests = connection.execute("SELECT COUNT(*) FROM reservations").fetchone()[0]
            daily_requests = connection.execute(
                "SELECT COUNT(*) FROM reservations WHERE created_at >= date('now')"
            ).fetchone()[0]
        finally:
            connection.close()
        daily_limit = getattr(settings, "APPEALS_BEDROCK_MAX_REQUESTS_PER_DAY", 0)
        if requests >= settings.APPEALS_BEDROCK_MAX_REQUESTS:
            raise BedrockBudgetExceeded("request_limit_reached")
        if daily_limit and daily_requests >= daily_limit:
            raise BedrockBudgetExceeded("daily_request_limit_reached")

    def reserve(
        self,
        *,
        input_tokens: int,
        settings: Any,
        max_output_tokens: int,
        model_id: str | None = None,
    ) -> Reservation:
        """Reserve the worst-case cost of one call (input tokens and the maximum output tokens) in
        one locked transaction. Refuses when the token limits, the request limits or the cost
        limit would be exceeded.
        """
        self._limits(settings, model_id)
        if (
            not isinstance(input_tokens, int)
            or input_tokens < 1
            or input_tokens > settings.APPEALS_BEDROCK_MAX_INPUT_TOKENS
        ):
            raise BedrockBudgetExceeded("input_token_limit_exceeded")
        if max_output_tokens < 1 or max_output_tokens > settings.APPEALS_BEDROCK_MAX_OUTPUT_TOKENS:
            raise BedrockBudgetExceeded("output_token_limit_exceeded")
        micro = math.ceil(
            input_tokens * settings.APPEALS_BEDROCK_INPUT_PRICE_PER_MILLION
            + max_output_tokens * settings.APPEALS_BEDROCK_OUTPUT_PRICE_PER_MILLION
        )
        identifier = uuid.uuid4().hex
        connection = self._connect(settings)
        try:
            connection.execute("BEGIN IMMEDIATE")
            count, reserved = connection.execute(
                "SELECT COUNT(*), COALESCE(SUM(reserved_microusd), 0) FROM reservations"
            ).fetchone()
            daily_count = connection.execute(
                "SELECT COUNT(*) FROM reservations WHERE created_at >= date('now')"
            ).fetchone()[0]
            daily_limit = getattr(settings, "APPEALS_BEDROCK_MAX_REQUESTS_PER_DAY", 0)
            if count >= settings.APPEALS_BEDROCK_MAX_REQUESTS:
                raise BedrockBudgetExceeded("request_limit_reached")
            if daily_limit and daily_count >= daily_limit:
                raise BedrockBudgetExceeded("daily_request_limit_reached")
            if reserved + micro > math.floor(
                settings.APPEALS_BEDROCK_MAX_ESTIMATED_COST_USD * 1_000_000
            ):
                raise BedrockBudgetExceeded("estimated_cost_limit_reached")
            connection.execute(
                "INSERT INTO reservations (id, reserved_microusd, input_tokens, max_output_tokens) VALUES (?, ?, ?, ?)",
                (identifier, micro, input_tokens, max_output_tokens),
            )
            connection.commit()
        except sqlite3.Error as exc:
            connection.rollback()
            raise BedrockBudgetExceeded("budget_ledger_unavailable") from exc
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return Reservation(identifier, micro / 1_000_000)

    def reconcile(
        self,
        reservation: Reservation,
        *,
        settings: Any,
        input_tokens: object,
        output_tokens: object,
    ) -> None:
        """After the call, record the actual token usage and cost on the reservation. Refuses when
        the usage is missing or higher than the reservation.
        """
        if (
            not isinstance(input_tokens, int)
            or not isinstance(output_tokens, int)
            or input_tokens < 0
            or output_tokens < 0
        ):
            raise BedrockBudgetExceeded("actual_usage_unavailable")
        actual_micro = math.ceil(
            input_tokens * settings.APPEALS_BEDROCK_INPUT_PRICE_PER_MILLION
            + output_tokens * settings.APPEALS_BEDROCK_OUTPUT_PRICE_PER_MILLION
        )
        connection = self._connect(settings)
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT reserved_microusd, actual_microusd FROM reservations WHERE id = ?",
                (reservation.id,),
            ).fetchone()
            if row is None or row[1] is not None or actual_micro > row[0]:
                raise BedrockBudgetExceeded("actual_usage_exceeds_reservation")
            connection.execute(
                "UPDATE reservations SET actual_input_tokens = ?, actual_output_tokens = ?, actual_microusd = ? WHERE id = ?",
                (input_tokens, output_tokens, actual_micro, reservation.id),
            )
            connection.commit()
        except sqlite3.Error as exc:
            connection.rollback()
            raise BedrockBudgetExceeded("budget_ledger_unavailable") from exc
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()


bedrock_budget = BedrockBudget()
