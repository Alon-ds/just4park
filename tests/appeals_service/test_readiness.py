from services.appeals_service.main import readiness


def test_readiness_is_diagnostic_only() -> None:
    response = __import__("asyncio").run(readiness())
    assert response.status_code == 200
    assert "extraction" in response.body.decode()
    assert "credentials_available" in response.body.decode()
