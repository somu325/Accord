from datetime import datetime
from typing import Literal, Self

from pydantic import PositiveInt, SecretStr, model_validator
from pydantic_settings import BaseSettings

Environment = Literal["dev", "test", "demo", "prod"]
LogLevel = Literal["critical", "error", "warning", "info", "debug"]
StorageBackend = Literal["memory", "firestore"]
GeminiMode = Literal["fake", "live"]
# api_key = Gemini Developer API (AI Studio key); vertex = Vertex AI with the runtime identity.
GeminiBackend = Literal["api_key", "vertex"]
MockbizAuth = Literal["none", "google_id_token"]


class Settings(BaseSettings):
    accord_env: Environment = "dev"
    log_level: LogLevel = "info"
    storage_backend: StorageBackend = "memory"
    firestore_emulator_host: str | None = None
    google_cloud_project: str = "accord-local"
    firestore_database: str = "(default)"
    seed_on_startup: bool = True
    mockbiz_url: str = "http://mockbiz:8100"
    # Cloud Run keeps mockbiz private; the api then proves its identity with a Google ID token.
    mockbiz_auth: MockbizAuth = "none"
    jwt_secret: SecretStr = SecretStr("dev-only-insecure-secret-change-me")
    approval_ttl_hours: PositiveInt = 24
    voice_ticket_ttl_seconds: PositiveInt = 60
    gemini_mode: GeminiMode = "fake"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_live_model: str = ""
    gemini_backend: GeminiBackend = "api_key"
    gemini_vertex_location: str = "us-central1"
    demo_clock_anchor: datetime | None = None

    @property
    def dev_login_enabled(self) -> bool:
        return self.accord_env != "prod"

    @model_validator(mode="after")
    def validate_runtime(self) -> Self:
        if self.accord_env == "prod":
            self.seed_on_startup = False
            self.demo_clock_anchor = None
        if self.gemini_mode == "live":
            if not self.gemini_live_model.strip():
                raise ValueError("Live Gemini mode requires GEMINI_LIVE_MODEL")
            has_key = bool(self.gemini_api_key.get_secret_value().strip())
            if self.gemini_backend == "api_key" and not has_key:
                raise ValueError(
                    "Live Gemini mode with the api_key backend requires GEMINI_API_KEY"
                )
        return self
