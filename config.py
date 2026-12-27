from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    demo_mode: bool = True
    model_base_url: str = ""
    model_api_key: str = ""
    model_name: str = ""
    allowed_origins: str = "http://localhost:5500"
    max_message_chars: int = 12_000
    max_messages_per_minute: int = 20
    database_path: str = "drift_ai.sqlite3"

    @property
    def origins(self) -> list[str]:
        return [x.strip() for x in self.allowed_origins.split(",") if x.strip()]

settings = Settings()
