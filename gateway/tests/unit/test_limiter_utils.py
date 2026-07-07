from app.limiter.redis_lua import ceil_ms_to_seconds


def test_ceil_ms_to_seconds() -> None:
    assert ceil_ms_to_seconds(0) == 0
    assert ceil_ms_to_seconds(1) == 1
    assert ceil_ms_to_seconds(999) == 1
    assert ceil_ms_to_seconds(1000) == 1
    assert ceil_ms_to_seconds(1001) == 2
