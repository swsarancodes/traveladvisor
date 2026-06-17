"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(ENV_FILE)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_temperature: float = 1.0
    groq_max_completion_tokens: int = 8192
    groq_top_p: float = 1.0
    groq_reasoning_effort: Literal["low", "medium", "high"] = "medium"
    groq_stream: bool = False

    openweather_api_key: str = ""
    restcountries_api_key: str = ""

    geoapify_key: str = ""
    newsapi_key: str = ""
    tinyfish_api_key: str = ""

    api_host: str = "0.0.0.0"
    api_port: int = 8000


@lru_cache
def get_settings() -> Settings:
    return Settings()