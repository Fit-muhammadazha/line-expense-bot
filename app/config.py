from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    line_channel_secret: str
    line_channel_access_token: str

    typhoon_api_key: str

    gemini_api_key: str
    gemini_model: str = "models/gemini-3-flash-preview"

    google_auth_mode: str = "oauth"  # oauth | sa
    google_oauth_client_secret: str = "client_secret.json"
    google_oauth_token: str = "token.json"
    google_sa_file: str = "service_account.json"

    sheet_id: str
    drive_folder_id: str
    drive_is_shared: bool = False

    public_base_url: str = "http://localhost:8000"  # ngrok URL — changes on each restart (free tier)


settings = Settings()
