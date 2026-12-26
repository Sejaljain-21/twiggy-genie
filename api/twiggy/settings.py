"""Everything that can be configured, read from the environment or from a .env file at the top of the repo."""

from functools import cached_property
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO / ".env", extra="ignore")

    environment: Literal["development", "production"] = "development"
    public_url: str = "http://localhost:3000"
    """The address people and assistants use. The MCP endpoint is <public_url>/mcp."""

    database_url: str | None = None
    """Left empty in development, a private Postgres is started under .data/."""

    data_dir: Path = REPO / "data"
    sim_speed: float = Field(default=10, ge=1, le=100)
    """How fast simulated orders run. 1 is real time; at 10 a 40 minute delivery takes 4 minutes."""

    confirmation_seconds: int = Field(default=600, ge=1)
    proxy_hops: int = Field(default=0, ge=0)
    """How many trusted proxies sit in front of us, for reading the caller's address."""

    genie_model: str = ""
    """provider/model, for example anthropic/claude-haiku-5-5. Empty picks the default of the first key that is set.
    "rules" uses no model at all."""

    genie_daily_usd: float = Field(default=3, ge=0)
    """When models have cost this much today, Genie works with its simple rules until tomorrow (UTC)."""

    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    groq_api_key: str = ""
    openrouter_api_key: str = ""

    @model_validator(mode="after")
    def _production_needs_real_things(self) -> Self:
        if self.environment == "production":
            if not self.database_url:
                raise ValueError("DATABASE_URL is required in production")
            if urlsplit(self.public_url).scheme != "https":
                raise ValueError("PUBLIC_URL must be https in production")
        return self

    @cached_property
    def mcp_url(self) -> str:
        return self.public_url.rstrip("/") + "/mcp"
