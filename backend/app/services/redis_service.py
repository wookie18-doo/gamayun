from redis.asyncio import Redis

from app.libs.redis.client import RedisClient


class RedisService:
    """
    Business logic for working with Redis.

    Wraps a low-level :class:`~app.libs.redis.client.RedisClient`. Not
    exposed through an example API or GraphQL route -- it's up to the
    caller (your own endpoint, a taskiq task, ...) to obtain the client
    from ``request.app.state.redis_client`` and construct this service.
    """

    def __init__(self, client: RedisClient) -> None:
        self.client = client

    async def get_value(self, key: str) -> str | None:
        """
        Read a value from redis.

        :param key: redis key to read.
        :return: stored value, if any.
        """
        async with Redis(connection_pool=self.client.pool) as redis:
            value = await redis.get(key)
        if isinstance(value, bytes):
            return value.decode("utf-8")
        return value

    async def set_value(self, key: str, value: str) -> None:
        """
        Write a value to redis.

        :param key: redis key to write.
        :param value: value to store.
        """
        async with Redis(connection_pool=self.client.pool) as redis:
            await redis.set(name=key, value=value)

    async def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        """
        Increment a counter; the first increment starts its expiry window.

        :param key: redis key of the counter.
        :param ttl_seconds: lifetime of the counter, set on the first hit.
        :return: the counter value after the increment.
        """
        async with Redis(connection_pool=self.client.pool) as redis:
            value = int(await redis.incr(key))
            # ttl -1 also heals a counter whose first EXPIRE was lost
            if value == 1 or await redis.ttl(key) == -1:
                await redis.expire(key, ttl_seconds)
        return value

    async def set_with_ttl(self, key: str, value: str, ttl_seconds: int) -> None:
        """
        Write a value that expires on its own.

        :param key: redis key to write.
        :param value: value to store.
        :param ttl_seconds: lifetime of the key.
        """
        async with Redis(connection_pool=self.client.pool) as redis:
            await redis.set(name=key, value=value, ex=ttl_seconds)

    async def delete_value(self, key: str) -> None:
        """
        Remove a key; a missing key is ignored.

        :param key: redis key to remove.
        """
        async with Redis(connection_pool=self.client.pool) as redis:
            await redis.delete(key)
