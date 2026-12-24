"""Paths meant only for other services must not be reachable through the public proxy."""

import re
from pathlib import Path

from services.cv_edge_service.main import app

CONF = Path(__file__).resolve().parents[1] / "nginx/just4park-app.conf"
COUNTS = "/v1/cv/spots/counts"


def test_spot_counts_are_not_public() -> None:
    conf = re.sub(r"#.*", "", CONF.read_text(encoding="utf-8"))
    # "^~" also covers a trailing slash, which the service would redirect to the real path.
    block = re.search(rf"location \^~ /api/cv{COUNTS} \{{([^}}]*)\}}", conf)
    assert block is not None
    assert block[1].split() == ["return", "404;"]


def test_the_blocked_path_is_the_one_the_service_serves() -> None:
    assert COUNTS in app.openapi()["paths"]
