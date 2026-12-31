from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    APP_NAME: str = "Circuit Lab API"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    DATABASE_URL: str = "sqlite:///./circuit_lab.db"
    CORS_ORIGINS: list[str] = ["http://127.0.0.1:5176", "http://localhost:5176"]
    API_PREFIX: str = "/api"
    PDK_ROOT: str = ""
    PDK_NAME: str = "sky130A"
    PDK_MODEL_PATH: str = ""
    SKY130A_PATH: str = ""
    NGSPICE_PATH: str = ""
    NGSPICE_TIMEOUT_SECONDS: int = 120
    SIMULATION_OUTPUT_DIR: str = "./simulation_runs"
    NGSPICE_BIN: str = ""
    SPICE_TIMEOUT_S: int = 60

    LLM_PROVIDER: str = "groq"
    LLM_API_KEY: Optional[str] = None
    GROQ_API_KEY: Optional[str] = None
    LLM_BASE_URL: str = "https://api.groq.com/openai/v1"
    LLM_MODEL: str = "openai/gpt-oss-120b"
    LLM_TIMEOUT_S: float = 20.0
    LLM_MAX_RETRIES: int = 1

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
