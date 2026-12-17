import redis.asyncio as redis

from app.core.config import settings

redis_client = redis.from_url(
    settings.REDIS_URL,
    decode_responses=True
)
redis_subscriber = redis.from_url(
    settings.REDIS_URL,
    decode_responses=True,
)


async def get_redis():
    return redis_client


async def close_redis():
    await redis_subscriber.aclose()
    await redis_client.aclose()

