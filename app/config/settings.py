"""
Citizen AI Engine — Application Settings.

Layer:
    Core → Configuration

Responsibility:
    Strongly-typed settings loaded from environment variables using
    pydantic-settings. Organized into logical groups. The singleton
    accessor `get_settings()` provides a cached instance used across
    the application via FastAPI dependency injection.

    Settings are validated at startup; missing required values produce
    clear error messages instead of silent failures at runtime.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_AADHAAR_HMAC_SECRET = "sahayak-dev-aadhaar-hmac-secret-change-in-prod"

# ── Application ────────────────────────────────────────────────


class AppSettings(BaseSettings):
    """Core application identity and behavior flags."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    app_name: str = Field(default="sahayak-ai-engine", alias="APP_NAME")
    app_env: Literal["development", "staging", "production"] = Field(
        default="development", alias="APP_ENV"
    )
    app_version: str = Field(default="0.1.0", alias="APP_VERSION")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO", alias="LOG_LEVEL"
    )
    debug: bool = Field(default=False, alias="DEBUG")
    secret_key: SecretStr = Field(default=SecretStr(""), alias="APP_SECRET_KEY")
    jwt_secret: SecretStr = Field(default=SecretStr(""), alias="JWT_SECRET")
    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return origins or ["http://localhost:3000"]


# ── FastAPI Server ─────────────────────────────────────────────


class ServerSettings(BaseSettings):
    """FastAPI / Uvicorn server binding."""

    model_config = SettingsConfigDict(env_prefix="API_", extra="ignore")

    host: str = Field(default="0.0.0.0", alias="API_HOST")
    port: int = Field(default=8000, alias="API_PORT")


# ── Google / Gemini ────────────────────────────────────────────


class GeminiSettings(BaseSettings):
    """Google Gemini API and Vertex AI configuration.

    Two mutually-exclusive authentication paths:
    - AI Studio: set GEMINI_API_KEY
    - Vertex AI: set GOOGLE_GENAI_USE_VERTEXAI=true + project/location
    """

    model_config = SettingsConfigDict(extra="ignore")

    gemini_api_key: SecretStr | None = Field(default=None, alias="GEMINI_API_KEY")
    google_api_key: SecretStr | None = Field(default=None, alias="GOOGLE_API_KEY")
    use_vertex_ai: bool = Field(default=False, alias="GOOGLE_GENAI_USE_VERTEXAI")
    gcp_project: str | None = Field(default=None, alias="GOOGLE_CLOUD_PROJECT")
    gcp_location: str = Field(default="us-central1", alias="GOOGLE_CLOUD_LOCATION")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def effective_api_key(self) -> SecretStr | None:
        """Return whichever key is available (GEMINI_API_KEY preferred)."""
        return self.gemini_api_key or self.google_api_key


# ── AI Configuration ──────────────────────────────────────────


class AISettings(BaseSettings):
    """Model selection and generation parameters."""

    model_config = SettingsConfigDict(extra="ignore")

    default_model: str = Field(default="gemini-3.5-flash", alias="DEFAULT_MODEL")
    fast_model: str = Field(default="gemini-3.5-flash", alias="FAST_MODEL")
    reasoning_model: str = Field(default="gemini-3.1-pro", alias="REASONING_MODEL")
    embedding_model: str = Field(default="text-embedding-004", alias="EMBEDDING_MODEL")
    max_output_tokens: int = Field(default=8192, alias="MAX_OUTPUT_TOKENS")
    temperature: float = Field(default=0.1, alias="TEMPERATURE")


# ── Vector Store (Qdrant) ─────────────────────────────────────


class VectorStoreSettings(BaseSettings):
    """Qdrant vector database connection."""

    model_config = SettingsConfigDict(env_prefix="QDRANT_", extra="ignore")

    url: str = Field(default="http://localhost:6333", alias="QDRANT_URL")
    api_key: SecretStr | None = Field(default=None, alias="QDRANT_API_KEY")
    collection_name: str = Field(default="scheme_knowledge", alias="QDRANT_COLLECTION_NAME")


# ── PostgreSQL ────────────────────────────────────────────────


class DatabaseSettings(BaseSettings):
    """PostgreSQL connection for eligibility rules, workflow state, scheme metadata."""

    model_config = SettingsConfigDict(env_prefix="POSTGRES_", extra="ignore")

    host: str = Field(default="localhost", alias="POSTGRES_HOST")
    port: int = Field(default=5432, alias="POSTGRES_PORT")
    db: str = Field(default="citizen_ai", alias="POSTGRES_DB")
    user: str = Field(default="citizen_ai", alias="POSTGRES_USER")
    password: SecretStr = Field(default=SecretStr(""), alias="POSTGRES_PASSWORD")
    database_url: str | None = Field(default=None, alias="DATABASE_URL")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def dsn(self) -> str:
        """Compute asyncpg-compatible DSN."""
        if self.database_url:
            return self.database_url
        pwd = self.password.get_secret_value()
        return f"postgresql://{self.user}:{pwd}@{self.host}:{self.port}/{self.db}"


# ── Redis ─────────────────────────────────────────────────────


class CacheSettings(BaseSettings):
    """Redis for caching LLM responses, session state, rate limiting."""

    model_config = SettingsConfigDict(extra="ignore")

    url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")


# ── MinIO / Object Storage ────────────────────────────────────


class StorageSettings(BaseSettings):
    """MinIO / S3-compatible object storage for Sahayak AI Engine documents."""

    model_config = SettingsConfigDict(env_prefix="MINIO_", extra="ignore")

    endpoint: str = Field(default="localhost:9000", alias="MINIO_ENDPOINT")
    access_key: str = Field(default="minioadmin", alias="MINIO_ACCESS_KEY")
    secret_key: SecretStr = Field(default=SecretStr("minioadmin"), alias="MINIO_SECRET_KEY")
    bucket_name: str = Field(default="sahayak-docs", alias="MINIO_BUCKET_NAME")
    secure: bool = Field(default=False, alias="MINIO_SECURE")
    region: str = Field(default="us-east-1", alias="MINIO_REGION")


class DocumentVaultSettings(BaseSettings):
    """Document vault validation, OCR, retention, and security settings."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    max_upload_size_bytes: int = Field(
        default=10 * 1024 * 1024,
        alias="DOCUMENT_MAX_UPLOAD_SIZE_BYTES",
    )
    min_confidence_threshold: float = Field(
        default=0.75,
        alias="OCR_MIN_CONFIDENCE_THRESHOLD",
    )
    raw_file_retention_days: int = Field(
        default=7,
        alias="DOCUMENT_RAW_RETENTION_DAYS",
    )
    sse_enabled: bool = Field(
        default=True,
        alias="DOCUMENT_SSE_ENABLED",
    )
    aadhaar_hmac_secret: SecretStr = Field(
        default=SecretStr(_DEFAULT_AADHAAR_HMAC_SECRET),
        alias="AADHAAR_HMAC_SECRET",
    )
    enable_paddleocr: bool = Field(
        default=True,
        alias="ENABLE_PADDLEOCR",
    )


class AuthSettings(BaseSettings):
    """Supabase JWT authentication and citizen identity settings."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    supabase_url: str = Field(default="", alias="NEXT_PUBLIC_SUPABASE_URL")
    supabase_jwt_secret: SecretStr | None = Field(
        default=None, alias="SUPABASE_JWT_SECRET"
    )
    allow_dev_header_auth: bool = Field(
        default=True, alias="ALLOW_DEV_HEADER_AUTH"
    )


# ── Core Backend ──────────────────────────────────────────────


class BackendSettings(BaseSettings):
    """Connection to the Java/Spring Boot core backend."""

    model_config = SettingsConfigDict(extra="ignore")

    url: str = Field(default="http://localhost:8080", alias="CORE_BACKEND_URL")
    api_key: SecretStr = Field(default=SecretStr(""), alias="CORE_BACKEND_API_KEY")


# ── Kafka ─────────────────────────────────────────────────────


class KafkaSettings(BaseSettings):
    """Kafka producer configuration (optional)."""

    model_config = SettingsConfigDict(env_prefix="KAFKA_", extra="ignore")

    bootstrap_servers: str = Field(
        default="localhost:9092", alias="KAFKA_BOOTSTRAP_SERVERS"
    )
    security_protocol: str = Field(default="PLAINTEXT", alias="KAFKA_SECURITY_PROTOCOL")


# ── Observability ─────────────────────────────────────────────


class ObservabilitySettings(BaseSettings):
    """OpenTelemetry and Sentry configuration (optional)."""

    model_config = SettingsConfigDict(extra="ignore")

    otel_endpoint: str | None = Field(
        default=None, alias="OTEL_EXPORTER_OTLP_ENDPOINT"
    )
    sentry_dsn: str | None = Field(default=None, alias="SENTRY_DSN")


# ── MongoDB ───────────────────────────────────────────────────


class MongoSettings(BaseSettings):
    """MongoDB connection settings for user information DB."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    uri: str = Field(default="mongodb://localhost:27017", alias="MONGODB_URI")
    database_name: str = Field(
        default="BE_Project_Sahayak_AI_User_Information_DB", alias="MONGODB_DB_NAME"
    )
    tls: bool = Field(default=False, alias="MONGODB_TLS")
    server_selection_timeout_ms: int = Field(
        default=3000, alias="MONGODB_SERVER_SELECTION_TIMEOUT_MS"
    )


class SetuSettings(BaseSettings):
    """Setu DigiLocker Sandbox / Production API settings."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    base_url: str = Field(default="https://dg-sandbox.setu.co", alias="SETU_BASE_URL")
    client_id: str = Field(default="", alias="SETU_CLIENT_ID")
    client_secret: str = Field(default="", alias="SETU_CLIENT_SECRET")
    product_instance_id: str = Field(default="", alias="SETU_PRODUCT_INSTANCE_ID")
    redirect_url: str = Field(
        default="http://localhost:8443/dashboard?digilocker=success",
        alias="SETU_REDIRECT_URL",
    )
    session_ttl_seconds: int = Field(
        default=3600,
        alias="DIGILOCKER_SESSION_TTL_SECONDS",
    )
    use_mock_when_unconfigured: bool = Field(
        default=True,
        alias="DIGILOCKER_USE_MOCK_WHEN_UNCONFIGURED",
    )

    @property
    def is_configured(self) -> bool:
        """Return True only when real Setu DigiLocker credentials are provided."""
        placeholders = {
            "",
            "your_setu_client_id_here",
            "your_setu_client_secret_here",
            "your_setu_product_instance_id_here",
        }
        return (
            self.client_id.strip() not in placeholders
            and self.client_secret.strip() not in placeholders
            and self.product_instance_id.strip() not in placeholders
        )

    def get_headers(self) -> dict[str, str]:
        return {
            "x-client-id": self.client_id,
            "x-client-secret": self.client_secret,
            "x-product-instance-id": self.product_instance_id,
            "Content-Type": "application/json",
        }


class OllamaSettings(BaseSettings):
    """Local Ollama AI model settings."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    default_model: str = Field(default="qwen3:8b", alias="OLLAMA_MODEL")



# ── Root Settings ─────────────────────────────────────────────


class Settings(BaseSettings):
    """
    Root settings aggregating all configuration groups.

    Usage::

        from app.config import get_settings
        settings = get_settings()
        model = settings.ai.default_model
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Compose sub-settings (each reads its own env vars)
    app: AppSettings = Field(default_factory=AppSettings)
    server: ServerSettings = Field(default_factory=ServerSettings)
    gemini: GeminiSettings = Field(default_factory=GeminiSettings)
    ai: AISettings = Field(default_factory=AISettings)
    mongo: MongoSettings = Field(default_factory=MongoSettings)
    setu: SetuSettings = Field(default_factory=SetuSettings)
    ollama: OllamaSettings = Field(default_factory=OllamaSettings)
    vector_store: VectorStoreSettings = Field(default_factory=VectorStoreSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    cache: CacheSettings = Field(default_factory=CacheSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    document_vault: DocumentVaultSettings = Field(default_factory=DocumentVaultSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    backend: BackendSettings = Field(default_factory=BackendSettings)
    kafka: KafkaSettings = Field(default_factory=KafkaSettings)
    observability: ObservabilitySettings = Field(default_factory=ObservabilitySettings)

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> Settings:
        """Reject dev placeholder secrets when running in production mode."""
        if self.app.app_env == "production":
            hmac_secret = self.document_vault.aadhaar_hmac_secret.get_secret_value().strip()
            if not hmac_secret or hmac_secret == _DEFAULT_AADHAAR_HMAC_SECRET or len(hmac_secret) < 16:
                raise ValueError(
                    "AADHAAR_HMAC_SECRET must be set to a strong non-default secret (>= 16 chars) in production."
                )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached singleton Settings instance.

    The first call loads from environment / .env file.
    Subsequent calls return the same object.
    """
    return Settings()
