from typing import Optional, Any, Dict
from neo4j import GraphDatabase, AsyncGraphDatabase, Driver, AsyncDriver, TrustAll, TrustSystemCAs, TrustCustomCAs
from src.config.neo4j_config import get_neo4j_config


class Neo4jConnectionManager:
    """
    Manages Neo4j database connections with proper lifecycle management (Synchronous)
    """
    _instance: Optional['Neo4jConnectionManager'] = None
    _driver: Optional[Driver] = None
    
    def __new__(cls) -> 'Neo4jConnectionManager':
        if cls._instance is None:
            cls._instance = super(Neo4jConnectionManager, cls).__new__(cls)
        return cls._instance
    
    def get_driver(self) -> Driver:
        if self._driver is None:
            config = get_neo4j_config()
            trust_strategy = TrustAll() if config.TRUST_STRATEGY == "TRUST_ALL_CERTIFICATES" else TrustSystemCAs()

            self._driver = GraphDatabase.driver(
                config.URI,
                auth=(config.USERNAME, config.PASSWORD),
                max_connection_lifetime=config.MAX_CONNECTION_LIFETIME,
                max_connection_pool_size=config.MAX_CONNECTION_POOL_SIZE,
                connection_acquisition_timeout=config.CONNECTION_ACQUISITION_TIMEOUT,
                connection_timeout=config.CONNECTION_TIMEOUT,
                trusted_certificates=trust_strategy,
            )
        return self._driver
    
    def close_driver(self) -> None:
        if self._driver is not None:
            self._driver.close()
            self._driver = None


class AsyncNeo4jConnectionManager:
    """
    Manages Neo4j database connections with proper lifecycle management (Asynchronous)
    """
    _instance: Optional['AsyncNeo4jConnectionManager'] = None
    _driver: Optional[AsyncDriver] = None
    _loop_id: Optional[int] = None
    _pool_stats: Dict[str, Any] = {}
    _last_health_check: float = 0

    def __new__(cls) -> 'AsyncNeo4jConnectionManager':
        if cls._instance is None:
            cls._instance = super(AsyncNeo4jConnectionManager, cls).__new__(cls)
        return cls._instance

    def get_driver(self) -> AsyncDriver:
        import asyncio
        try:
            current_loop = id(asyncio.get_running_loop())
        except RuntimeError:
            current_loop = 0

        if self._driver is None or self._loop_id != current_loop:
            # If the driver already exists but the running loop has changed,
            # clear the old driver instance so we don't share connection futures.
            self._driver = None
            
            config = get_neo4j_config()
            trust_strategy = TrustAll() if config.TRUST_STRATEGY == "TRUST_ALL_CERTIFICATES" else TrustSystemCAs()

            self._driver = AsyncGraphDatabase.driver(
                config.URI,
                auth=(config.USERNAME, config.PASSWORD),
                max_connection_lifetime=config.MAX_CONNECTION_LIFETIME,
                max_connection_pool_size=config.MAX_CONNECTION_POOL_SIZE,
                connection_acquisition_timeout=config.CONNECTION_ACQUISITION_TIMEOUT,
                connection_timeout=config.CONNECTION_TIMEOUT,
                trusted_certificates=trust_strategy,
            )
            self._loop_id = current_loop
            self._pool_stats = {
                "pool_size": config.MAX_CONNECTION_POOL_SIZE,
                "max_lifetime": config.MAX_CONNECTION_LIFETIME,
                "acquisition_timeout": config.CONNECTION_ACQUISITION_TIMEOUT,
                "connection_timeout": config.CONNECTION_TIMEOUT,
            }
        return self._driver

    async def close_driver(self) -> None:
        if self._driver is not None:
            await self._driver.close()
            self._driver = None
            self._pool_stats = {}

    def get_pool_stats(self) -> Dict[str, Any]:
        """Return current connection pool configuration stats."""
        return dict(self._pool_stats)


def get_neo4j_driver() -> Driver:
    return Neo4jConnectionManager().get_driver()


def get_async_neo4j_driver() -> AsyncDriver:
    return AsyncNeo4jConnectionManager().get_driver()


def close_neo4j_driver() -> None:
    Neo4jConnectionManager().close_driver()


async def close_async_neo4j_driver() -> None:
    await AsyncNeo4jConnectionManager().close_driver()


async def test_async_connection() -> bool:
    try:
        driver = get_async_neo4j_driver()
        async with driver.session() as session:
            result = await session.run("RETURN 'Connection successful' AS message")
            record = await result.single()
            return record["message"] == "Connection successful"
    except Exception as e:
        print(f"Async Connection test failed: {e}")
        return False