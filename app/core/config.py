from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Chess MVP Backend"
    app_env: str = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"

    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/chess_db",
        alias="DATABASE_URL",
    )

    jwt_secret_key: str = Field(alias="JWT_SECRET_KEY", min_length=32)
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_issuer: str = Field(default="chess-mvp-backend", alias="JWT_ISSUER")
    jwt_audience: str = Field(default="chess-mvp-clients", alias="JWT_AUDIENCE")
    access_token_expire_minutes: int = Field(default=15, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    refresh_token_expire_days: int = Field(default=7, alias="REFRESH_TOKEN_EXPIRE_DAYS")

    cors_origins: str = Field(default="http://localhost:3000", alias="CORS_ORIGINS")

    default_rating: int = 1200
    provisional_games_count: int = 30
    elo_k_provisional: int = 40
    elo_k_regular: int = 20


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
