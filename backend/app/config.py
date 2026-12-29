from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # min_length stops the app from starting with a blank secret, which would
    # make webhook signatures forgeable.
    meta_app_secret: SecretStr = Field(min_length=1)
    whatsapp_access_token: SecretStr = Field(min_length=1)
    whatsapp_phone_number_id: str = Field(min_length=1)
    graph_api_version: str = Field(pattern=r"^v\d+\.\d+$")
    webhook_verify_token: SecretStr = Field(min_length=1)
    # Set to false once everyone who needs an account has one.
    signups_open: bool = True
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "whatsapp_saas_poc"


@lru_cache
def get_settings() -> Settings:
    return Settings()
