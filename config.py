"""Application configuration loaded from environment variables / .env."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    groq_api_key: str
    groq_model: str
    output_dir: str
    llm_max_retries: int
    llm_timeout_seconds: int


def get_settings() -> Settings:
    return Settings(
        groq_api_key=os.getenv("GROQ_API_KEY", ""),
        groq_model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        output_dir=os.getenv("OUTPUT_DIR", "outputs"),
        llm_max_retries=int(os.getenv("LLM_MAX_RETRIES", "3")),
        llm_timeout_seconds=int(os.getenv("LLM_TIMEOUT_SECONDS", "20")),
    )


settings = get_settings()
