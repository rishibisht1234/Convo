
from app.core.pubsub import publish_message
from app.websocket.manager import ConnectionManager


class RedisBroadcaster:
    def __init__(self, manager: ConnectionManager):
        self.manager = manager

    async def publish(
        self,
        chat_id: str,
        message: dict,
        exclude_user_id: str | None = None,
        target_user_id: str | None = None,
    ):
        await publish_message(
            f"chat:{chat_id}",
            {
                "chat_id": chat_id,
                "message": message,
                "exclude_user_id": exclude_user_id,
                "target_user_id": target_user_id,
            },
        )


    async def handle_event(self, event: dict):
        print("BROADCASTER RECEIVED:", event)

        chat_id = event["chat_id"]
        message = event["message"]
        target_user_id = event.get("target_user_id")

        if target_user_id:
            await self.manager.send_personal_message(
                chat_id,
                target_user_id,
                message,
            )
        else:
            await self.manager.broadcast_local(
                chat_id=chat_id,
                message=message,
                exclude_user_id=event.get("exclude_user_id"),
            )
