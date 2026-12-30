from functools import lru_cache

from pydantic import Field, SecretStr, model_validator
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
    # False leaves queued messages for another server. Use it when running on a PC
    # against the live database, so the PC does not answer real customers.
    process_messages: bool = True
    # Leave both blank to turn account emails off.
    brevo_api_key: SecretStr = SecretStr("")
    email_from: str = ""
    email_from_name: str = "WhatsApp Auto-Reply"
    # Where emailed links point. Never taken from the request, which can be forged.
    app_url: str = Field("http://localhost:5173", pattern=r"^https?://[^\s#?]+$")
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "whatsapp_saas_poc"

    @property
    def email_enabled(self) -> bool:
        return bool(self.brevo_api_key.get_secret_value())

    @model_validator(mode="after")
    def check_email_settings(self):
        if self.email_enabled != bool(self.email_from):
            raise ValueError("Set both BREVO_API_KEY and EMAIL_FROM, or neither")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
