from services.public_lots_service.services.mock_routing_provider import MockRoutingProvider
from services.shared.config import settings


def test_mock_driving_duration_responds_to_congestion_multiplier(monkeypatch) -> None:
    origin = (31.9730, 34.7925)
    destination = (32.0719, 34.7773)

    monkeypatch.setattr(settings, "MOCK_ROUTING_CONGESTION_MULTIPLIER", 1.0)
    baseline = MockRoutingProvider.driving_seconds(origin, destination)
    monkeypatch.setattr(settings, "MOCK_ROUTING_CONGESTION_MULTIPLIER", 2.0)

    congested = MockRoutingProvider.driving_seconds(origin, destination)

    assert congested == baseline * 2
    assert congested > baseline
