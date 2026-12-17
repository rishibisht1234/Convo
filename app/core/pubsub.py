
import json
import logging

from app.core.redis import redis_client, redis_subscriber

logger = logging.getLogger(__name__)


async def publish_message(channel: str, message: dict):
    await redis_client.publish(
        channel,
        json.dumps(message),
    )


async def subscribe(channel: str, callback):
    pubsub = redis_subscriber.pubsub()

    try:
        await pubsub.subscribe(channel)
        logger.info("Subscribed to Redis channel: %s", channel)

        async for event in pubsub.listen():
            if event["type"] != "message":
                continue

            try:
                data = json.loads(event["data"])
                await callback(data)
            except Exception:
                logger.exception("Failed to process Redis event")

    finally:
        await pubsub.aclose()


async def subscribe_all(callback):
    pubsub = redis_subscriber.pubsub()

    try:
        await pubsub.psubscribe("chat:*")
        print("REDIS: Subscribed to chat:*")

        async for event in pubsub.listen():
            if event["type"] != "pmessage":
                continue

            print("REDIS EVENT RECEIVED:", event["data"])

            try:
                data = json.loads(event["data"])
                await callback(data)
            except Exception:
                logger.exception("Failed to process Redis event")

    finally:
        await pubsub.aclose()