"""Offline tests for the opt-in Bedrock runtime diagnostic."""

from unittest.mock import MagicMock, patch

import pytest

from scripts.appeals.check_appeals_bedrock import main


@pytest.mark.parametrize("scenario", ["missing", "denied", "empty", "success"])
def test_smoke_outcomes(scenario: str, capsys: pytest.CaptureFixture[str]) -> None:
    session = MagicMock()
    client = session.client.return_value
    if scenario == "missing":
        session.get_credentials.return_value = None
    elif scenario == "denied":
        client.converse.side_effect = RuntimeError("private credential details")
    elif scenario == "empty":
        client.converse.return_value = {}
    else:
        client.converse.return_value = {"output": {"message": {"content": [{"text": "OK"}]}}}

    with patch("boto3.Session", return_value=session):
        status = main()

    output = capsys.readouterr().out
    assert "private credential details" not in output
    assert status == (0 if scenario == "success" else 1)
    if scenario == "missing":
        client.converse.assert_not_called()
        assert "FAIL credentials" in output
    elif scenario == "success":
        client.converse.assert_called_once()
        assert "PASS converse" in output
    else:
        assert "FAIL converse" in output
