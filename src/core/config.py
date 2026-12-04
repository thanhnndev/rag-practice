import os
import secrets
from dotenv import load_dotenv

load_dotenv()


def _env_bool(name: str, default: bool = False) -> bool:
    """Parse a boolean environment variable."""
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in ("true", "1", "yes", "on")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
DASHSCOPE_ENDPOINT = os.getenv("DASHSCOPE_ENDPOINT", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1")
QWEN_MODEL = os.getenv("QWEN_MODEL", "qwen-max")
DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "deepseek-flash")
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_ENDPOINT = os.getenv("DEEPSEEK_ENDPOINT", "https://api.deepseek.com")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
FASTAPI_HOST = os.getenv("FASTAPI_HOST", "27480")
FAQ_SHORTCUT_THRESHOLD = float(os.getenv("FAQ_SHORTCUT_THRESHOLD", "0.82"))

OPENAI_EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
DASHSCOPE_RERANKER = os.getenv("DASHSCOPE_RERANKER", "qwen3-rerank")

def get_db_url() -> str:
    db_user = os.getenv("POSTGRES_USER", "postgres")
    db_pwd = os.getenv("POSTGRES_PASSWORD", "postgres")
    
    # Kiểm tra xem có đang chạy trong Docker container không
    is_docker = os.getenv("IS_DOCKER", "False").lower() in ("true", "1", "yes")
    default_host = "db" if is_docker else "localhost"
    default_port = "5432" if is_docker else "27438"
    
    db_host = os.getenv("POSTGRES_HOST", default_host)
    db_port = os.getenv("POSTGRES_PORT", default_port)
    db_name = os.getenv("POSTGRES_DB", "vbpl_db")
    
    default_url = f"postgresql://{db_user}:{db_pwd}@{db_host}:{db_port}/{db_name}"
    url = os.getenv("DATABASE_URL") or default_url
    if url and "{POSTGRES_PASSWORD}" in url:
        url = url.replace("{POSTGRES_PASSWORD}", db_pwd)
        
    return url

DB_URL = get_db_url()

# --- Environment Mode ---
ENVIRONMENT = os.getenv("APP_ENV", "development").lower()

# --- JWT / Auth Configuration ---
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
if not JWT_SECRET_KEY:
    if ENVIRONMENT == "production":
        raise RuntimeError(
            "JWT_SECRET_KEY is mandatory in production environment. "
            "Please set it in your secrets manager or environment variables."
        )
    else:
        # Development fallback — use a random key generated at runtime
        # This prevents forging tokens across different app instances/restarts
        # while still being convenient for local development.
        JWT_SECRET_KEY = secrets.token_urlsafe(32)
        import logging
        logging.getLogger("config").warning(
            "⚠️ JWT_SECRET_KEY not set. Using a dynamic random key for development. "
            "Tokens will be invalidated on application restart."
        )
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

# --- Rate Limiting Configuration ---
RATE_LIMIT_PER_KEY = os.getenv("RATE_LIMIT_PER_KEY", "30/minute")
RATE_LIMIT_GLOBAL = os.getenv("RATE_LIMIT_GLOBAL", "100/minute")

# --- Qdrant Configuration ---
QDRANT_HOST = os.getenv("QDRANT_HOST", "http://localhost:27453")
QDRANT_PORT = int(os.getenv("QDRANT_PORT", "27453"))
QDRANT_CLUSTER_ENDPOINT = os.getenv("QDRANT_CLUSTER_ENDPOINT", "")
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "legal_docs_openai")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY", "")


def build_http_base_url(host: str, port: int) -> str:
    """Build an HTTP base URL from a host that may already include scheme/port."""
    normalized_host = host.strip().rstrip("/") if host else ""
    if not normalized_host:
        return ""
    if "://" in normalized_host:
        return normalized_host
    if ":" in normalized_host:
        return f"http://{normalized_host}"
    return f"http://{normalized_host}:{port}"


QDRANT_BASE_URL = build_http_base_url(QDRANT_HOST, QDRANT_PORT)

# --- Model Lifecycle Configuration ---
PRELOAD_MODELS = _env_bool("PRELOAD_MODELS", default=False)
MODEL_PRELOAD_REQUIRED = _env_bool("MODEL_PRELOAD_REQUIRED", default=False)

# --- Neo4j Configuration for GraphRAG ---
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:27487")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "neo4j12345")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")
NEO4J_MAX_CONNECTION_LIFETIME = int(os.getenv("NEO4J_MAX_CONNECTION_LIFETIME", "3600"))  # 1 hour
NEO4J_MAX_CONNECTION_POOL_SIZE = int(os.getenv("NEO4J_MAX_CONNECTION_POOL_SIZE", "50"))
NEO4J_CONNECTION_ACQUISITION_TIMEOUT = int(os.getenv("NEO4J_CONNECTION_ACQUISITION_TIMEOUT", "60"))  # 60 seconds
NEO4J_ENCRYPTED = os.getenv("NEO4J_ENCRYPTED", "False").lower() in ("true", "1", "yes")
NEO4J_TRUST_STRATEGY = os.getenv("NEO4J_TRUST_STRATEGY", "TRUST_ALL_CERTIFICATES")

# --- SMTP / Email Configuration ---
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "")
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "True").lower() in ("true", "1", "yes")

# --- Langfuse Tracing Configuration (self-hosted) ---
# Langfuse replaces LangSmith (M014). Set LANGFUSE_ENABLED=false to disable tracing.
# For self-hosted: LANGFUSE_HOST=http://localhost:3000 (or your Langfuse URL)
# Get keys from Langfuse Settings → Projects → API Keys
LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY", "")
LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY", "")
LANGFUSE_HOST = os.getenv("LANGFUSE_HOST", "")
LANGFUSE_ENABLED = bool(LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY and LANGFUSE_HOST)
LANGFUSE_PROJECT = os.getenv("LANGFUSE_PROJECT", "luat-giao-duc-agent")

# Legacy LangSmith env vars (deprecated, kept for backward compat)
LANGSMITH_API_KEY = os.getenv("LANGSMITH_API_KEY", "")
LANGSMITH_TRACING_ENABLED = os.getenv("LANGSMITH_TRACING", "false").lower() == "true"
LANGSMITH_PROJECT = os.getenv("LANGSMITH_PROJECT", "luat-giao-duc-agent")

# --- Redis Configuration for Caching ---
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "27479"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")
REDIS_SSL = os.getenv("REDIS_SSL", "False").lower() in ("true", "1", "yes")

# --- GraphRAG Feature Flags ---
GRAPHRAG_ENABLED = os.getenv("GRAPHRAG_ENABLED", "true").lower() == "true"
GRAPHRAG_DEFAULT = os.getenv("GRAPHRAG_DEFAULT", "true").lower() == "true"  # Whether to use GraphRAG by default
GRAPHRAG_CACHE_TTL = int(os.getenv("GRAPHRAG_CACHE_TTL", "300"))  # Cache TTL in seconds
GRAPHRAG_VECTOR_WEIGHT = float(os.getenv("GRAPHRAG_VECTOR_WEIGHT", "0.8"))
GRAPHRAG_GRAPH_WEIGHT = float(os.getenv("GRAPHRAG_GRAPH_WEIGHT", "0.2"))
GRAPHRAG_GRAPH_DEPTH = int(os.getenv("GRAPHRAG_GRAPH_DEPTH", "2"))
GRAPHRAG_MAX_CONCURRENT_SEARCHES = int(os.getenv("GRAPHRAG_MAX_CONCURRENT_SEARCHES", "3"))

# --- Performance Monitoring ---
GRAPHRAG_PERFORMANCE_MONITORING = os.getenv("GRAPHRAG_PERFORMANCE_MONITORING", "true").lower() == "true"

# --- LangSmith Observability ---
LANGCHAIN_TRACING_V2 = _env_bool("LANGCHAIN_TRACING_V2", default=False)
LANGCHAIN_ENDPOINT = os.getenv("LANGCHAIN_ENDPOINT", "https://api.smith.langchain.com")
LANGCHAIN_API_KEY = os.getenv("LANGCHAIN_API_KEY", "")
LANGCHAIN_PROJECT = os.getenv("LANGCHAIN_PROJECT", "vbpl-graphrag")


