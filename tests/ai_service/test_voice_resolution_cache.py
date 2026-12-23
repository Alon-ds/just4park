from services.ai_service.voice.resolution_cache import ResolutionCache, cache_key
from services.ai_service.voice.resolve import Resolution


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _res(status: str = "resolved", label: str = "x") -> Resolution:
    return Resolution(
        status=status,
        label=label,
        latitude=32.0,
        longitude=34.0,
        source="landmark",
        spoken_as=label,
        confidence="high",
    )


def test_hit_within_ttl():
    clock = FakeClock()
    cache = ResolutionCache(ttl_s=60, max_items=10, clock=clock)
    cache.put("a", _res())
    clock.now = 60
    assert cache.get("a") == _res()


def test_expires_after_ttl():
    clock = FakeClock()
    cache = ResolutionCache(ttl_s=60, max_items=10, clock=clock)
    cache.put("a", _res())
    clock.now = 60.001
    assert cache.get("a") is None
    clock.now = 0
    assert cache.get("a") is None  # removed on expired get


def test_evicts_oldest_beyond_max_items():
    cache = ResolutionCache(ttl_s=60, max_items=2)
    cache.put("a", _res(label="a"))
    cache.put("b", _res(label="b"))
    cache.put("c", _res(label="c"))
    assert cache.get("a") is None
    assert cache.get("b") is not None
    assert cache.get("c") is not None


def test_overwrite_refreshes_position():
    cache = ResolutionCache(ttl_s=60, max_items=2)
    cache.put("a", _res(label="a"))
    cache.put("b", _res(label="b"))
    cache.put("a", _res(label="a2"))
    cache.put("c", _res(label="c"))
    assert cache.get("b") is None
    assert cache.get("a").label == "a2"


def test_only_resolved_and_ambiguous_are_cached():
    cache = ResolutionCache(ttl_s=60, max_items=10)
    cache.put("nf", _res("not_found"))
    cache.put("oa", _res("out_of_area"))
    cache.put("r", _res("resolved"))
    cache.put("am", _res("ambiguous"))
    assert cache.get("nf") is None
    assert cache.get("oa") is None
    assert cache.get("r") is not None
    assert cache.get("am") is not None


def test_cache_key_ignores_case_spacing_and_punctuation():
    assert cache_key("  כיכר   דיזנגוף!! ") == cache_key("כיכר דיזנגוף")
    assert cache_key("Dizengoff Square") == cache_key("dizengoff square")
