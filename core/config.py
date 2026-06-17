"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
DATA_DIR = PROJECT_ROOT / "data"
SAMPLE_CSV = DATA_DIR / "sample_movement.csv"
SAMPLE_XLSX = DATA_DIR / "sample_movement.xlsx"
CROF_BASE_URL = "https://crof.ai/v1"

load_dotenv(ENV_FILE)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    crofai_api_key: str = ""
    crofai_model: str = "kimi-k2.5-lightning"
    crofai_temperature: float = 1.0
    crofai_max_tokens: int = 8192
    crofai_top_p: float = 1.0
    crofai_reasoning_effort: Literal["none", "low", "medium", "high"] = "medium"
    crofai_stream: bool = False

    api_host: str = "0.0.0.0"
    api_port: int = 8000


@lru_cache
def get_settings() -> Settings:
    return Settings()