"""설정 관리

환경 변수와 Pydantic Settings를 사용해 설정을 관리합니다.
기존 .env 파일과 호환됩니다.
"""
import os
from typing import Optional, List
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class OracleSettings(BaseSettings):
    """Oracle DB 설정"""
    model_config = SettingsConfigDict(env_file=".env", env_prefix="ORACLE_", extra="ignore")

    user: str = Field(default="BIS_WEB")
    password: str = Field(default="")
    dsn: str = Field(default="")
    client_path: str = Field(default="")
    pool_min: int = Field(default=2, ge=1)
    pool_max: int = Field(default=10, ge=1)
    pool_increment: int = Field(default=1)

    @field_validator("dsn")
    @classmethod
    def clean_dsn(cls, v: str) -> str:
        return v.strip().replace("\n", "").replace(" ", "")


class RedisSettings(BaseSettings):
    """Redis 설정"""
    model_config = SettingsConfigDict(env_file=".env", env_prefix="REDIS_", extra="ignore")

    host: str = Field(default="localhost")
    port: int = Field(default=6379)
    password: Optional[str] = Field(default=None)
    db: int = Field(default=0)
    session_ttl: int = Field(default=3600)
    max_history: int = Field(default=20)
    connect_timeout: int = Field(default=5)
    socket_timeout: int = Field(default=5)


class ElasticsearchSettings(BaseSettings):
    """Elasticsearch 설정"""
    model_config = SettingsConfigDict(env_file=".env", env_prefix="ELASTIC_", extra="ignore")

    host: str = Field(default="http://localhost:9200")
    user: Optional[str] = Field(default=None)
    password: Optional[str] = Field(default=None)
    qna_index: str = Field(default="binzib_qna")
    policy_index: str = Field(default="binzib_policy")
    request_timeout: int = Field(default=30)
    verify_certs: bool = Field(default=False)


class LLMSettings(BaseSettings):
    """LLM 설정 (vLLM 서버)"""
    model_config = SettingsConfigDict(env_file=".env", env_prefix="LLM_", extra="ignore")

    base_url: str = Field(default="http://localhost:8005")
    model: str = Field(default="gpt-oss-20b")
    api_key: str = Field(default="EMPTY")
    temperature: float = Field(default=0.1)
    max_tokens: int = Field(default=2048)
    timeout: float = Field(default=60.0)


class TritonSettings(BaseSettings):
    """Triton Inference Server 설정"""
    model_config = SettingsConfigDict(env_file=".env", env_prefix="TRITON_", extra="ignore")

    host: str = Field(default="localhost")
    http_port: int = Field(default=10001)
    grpc_port: int = Field(default=10002)
    model: str = Field(default="bge-m3")


class MinIOSettings(BaseSettings):
    """MinIO 설정"""
    model_config = SettingsConfigDict(env_file=".env", env_prefix="MINIO_", extra="ignore")

    host: str = Field(default="localhost:9000")
    external_host: str = Field(default="")
    access_key: str = Field(default="")
    secret_key: str = Field(default="")
    bucket: str = Field(default="documents")


class LangfuseSettings(BaseSettings):
    """Langfuse 설정 (옵저버빌리티)"""
    model_config = SettingsConfigDict(env_file=".env", env_prefix="LANGFUSE_", extra="ignore")

    host: str = Field(default="http://localhost:3000")
    public_key: str = Field(default="")
    secret_key: str = Field(default="")
    enabled: bool = Field(default=False)


class APISettings(BaseSettings):
    """API 설정"""
    model_config = SettingsConfigDict(env_file=".env", env_prefix="API_", extra="ignore")

    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000)
    workers: int = Field(default=1)
    cors_origins: str = Field(default="*")
    rate_limit: int = Field(default=60)

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",")]


class Settings:
    """통합 설정 클래스"""
    
    def __init__(self):
        from dotenv import load_dotenv
        load_dotenv()

        self.app_name = os.environ.get("APP_NAME", "binzib-chatbot")
        self.app_env = os.environ.get("APP_ENV", "development")
        self.debug = os.environ.get("DEBUG", "false").lower() == "true"

        # 하위 설정
        self.oracle = OracleSettings()
        self.redis = RedisSettings()
        self.elasticsearch = ElasticsearchSettings()
        self.llm = LLMSettings()
        self.triton = TritonSettings()
        self.langfuse = LangfuseSettings()
        self.minio = MinIOSettings()
        self.api = APISettings()

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


# 싱글톤
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """설정 싱글톤 가져오기"""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reload_settings() -> Settings:
    """설정 리로드"""
    global _settings
    _settings = Settings()
    return _settings
