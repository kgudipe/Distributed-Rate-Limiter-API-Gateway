from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    redis_url: str = "redis://redis:6379/0"
    database_url: str = "sqlite:///./data/config.db"

    admin_username: str = "admin"
    admin_password_hash: str = ""
    jwt_secret: str = Field(default="dev-only-change-me-dev-only-change-me")
    jwt_expiry_minutes: int = 30

    fail_open_default: bool = False
    log_level: str = "INFO"
    policy_cache_ttl_seconds: int = 30
    policy_cache_max_entries: int = 10_000

    gateway_request_timeout_seconds: float = 10.0
    gateway_instance_id: str = "gateway-local"

    demo_api_key: str = "rl_demo_key_00000000000000000000000000000000"


@lru_cache
def get_settings() -> Settings:
    return Settings()
