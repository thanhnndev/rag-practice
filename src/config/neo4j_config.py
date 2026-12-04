"""
Neo4j Configuration Module

Configuration settings for Neo4j database connection including authentication,
connection pooling, and other database-specific parameters.
"""
import os
from typing import Optional
from dotenv import load_dotenv

load_dotenv()


class Neo4jConfig:
    """Configuration class for Neo4j database connection"""
    
    # Connection settings
    URI: str = os.getenv("NEO4J_URI", "bolt://localhost:27487")
    USERNAME: str = os.getenv("NEO4J_USERNAME", "neo4j")
    PASSWORD: str = os.getenv("NEO4J_PASSWORD", "neo4j12345")
    
    # Connection pool settings — tuned for 100+ concurrent users
    MAX_CONNECTION_LIFETIME: int = int(os.getenv("NEO4J_MAX_CONNECTION_LIFETIME", "1800"))  # 30 min (faster rotation prevents stale connections)
    MAX_CONNECTION_POOL_SIZE: int = int(os.getenv("NEO4J_MAX_CONNECTION_POOL_SIZE", "100"))  # match concurrent user target
    CONNECTION_ACQUISITION_TIMEOUT: int = int(os.getenv("NEO4J_CONNECTION_ACQUISITION_TIMEOUT", "30"))  # 30s (fail fast rather than hang)
    CONNECTION_TIMEOUT: int = int(os.getenv("NEO4J_CONNECTION_TIMEOUT", "10"))  # 10s (quick failure for unreachable hosts)

    # New pool tuning options
    CONNECTION_MAX_LIFETIME_JITTER: int = int(os.getenv("NEO4J_CONNECTION_MAX_LIFETIME_JITTER", "300"))  # 5 min jitter to prevent thundering herd
    POOL_KEEP_ALIVE: bool = os.getenv("NEO4J_POOL_KEEP_ALIVE", "True").lower() in ("true", "1", "yes")
    POOL_HEALTH_CHECK_INTERVAL: int = int(os.getenv("NEO4J_POOL_HEALTH_CHECK_INTERVAL", "60"))  # check connection health every 60s
    
    # Encryption settings
    ENCRYPTED: bool = os.getenv("NEO4J_ENCRYPTED", "False").lower() in ("true", "1", "yes")
    TRUST_STRATEGY: str = os.getenv("NEO4J_TRUST_STRATEGY", "TRUST_ALL_CERTIFICATES")
    
    # Database settings
    DATABASE: str = os.getenv("NEO4J_DATABASE", "neo4j")
    
    @classmethod
    def validate(cls) -> bool:
        """
        Validate that required configuration values are present
        """
        if not cls.PASSWORD:
            raise ValueError("NEO4J_PASSWORD environment variable must be set")
        
        if not cls.URI:
            raise ValueError("NEO4J_URI environment variable must be set")
        
        return True


def get_neo4j_config() -> Neo4jConfig:
    """
    Factory function to get Neo4j configuration instance
    """
    config = Neo4jConfig()
    config.validate()
    return config


# Convenience functions for direct access to config values
def get_neo4j_uri() -> str:
    """Get Neo4j URI from configuration"""
    return Neo4jConfig.URI


def get_neo4j_username() -> str:
    """Get Neo4j username from configuration"""
    return Neo4jConfig.USERNAME


def get_neo4j_password() -> str:
    """Get Neo4j password from configuration"""
    password = Neo4jConfig.PASSWORD
    if not password:
        raise ValueError("NEO4J_PASSWORD environment variable must be set")
    return password


def get_neo4j_database() -> str:
    """Get Neo4j database name from configuration"""
    return Neo4jConfig.DATABASE