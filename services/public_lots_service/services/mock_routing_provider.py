"""Deterministic, synthetic routing for isolated local demonstrations."""

from math import ceil

from services.shared.config import settings
from services.shared.geo import haversine_m

Point = tuple[float, float]


class MockRoutingProvider:
    @staticmethod
    def driving_seconds(origin: Point, destination: Point) -> int:
        distance = haversine_m(*origin, *destination)
        # Synthetic road multiplier and congestion knob for reproducible scenarios.
        uncongested = max(60, ceil(distance / 8.0))
        return ceil(uncongested * settings.MOCK_ROUTING_CONGESTION_MULTIPLIER)

    @staticmethod
    def walking_seconds(origin: Point, destination: Point) -> int:
        distance = haversine_m(*origin, *destination)
        return max(60, ceil(distance / 1.25))
