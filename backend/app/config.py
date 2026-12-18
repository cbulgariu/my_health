from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Typed settings read from environment variables (set by Docker Compose)."""

    database_url: str
    upload_dir: str = "/data/uploads"
    max_upload_mb: int = 10

    session_days: int = 7
    # Secure cookies are only sent over HTTPS (set COOKIE_SECURE=false for local http).
    cookie_secure: bool = True
    # Browser origins allowed to make state-changing requests (comma separated).
    allowed_origins: str = "http://localhost:5173,http://localhost:8000"

    @property
    def allowed_origin_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


settings = Settings()
