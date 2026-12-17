"""Application settings (override with environment variables or a .env file)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="EV_")

    app_name: str = "Email Verification System"
    database_url: str = "sqlite:///./emails.db"
    # DNS MX lookups make verification realistic but need internet access.
    check_mx: bool = True
    dns_timeout: float = 5.0
    dns_retries: int = 1
    dns_workers: int = 10
    insert_chunk_size: int = 1000
    max_bulk_emails: int = 50_000


settings = Settings()
