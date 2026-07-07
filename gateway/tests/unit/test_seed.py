from app.db.seed import hash_api_key, key_prefix


def test_hash_api_key_is_sha256_hex() -> None:
    digest = hash_api_key("rl_example")

    assert len(digest) == 64
    assert digest == hash_api_key("rl_example")
    assert digest != hash_api_key("rl_other")


def test_key_prefix_uses_first_eight_characters() -> None:
    assert key_prefix("rl_abcdef123") == "rl_abcde"
