from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "FareFair"
    environment: str = "development"
    database_url: str = "sqlite:///./farefair.db"
    redis_url: str | None = None
    cors_origins: str = "http://localhost:3000"

    jwt_secret: str = "dev-only-change-me"
    jwt_expire_minutes: int = 60 * 24 * 7
    credentials_key: str | None = None  # Fernet key; encrypts supplier credentials at rest

    # Suppliers. Simulated suppliers are always labelled as simulated in API output.
    simulated_drift_scale: float = 1.0  # 0 disables random price drift / withdrawals in simulated suppliers (used by tests)
    enable_simulated_suppliers: bool = True
    supplier_timeout_seconds: float = 6.0
    amadeus_client_id: str | None = None
    amadeus_client_secret: str | None = None
    amadeus_base_url: str = "https://test.api.amadeus.com"

    # Freshness / verification
    verified_window_seconds: int = 600

    # Payments: "simulated" never moves money. A real gateway adapter must verify signed webhooks.
    payments_mode: str = "simulated"
    payment_webhook_secret: str = "dev-webhook-secret"
    seat_hold_minutes: int = 15

    # Abuse protection
    rate_limit_per_minute: int = 120
    search_rate_limit_per_minute: int = 30

    # Dev conveniences. Never enable in production.
    dev_return_otp: bool = True
    dev_return_reset_token: bool = True
    google_client_id: str | None = None
    google_client_secret: str | None = None
    microsoft_client_id: str | None = None
    microsoft_client_secret: str | None = None
    microsoft_tenant: str = "common"
    x_client_id: str | None = None
    x_client_secret: str | None = None
    # Where users reach the site (also the origin registered with each provider). Callback = {public_url}/api/auth/oauth/<provider>/callback
    public_url: str = "http://localhost:3000"
    # WhatsApp Business Cloud API (Meta). Messages outside a 24 h window must use pre-approved templates.
    whatsapp_token: str | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_api_version: str = "v21.0"
    whatsapp_alert_template: str = "farefair_price_alert"     # body params: {{1}} route, {{2}} date, {{3}} price, {{4}} target
    whatsapp_code_template: str = "farefair_verify_code"      # body param: {{1}} code
    whatsapp_template_lang: str = "en"
    travelpayouts_token: str | None = None
    travelpayouts_marker: str | None = None
    serpapi_key: str | None = None
    enable_serpapi_google_flights: bool = False  # explicit opt-in: SerpApi scrapes Google Flights (legal risk)
    opensky_user: str | None = None
    opensky_password: str | None = None
    opensky_client_id: str | None = None
    opensky_client_secret: str | None = None
    smtp_host: str | None = None
    flight_status_provider: str = "simulated"
    aviationstack_key: str | None = None

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.environment == "production":
        s.enable_simulated_suppliers = False  # demo data can never be served in production
    return s
