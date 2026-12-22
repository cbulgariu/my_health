from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Typed settings read from environment variables (set by Docker Compose)."""

    database_url: str
    upload_dir: str = "/data/uploads"
    max_upload_mb: int = 10

    # Google Identity Services OAuth client ID (public, no client secret is used).
    google_client_id: str = ""

    # The assistant's model: any service with an OpenAI-style chat API (Gemini, Mistral, Groq, OpenRouter...).
    # Personal data is removed before anything is sent: see services/privacy.py.
    online_llm_url: str = ""  # base URL, e.g. https://api.mistral.ai/v1
    online_llm_api_key: str = ""
    online_llm_model: str = ""
    # Personal data to remove before anything is sent online. Comma separated.
    anon_names: str = ""  # your full name and variants, e.g. "Popescu Ion, Ion Popescu"
    anon_doctors: bool = False  # also remove doctor names (lines "Medic:", "Trimitator:"...)
    anon_terms: str = ""  # anything else that identifies you: address, phone, birth date...

    session_days: int = 7
    # Secure cookies are only sent over HTTPS (set COOKIE_SECURE=false for local http).
    cookie_secure: bool = True
    # Browser origins allowed to make state-changing requests (comma separated).
    allowed_origins: str = "http://localhost:5173,http://localhost:8000"

    @property
    def anon_name_list(self) -> list[str]:
        return [n.strip() for n in self.anon_names.split(",") if n.strip()]

    @property
    def anon_term_list(self) -> list[str]:
        return [n.strip() for n in self.anon_terms.split(",") if n.strip()]

    @property
    def allowed_origin_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


settings = Settings()
