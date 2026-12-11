"""Fail-closed, per-process Bedrock budget for controlled synthetic evaluations."""

from __future__ import annotations

from threading import Lock


class BedrockBudgetExceeded(RuntimeError):
    pass


class BedrockBudget:
    """Reserve worst-case request cost before inference; reset is process lifetime only."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._requests = 0
        self._reserved_cost_usd = 0.0

    @property
    def snapshot(self) -> tuple[int, float]:
        with self._lock:
            return self._requests, self._reserved_cost_usd

    def assert_enabled(self, *, settings) -> None:
        with self._lock:
            if settings.APPEALS_BEDROCK_MAX_REQUESTS <= 0:
                raise BedrockBudgetExceeded("request_budget_disabled")
            if self._requests >= settings.APPEALS_BEDROCK_MAX_REQUESTS:
                raise BedrockBudgetExceeded("request_limit_reached")

    def reserve(self, *, input_tokens: int, settings, max_output_tokens: int) -> float:
        if settings.APPEALS_BEDROCK_MAX_REQUESTS <= 0:
            raise BedrockBudgetExceeded("request_budget_disabled")
        if input_tokens > settings.APPEALS_BEDROCK_MAX_INPUT_TOKENS:
            raise BedrockBudgetExceeded("input_token_limit_exceeded")
        if max_output_tokens > settings.APPEALS_BEDROCK_MAX_OUTPUT_TOKENS:
            raise BedrockBudgetExceeded("output_token_limit_exceeded")

        worst_case = (
            input_tokens * settings.APPEALS_BEDROCK_INPUT_PRICE_PER_MILLION
            + max_output_tokens * settings.APPEALS_BEDROCK_OUTPUT_PRICE_PER_MILLION
        ) / 1_000_000
        with self._lock:
            if self._requests >= settings.APPEALS_BEDROCK_MAX_REQUESTS:
                raise BedrockBudgetExceeded("request_limit_reached")
            if (
                self._reserved_cost_usd + worst_case
                > settings.APPEALS_BEDROCK_MAX_ESTIMATED_COST_USD
            ):
                raise BedrockBudgetExceeded("estimated_cost_limit_reached")
            self._requests += 1
            self._reserved_cost_usd += worst_case
        return worst_case


bedrock_budget = BedrockBudget()
