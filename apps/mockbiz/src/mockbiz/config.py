from typing import Literal, Self

from pydantic import model_validator
from pydantic_settings import BaseSettings

Environment = Literal["dev", "test", "demo", "prod"]
LogLevel = Literal["critical", "error", "warning", "info", "debug"]
StorageBackend = Literal["memory", "firestore"]


class Settings(BaseSettings):
    accord_env: Environment = "dev"
    log_level: LogLevel = "info"
    storage_backend: StorageBackend = "memory"
    firestore_emulator_host: str | None = None
    google_cloud_project: str = "accord-mockbiz"
    firestore_database: str = "(default)"
    seed_on_startup: bool = True
    mockbiz_faults_enabled: bool = True

    @property
    def faults_enabled(self) -> bool:
        return self.mockbiz_faults_enabled and self.accord_env != "prod"

    @model_validator(mode="after")
    def disable_dev_features_in_production(self) -> Self:
        if self.accord_env == "prod":
            self.seed_on_startup = False
            self.mockbiz_faults_enabled = False
        return self
