"""Settings every service has; each service subclasses this."""

from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_INTERNAL_TOKEN_SECRET = "dev-only-internal-token-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "service"
    database_url: str
    nats_url: str = "nats://nats:4222"
    internal_token_secret: str = DEV_INTERNAL_TOKEN_SECRET
    cookie_secure: bool = False
    public_url: str = "http://localhost:8080"
    migrations_dir: str = "migrations"
